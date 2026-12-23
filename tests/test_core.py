from __future__ import annotations

import os
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from mgs4_remastered_importer.asset_names import (
    AssetNameError,
    AssetNameRegistry,
    asset_hash_from_path,
    load_user_names,
)
from mgs4_remastered_importer.catalog import (
    MISSION,
    MODEL,
    MOTION,
    STAGE,
    AssetRecord,
    GameCatalog,
    first_model_occurrences,
    infer_auxiliary_stage_models,
    infer_exterior_stage_models,
    select_default_motion,
)
from mgs4_remastered_importer.errors import FormatError, TextureCacheError
from mgs4_remastered_importer.formats.common import strcode, uint32_to_int32
from mgs4_remastered_importer.formats.gcx import (
    GcxDocument,
    _ScriptDecoder,
    extract_section_geometries,
    extract_stage_layout,
    parse_gcx,
)
from mgs4_remastered_importer.formats.geom import GeomEffect, GeomEffects
from mgs4_remastered_importer.formats.mdn import parse_mdn
from mgs4_remastered_importer.formats.mtar import MotionArchive, parse_mtar
from mgs4_remastered_importer.formats.texture import (
    TextureResolver,
    _write_tga,
    ensure_writable_cache,
)
from mgs4_remastered_importer.formats.vpak import (
    VpakArchive,
    decompress_lz4_block,
)
from mgs4_remastered_importer.inferred_lods import (
    inferred_lod_chain,
    inferred_lod_chains,
    inferred_lod_lower_hashes,
    is_inferred_lod_lower,
)
from mgs4_remastered_importer.level_names import (
    mission_label,
    mission_name,
    mission_name_for_stage,
    stage_area_aliases,
    stage_area_label,
    stage_area_name,
)


INSTALL_ROOT = Path(
    os.environ.get(
        "MGS4_ROOT",
        r"E:\SteamLibrary\steamapps\common\METAL GEAR SOLID 4",
    )
)
DATA_ROOT = INSTALL_ROOT / "MGS4" if (INSTALL_ROOT / "MGS4").is_dir() else INSTALL_ROOT
STAGE_PAK = DATA_ROOT / "common" / "stage" / "stage_data_compressed.1.pak"
RIG_PATH = "common/stage/stage01/s01a00l/cache/007ec102.mdn"
MOTION_PATH = "common/stage/stage01/s01a00l/cache/0005bb6e.mtar"
CHARACTER_MOTION_PATH = "common/stage/stage01/s01a00l/cache/00815bae.mtar"
RESTART_STRIP_PATH = "common/stage/stage00/r_sna01/resident/00397327.mdn"
NON_MDN_PATH = "common/stage/slot/00000027/cache/00560e6d.mdn"
BUNDLED_NAMES = (
    Path(__file__).resolve().parents[1]
    / "mgs4_remastered_importer"
    / "resources"
    / "solideye_dictionary.txt"
)


class AssetNameTests(unittest.TestCase):
    def test_hash_is_parsed_from_asset_filename(self):
        self.assertEqual(
            asset_hash_from_path("common/mesh/pc/00c3a92a.mdn"),
            0x00C3A92A,
        )
        self.assertEqual(asset_hash_from_path(r"cache\000062b5.mdn"), 0x000062B5)
        self.assertIsNone(asset_hash_from_path("cache/model.mdn"))
        self.assertIsNone(asset_hash_from_path("cache/123456789.mdn"))

    def test_bundled_names_preserve_collisions(self):
        with tempfile.TemporaryDirectory() as temporary:
            registry = AssetNameRegistry.load(
                BUNDLED_NAMES,
                Path(temporary) / "asset_names.json",
            )
        self.assertEqual(
            registry.bundled_candidates(0x000062B5),
            ("s01a_bpot_a0_sk",),
        )
        self.assertEqual(
            registry.bundled_candidates(0x0031397B),
            ("nwp_def", "p90_def"),
        )
        self.assertEqual(registry.display_name(0x00C3A92A), "")

    def test_custom_name_overrides_and_persists(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            wordlist = directory / "bundled.txt"
            wordlist.write_text("known_name\n", encoding="utf-8")
            user_path = directory / "asset_names.json"
            registry = AssetNameRegistry.load(wordlist, user_path)
            name_hash = next(iter(registry.bundled_names))

            registry.set_custom_name(name_hash, "Friendly Name")
            self.assertEqual(registry.display_name(name_hash), "Friendly Name")
            self.assertEqual(
                registry.searchable_names(name_hash),
                ("Friendly Name", "known_name"),
            )
            reloaded = AssetNameRegistry.load(wordlist, user_path)
            self.assertEqual(reloaded.custom_name(name_hash), "Friendly Name")

            self.assertTrue(reloaded.remove_custom_name(name_hash))
            self.assertEqual(reloaded.display_name(name_hash), "known_name")
            self.assertFalse(reloaded.remove_custom_name(name_hash))

    def test_import_merges_without_overwriting_by_default(self):
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            wordlist = directory / "bundled.txt"
            wordlist.write_text("known_name\n", encoding="utf-8")
            user_path = directory / "asset_names.json"
            registry = AssetNameRegistry.load(wordlist, user_path)
            registry.set_custom_name(1, "Existing")

            imported_path = directory / "imported.json"
            imported_path.write_text(
                '{"schema_version": 1, "names": {'
                '"00000001": "Replacement", "00000002": "Added"}}',
                encoding="utf-8",
            )
            result = registry.import_custom_names(
                imported_path,
                overwrite_existing=False,
            )
            self.assertEqual((result.added, result.updated, result.skipped), (1, 0, 1))
            self.assertEqual(registry.custom_name(1), "Existing")
            self.assertEqual(registry.custom_name(2), "Added")

            result = registry.import_custom_names(
                imported_path,
                overwrite_existing=True,
            )
            self.assertEqual((result.added, result.updated, result.skipped), (0, 1, 1))
            self.assertEqual(registry.custom_name(1), "Replacement")

    def test_invalid_user_dictionary_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "invalid.json"
            path.write_text(
                '{"schema_version": 1, "names": {"not-a-hash": "Name"}}',
                encoding="utf-8",
            )
            with self.assertRaisesRegex(AssetNameError, "Invalid asset hash"):
                load_user_names(path)


class InferredLodTests(unittest.TestCase):
    def test_validated_chains_are_loaded_highest_to_lowest(self):
        chains = inferred_lod_chains()
        self.assertEqual(len(chains), 105)
        self.assertEqual(sum(len(chain) for chain in chains), 307)
        self.assertEqual(sum(len(chain) == 3 for chain in chains), 97)
        self.assertEqual(sum(len(chain) == 2 for chain in chains), 8)
        self.assertIn(
            (0x0051D172, 0x0051A3F7, 0x0051B7F4),
            chains,
        )

    def test_every_member_resolves_to_its_complete_chain(self):
        chain = (0x0051D172, 0x0051A3F7, 0x0051B7F4)
        self.assertEqual(inferred_lod_chain(chain[0]), chain)
        self.assertEqual(inferred_lod_chain(chain[1]), chain)
        self.assertEqual(inferred_lod_chain(chain[2]), chain)
        self.assertIsNone(inferred_lod_chain(0x00FFFFFF))

    def test_only_lower_levels_are_hidden(self):
        lower_hashes = inferred_lod_lower_hashes()
        self.assertEqual(len(lower_hashes), 202)
        self.assertNotIn(0x0051D172, lower_hashes)
        self.assertTrue(is_inferred_lod_lower(0x0051A3F7))
        self.assertTrue(is_inferred_lod_lower(0x0051B7F4))
        self.assertFalse(is_inferred_lod_lower(0x0051D172))


class CommonFormatTests(unittest.TestCase):
    def test_uint32_to_int32_preserves_the_source_bit_pattern(self):
        self.assertEqual(uint32_to_int32(0), 0)
        self.assertEqual(uint32_to_int32(0x7FFFFFFF), 0x7FFFFFFF)
        self.assertEqual(uint32_to_int32(0x80000000), -0x80000000)
        self.assertEqual(uint32_to_int32(0xFFFFFFFF), -1)
        self.assertEqual(uint32_to_int32(0x80000000) & 0xFFFFFFFF, 0x80000000)
        with self.assertRaises(ValueError):
            uint32_to_int32(-1)
        with self.assertRaises(ValueError):
            uint32_to_int32(0x100000000)


class Lz4Tests(unittest.TestCase):
    def test_literal_block(self):
        self.assertEqual(decompress_lz4_block(b"\x50hello", 5), b"hello")

    def test_literal_length_extension(self):
        literal = b"abcdefghijklmnopqrst"
        self.assertEqual(
            decompress_lz4_block(b"\xf0\x05" + literal, len(literal)),
            literal,
        )

    def test_non_overlapping_match(self):
        block = b"\x80abcdWXYZ\x08\x00"
        self.assertEqual(
            decompress_lz4_block(block, 12),
            b"abcdWXYZabcd",
        )

    def test_overlapping_match(self):
        block = b"\x32abc\x03\x00"
        self.assertEqual(decompress_lz4_block(block, 9), b"abcabcabc")

    def test_match_length_extension(self):
        block = b"\x4fabcd\x04\x00\x01"
        self.assertEqual(
            decompress_lz4_block(block, 24),
            b"abcd" * 6,
        )

    def test_decodes_without_declared_size(self):
        block = b"\x32abc\x03\x00"
        self.assertEqual(decompress_lz4_block(block), b"abcabcabc")

    def test_rejects_truncated_literal(self):
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"\x20a")

    def test_rejects_truncated_match_offset(self):
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"\x00\x01")

    def test_rejects_invalid_match_offsets(self):
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"\x00\x00\x00")
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"\x00\x01\x00")

    def test_enforces_declared_size(self):
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"\x50hello", 4)
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"\x50hello", 6)
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"\x10a\x01\x00", 4)
        with self.assertRaises(FormatError):
            decompress_lz4_block(b"", -1)


class GcxDecoderTests(unittest.TestCase):
    @staticmethod
    def _strcode(value: int) -> bytes:
        return b"\x06" + value.to_bytes(3, "little")

    @classmethod
    def _command(cls, name_hash: int, body: bytes = b"") -> bytes:
        header = cls._strcode(name_hash) if name_hash else b""
        content = b"\x01\x00\x00" + bytes((len(header),)) + header + body
        return bytes((0x6D, len(content))) + content

    @staticmethod
    def _parameter(letter: str, name_hash: int, values: bytes) -> bytes:
        content = letter.encode("ascii") + name_hash.to_bytes(3, "little")
        content += values
        return bytes((0x5D, len(content))) + content

    def test_unnamed_commands_do_not_shift_parent_indices(self):
        put_stage_model_set = 0x7E641F
        models = (0x123456, 0x654321)
        script = _ScriptDecoder(
            self._command(0)
            + self._command(
                0x00ABCD,
                self._parameter(
                    "d",
                    strcode("data"),
                    b"".join(self._strcode(value) for value in models),
                )
                # Literal 1, stored as value + 1 in a short literal tag.
                + self._parameter("a", strcode("argc"), b"\xC2")
                + self._command(
                    put_stage_model_set,
                    # Argument 1 of the enclosing foreach.
                    self._parameter("m", strcode("model"), b"\x41"),
                ),
            )
        ).decode()

        self.assertEqual(
            [command.parent_index for command in script.commands],
            [None, None, 1],
        )
        self.assertEqual(script.commands[1].name_hash, 0x00ABCD)
        layout = extract_stage_layout(GcxDocument((script,)))
        self.assertEqual(layout.stage_model_hashes, models)
        self.assertEqual(layout.placements, ())

    def _foreach_models(self, columns: bytes, rows: bytes, model: bytes):
        script = _ScriptDecoder(
            self._command(
                0x00ABCD,
                self._parameter("a", strcode("argc"), columns)
                + self._parameter("r", strcode("repeat"), b"\xC3")
                + self._parameter("d", strcode("data"), rows)
                + self._command(
                    0x7E641F,
                    self._parameter("m", strcode("model"), model),
                ),
            )
        ).decode()
        return extract_stage_layout(GcxDocument((script,))).stage_model_hashes

    def test_foreach_entries_without_a_value_keep_their_column(self):
        models = (0x123456, 0x654321)
        entries = {
            "variable": b"\x19\x00\x05\x8C",
            "string": b"\x07\x03ab\x00",
            "array lookup": b"\x24\x00\x06\x62\xD9\xC1",
        }
        for label, entry in entries.items():
            with self.subTest(entry=label):
                rows = b"".join(
                    self._strcode(0x00AAAA) + entry + self._strcode(model)
                    for model in models
                )
                self.assertEqual(
                    self._foreach_models(b"\xC4", rows, b"\x43"),
                    models,
                )
                # The entry itself must not be mistaken for a model.
                self.assertEqual(
                    self._foreach_models(b"\xC4", rows, b"\x42"),
                    (),
                )

    def _placed_positions(self, parameters: bytes):
        return [
            placement.position and placement.position[0]
            for placement in self._place(self._put_object(parameters))
        ]

    def _put_object(self, parameters: bytes) -> bytes:
        return self._command(
            0x07A516,
            self._parameter("m", strcode("model"), self._strcode(0x123456))
            + parameters,
        )

    @staticmethod
    def _place(commands: bytes):
        """Read commands using two GEOM files that repeat the same names."""

        def section(offset: float) -> GeomEffects:
            zero = (0.0, 0.0, 0.0)
            return GeomEffects(
                (
                    GeomEffect(0x0A0A0A, zero, zero, None),
                    GeomEffect(0x00C1C1, (offset + 1.0, 0.0, 0.0), zero, 0),
                    GeomEffect(0x00C2C2, (offset + 2.0, 0.0, 0.0), zero, 0),
                    GeomEffect(0x0B0B0B, zero, zero, None),
                    GeomEffect(0x00C1C1, (offset + 3.0, 0.0, 0.0), zero, 3),
                )
            )

        return extract_stage_layout(
            GcxDocument((_ScriptDecoder(commands).decode(),)),
            (section(0.0), section(100.0)),
        ).placements

    def test_effect_group_places_the_model_at_every_child(self):
        self.assertEqual(
            self._placed_positions(
                self._parameter("e", 0x9B9E62, self._strcode(0x0A0A0A))
            ),
            [1.0, 2.0, 101.0, 102.0],
        )

    def test_property_pair_selects_the_child_of_its_group(self):
        self.assertEqual(
            self._placed_positions(
                self._parameter(
                    "p",
                    strcode("prop"),
                    self._strcode(0x0B0B0B) + self._strcode(0x00C1C1),
                )
            ),
            [3.0, 103.0],
        )

    def test_breakable_object_places_only_its_intact_model(self):
        placements = self._place(
            self._command(
                0x9396D5,
                self._parameter("p", 0x34BAF7, self._strcode(0x0A0A0A))
                + self._parameter(
                    "m",
                    strcode("model"),
                    b"".join(
                        self._strcode(value)
                        for value in (0x111111, 0x222222, 0x333333)
                    ),
                ),
            )
        )
        self.assertEqual(
            [(item.model_hash, item.position[0]) for item in placements],
            [(0x111111, x) for x in (1.0, 2.0, 101.0, 102.0)],
        )

    def test_object_effect_places_the_model_at_a_named_point(self):
        placements = self._place(
            self._command(
                0x192604,
                self._parameter("p", 0x9C3EAB, self._strcode(0x00C2C2))
                + self._parameter(
                    "m", strcode("model"), self._strcode(0x111111)
                ),
            )
        )
        self.assertEqual(
            [item.position[0] for item in placements], [2.0, 102.0]
        )

    def test_two_commands_do_not_stack_copies_of_a_model(self):
        model = self._parameter("m", strcode("model"), self._strcode(0x123456))
        group = self._strcode(0x0B0B0B)
        placements = self._place(
            self._put_object(self._parameter("e", 0x9B9E62, group))
            + self._command(
                0x2808D7, model + self._parameter("p", 0x34BAF7, group)
            )
        )
        self.assertEqual(
            [(item.command_hash, item.position[0]) for item in placements],
            [(0x07A516, 3.0), (0x07A516, 103.0)],
        )

    def test_unknown_reference_stays_unresolved(self):
        self.assertEqual(
            self._placed_positions(
                self._parameter("e", 0x9B9E62, self._strcode(0x00DEAD))
            ),
            [None],
        )

    def test_streamed_sections_are_read_from_the_load_command(self):
        rows = (
            self._strcode(0xC8731A)
            + b"\x01\x83\x21"
            + self._strcode(0xC8771A)
            + b"\xC2"
        )
        script = _ScriptDecoder(
            self._command(
                0x00ABCD,
                self._parameter("a", strcode("argc"), b"\xC3")
                + self._parameter("d", strcode("data"), rows)
                + self._command(
                    0x6569FE,
                    self._parameter("M", 0x92D665, b"\x41")
                    + self._parameter("s", strcode("slot"), b"\x42"),
                ),
            )
        ).decode()
        self.assertEqual(
            extract_section_geometries(GcxDocument((script,))),
            ((0x2183, 0xC8731A), (0x1, 0xC8771A)),
        )

    def test_foreach_ignores_rows_beyond_its_repeat_count(self):
        models = (0x123456, 0x654321, 0x00CAFE)
        rows = b"".join(self._strcode(model) for model in models)
        self.assertEqual(
            self._foreach_models(b"\xC2", rows, b"\x41"),
            models[:2],
        )


class TextureCacheTests(unittest.TestCase):
    def test_writable_cache_is_created_without_leftovers(self):
        with tempfile.TemporaryDirectory() as temporary:
            cache = Path(temporary) / "nested" / "cache"
            ensure_writable_cache(cache)
            self.assertTrue(cache.is_dir())
            self.assertEqual(list(cache.iterdir()), [])

    def test_unusable_cache_is_reported(self):
        with tempfile.TemporaryDirectory() as temporary:
            blocker = Path(temporary) / "file"
            blocker.write_bytes(b"")
            with self.assertRaisesRegex(TextureCacheError, "not writable"):
                ensure_writable_cache(blocker / "cache")


class TextureConversionTests(unittest.TestCase):
    def test_argb32_is_batched_to_tga_bgra(self):
        payload = bytes(
            (
                0x10,
                0x20,
                0x30,
                0x40,
                0x50,
                0x60,
                0x70,
                0x80,
            )
        )
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "texture.tga"
            _write_tga(path, payload, 2, 1)
            self.assertEqual(
                path.read_bytes()[18:],
                bytes(
                    (
                        0x40,
                        0x30,
                        0x20,
                        0x10,
                        0x80,
                        0x70,
                        0x60,
                        0x50,
                    )
                ),
            )


class MotionSelectionTests(unittest.TestCase):
    @staticmethod
    def _candidate(
        virtual_path: str,
        bone_hashes: tuple[int, ...],
        clip_count: int,
    ) -> tuple[AssetRecord, MotionArchive]:
        return (
            AssetRecord(MOTION, virtual_path, None, 0),
            MotionArchive(
                max_joint_count=0,
                max_effect_position_count=0,
                flags=0,
                bone_hashes=bone_hashes,
                clips=(),
                source_motion_count=clip_count,
            ),
        )

    def test_exact_skeleton_has_priority(self):
        selected = select_default_motion(
            (1, 2, 3),
            (
                self._candidate("cache/partial.mtar", (1, 2), 1_000),
                self._candidate("cache/exact.mtar", (1, 2, 3), 1),
            ),
        )
        self.assertEqual(selected.virtual_path, "cache/exact.mtar")

    def test_coverage_clip_count_and_path_break_ties(self):
        selected = select_default_motion(
            (1, 2, 3, 4),
            (
                self._candidate("cache/small.mtar", (1,), 1_000),
                self._candidate("cache/short.mtar", (1, 2), 5),
                self._candidate("cache/z.mtar", (1, 2), 10),
                self._candidate("cache/a.mtar", (1, 2), 10),
            ),
        )
        self.assertEqual(selected.virtual_path, "cache/a.mtar")

    def test_incompatible_and_empty_archives_are_ignored(self):
        selected = select_default_motion(
            (1, 2, 3),
            (
                self._candidate("cache/incompatible.mtar", (1, 4), 10),
                self._candidate("cache/empty-bones.mtar", (), 10),
                self._candidate("cache/empty-clips.mtar", (1,), 0),
            ),
        )
        self.assertIsNone(selected)


class CatalogFilterTests(unittest.TestCase):
    def test_first_model_occurrences_preserve_catalog_order(self):
        first = AssetRecord(
            MODEL,
            "common/stage/stage00/s00a10l/cache/00e1a168.mdn",
            None,
            3_440,
        )
        duplicate = AssetRecord(
            MODEL,
            "common/stage/stage01/s01a00l/cache/00e1a168.mdn",
            None,
            3_440,
        )
        other = AssetRecord(
            MODEL,
            "common/stage/stage01/s01a00l/cache/00463172.mdn",
            None,
            21_280,
        )

        self.assertEqual(
            first_model_occurrences((first, duplicate, other)),
            (first, other),
        )


class LevelNameTests(unittest.TestCase):
    def test_stage_area_name_and_label_preserve_the_code(self):
        virtual_path = "common/stage/stage01/s01a00l"
        self.assertEqual(stage_area_name(virtual_path), "Ground Zero")
        self.assertEqual(
            mission_name_for_stage(virtual_path),
            "Act 1: Liquid Sun",
        )
        self.assertEqual(
            stage_area_label(virtual_path),
            "Ground Zero  (s01a00l)  [Act 1: Liquid Sun]",
        )
        self.assertEqual(
            AssetRecord(STAGE, virtual_path, None, 0).label,
            "Ground Zero  (s01a00l)  [Act 1: Liquid Sun]",
        )
        self.assertEqual(
            stage_area_aliases(virtual_path),
            ("Middle East Infiltration",),
        )

    def test_mission_name_and_label_preserve_the_code(self):
        virtual_path = r"common\stage\stage04\s04"
        self.assertEqual(mission_name(virtual_path), "Act 4: Twin Suns")
        self.assertEqual(
            mission_label(virtual_path),
            r"Act 4: Twin Suns  (s04)  [stage04]",
        )

    def test_internal_stage_groups_are_named_explicitly(self):
        self.assertEqual(
            stage_area_name("common/stage/stage00/mg_extra"),
            "Internal: Extra Shared Assets",
        )
        self.assertEqual(
            stage_area_name("common/stage/stage00/r_sna01"),
            "Internal: Snake Resident Assets",
        )

    def test_unknown_level_codes_keep_the_previous_fallback_label(self):
        self.assertEqual(
            stage_area_label("common/stage/stage99/unknown"),
            "stage99 / unknown",
        )
        self.assertEqual(
            mission_label("common/stage/stage99/s99"),
            "stage99 / s99 mission",
        )


@unittest.skipUnless(STAGE_PAK.is_file(), "MGS4 installation is not available")
class InstalledAssetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.archive = VpakArchive(STAGE_PAK)

    def test_catalog_discovers_asset_types(self):
        catalog = GameCatalog(INSTALL_ROOT)
        self.assertGreater(len(catalog.search(MODEL, limit=0)), 6_000)
        self.assertGreater(len(catalog.search(MOTION, limit=0)), 200)
        self.assertGreater(len(catalog.search(STAGE, limit=0)), 60)
        self.assertGreater(len(catalog.search(MISSION, limit=0)), 5)

    def test_every_catalog_level_has_a_mapped_name(self):
        catalog = GameCatalog(INSTALL_ROOT)
        stages = catalog.search(STAGE, limit=0)
        missions = catalog.search(MISSION, limit=0)
        self.assertEqual(len(stages), 67)
        self.assertEqual(len(missions), 10)
        self.assertEqual(
            [stage.virtual_path for stage in stages if not stage_area_name(
                stage.virtual_path
            )],
            [],
        )
        self.assertEqual(
            [mission.virtual_path for mission in missions if not mission_name(
                mission.virtual_path
            )],
            [],
        )

    def test_catalog_falls_back_to_compatible_chapter_motion(self):
        catalog = GameCatalog(INSTALL_ROOT)
        model_asset = next(
            asset
            for asset in catalog.search(MODEL, "00aee46b.mdn", limit=0)
            if asset.virtual_path
            == "common/stage/stage03/s03a00l/cache/00aee46b.mdn"
        )
        model = parse_mdn(catalog.read(model_asset))
        motion_asset = catalog.default_motion_for_model(
            model_asset,
            tuple(bone.name_hash for bone in model.bones),
        )
        self.assertIsNotNone(motion_asset)
        self.assertEqual(
            motion_asset.virtual_path,
            "common/stage/stage03/s03a35l/cache/0084802f.mtar",
        )

    def test_catalog_falls_back_to_reused_model_motion(self):
        catalog = GameCatalog(INSTALL_ROOT)
        for virtual_path in (
            "common/stage/stage02/s02a30l/cache/00463172.mdn",
            "common/stage/stage03/s03a15l/cache/00463172.mdn",
            "ww/stage/slot/0000301e/cache/00463172.mdn",
        ):
            model_asset = next(
                asset
                for asset in catalog.search(MODEL, "00463172.mdn", limit=0)
                if asset.virtual_path == virtual_path
            )
            model = parse_mdn(catalog.read(model_asset))
            motion_asset = catalog.default_motion_for_model(
                model_asset,
                tuple(bone.name_hash for bone in model.bones),
            )
            self.assertIsNotNone(motion_asset)
            self.assertEqual(
                motion_asset.virtual_path,
                "common/stage/stage01/s01a10l/cache/00489370.mtar",
            )

    def test_catalog_resolves_inferred_lod_chain_from_any_member(self):
        catalog = GameCatalog(INSTALL_ROOT)
        selected = catalog.model_for_hash(
            0x0051A3F7,
            "common/stage/stage02/s02a40l",
        )
        self.assertIsNotNone(selected)
        chain = catalog.inferred_lod_models(selected)
        self.assertEqual(
            tuple(Path(asset.virtual_path).stem for asset in chain),
            ("0051d172", "0051a3f7", "0051b7f4"),
        )
        self.assertTrue(
            all(
                asset.virtual_path.startswith(
                    "common/stage/stage02/s02a40l/"
                )
                for asset in chain
            )
        )
        self.assertEqual(catalog.inferred_lod_models(chain[-1]), chain)

    def test_stage_layout_resolves_environment_and_auxiliary_models(self):
        catalog = GameCatalog(INSTALL_ROOT)
        stage = catalog.search(STAGE, "stage05/s20a10l", limit=1)[0]
        resources = catalog.stage_resources(stage.virtual_path)
        self.assertEqual(len(resources.models), 22)
        self.assertEqual(len(resources.scripts), 1)
        self.assertEqual(len(resources.geometries), 1)
        self.assertEqual(len(resources.configurations), 1)

        manifest = catalog.stage_manifest(stage.virtual_path)
        self.assertEqual(len(manifest.models), 104)
        self.assertEqual(manifest.unresolved_models, ())
        self.assertIn(
            "common/stage/stage04/s04a75l/cache/00674471.mdn",
            {asset.virtual_path for asset in manifest.models},
        )
        self.assertIn(
            "common/stage/stage04/s04a75l/cache/00174953.mdn",
            {asset.virtual_path for asset in manifest.models},
        )

        layout = catalog.stage_layout(stage.virtual_path)
        self.assertIsNotNone(layout)
        self.assertEqual(
            set(layout.stage_model_hashes),
            {
                0x00FB6416,
                0x00931C63,
                0x002EA1C9,
                0x00C3447C,
                0x00B53074,
                0x00B53874,
                0x00B54074,
            },
        )
        self.assertEqual(layout.placements, ())
        for name_hash in layout.stage_model_hashes:
            asset = catalog.model_for_hash(name_hash, stage.virtual_path)
            self.assertIsNotNone(asset)
            self.assertTrue(
                asset.virtual_path.startswith(
                    "common/stage/stage05/s20a10l/"
                )
            )
        models = {
            asset: parse_mdn(catalog.read(asset))
            for asset in manifest.models
        }
        selected = tuple(
            catalog.model_for_hash(name_hash, stage.virtual_path)
            for name_hash in layout.stage_model_hashes
        )
        auxiliary = infer_auxiliary_stage_models(models, selected)
        self.assertEqual(
            {Path(asset.virtual_path).stem for asset in auxiliary},
            {"00374816", "00674471", "00f7458e"},
        )
        self.assertEqual(
            {
                Path(asset.virtual_path).stem:
                sum(len(mesh.triangles) for mesh in models[asset].meshes)
                for asset in auxiliary
            },
            {
                "00374816": 266,
                "00674471": 8_894,
                "00f7458e": 873,
            },
        )
        exterior = infer_exterior_stage_models(
            models,
            (*selected, *auxiliary),
        )
        self.assertEqual(
            tuple(Path(asset.virtual_path).stem for asset in exterior),
            ("00174953", "00374492"),
        )
        self.assertEqual(
            {
                Path(asset.virtual_path).stem: (
                    models[asset].header.bone_count,
                    len(models[asset].meshes),
                )
                for asset in exterior
            },
            {
                "00174953": (10, 1),
                "00374492": (59, 16),
            },
        )

    def test_layouts_with_unnamed_script_commands(self):
        catalog = GameCatalog(INSTALL_ROOT)
        # These scripts previously caused an endless loop and an IndexError.
        expected = {
            "common/stage/stage02/s02a50l": (14, 125),
            "common/stage/stage04/s04a65l": (13, 0),
        }
        for prefix, (model_count, placement_count) in expected.items():
            with self.subTest(prefix=prefix):
                resources = catalog.stage_resources(prefix)
                for resource in resources.scripts:
                    for script in parse_gcx(catalog.read(resource)).scripts:
                        for index, command in enumerate(script.commands):
                            # Checked before the layout, which would hang on
                            # a cyclic parent chain.
                            self.assertLess(
                                -1
                                if command.parent_index is None
                                else command.parent_index,
                                index,
                            )
                layout = catalog.stage_layout(prefix)
                self.assertEqual(len(layout.stage_model_hashes), model_count)
                self.assertEqual(len(layout.placements), placement_count)

    def test_every_layout_model_and_position_exists(self):
        catalog = GameCatalog(INSTALL_ROOT)
        layouts = 0
        commands = set()
        for stage in catalog.assets:
            if stage.kind != STAGE:
                continue
            layout = catalog.stage_layout(stage.virtual_path)
            if layout is None:
                continue
            layouts += 1
            commands.update(item.command_hash for item in layout.placements)
            with self.subTest(stage=stage.virtual_path):
                self.assertEqual(
                    [
                        f"{name_hash:08X}"
                        for name_hash in layout.model_hashes
                        if catalog.model_for_hash(name_hash, stage.virtual_path)
                        is None
                    ],
                    [],
                )
                self.assertEqual(
                    [
                        placement
                        for placement in layout.placements
                        if placement.position is None
                        and (placement.effect_hash or placement.property_hash)
                    ],
                    [],
                )
        self.assertGreater(layouts, 0)
        # Breakable and interactive objects must not be skipped.
        self.assertLessEqual({0x9396D5, 0x2808D7, 0x9EF3C9, 0x192604}, commands)

    def test_mission_groups_stage_areas_and_direct_placements(self):
        catalog = GameCatalog(INSTALL_ROOT)
        mission = catalog.search(MISSION, "stage05/s20", limit=1)[0]
        stages = catalog.mission_stages(mission.virtual_path)
        self.assertEqual(
            tuple(stage.virtual_path for stage in stages),
            (
                "common/stage/stage05/s20a00l",
                "common/stage/stage05/s20a10l",
            ),
        )
        layout = catalog.stage_layout(stages[0].virtual_path)
        self.assertEqual(
            layout.stage_model_hashes,
            (0x000ACB5F, 0x004DA2BB),
        )
        self.assertEqual(len(layout.placements), 4)
        self.assertEqual(
            {placement.model_hash for placement in layout.placements},
            {0x00FF5F4B},
        )
        self.assertTrue(
            all(placement.position is not None for placement in layout.placements)
        )

    def test_rigged_model_and_matching_motion(self):
        model = parse_mdn(self.archive.fetch(RIG_PATH))
        motion = parse_mtar(self.archive.fetch(MOTION_PATH))
        self.assertEqual(len(model.bones), 70)
        self.assertEqual(motion.source_motion_count, 3)
        self.assertEqual(len(motion.clips), 3)
        self.assertEqual(set(motion.bone_hashes), {bone.name_hash for bone in model.bones})
        self.assertTrue(any(mesh.weights for mesh in model.meshes))
        self.assertTrue(any(mesh.bone_indices for mesh in model.meshes))
        self.assertTrue(all(clip.tracks for clip in motion.clips))

    def test_restart_separated_triangle_strip(self):
        model = parse_mdn(self.archive.fetch(RESTART_STRIP_PATH))
        self.assertEqual(len(model.meshes), 1)
        self.assertEqual(len(model.meshes[0].triangles), 84)

    def test_motion_quaternion_uses_blender_convention(self):
        motion = parse_mtar(
            self.archive.fetch(CHARACTER_MOTION_PATH),
            max_clips=1,
        )
        self.assertEqual(motion.clips[0].source_index, 0)
        key = motion.clips[0].tracks[0].rotations[0]
        self.assertEqual(key.frame, 1)
        expected = (
            0.9999839678277213,
            -0.005375227720716683,
            -0.001780708699733073,
            0.0000095396085132908,
        )
        for actual, wanted in zip(key.value, expected):
            self.assertAlmostEqual(actual, wanted, places=7)

    def test_non_mdn_payload_is_rejected(self):
        payload = self.archive.fetch(NON_MDN_PATH)
        self.assertEqual(payload[:4], b"INDX")
        with self.assertRaisesRegex(FormatError, "Not an MDN model"):
            parse_mdn(payload)

    def test_texture_resolution_writes_blender_input(self):
        model = parse_mdn(self.archive.fetch(RIG_PATH))
        texture_hash = model.textures[0].name_hash
        with tempfile.TemporaryDirectory() as temporary:
            resolver = TextureResolver(DATA_ROOT, temporary)
            path, source = resolver.materialize(texture_hash)
            self.assertTrue(path.is_file())
            self.assertGreater(source.width, 0)
            self.assertGreater(source.height, 0)
            self.assertIn(path.suffix.lower(), {".dds", ".tga"})
            if path.suffix.lower() == ".dds":
                self.assertEqual(path.read_bytes()[:4], b"DDS ")

            with (
                mock.patch.object(Path, "write_bytes", side_effect=OSError(28, "full")),
                self.assertRaisesRegex(TextureCacheError, "Cannot cache texture"),
            ):
                path.unlink()
                resolver.materialize(texture_hash)

            cached_resolver = TextureResolver(DATA_ROOT, temporary)
            with mock.patch.object(
                cached_resolver,
                "_scan_sources",
                side_effect=AssertionError("source archives were rescanned"),
            ):
                self.assertEqual(
                    cached_resolver.resolve(texture_hash),
                    source,
                )


if __name__ == "__main__":
    unittest.main()

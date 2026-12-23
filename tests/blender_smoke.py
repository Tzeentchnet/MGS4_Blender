from __future__ import annotations

from dataclasses import replace
import os
from pathlib import Path
import sys
import tempfile

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mgs4_remastered_importer.blender_import import (  # noqa: E402
    LAYER_MODE_PREVIEW,
    MaterialImportOptions,
    _diffuse_alpha_mode,
    _legacy_specular,
    _load_texture_image,
    _material_alpha_render_states,
    _material_inferred_hair_masks,
    _material_inferred_tree_masks,
    _material_render_families,
    _mesh_alpha_mode,
    _texture_roles,
    _uses_control_parameter_0,
    _uses_diffuse_alpha,
    _variant_a5_tint,
    _variant_a5_translucency,
    game_transform_matrix,
    import_mdn_model,
    import_motion_archive,
)
from mgs4_remastered_importer.catalog import GameCatalog, MODEL  # noqa: E402
from mgs4_remastered_importer.errors import MGS4Error  # noqa: E402
from mgs4_remastered_importer.formats.common import (  # noqa: E402
    hash_name,
    strcode,
)
from mgs4_remastered_importer.formats.mdn import (  # noqa: E402
    MdnMaterial,
    parse_mdn,
)
from mgs4_remastered_importer.formats.mtar import parse_mtar  # noqa: E402
from mgs4_remastered_importer.formats.texture import (  # noqa: E402
    FORMAT_DXT1,
    FORMAT_DXT5,
    TextureResolver,
)
from mgs4_remastered_importer.formats.vpak import VpakArchive  # noqa: E402


install_root = Path(
    os.environ.get(
        "MGS4_ROOT",
        r"E:\SteamLibrary\steamapps\common\METAL GEAR SOLID 4",
    )
)
data_root = (
    install_root / "MGS4" if (install_root / "MGS4").is_dir() else install_root
)
archive = VpakArchive(
    data_root / "common" / "stage" / "stage_data_compressed.1.pak"
)
specular_level, roughness = _legacy_specular((1.0, 1.0, 1.0, 64.0))
assert specular_level == 0.12
assert abs(roughness - 1.6 * (2.0 / 66.0) ** 0.25) < 1e-8
shader_005 = MdnMaterial(
    flags=0x00110005,
    name_hash=0,
    texture_count=5,
    parameter_count=0,
    texture_indices=(0, 1, 2, 3, 4),
    parameters=(),
)
assert _texture_roles(shader_005) == (
    "diffuse",
    "normal",
    "specular",
    "layer",
    "environment",
)
transform = game_transform_matrix(
    (1000.0, 2000.0, 3000.0),
    (0.0, 0.0, 0.0),
)
assert tuple(transform.translation) == (1.0, -3.0, 2.0)
model = parse_mdn(
    archive.fetch("common/stage/stage01/s01a00l/cache/007ec102.mdn")
)
motion = parse_mtar(
    archive.fetch("common/stage/stage01/s01a00l/cache/0005bb6e.mtar")
)

with tempfile.TemporaryDirectory() as temporary:
    resolver = TextureResolver(data_root, temporary)
    imported = import_mdn_model(
        bpy.context,
        model,
        name="MGS4_SMOKE",
        resolver=resolver,
    )
    assert imported.armature is not None
    assert not imported.armature.show_in_front
    assert len(imported.armature.data.bones) == 70
    assert len([obj for obj in imported.objects if obj.type == "MESH"]) == 5
    assert sum(
        len(obj.vertex_groups) for obj in imported.objects if obj.type == "MESH"
    ) > 0
    assert not imported.warnings
    first_mesh = bpy.data.objects["MGS4_SMOKE_Mesh_000"].data
    first_source = model.meshes[0]
    assert len(first_mesh.vertices) == len(first_source.vertices)
    assert len(first_mesh.polygons) == len(first_source.triangles)
    assert len(first_mesh.loops) == len(first_source.triangles) * 3
    for mesh_object in imported.objects:
        if mesh_object.type != "MESH":
            continue
        mesh = mesh_object.data
        agreeing_corners = sum(
            mesh.corner_normals[loop_index].vector.dot(polygon.normal) > 0.0
            for polygon in mesh.polygons
            for loop_index in polygon.loop_indices
        )
        assert agreeing_corners > 0.95 * len(mesh.loops), mesh_object.name
    expected_vertex = (
        first_source.vertices[0][0] * 0.001,
        -first_source.vertices[0][2] * 0.001,
        first_source.vertices[0][1] * 0.001,
    )
    for actual, expected in zip(first_mesh.vertices[0].co, expected_vertex):
        assert abs(actual - expected) < 1e-6
    assert bpy.data.images
    assert any(
        image.source == "FILE"
        and Path(bpy.path.abspath(image.filepath)).suffix.lower() == ".dds"
        for image in bpy.data.images
    )
    principled_nodes = [
        node
        for material in bpy.data.materials
        for node in material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    ]
    assert principled_nodes
    assert all(
        node.inputs["Metallic"].default_value == 0.0
        for node in principled_nodes
    )
    assert all(
        node.inputs["Roughness"].default_value >= 0.45
        for node in principled_nodes
    )
    alpha_linked_materials = {
        material["mgs4_name_hash"] & 0xFFFFFFFF
        for material in bpy.data.materials
        if next(
            node
            for node in material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        ).inputs["Alpha"].is_linked
    }
    assert alpha_linked_materials == {0x00890BE2, 0x004B0D4D}
    normal_nodes = [
        node
        for material in bpy.data.materials
        for node in material.node_tree.nodes
        if node.bl_idname == "ShaderNodeNormalMap"
    ]
    assert normal_nodes
    assert all(
        node.inputs["Strength"].default_value == 0.5
        for node in normal_nodes
    )

    high_flag_model = parse_mdn(
        VpakArchive(
            data_root
            / "common"
            / "stage"
            / "stage_data_compressed.2.pak"
        ).fetch("common/stage/stage02/s02a95l/cache/001a1f43.mdn")
    )
    high_flag_import = import_mdn_model(
        bpy.context,
        high_flag_model,
        name="MGS4_HIGH_FLAG",
        resolver=resolver,
    )
    assert not high_flag_import.warnings
    assert len(high_flag_import.objects) == 1
    high_flag_mesh = high_flag_import.objects[0]
    assert len(high_flag_mesh.data.vertices) == 36
    assert len(high_flag_mesh.data.polygons) == 42
    assert high_flag_mesh["mgs4_flags"] == -0x80000000
    assert high_flag_mesh["mgs4_flags"] & 0xFFFFFFFF == 0x80000000
    high_flag_material = high_flag_mesh.data.materials[0]
    high_flag_principled = next(
        node
        for node in high_flag_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert high_flag_material.diffuse_color[3] == 1.0
    assert high_flag_principled.inputs["Alpha"].default_value == 1.0
    # The texture background around the fish is cut away.
    assert high_flag_material["mgs4_inferred_cutout"]
    assert high_flag_material["mgs4_diffuse_alpha_mode"] == "MASKED"
    assert high_flag_principled.inputs["Alpha"].links[0].from_node.get(
        "mgs4_role"
    ) == "diffuse"

    decal_model = parse_mdn(
        (
            data_root
            / "common"
            / "mesh"
            / "pc"
            / "00126129.mdn"
        ).read_bytes()
    )
    decal = import_mdn_model(
        bpy.context,
        decal_model,
        name="MGS4_DECAL",
        resolver=resolver,
    )
    assert not decal.warnings
    decal_mesh = bpy.data.objects["MGS4_DECAL_Mesh_009"]
    decal_materials = tuple(decal_mesh.data.materials)
    assert len(decal_materials) == 2
    assert all(
        material["mgs4_flags"] & 0xFF == 0xA6
        and material.surface_render_method == "BLENDED"
        and not material.use_transparency_overlap
        for material in decal_materials
    )
    opacity_nodes = [
        node
        for material in decal_materials
        for node in material.node_tree.nodes
        if node.bl_idname == "ShaderNodeTexImage"
        and node.get("mgs4_role") == "opacity"
    ]
    assert len(opacity_nodes) == 2
    assert all(
        node.image.colorspace_settings.name == "sRGB"
        for node in opacity_nodes
    )
    assert all(
        {
            node.get("mgs4_role")
            for node in material.node_tree.nodes
            if node.bl_idname == "ShaderNodeTexImage"
        }
        == {"opacity", "normal", "environment"}
        for material in decal_materials
    )

    diffuse_alpha_model = parse_mdn(
        (
            data_root
            / "common"
            / "mesh"
            / "pc"
            / "00325067.mdn"
        ).read_bytes()
    )
    diffuse_alpha_hashes = {0x00097A97, 0x00069813}
    diffuse_alpha_source_indices = tuple(
        material_index
        for material_index, material in enumerate(
            diffuse_alpha_model.materials
        )
        if material.name_hash in diffuse_alpha_hashes
    )
    diffuse_alpha_sources = tuple(
        diffuse_alpha_model.materials[material_index]
        for material_index in diffuse_alpha_source_indices
    )
    assert len(diffuse_alpha_sources) == 2
    reduced_materials = []
    reduced_textures = []
    for source_material in diffuse_alpha_sources:
        assert _texture_roles(source_material) == ("diffuse", "normal")
        first_texture_index = len(reduced_textures)
        active_textures = tuple(
            diffuse_alpha_model.textures[texture_index]
            for texture_index in source_material.texture_indices[
                : source_material.texture_count
            ]
        )
        reduced_textures.extend(active_textures)
        texture_source = resolver.resolve(
            active_textures[0].name_hash,
            "common",
        )
        assert _uses_diffuse_alpha(source_material, texture_source)
        reduced_materials.append(
            replace(
                source_material,
                texture_indices=(
                    first_texture_index,
                    first_texture_index + 1,
                    *source_material.texture_indices[2:],
                ),
            )
        )
    diffuse_alpha_index_map = {
        source_index: reduced_index
        for reduced_index, source_index in enumerate(
            diffuse_alpha_source_indices
        )
    }
    diffuse_alpha_geometry = diffuse_alpha_model.meshes[50]
    assert diffuse_alpha_geometry.info.flags & 0x00001000
    diffuse_alpha_triangles = tuple(
        triangle
        for triangle, material_index in zip(
            diffuse_alpha_geometry.triangles,
            diffuse_alpha_geometry.triangle_materials,
        )
        if material_index in diffuse_alpha_index_map
    )
    diffuse_alpha_triangle_materials = tuple(
        diffuse_alpha_index_map[material_index]
        for material_index in diffuse_alpha_geometry.triangle_materials
        if material_index in diffuse_alpha_index_map
    )
    assert set(diffuse_alpha_triangle_materials) == {0, 1}
    reduced_diffuse_alpha_model = replace(
        diffuse_alpha_model,
        bones=(),
        groups=(),
        materials=tuple(reduced_materials),
        textures=tuple(reduced_textures),
        skins=(),
        meshes=(
            replace(
                diffuse_alpha_geometry,
                triangles=diffuse_alpha_triangles,
                triangle_materials=diffuse_alpha_triangle_materials,
            ),
        ),
    )
    diffuse_alpha_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    diffuse_alpha_import = import_mdn_model(
        bpy.context,
        reduced_diffuse_alpha_model,
        name="MGS4_DIFFUSE_ALPHA",
        resolver=resolver,
    )
    assert not diffuse_alpha_import.warnings
    diffuse_alpha_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in diffuse_alpha_existing
    )
    assert len(diffuse_alpha_materials) == 2
    for diffuse_alpha_material in diffuse_alpha_materials:
        assert diffuse_alpha_material["mgs4_alpha_render_state"]
        assert not diffuse_alpha_material[
            "mgs4_diffuse_alpha_suppressed"
        ]
        assert diffuse_alpha_material["mgs4_diffuse_alpha_enabled"]
        assert (
            diffuse_alpha_material["mgs4_diffuse_alpha_mode"]
            == "BLENDED"
        )
        assert diffuse_alpha_material.surface_render_method == "BLENDED"
        assert not diffuse_alpha_material.use_transparency_overlap
        principled = next(
            node
            for node in diffuse_alpha_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        )
        alpha_link = principled.inputs["Alpha"].links[0]
        assert alpha_link.from_node.get("mgs4_role") == "diffuse"
        assert alpha_link.from_socket.name == "Alpha"
        assert principled.inputs["Normal"].is_linked
        assert (
            principled.inputs["Normal"].links[0].from_node.bl_idname
            == "ShaderNodeNormalMap"
        )

    grime_source = diffuse_alpha_model.materials[8]
    assert grime_source.name_hash == 0x001E4C5B
    assert grime_source.flags == 0x00100010
    assert _texture_roles(grime_source) == ("diffuse",)
    grime_texture = diffuse_alpha_model.textures[
        grime_source.texture_indices[0]
    ]
    assert grime_texture.name_hash == 0x00E237D5
    assert _uses_diffuse_alpha(
        grime_source,
        resolver.resolve(grime_texture.name_hash, "common"),
    )
    reduced_grime_model = replace(
        diffuse_alpha_model,
        bones=(),
        groups=(),
        materials=(
            replace(
                grime_source,
                texture_indices=(
                    0,
                    *grime_source.texture_indices[1:],
                ),
            ),
        ),
        textures=(grime_texture,),
        skins=(),
        meshes=(),
    )
    grime_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    grime_import = import_mdn_model(
        bpy.context,
        reduced_grime_model,
        name="MGS4_GRIME_DECAL_ALPHA",
        resolver=resolver,
    )
    assert not grime_import.warnings
    grime_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in grime_existing
    )
    assert len(grime_materials) == 1
    grime_material = grime_materials[0]
    assert grime_material["mgs4_diffuse_alpha_enabled"]
    assert grime_material["mgs4_diffuse_alpha_mode"] == "BLENDED"
    assert not grime_material["mgs4_inferred_detail_decal"]
    assert grime_material.surface_render_method == "BLENDED"
    assert not grime_material.use_transparency_overlap
    grime_principled = next(
        node
        for node in grime_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    grime_alpha_link = grime_principled.inputs["Alpha"].links[0]
    assert grime_alpha_link.from_node.get("mgs4_role") == "diffuse"
    assert grime_alpha_link.from_socket.name == "Alpha"
    diffuse_alpha_families = _material_render_families(
        diffuse_alpha_model
    )
    diffuse_alpha_states = _material_alpha_render_states(
        diffuse_alpha_model
    )
    assert not _material_inferred_tree_masks(
        diffuse_alpha_model,
        diffuse_alpha_families,
        diffuse_alpha_states,
    )[8]

    tree_model = parse_mdn(
        archive.fetch(
            "common/stage/slot/0000001e/cache/00f686ed.mdn"
        )
    )
    assert len(tree_model.meshes) == 1
    assert tree_model.meshes[0].info.flags == 0x00001000
    assert len(tree_model.meshes[0].triangles) == 1080
    assert len(tree_model.materials) == 1
    tree_source = tree_model.materials[0]
    assert tree_source.name_hash == 0x003A99E2
    assert tree_source.flags == 0x00100010
    assert tree_source.texture_count == 1
    tree_diffuse = tree_model.textures[tree_source.texture_indices[0]]
    assert tree_diffuse.name_hash == 0x00DDEC65
    assert (
        resolver.resolve(tree_diffuse.name_hash, "common").format
        == FORMAT_DXT5
    )
    tree_families = _material_render_families(tree_model)
    tree_states = _material_alpha_render_states(tree_model)
    assert _material_inferred_tree_masks(
        tree_model,
        tree_families,
        tree_states,
    ) == (True,)
    tree_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    tree_import = import_mdn_model(
        bpy.context,
        tree_model,
        name="MGS4_TREE_MASK",
        resolver=resolver,
    )
    assert not tree_import.warnings
    tree_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in tree_existing
    )
    assert len(tree_materials) == 1
    tree_material = tree_materials[0]
    assert tree_material["mgs4_alpha_render_state"]
    assert tree_material["mgs4_inferred_tree_mask"]
    assert tree_material["mgs4_diffuse_alpha_enabled"]
    assert tree_material["mgs4_diffuse_alpha_mode"] == "MASKED"
    assert tree_material.surface_render_method == "DITHERED"
    assert tree_material.use_transparency_overlap
    tree_principled = next(
        node
        for node in tree_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    tree_alpha_link = tree_principled.inputs["Alpha"].links[0]
    assert tree_alpha_link.from_node.get("mgs4_role") == "diffuse"
    assert (
        tree_alpha_link.from_node.get("mgs4_texture_hash") & 0xFFFFFFFF
        == 0x00DDEC65
    )
    assert tree_alpha_link.from_socket.name == "Alpha"

    cwr_model = parse_mdn(
        archive.fetch(
            "common/stage/stage01/s01a00l/cache/00463172.mdn"
        )
    )
    assert len(cwr_model.bones) == 6
    assert len(cwr_model.groups) == 11
    assert len(cwr_model.meshes) == 13
    assert len(cwr_model.materials) == 8
    assert cwr_model.groups[8].flags == 0x0000000F
    assert cwr_model.groups[9].flags == 0
    assert cwr_model.groups[10].flags == 0x0000000F
    assert cwr_model.meshes[9].vertices == cwr_model.meshes[10].vertices
    assert cwr_model.meshes[9].vertices == cwr_model.meshes[11].vertices
    cwr_existing_materials = {
        material.as_pointer() for material in bpy.data.materials
    }
    cwr_existing_collections = {
        collection.as_pointer() for collection in bpy.data.collections
    }
    cwr_import = import_mdn_model(
        bpy.context,
        cwr_model,
        name="cwr_hel_def",
        resolver=resolver,
    )
    assert not cwr_import.warnings
    cwr_materials = {
        material["mgs4_name_hash"] & 0xFFFFFFFF: material
        for material in bpy.data.materials
        if material.as_pointer() not in cwr_existing_materials
    }
    assert len(cwr_materials) == 8
    expected_effects = {
        0x00D00A31: (0xE0, 0x00B1F871, None),
        0x00890BE2: (0xE1, 0x00D3BE7B, (1.0, 0.0, 0.0)),
        0x00963DDE: (0xE0, 0x00C6E1DB, None),
        0x005D4363: (
            0xE1,
            0x00E34BA9,
            (0.677734, 1.0, 0.768555),
        ),
        0x00A8ACBB: (0xE0, 0x0083C685, None),
    }
    for material_hash, (
        variant,
        texture_hash,
        tint_color,
    ) in expected_effects.items():
        imported_material = cwr_materials[material_hash]
        assert imported_material["mgs4_flags"] & 0xFF == variant
        assert imported_material["mgs4_diffuse_alpha_enabled"]
        assert imported_material["mgs4_diffuse_alpha_mode"] == "BLENDED"
        assert imported_material.surface_render_method == "BLENDED"
        assert not imported_material.use_transparency_overlap
        principled = next(
            node
            for node in imported_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        )
        alpha_link = principled.inputs["Alpha"].links[0]
        assert alpha_link.from_node.get("mgs4_role") == "diffuse"
        assert (
            alpha_link.from_node.get("mgs4_texture_hash") & 0xFFFFFFFF
            == texture_hash
        )
        assert imported_material["mgs4_variant_e1_tint"] == (
            tint_color is not None
        )
        if tint_color is not None:
            assert all(
                abs(actual - expected) < 1e-6
                for actual, expected in zip(
                    imported_material["mgs4_variant_e1_tint_color"],
                    tint_color,
                )
            )
            tint_link = principled.inputs["Base Color"].links[0]
            assert (
                tint_link.from_node.get("mgs4_role")
                == "material_tint"
            )
            assert all(
                abs(actual - expected) < 1e-6
                for actual, expected in zip(
                    tint_link.from_node.inputs[2].default_value[:3],
                    tint_color,
                )
            )

    cwr_groups = {
        collection["mgs4_group_index"]: collection
        for collection in bpy.data.collections
        if collection.as_pointer() not in cwr_existing_collections
        and collection.get("mgs4_group_index") is not None
    }
    assert len(cwr_groups) == 11
    assert {
        index
        for index, collection in cwr_groups.items()
        if collection["mgs4_default_hidden"]
    } == {8, 10}
    for index in (8, 10):
        assert cwr_groups[index].hide_viewport
        assert cwr_groups[index].hide_render
    assert not cwr_groups[9].hide_viewport
    assert not cwr_groups[9].hide_render

    cwr_motion = parse_mtar(
        archive.fetch(
            "common/stage/stage01/s01a10l/cache/00489370.mtar"
        )
    )
    object_count = len(bpy.data.objects)
    mesh_count = len(bpy.data.meshes)
    cwr_motion_import = import_motion_archive(
        bpy.context,
        cwr_import.armature,
        cwr_motion,
        archive_name="00489370.mtar",
    )
    assert {action.name for action in cwr_motion_import.actions} == {
        "00489370_0000_00BA6B31",
        "00489370_0001_00239F39",
    }
    assert len(bpy.data.objects) == object_count
    assert len(bpy.data.meshes) == mesh_count
    for action in cwr_motion_import.actions:
        cwr_import.armature.animation_data.action = action
        cwr_import.armature.animation_data.action_slot = action.slots[0]
        bpy.context.scene.frame_set(round(action.frame_start))
        assert len(bpy.data.objects) == object_count
        assert len(bpy.data.meshes) == mesh_count

    stage_geometry_model = parse_mdn(
        (
            data_root
            / "common"
            / "mesh"
            / "pc"
            / "00416fe4.mdn"
        ).read_bytes()
    )
    opaque_alpha_geometry = stage_geometry_model.meshes[45]
    assert opaque_alpha_geometry.info.flags == 0x10000000
    opaque_alpha_source = stage_geometry_model.materials[219]
    assert opaque_alpha_source.name_hash == 0x00F9864C
    assert opaque_alpha_source.flags == 0x00120000
    assert _texture_roles(opaque_alpha_source) == ("diffuse", "normal")
    opaque_alpha_textures = tuple(
        stage_geometry_model.textures[index]
        for index in opaque_alpha_source.texture_indices[
            : opaque_alpha_source.texture_count
        ]
    )
    assert opaque_alpha_textures[0].name_hash == 0x000D1C01
    opaque_alpha_texture_source = resolver.resolve(
        opaque_alpha_textures[0].name_hash,
        "common",
    )
    assert opaque_alpha_texture_source.format == FORMAT_DXT5
    assert _uses_diffuse_alpha(
        opaque_alpha_source,
        opaque_alpha_texture_source,
    )
    opaque_alpha_triangles = tuple(
        triangle
        for triangle, material_index in zip(
            opaque_alpha_geometry.triangles,
            opaque_alpha_geometry.triangle_materials,
        )
        if material_index == 219
    )
    reduced_opaque_alpha_model = replace(
        stage_geometry_model,
        bones=(),
        groups=(),
        materials=(
            replace(
                opaque_alpha_source,
                texture_indices=(
                    0,
                    1,
                    *opaque_alpha_source.texture_indices[2:],
                ),
            ),
        ),
        textures=opaque_alpha_textures,
        skins=(),
        meshes=(
            replace(
                opaque_alpha_geometry,
                triangles=opaque_alpha_triangles,
                triangle_materials=(0,) * len(opaque_alpha_triangles),
            ),
        ),
    )
    opaque_alpha_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    opaque_alpha_import = import_mdn_model(
        bpy.context,
        reduced_opaque_alpha_model,
        name="MGS4_ATLAS_CUTOUT",
        resolver=resolver,
    )
    assert not opaque_alpha_import.warnings
    opaque_alpha_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in opaque_alpha_existing
    )
    assert len(opaque_alpha_materials) == 1
    opaque_alpha_material = opaque_alpha_materials[0]
    assert not opaque_alpha_material["mgs4_alpha_render_state"]
    # The atlas holds a small pipe cutout that this wall does not sample. A
    # mask keeps the wall solid, while blending would cause sorting errors.
    assert not opaque_alpha_material["mgs4_diffuse_alpha_suppressed"]
    assert opaque_alpha_material["mgs4_inferred_cutout"]
    assert opaque_alpha_material["mgs4_diffuse_alpha_mode"] == "MASKED"
    assert opaque_alpha_material.surface_render_method == "DITHERED"
    opaque_alpha_principled = next(
        node
        for node in opaque_alpha_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert opaque_alpha_principled.inputs["Alpha"].default_value == 1.0
    assert opaque_alpha_principled.inputs["Alpha"].links[0].from_node.get(
        "mgs4_texture_hash"
    ) == 0x000D1C01

    handprint_model = parse_mdn(
        (
            data_root
            / "common"
            / "mesh"
            / "pc"
            / "00b267e5.mdn"
        ).read_bytes()
    )
    assert len(handprint_model.materials) == 4
    assert _texture_roles(handprint_model.materials[0]) == (
        "diffuse",
        "normal",
        "specular",
    )
    handprint_sources = handprint_model.materials[1:]
    assert tuple(source.name_hash for source in handprint_sources) == (
        0x00EBB437,
        0x00A1E9BF,
        0x007ACC3D,
    )
    assert all(
        source.flags == 0x00000050
        and source.texture_count == 4
        and source.parameters[0] == (3.0, 0.0, 0.0, 1.0)
        and _texture_roles(source)
        == (
            "secondary_color",
            "normal",
            "diffuse",
            "specular_gradient",
        )
        for source in handprint_sources
    )
    handprint_expected_diffuse = {
        source.name_hash: handprint_model.textures[
            source.texture_indices[2]
        ].name_hash
        for source in handprint_sources
    }
    handprint_expected_secondary = {
        source.name_hash: handprint_model.textures[
            source.texture_indices[0]
        ].name_hash
        for source in handprint_sources
    }
    handprint_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    handprint_import = import_mdn_model(
        bpy.context,
        handprint_model,
        name="MGS4_HANDPRINT_COLOR",
        resolver=resolver,
    )
    assert not handprint_import.warnings
    handprint_materials = {
        material["mgs4_name_hash"] & 0xFFFFFFFF: material
        for material in bpy.data.materials
        if material.as_pointer() not in handprint_existing
    }
    assert len(handprint_materials) == 4
    for source in handprint_sources:
        handprint_material = handprint_materials[source.name_hash]
        assert handprint_material["mgs4_variant_50_color_presentation"]
        assert all(
            abs(component - expected) < 1e-6
            for component, expected in zip(
                handprint_material.diffuse_color,
                (0.8, 0.8, 0.8, 1.0),
            )
        )
        assert not handprint_material["mgs4_vertex_color_enabled"]
        handprint_principled = next(
            node
            for node in handprint_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        )
        handprint_base_link = handprint_principled.inputs[
            "Base Color"
        ].links[0]
        assert handprint_base_link.from_node.get("mgs4_role") == "diffuse"
        assert (
            handprint_base_link.from_node.get("mgs4_texture_hash")
            & 0xFFFFFFFF
            == handprint_expected_diffuse[source.name_hash]
        )
        assert (
            handprint_base_link.from_node.image.colorspace_settings.name
            == "sRGB"
        )
        secondary_node = next(
            node
            for node in handprint_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeTexImage"
            and node.get("mgs4_role") == "secondary_color"
        )
        assert (
            secondary_node.get("mgs4_texture_hash") & 0xFFFFFFFF
            == handprint_expected_secondary[source.name_hash]
        )
        assert not secondary_node.outputs["Color"].is_linked

    vegetation_model = parse_mdn(
        (
            data_root
            / "common"
            / "mesh"
            / "pc"
            / "00517be4.mdn"
        ).read_bytes()
    )
    vegetation_source = vegetation_model.materials[87]
    assert vegetation_source.name_hash == 0x00EA7750
    assert _texture_roles(vegetation_source) == ("diffuse",)
    vegetation_texture = vegetation_model.textures[
        vegetation_source.texture_indices[0]
    ]
    assert _uses_diffuse_alpha(
        vegetation_source,
        resolver.resolve(vegetation_texture.name_hash, "common"),
    )
    reduced_vegetation_model = replace(
        vegetation_model,
        bones=(),
        groups=(),
        materials=(
            replace(
                vegetation_source,
                texture_indices=(
                    0,
                    *vegetation_source.texture_indices[1:],
                ),
            ),
        ),
        textures=(vegetation_texture,),
        skins=(),
        meshes=(),
    )
    vegetation_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    vegetation_import = import_mdn_model(
        bpy.context,
        reduced_vegetation_model,
        name="MGS4_VEGETATION_ALPHA",
        resolver=resolver,
    )
    assert not vegetation_import.warnings
    vegetation_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in vegetation_existing
    )
    assert len(vegetation_materials) == 1
    vegetation_material = vegetation_materials[0]
    assert vegetation_material["mgs4_diffuse_alpha_enabled"]
    assert vegetation_material["mgs4_diffuse_alpha_mode"] == "MASKED"
    assert vegetation_material.surface_render_method == "DITHERED"
    assert vegetation_material.use_transparency_overlap
    vegetation_principled = next(
        node
        for node in vegetation_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    vegetation_alpha_link = vegetation_principled.inputs["Alpha"].links[0]
    assert vegetation_alpha_link.from_node.get("mgs4_role") == "diffuse"
    assert vegetation_alpha_link.from_socket.name == "Alpha"

    planar_variant_50_model = parse_mdn(
        archive.fetch(
            "common/stage/slot/00000001/cache/0094b09f.mdn"
        )
    )
    assert len(planar_variant_50_model.meshes) == 1
    assert planar_variant_50_model.meshes[0].info.flags == 0x80001000
    assert planar_variant_50_model.materials[0].flags == 0x00100050
    planar_variant_50_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    planar_variant_50_import = import_mdn_model(
        bpy.context,
        planar_variant_50_model,
        name="MGS4_PLANAR_VARIANT_50",
        resolver=resolver,
    )
    assert not planar_variant_50_import.warnings
    planar_variant_50_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in planar_variant_50_existing
    )
    assert len(planar_variant_50_materials) == 1
    planar_variant_50_material = planar_variant_50_materials[0]
    assert not planar_variant_50_material[
        "mgs4_inferred_variant_50_vegetation"
    ]
    assert not planar_variant_50_material["mgs4_diffuse_alpha_enabled"]
    planar_variant_50_principled = next(
        node
        for node in planar_variant_50_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert not planar_variant_50_principled.inputs["Alpha"].is_linked

    shot_shell_paths = (
        "common/stage/stage00/s00a10l/cache/00e1a168.mdn",
        "common/stage/stage01/s01a00l/cache/00e1a168.mdn",
    )
    shot_shell_payloads = tuple(
        archive.fetch(path) for path in shot_shell_paths
    )
    assert shot_shell_payloads[0][8:] == shot_shell_payloads[1][8:]
    shot_shell_models = tuple(
        parse_mdn(payload) for payload in shot_shell_payloads
    )
    assert (
        shot_shell_models[0].header.filename_hash
        == 0x00E1A168
    )
    assert (
        shot_shell_models[1].header.filename_hash
        == strcode("s01a00l")
    )
    assert replace(
        shot_shell_models[0],
        header=replace(
            shot_shell_models[0].header,
            filename_hash=0,
        ),
    ) == replace(
        shot_shell_models[1],
        header=replace(
            shot_shell_models[1].header,
            filename_hash=0,
        ),
    )
    shot_shell_model = shot_shell_models[0]
    assert len(shot_shell_model.meshes) == 1
    assert shot_shell_model.meshes[0].info.flags == 0x80000000
    assert len(shot_shell_model.materials) == 1
    shot_shell_source = shot_shell_model.materials[0]
    assert shot_shell_source.name_hash == 0x0079CCD3
    assert shot_shell_source.flags == 0x00100050
    assert _texture_roles(shot_shell_source) == (
        "diffuse",
        "normal",
        "specular",
    )
    shot_shell_texture_hashes = tuple(
        shot_shell_model.textures[index].name_hash
        for index in shot_shell_source.texture_indices[
            : shot_shell_source.texture_count
        ]
    )
    assert shot_shell_texture_hashes == (
        0x00EEDCEF,
        0x00EF0696,
        0x008572F1,
    )
    assert tuple(
        resolver.resolve(texture_hash, "common").format
        for texture_hash in shot_shell_texture_hashes
    ) == (FORMAT_DXT1, FORMAT_DXT5, FORMAT_DXT1)
    shot_shell_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    shot_shell_import = import_mdn_model(
        bpy.context,
        shot_shell_model,
        name="MGS4_SHOT_SHELL",
        resolver=resolver,
    )
    assert not shot_shell_import.warnings
    shot_shell_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in shot_shell_existing
    )
    assert len(shot_shell_materials) == 1
    shot_shell_material = shot_shell_materials[0]
    assert not shot_shell_material[
        "mgs4_inferred_variant_50_vegetation"
    ]
    assert not shot_shell_material["mgs4_diffuse_alpha_enabled"]
    assert shot_shell_material["mgs4_missing_texture_count"] == 0
    shot_shell_nodes = {
        node.get("mgs4_role"): (
            node.get("mgs4_texture_hash") & 0xFFFFFFFF
        )
        for node in shot_shell_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeTexImage"
    }
    assert shot_shell_nodes == {
        "diffuse": 0x00EEDCEF,
        "normal": 0x00EF0696,
        "specular": 0x008572F1,
    }
    shot_shell_principled = next(
        node
        for node in shot_shell_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert not shot_shell_principled.inputs["Alpha"].is_linked

    ww_archive = VpakArchive(
        data_root / "ww" / "stage" / "stage_data_compressed.1.pak"
    )
    plant_model = parse_mdn(
        ww_archive.fetch(
            "ww/stage/slot/00008d4d/cache/0078b3f0.mdn"
        )
    )
    assert len(plant_model.meshes) == 1
    assert plant_model.meshes[0].info.flags == 0x80001000
    assert len(plant_model.materials) == 1
    plant_source = plant_model.materials[0]
    assert plant_source.name_hash == 0x0027F049
    assert plant_source.flags == 0x00100050
    assert plant_source.texture_count == 3
    plant_diffuse = plant_model.textures[plant_source.texture_indices[0]]
    assert plant_diffuse.name_hash == 0x00BE7D8F
    assert (
        resolver.resolve(plant_diffuse.name_hash, "ww").format
        == FORMAT_DXT5
    )
    plant_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    plant_import = import_mdn_model(
        bpy.context,
        plant_model,
        name="MGS4_VARIANT_50_VEGETATION",
        resolver=resolver,
        preferred_region="ww",
    )
    assert not plant_import.warnings
    plant_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in plant_existing
    )
    assert len(plant_materials) == 1
    plant_material = plant_materials[0]
    assert plant_material["mgs4_alpha_render_state"]
    assert plant_material["mgs4_inferred_variant_50_vegetation"]
    assert plant_material["mgs4_diffuse_alpha_enabled"]
    assert plant_material["mgs4_diffuse_alpha_mode"] == "MASKED"
    assert plant_material.surface_render_method == "DITHERED"
    assert plant_material.use_transparency_overlap
    plant_principled = next(
        node
        for node in plant_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    plant_alpha_link = plant_principled.inputs["Alpha"].links[0]
    assert plant_alpha_link.from_node.get("mgs4_role") == "diffuse"
    assert (
        plant_alpha_link.from_node.get("mgs4_texture_hash") & 0xFFFFFFFF
        == 0x00BE7D8F
    )
    assert plant_alpha_link.from_socket.name == "Alpha"

    grass_source = vegetation_model.materials[159]
    assert grass_source.name_hash == 0x000DA0C9
    grass_textures = tuple(
        vegetation_model.textures[texture_index]
        for texture_index in grass_source.texture_indices[
            : grass_source.texture_count
        ]
    )
    grass_geometry_source = vegetation_model.meshes[31]
    assert grass_geometry_source.info.flags == 0x10001000
    grass_triangles = tuple(
        triangle
        for triangle, material_index in zip(
            grass_geometry_source.triangles,
            grass_geometry_source.triangle_materials,
        )
        if material_index == 159
    )
    grass_opaque_geometry = vegetation_model.meshes[19]
    assert grass_opaque_geometry.info.flags == 0x10000000
    grass_opaque_triangles = tuple(
        triangle
        for triangle, material_index in zip(
            grass_opaque_geometry.triangles,
            grass_opaque_geometry.triangle_materials,
        )
        if material_index == 159
    )
    assert grass_opaque_triangles
    reduced_grass_model = replace(
        vegetation_model,
        bones=(),
        groups=(),
        materials=(
            replace(
                grass_source,
                texture_indices=(
                    0,
                    1,
                    *grass_source.texture_indices[2:],
                ),
            ),
        ),
        textures=grass_textures,
        skins=(),
        meshes=(
            replace(
                grass_opaque_geometry,
                triangles=grass_opaque_triangles,
                triangle_materials=(0,) * len(grass_opaque_triangles),
            ),
            replace(
                grass_geometry_source,
                triangles=grass_triangles,
                triangle_materials=(0,) * len(grass_triangles),
            ),
        ),
    )
    grass_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    grass_import = import_mdn_model(
        bpy.context,
        reduced_grass_model,
        name="MGS4_GRASS_ALPHA",
        resolver=resolver,
    )
    assert not grass_import.warnings
    grass_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in grass_existing
    )
    assert len(grass_materials) == 1
    grass_material = grass_materials[0]
    assert grass_material["mgs4_alpha_render_state"]
    assert not grass_material["mgs4_diffuse_alpha_suppressed"]
    assert grass_material["mgs4_diffuse_alpha_enabled"]
    assert grass_material["mgs4_diffuse_alpha_mode"] == "MASKED"
    assert grass_material.surface_render_method == "DITHERED"
    assert grass_material.use_transparency_overlap
    grass_principled = next(
        node
        for node in grass_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    grass_alpha_link = grass_principled.inputs["Alpha"].links[0]
    assert grass_alpha_link.from_node.get("mgs4_role") == "diffuse"
    assert grass_alpha_link.from_socket.name == "Alpha"

    reflective_model = parse_mdn(
        (
            data_root
            / "common"
            / "mesh"
            / "pc"
            / "00c3a92a.mdn"
        ).read_bytes()
    )
    reflective_geometry = reflective_model.meshes[12]
    assert reflective_geometry.info.flags == 0x10001110
    assert set(reflective_geometry.triangle_materials) == {44, 45}
    reflective_sources = tuple(
        reflective_model.materials[index] for index in (44, 45)
    )
    assert tuple(source.name_hash for source in reflective_sources) == (
        0x004E2EE5,
        0x0048747B,
    )
    assert all(
        source.flags == 0x00110000
        and source.texture_count == 4
        and _texture_roles(source)
        == ("diffuse", "normal", "specular", "environment")
        for source in reflective_sources
    )
    opaque_reflective_source = reflective_model.materials[42]
    assert opaque_reflective_source.flags == 0x00110000
    assert opaque_reflective_source.texture_count == 4
    opaque_reflective_texture = reflective_model.textures[
        opaque_reflective_source.texture_indices[0]
    ]
    opaque_texture_source = resolver.resolve(
        opaque_reflective_texture.name_hash,
        "common",
    )
    assert opaque_texture_source.format == FORMAT_DXT1
    assert (
        _diffuse_alpha_mode(
            opaque_reflective_source,
            opaque_texture_source,
            masked=True,
        )
        is None
    )
    reflective_textures = []
    reduced_reflective_sources = []
    for source in reflective_sources:
        first_texture_index = len(reflective_textures)
        active_textures = tuple(
            reflective_model.textures[index]
            for index in source.texture_indices[: source.texture_count]
        )
        reflective_textures.extend(active_textures)
        reduced_reflective_sources.append(
            replace(
                source,
                texture_indices=(
                    *range(
                        first_texture_index,
                        first_texture_index + source.texture_count,
                    ),
                    *source.texture_indices[source.texture_count :],
                ),
            )
        )
    reduced_reflective_model = replace(
        reflective_model,
        bones=(),
        groups=(),
        materials=tuple(reduced_reflective_sources),
        textures=tuple(reflective_textures),
        skins=(),
        meshes=(
            replace(
                reflective_geometry,
                triangle_materials=tuple(
                    0 if index == 44 else 1
                    for index in reflective_geometry.triangle_materials
                ),
            ),
        ),
    )
    reflective_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    reflective_import = import_mdn_model(
        bpy.context,
        reduced_reflective_model,
        name="MGS4_REFLECTIVE_GLASS",
        resolver=resolver,
    )
    assert not reflective_import.warnings
    reflective_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in reflective_existing
    )
    assert len(reflective_materials) == 2
    for reflective_material in reflective_materials:
        assert reflective_material["mgs4_diffuse_alpha_enabled"]
        assert reflective_material["mgs4_diffuse_alpha_mode"] == "BLENDED"
        assert reflective_material.surface_render_method == "BLENDED"
        assert not reflective_material.use_transparency_overlap
        reflective_principled = next(
            node
            for node in reflective_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        )
        reflective_alpha_link = reflective_principled.inputs["Alpha"].links[0]
        assert reflective_alpha_link.from_node.get("mgs4_role") == "diffuse"
        assert reflective_alpha_link.from_socket.name == "Alpha"

    glasses_archive = VpakArchive(
        data_root
        / "common"
        / "stage"
        / "stage_data_compressed.2.pak"
    )
    glasses_model = parse_mdn(
        glasses_archive.fetch(
            "common/stage/stage05/s20a00l/cache/0033f269.mdn"
        )
    )
    assert len(glasses_model.meshes) == 3
    assert glasses_model.meshes[1].info.flags == 0x05011010
    assert set(glasses_model.meshes[1].triangle_materials) == {2}
    glasses_source = glasses_model.materials[2]
    assert glasses_source.name_hash == 0x00F31905
    assert glasses_source.flags == 0x000000A5
    assert glasses_source.texture_count == 2
    assert _texture_roles(glasses_source) == ("diffuse", "environment")
    glasses_translucency = _variant_a5_translucency(glasses_source)
    assert glasses_translucency is not None
    assert abs(glasses_translucency[0] - 0.39990234375) < 1e-8
    assert abs(glasses_translucency[1] - 0.0999755859375) < 1e-8
    boundary_parameters = list(glasses_source.parameters)
    boundary_parameters[2] = (*boundary_parameters[2][:3], 1.0)
    assert (
        _variant_a5_translucency(
            replace(
                glasses_source,
                parameters=tuple(boundary_parameters),
            )
        )
        is None
    )
    boundary_parameters[2] = (*boundary_parameters[2][:3], 0.0)
    assert (
        _variant_a5_translucency(
            replace(
                glasses_source,
                parameters=tuple(boundary_parameters),
            )
        )
        is None
    )
    assert _variant_a5_tint(glasses_source) is None
    truck_model = parse_mdn(
        archive.fetch("common/stage/stage01/s01a00l/cache/00f096f2.mdn")
    )
    truck_import = import_mdn_model(
        bpy.context,
        truck_model,
        name="MGS4_VARIANT_A5_TRUCK_WINDOWS",
        resolver=resolver,
    )
    window_material = next(
        slot.material
        for mesh_object in truck_import.objects
        for slot in mesh_object.material_slots
        if slot.material["mgs4_name_hash"] & 0xFFFFFFFF == 0x003964D5
    )
    assert window_material["mgs4_variant_a5_tint"]
    assert tuple(window_material["mgs4_variant_a5_tint_color"]) == (0, 0, 0)
    assert not window_material["mgs4_variant_a5_translucency"]
    window_principled = next(
        node
        for node in window_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert not window_principled.inputs["Alpha"].is_linked
    window_tint = window_principled.inputs["Base Color"].links[0].from_node
    assert window_tint.name == "MGS4_Variant_A5_Tint"
    assert tuple(window_tint.inputs[2].default_value) == (0, 0, 0, 1)
    assert window_tint.inputs[1].links[0].from_node.get("mgs4_role") == "diffuse"
    motorcycle_model = parse_mdn(
        (data_root / "common" / "mesh" / "pc" / "00126129.mdn").read_bytes()
    )
    motorcycle_import = import_mdn_model(
        bpy.context,
        motorcycle_model,
        name="MGS4_VARIANT_61_MOTORCYCLE",
        resolver=resolver,
    )
    object_alpha_hashes = {0x0086EA0D, 0x0075B02A, 0x00FA2167}
    motorcycle_modes = {}
    variant_61_count = 0
    for mesh_object in motorcycle_import.objects:
        if mesh_object.type != "MESH":
            continue
        expected_mode = "NONE"
        if mesh_object["mgs4_flags"] & 0x00000010:
            expected_mode = "BLENDED"
        elif mesh_object["mgs4_flags"] & 0x00001000:
            expected_mode = "MASKED"
        source_geometry = motorcycle_model.meshes[
            mesh_object["mgs4_mesh_index"]
        ]
        assert len(mesh_object.material_slots) == len(
            set(source_geometry.triangle_materials)
        )
        for slot in mesh_object.material_slots:
            material_hash = slot.material["mgs4_name_hash"] & 0xFFFFFFFF
            object_principled = next(
                node
                for node in slot.material.node_tree.nodes
                if node.bl_idname == "ShaderNodeBsdfPrincipled"
            )
            if (
                slot.material["mgs4_flags"] & 0xFF == 0x61
                and slot.material["mgs4_texture_count"] == 5
            ):
                environment_node = next(
                    node
                    for node in slot.material.node_tree.nodes
                    if node.bl_idname == "ShaderNodeTexImage"
                    and node.parent["mgs4_slot"] == 4
                )
                assert environment_node["mgs4_role"] == "environment"
                assert (
                    environment_node.image.colorspace_settings.name == "sRGB"
                )
                assert not environment_node.outputs["Color"].is_linked
                variant_61_count += 1
            if material_hash not in object_alpha_hashes:
                continue
            assert slot.material["mgs4_object_alpha_mode"] == expected_mode
            assert slot.material["mgs4_diffuse_alpha_mode"] == expected_mode
            assert object_principled.inputs["Alpha"].is_linked == (
                expected_mode != "NONE"
            )
            motorcycle_modes.setdefault(material_hash, set()).add(
                (slot.material.name, expected_mode)
            )
    assert {mode for _name, mode in motorcycle_modes[0x0086EA0D]} == {
        "NONE",
        "MASKED",
        "BLENDED",
    }
    assert len(motorcycle_modes[0x0086EA0D]) == 3
    assert len(motorcycle_modes[0x0075B02A]) == 1
    assert variant_61_count > 0
    humvee_model = parse_mdn(
        VpakArchive(
            data_root / "common" / "stage" / "stage_data_compressed.2.pak"
        ).fetch("common/stage/stage03/s03a10l/cache/0091d1f0.mdn")
    )
    humvee_import = import_mdn_model(
        bpy.context,
        humvee_model,
        name="MGS4_VARIANT_50_HUMVEE_DECALS",
        resolver=resolver,
    )
    decal_material = next(
        slot.material
        for mesh_object in humvee_import.objects
        for slot in mesh_object.material_slots
        if slot.material["mgs4_name_hash"] & 0xFFFFFFFF == 0x00B9BE91
    )
    assert decal_material["mgs4_diffuse_alpha_mode"] == "BLENDED"
    assert decal_material.surface_render_method == "BLENDED"
    # Residue, snow, fur, wing, and ice materials on blend-state meshes.
    overlay_catalog = GameCatalog(data_root)
    for overlay_name, overlay_flags in (
        ("00dd9c87.mdn", 0x50),
        ("00daed2e.mdn", 0x06),
        ("00c136b7.mdn", 0x13),
        ("0022aaae.mdn", 0x01),
        ("00407c62.mdn", 0x03),
    ):
        overlay_asset = next(
            asset
            for asset in overlay_catalog.assets
            if asset.virtual_path.endswith(overlay_name)
        )
        overlay_import = import_mdn_model(
            bpy.context,
            parse_mdn(overlay_catalog.read(overlay_asset)),
            name=f"MGS4_OVERLAY_{overlay_flags:02X}",
            resolver=resolver,
        )
        overlay_materials = [
            slot.material
            for mesh_object in overlay_import.objects
            if mesh_object.type == "MESH"
            and mesh_object["mgs4_flags"] & 0x00001010 == 0x00001010
            for slot in mesh_object.material_slots
            if slot.material["mgs4_flags"] & 0xFFFFEFFF == overlay_flags
        ]
        assert overlay_materials, overlay_name
        overlay_blended = 0
        for material in overlay_materials:
            assert material["mgs4_object_alpha_mode"] == "BLENDED"
            diffuse_node = next(
                node
                for node in material.node_tree.nodes
                if node.type == "TEX_IMAGE" and node["mgs4_role"] == "diffuse"
            )
            # A DXT1 diffuse has no usable alpha and stays opaque.
            has_alpha = (
                resolver.resolve(
                    diffuse_node["mgs4_texture_hash"] & 0xFFFFFFFF,
                    "common",
                ).format
                != FORMAT_DXT1
            )
            assert material["mgs4_diffuse_alpha_mode"] == (
                "BLENDED" if has_alpha else "NONE"
            ), (overlay_name, material.name)
            overlay_blended += has_alpha
        assert overlay_blended, overlay_name
    # The blend state alone, without the alpha-test state, also blends.
    dress_asset = next(
        asset
        for asset in overlay_catalog.assets
        if asset.virtual_path.endswith("00d34ab6.mdn")
    )
    dress_import = import_mdn_model(
        bpy.context,
        parse_mdn(overlay_catalog.read(dress_asset)),
        name="MGS4_BLEND_ONLY_DRESS",
        resolver=resolver,
    )
    dress_mesh = next(
        mesh_object
        for mesh_object in dress_import.objects
        if mesh_object.type == "MESH"
        and mesh_object["mgs4_flags"] == 0x05000010
        and any(
            slot.material["mgs4_name_hash"] & 0xFFFFFFFF == 0x00609444
            for slot in mesh_object.material_slots
        )
    )
    assert {
        slot.material["mgs4_diffuse_alpha_mode"]
        for slot in dress_mesh.material_slots
        if slot.material["mgs4_name_hash"] & 0xFFFFFFFF == 0x00609444
    } == {"BLENDED"}
    # The claymore mine shares the handprints' control value, but its color is
    # in the diffuse slot.
    claymore_asset = next(
        asset
        for asset in overlay_catalog.assets
        if asset.virtual_path.endswith("005e841b.mdn")
    )
    claymore_model = parse_mdn(overlay_catalog.read(claymore_asset))
    assert claymore_model.materials[0].parameters[0] == (3.0, 0.0, 0.0, 1.0)
    assert _texture_roles(claymore_model.materials[0]) == (
        "diffuse",
        "normal",
        "specular",
        "specular_gradient",
    )
    claymore_import = import_mdn_model(
        bpy.context,
        claymore_model,
        name="MGS4_CLAYMORE",
        resolver=resolver,
    )
    assert not claymore_import.warnings
    claymore_material = next(
        slot.material
        for mesh_object in claymore_import.objects
        if mesh_object.type == "MESH"
        for slot in mesh_object.material_slots
    )
    assert not claymore_material["mgs4_variant_50_color_presentation"]
    # The control value must not become a red viewport color.
    assert all(
        abs(component - expected) < 1e-6
        for component, expected in zip(
            claymore_material.diffuse_color,
            (0.8, 0.8, 0.8, 1.0),
        )
    )
    claymore_color = next(
        node
        for node in claymore_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeTexImage"
        and node.get("mgs4_role") == "diffuse"
    )
    assert claymore_color["mgs4_texture_hash"] & 0xFFFFFFFF == 0x006BE20F
    assert claymore_color.outputs["Color"].is_linked
    # These shaders store numbers, not a color, in the first parameter. Other
    # shaders keep their color.
    for control_name, control_flags in (
        ("00386822.mdn", {0x60, 0x1050}),
        ("0059c402.mdn", {0x61}),
        ("0091d1f0.mdn", {0x1061}),
        ("00a4a19f.mdn", {0x51}),
    ):
        control_asset = next(
            asset
            for asset in overlay_catalog.assets
            if asset.virtual_path.endswith(control_name)
        )
        control_model = parse_mdn(overlay_catalog.read(control_asset))
        control_existing = {
            material.as_pointer() for material in bpy.data.materials
        }
        import_mdn_model(
            bpy.context,
            control_model,
            name="MGS4_CONTROL_PARAMETER",
            resolver=None,
        )
        control_seen = set()
        for material in bpy.data.materials:
            if material.as_pointer() in control_existing:
                continue
            flags = material["mgs4_flags"] & 0xFFFFFFFF
            if flags & ~0x1000 not in {0x50, 0x51, 0x52, 0x60, 0x61}:
                continue
            control_seen.add(flags)
            principled = next(
                node
                for node in material.node_tree.nodes
                if node.bl_idname == "ShaderNodeBsdfPrincipled"
            )
            for color in (
                material.diffuse_color,
                principled.inputs["Base Color"].default_value,
            ):
                assert all(abs(channel - 0.8) < 1e-6 for channel in color[:3])
        assert control_flags <= control_seen, (control_name, control_seen)
    assert _uses_control_parameter_0(
        replace(claymore_model.materials[0], flags=0x00001052)
    )
    for color_flags in (0x000000E1, 0x00000041, 0x00100050, 0x00100061):
        assert not _uses_control_parameter_0(
            replace(claymore_model.materials[0], flags=color_flags)
        )
    # Untextured helper hulls are imported but hidden.
    helper_asset = next(
        asset
        for asset in overlay_catalog.assets
        if asset.virtual_path.endswith("008d69bd.mdn")
    )
    helper_import = import_mdn_model(
        bpy.context,
        parse_mdn(overlay_catalog.read(helper_asset)),
        name="MGS4_HELPER_HULL",
        resolver=resolver,
    )
    helper_meshes = [
        mesh_object
        for mesh_object in helper_import.objects
        if mesh_object.type == "MESH"
    ]
    assert [
        mesh_object["mgs4_mesh_index"]
        for mesh_object in helper_meshes
        if mesh_object["mgs4_default_hidden"]
    ] == [3]
    assert all(
        mesh_object.hide_render == mesh_object["mgs4_default_hidden"]
        and mesh_object.hide_viewport == mesh_object["mgs4_default_hidden"]
        for mesh_object in helper_meshes
    )
    # Hair cards that share a material with an opaque mesh remain masked.
    for hair_path in (
        "ww/stage/slot/00000001/cache/0039157f.mdn",
        "common/stage/stage02/s02a50l/cache/0063c031.mdn",
    ):
        hair_asset = next(
            asset
            for asset in overlay_catalog.assets
            if asset.virtual_path == hair_path
        )
        shared_hair_import = import_mdn_model(
            bpy.context,
            parse_mdn(overlay_catalog.read(hair_asset)),
            name="MGS4_SHARED_HAIR",
            resolver=resolver,
        )
        shared_hair_modes: dict[int, set[tuple[bool, str]]] = {}
        for mesh_object in shared_hair_import.objects:
            if mesh_object.type != "MESH":
                continue
            for slot in mesh_object.material_slots:
                if slot.material["mgs4_flags"] & 0xFF in {0x03, 0xA3}:
                    shared_hair_modes.setdefault(
                        slot.material["mgs4_name_hash"], set()
                    ).add(
                        (
                            mesh_object["mgs4_flags"] >> 24 == 0x05,
                            slot.material["mgs4_diffuse_alpha_mode"],
                        )
                    )
        assert {(True, "MASKED"), (False, "NONE")} in (
            shared_hair_modes.values()
        ), (hair_path, shared_hair_modes)
    glasses_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    glasses_import = import_mdn_model(
        bpy.context,
        glasses_model,
        name="MGS4_VARIANT_A5_GLASSES",
        resolver=resolver,
    )
    assert not glasses_import.warnings
    glasses_material = next(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in glasses_existing
        and material.get("mgs4_name_hash") is not None
        and material["mgs4_name_hash"] & 0xFFFFFFFF == 0x00F31905
    )
    assert glasses_material["mgs4_variant_a5_translucency"]
    assert (
        abs(
            glasses_material["mgs4_variant_a5_opacity"]
            - 0.39990234375
        )
        < 1e-8
    )
    assert (
        abs(
            glasses_material["mgs4_variant_a5_roughness"]
            - 0.0999755859375
        )
        < 1e-8
    )
    assert not glasses_material["mgs4_diffuse_alpha_enabled"]
    assert glasses_material["mgs4_diffuse_alpha_mode"] == "NONE"
    assert glasses_material.surface_render_method == "BLENDED"
    assert not glasses_material.use_transparency_overlap
    assert abs(glasses_material.diffuse_color[3] - 0.39990234375) < 1e-6
    assert abs(glasses_material.roughness - 0.0999755859375) < 1e-8
    glasses_principled = next(
        node
        for node in glasses_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert abs(
        glasses_principled.inputs["Roughness"].default_value
        - 0.0999755859375
    ) < 1e-8
    glasses_alpha_link = glasses_principled.inputs["Alpha"].links[0]
    assert glasses_alpha_link.from_node.bl_idname == "ShaderNodeValue"
    assert glasses_alpha_link.from_node.get("mgs4_role") == "opacity"
    assert (
        glasses_alpha_link.from_node.get("mgs4_parameter")
        == "parameter_2_w"
    )
    assert abs(
        glasses_alpha_link.from_socket.default_value - 0.39990234375
    ) < 1e-8
    glasses_base_link = glasses_principled.inputs["Base Color"].links[0]
    assert glasses_base_link.from_node.get("mgs4_role") == "diffuse"
    assert (
        glasses_base_link.from_node.get("mgs4_texture_hash") & 0xFFFFFFFF
        == 0x00EACE51
    )
    glasses_environment = next(
        node
        for node in glasses_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeTexImage"
        and node.get("mgs4_role") == "environment"
    )
    assert (
        glasses_environment.get("mgs4_texture_hash") & 0xFFFFFFFF
        == 0x0019FEA8
    )
    assert not glasses_environment.outputs["Color"].is_linked

    hair_blood_model = parse_mdn(
        glasses_archive.fetch(
            "common/stage/stage05/s05a50l/cache/00846b09.mdn"
        )
    )
    assert len(hair_blood_model.meshes) == 23
    expected_mesh_materials = {
        9: (0x05011010, 32),
        10: (0x05011010, 32),
        11: (0x05020010, 27),
        12: (0x05021010, 28),
        22: (0x050A1010, 30),
    }
    for mesh_index, (mesh_flags, material_index) in (
        expected_mesh_materials.items()
    ):
        source_mesh = hair_blood_model.meshes[mesh_index]
        assert source_mesh.info.flags == mesh_flags
        assert set(source_mesh.triangle_materials) == {material_index}
    expected_source_materials = {
        27: (0x006FF975, 0x000000A3, 3, 0x0028E963),
        28: (0x009FDFB9, 0x00000003, 4, 0x00D42573),
        30: (0x00EDE4E4, 0x00000060, 5, 0x0012860F),
        32: (0x001019E9, 0x00000060, 5, 0x007DAC4D),
    }
    for material_index, (
        material_hash,
        material_flags,
        texture_count,
        diffuse_hash,
    ) in expected_source_materials.items():
        source_material = hair_blood_model.materials[material_index]
        assert source_material.name_hash == material_hash
        assert source_material.flags == material_flags
        assert source_material.texture_count == texture_count
        diffuse_texture = hair_blood_model.textures[
            source_material.texture_indices[0]
        ]
        assert diffuse_texture.name_hash == diffuse_hash
        assert (
            resolver.resolve(diffuse_hash, "common").format
            == FORMAT_DXT5
        )
    hair_blood_families = _material_render_families(hair_blood_model)
    hair_blood_states = _material_alpha_render_states(hair_blood_model)
    assert {
        index
        for index, inferred in enumerate(
            _material_inferred_hair_masks(
                hair_blood_model,
                hair_blood_families,
                hair_blood_states,
            )
        )
        if inferred
    } == {5, 6, 25, 26, 27, 28, 29}
    no_alpha_state_model = replace(
        hair_blood_model,
        meshes=tuple(
            replace(
                source_mesh,
                info=replace(
                    source_mesh.info,
                    flags=source_mesh.info.flags & ~0x00001000,
                ),
            )
            for source_mesh in hair_blood_model.meshes
        ),
    )
    no_alpha_state_families = _material_render_families(
        no_alpha_state_model
    )
    no_alpha_states = _material_alpha_render_states(no_alpha_state_model)
    assert {
        index
        for index, inferred in enumerate(
            _material_inferred_hair_masks(
                no_alpha_state_model,
                no_alpha_state_families,
                no_alpha_states,
            )
        )
        if inferred
    } == {5, 6, 25, 26, 27, 29}
    blood_source = hair_blood_model.materials[32]
    assert _mesh_alpha_mode(blood_source, 0x05011010) == "BLENDED"
    assert _mesh_alpha_mode(blood_source, 0x05010010) == "BLENDED"
    assert _mesh_alpha_mode(blood_source, 0x00001000) == "MASKED"
    assert _mesh_alpha_mode(blood_source, 0x00000000) is None
    a3_source = hair_blood_model.materials[27]
    a3_dxt1_texture = hair_blood_model.textures[
        a3_source.texture_indices[1]
    ]
    assert (
        resolver.resolve(a3_dxt1_texture.name_hash, "common").format
        == FORMAT_DXT1
    )
    assert (
        _diffuse_alpha_mode(
            a3_source,
            resolver.resolve(a3_dxt1_texture.name_hash, "common"),
            inferred_hair_mask=True,
        )
        is None
    )

    reduced_material_indices = (27, 28, 30, 32)
    reduced_texture_indices = tuple(
        sorted(
            {
                texture_index
                for material_index in reduced_material_indices
                for texture_index in hair_blood_model.materials[
                    material_index
                ].texture_indices[
                    : hair_blood_model.materials[
                        material_index
                    ].texture_count
                ]
            }
        )
    )
    texture_index_map = {
        source_index: reduced_index
        for reduced_index, source_index in enumerate(
            reduced_texture_indices
        )
    }
    material_index_map = {
        source_index: reduced_index
        for reduced_index, source_index in enumerate(
            reduced_material_indices
        )
    }
    reduced_hair_blood_model = replace(
        hair_blood_model,
        bones=(),
        groups=(),
        materials=tuple(
            replace(
                hair_blood_model.materials[source_index],
                texture_indices=tuple(
                    texture_index_map.get(texture_index, 0)
                    for texture_index in hair_blood_model.materials[
                        source_index
                    ].texture_indices
                ),
            )
            for source_index in reduced_material_indices
        ),
        textures=tuple(
            hair_blood_model.textures[source_index]
            for source_index in reduced_texture_indices
        ),
        skins=(),
        meshes=tuple(
            replace(
                hair_blood_model.meshes[source_index],
                triangle_materials=tuple(
                    material_index_map[material_index]
                    for material_index in hair_blood_model.meshes[
                        source_index
                    ].triangle_materials
                ),
            )
            for source_index in (9, 10, 11, 12, 22)
        ),
    )
    hair_blood_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    hair_blood_import = import_mdn_model(
        bpy.context,
        reduced_hair_blood_model,
        name="MGS4_HAIR_BLOOD_MASKS",
        resolver=resolver,
    )
    assert not hair_blood_import.warnings
    hair_blood_materials = {
        material["mgs4_name_hash"] & 0xFFFFFFFF: material
        for material in bpy.data.materials
        if material.as_pointer() not in hair_blood_existing
        and material.get("mgs4_name_hash") is not None
    }
    assert set(hair_blood_materials) == {
        values[0] for values in expected_source_materials.values()
    }
    expected_presentations = {
        0x006FF975: ("MASKED", 0x0028E963, True),
        0x009FDFB9: ("MASKED", 0x00D42573, True),
        0x00EDE4E4: ("BLENDED", 0x0012860F, False),
        0x001019E9: ("BLENDED", 0x007DAC4D, False),
    }
    for material_hash, (
        alpha_mode,
        diffuse_hash,
        hair_mask,
    ) in expected_presentations.items():
        imported_material = hair_blood_materials[material_hash]
        assert imported_material["mgs4_diffuse_alpha_enabled"]
        assert imported_material["mgs4_diffuse_alpha_mode"] == alpha_mode
        assert imported_material["mgs4_inferred_hair_mask"] == hair_mask
        assert imported_material["mgs4_object_alpha_mode"] == alpha_mode
        assert imported_material.surface_render_method == (
            "DITHERED" if hair_mask else "BLENDED"
        )
        assert imported_material.use_transparency_overlap == hair_mask
        imported_principled = next(
            node
            for node in imported_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        )
        imported_alpha_link = imported_principled.inputs["Alpha"].links[0]
        assert imported_alpha_link.from_node.get("mgs4_role") == "diffuse"
        assert imported_alpha_link.from_socket.name == "Alpha"
        assert (
            imported_alpha_link.from_node.get("mgs4_texture_hash")
            & 0xFFFFFFFF
            == diffuse_hash
        )

    # One variant-0x60 material is opaque, masked, and blended on this vehicle.
    vehicle_model = parse_mdn(
        archive.fetch("common/stage/stage01/s01a20l/cache/00386203.mdn")
    )
    vehicle_import = import_mdn_model(
        bpy.context,
        vehicle_model,
        name="MGS4_VARIANT_60_VEHICLE",
        resolver=resolver,
    )
    vehicle_modes = {}
    for mesh_object in vehicle_import.objects:
        if mesh_object.type != "MESH":
            continue
        for slot in mesh_object.material_slots:
            if slot.material["mgs4_name_hash"] & 0xFFFFFFFF == 0x0007439A:
                vehicle_modes[mesh_object["mgs4_mesh_index"]] = slot.material
    assert {
        mesh_index: material["mgs4_diffuse_alpha_mode"]
        for mesh_index, material in vehicle_modes.items()
    } == {1: "NONE", 2: "MASKED", 11: "BLENDED"}
    lamp_material = vehicle_modes[11]
    assert lamp_material.surface_render_method == "BLENDED"
    assert all(
        abs(component - 0.8) < 1e-6
        for component in lamp_material.diffuse_color[:3]
    )
    assert [
        (node["mgs4_role"], node.image.colorspace_settings.name)
        for node in sorted(
            (
                node
                for node in lamp_material.node_tree.nodes
                if node.bl_idname == "ShaderNodeTexImage"
            ),
            key=lambda node: node.parent["mgs4_slot"],
        )
    ] == [
        ("diffuse", "sRGB"),
        ("normal", "Non-Color"),
        ("specular", "Non-Color"),
        ("specular_gradient", "Non-Color"),
        ("environment", "sRGB"),
    ]

    sky_model = parse_mdn(
        archive.fetch("common/stage/stage00/s00a10l/cache/003176fc.mdn")
    )
    assert {
        (source.flags, source.texture_count) for source in sky_model.materials
    } == {(0x00100060, 2)}
    for use_vertex_alpha in (False, True):
        sky_import = import_mdn_model(
            bpy.context,
            sky_model,
            name="MGS4_VARIANT_60_SKY",
            resolver=resolver,
            material_options=MaterialImportOptions(
                use_vertex_alpha=use_vertex_alpha,
            ),
        )
        assert not sky_import.warnings
        sky_materials = [
            slot.material
            for mesh_object in sky_import.objects
            if mesh_object.type == "MESH"
            for slot in mesh_object.material_slots
        ]
        assert len(sky_materials) == 2
        for material in sky_materials:
            assert material["mgs4_sky_horizon_blend"]
            assert not material["mgs4_vertex_alpha_enabled"]
            sky_principled = next(
                node
                for node in material.node_tree.nodes
                if node.bl_idname == "ShaderNodeBsdfPrincipled"
            )
            assert not sky_principled.inputs["Alpha"].is_linked
            assert not sky_principled.inputs["Normal"].is_linked
            blend = material.node_tree.nodes["MGS4_Sky_Horizon_Blend"]
            weight, zenith, horizon = (
                blend.inputs[index].links[0] for index in range(3)
            )
            assert weight.from_node.bl_idname == "ShaderNodeVertexColor"
            assert weight.from_socket.name == "Alpha"
            for link, role, uv_map in (
                (zenith, "diffuse", "UV0"),
                (horizon, "horizon", "UV1"),
            ):
                image_node = link.from_node
                assert image_node["mgs4_role"] == role
                assert image_node.image.colorspace_settings.name == "sRGB"
                assert image_node.image.alpha_mode == "CHANNEL_PACKED"
                mapping = image_node.inputs["Vector"].links[0].from_node
                uv_node = mapping.inputs["Vector"].links[0].from_node
                assert uv_node.uv_map == uv_map
            assert material["mgs4_sky_brightness"]
            assert sky_principled.inputs["Emission Strength"].default_value == 1
            tinted = sky_principled.inputs["Emission Color"].links[0].from_node
            assert tinted.name == "MGS4_Sky_Brightness_Vertex_Color"
            brightness = tinted.inputs[1].links[0].from_node
            assert brightness.inputs[0].links[0].from_socket.name == "Alpha"
            for index, source_link in ((1, zenith), (2, horizon)):
                scale = brightness.inputs[index].links[0].from_node
                assert scale.inputs[0].links[0].from_node == (
                    source_link.from_node
                )
                excess = scale.inputs["Scale"].links[0].from_node
                assert excess.inputs[1].default_value == 1
                factor = excess.inputs[0].links[0].from_node
                assert factor.operation == "POWER"
                assert (
                    abs(factor.inputs[0].default_value - 2.0**7.285127) < 1e-3
                )
                exponent = factor.inputs[1].links[0]
                assert exponent.from_node == source_link.from_node
                assert exponent.from_socket.name == "Alpha"

    # Alpha cuts these materials out, mostly on meshes without an alpha state.
    # Material 002765EB on the last model samples packed gray alpha and has to
    # stay opaque.
    cutout_catalog = GameCatalog(data_root)
    for path_suffix, expected_cutouts in (
        ("s00a10l/cache/00873cb3.mdn", {(0x00000001, None): "MASKED"}),
        # A frayed cloth is cut out, but a boxy hedge with dark gaps is solid.
        ("/00f7877e.mdn", {(0x00120000, 0x00DC6574): "MASKED"}),
        (
            "s00a10l/cache/009c9e56.mdn",
            {(0x00120000, 0x00A874C0): "NONE"},
        ),
        ("0000001e/cache/00be63cc.mdn", {(0x00100031, None): "MASKED"}),
        (
            "00000001/cache/0085ff3c.mdn",
            {
                (0x00100050, None): "MASKED",
                (0x00110000, None): "MASKED",
            },
        ),
        (
            "/0093e7b3.mdn",
            {
                (0x00000001, 0x00C7D9C2): "MASKED",
                (0x00000001, 0x002765EB): "NONE",
            },
        ),
        # Stair railings, gas tank lattices, and a sign whose material is also
        # used by a blended mesh. The next model has packed cloud alpha.
        (
            "/00f56c0c.mdn",
            {
                (0x00120000, 0x00EF12AC): "MASKED",
                (0x00120000, 0x00E255D6): "MASKED",
            },
        ),
        (
            "/00be909e.mdn",
            {
                (0x00120000, 0x001D5EF5): "MASKED",
                (0x00120000, 0x00D8B8CF): "MASKED",
            },
        ),
        ("/000cda13.mdn", {(0x00100000, 0x00303915): "MASKED"}),
        ("/00024d31.mdn", {(0x00110000, 0x00CDDA7E): "NONE"}),
    ):
        cutout_asset = next(
            asset
            for asset in cutout_catalog.assets
            if asset.virtual_path.endswith(path_suffix)
        )
        cutout_model = parse_mdn(cutout_catalog.read(cutout_asset))
        cutout_import = import_mdn_model(
            bpy.context,
            cutout_model,
            name=f"MGS4_CUTOUT_{cutout_asset.virtual_path[-12:-4]}",
            resolver=resolver,
        )
        assert not cutout_import.warnings
        found_modes: dict[tuple[int, int | None], set[str]] = {}
        for mesh_object in cutout_import.objects:
            if (
                mesh_object.type != "MESH"
                or mesh_object["mgs4_flags"] & 0x00000010
            ):
                continue
            for polygon in mesh_object.data.polygons:
                material = mesh_object.data.materials[polygon.material_index]
                mode = material["mgs4_diffuse_alpha_mode"]
                flags = material["mgs4_flags"] & 0xFFFFFFFF
                name_hash = material["mgs4_name_hash"] & 0xFFFFFFFF
                for key in ((flags, None), (flags, name_hash)):
                    found_modes.setdefault(key, set()).add(mode)
                principled = next(
                    node
                    for node in material.node_tree.nodes
                    if node.bl_idname == "ShaderNodeBsdfPrincipled"
                )
                assert principled.inputs["Alpha"].is_linked == (mode != "NONE")
        for key, expected_mode in expected_cutouts.items():
            assert expected_mode in found_modes[key], (
                path_suffix,
                found_modes,
            )
            assert key[1] is None or found_modes[key] == {expected_mode}

    # Environment decals and glass blend per mesh. Entries hold the diffuse
    # alpha mode and whether vertex alpha fades the surface out.
    for path_suffix, expected_blends in (
        ("/00da7e2b.mdn", {0x00D04B45: ("BLENDED", False)}),
        ("/00863390.mdn", {0x000329E7: ("BLENDED", False)}),
        ("/000cda13.mdn", {0x00303915: ("BLENDED", False)}),
        ("/00d43c7f.mdn", {0x005A32A2: ("BLENDED", True)}),
        # DXT1 decals fade by vertex alpha alone.
        ("/00f52c77.mdn", {0x006DF0EE: ("NONE", True)}),
        # With flag 0x00010000 the game's shaders ignore opacity.
        ("/00230750.mdn", {0x00C27C89: ("NONE", False)}),
        ("/0005da18.mdn", {0x0072AB60: ("NONE", False)}),
        # Vertex alpha dims car glass and hides an unused pane entirely.
        ("/00a765d4.mdn", {0x008EF33C: ("NONE", True)}),
        ("/00da7e0c.mdn", {0x00D04B41: ("BLENDED", True)}),
    ):
        blend_asset = next(
            asset
            for asset in cutout_catalog.assets
            if asset.virtual_path.endswith(path_suffix)
        )
        blend_import = import_mdn_model(
            bpy.context,
            parse_mdn(cutout_catalog.read(blend_asset)),
            name=f"MGS4_BLEND_{blend_asset.virtual_path[-12:-4]}",
            resolver=resolver,
        )
        assert not blend_import.warnings
        blend_materials = {
            material["mgs4_name_hash"] & 0xFFFFFFFF: material
            for mesh_object in blend_import.objects
            if mesh_object.type == "MESH"
            and mesh_object["mgs4_flags"] & 0x00000010
            for material in (
                mesh_object.data.materials[polygon.material_index]
                for polygon in mesh_object.data.polygons
            )
        }
        assert blend_materials
        for name_hash, (expected_mode, expected_fade) in (
            expected_blends.items()
        ):
            material = blend_materials[name_hash]
            assert material["mgs4_diffuse_alpha_mode"] == expected_mode, (
                path_suffix
            )
            assert material["mgs4_inferred_detail_decal"] == expected_fade
            assert material["mgs4_vertex_alpha_enabled"] == expected_fade
            blended = expected_mode == "BLENDED" or expected_fade
            assert (material.surface_render_method == "BLENDED") == blended
            principled = next(
                node
                for node in material.node_tree.nodes
                if node.bl_idname == "ShaderNodeBsdfPrincipled"
            )
            assert principled.inputs["Alpha"].is_linked == blended

    # Environment shaders add, multiply, or mix layers over the diffuse color.
    # Entries hold the blend and the UV set of each layer, and the nodes that
    # dim specular, last one first.
    first_dim = "MGS4_Layer_Specular"
    second_dim = "MGS4_Layer_Multiply_Specular"
    for path_suffix, name_hash, expected_layers, expected_dims in (
        ("/000f8359.mdn", 0x0055A669, (("ADD", "UV3"),), (first_dim,)),
        ("/00b7da0f.mdn", 0x008A9251, (("MULTIPLY", "UV3"),), (first_dim,)),
        # Flag 0x00020000 removes specular.
        (
            "/00f52c77.mdn",
            0x0060B68B,
            (("MIX", "UV2"), ("MULTIPLY", "UV3")),
            None,
        ),
        (
            "/0060c885.mdn",
            0x00879A04,
            (("MIX", "UV2"), ("MULTIPLY", "UV3")),
            (second_dim, first_dim),
        ),
        # Variants 0x101 and 0x103 keep full specular below their layer.
        ("/00230750.mdn", 0x00C27C89, (("MIX", "UV3"),), ()),
        ("/0005da18.mdn", 0x0072AB60, (("MULTIPLY", "UV3"),), ()),
    ):
        layer_asset = next(
            asset
            for asset in cutout_catalog.assets
            if asset.virtual_path.endswith(path_suffix)
        )
        layered_source = parse_mdn(cutout_catalog.read(layer_asset))
        layered_import = import_mdn_model(
            bpy.context,
            layered_source,
            name=f"MGS4_LAYERS_{layer_asset.virtual_path[-12:-4]}",
            resolver=resolver,
        )
        assert not layered_import.warnings
        layered_objects = [
            (mesh_object, material)
            for mesh_object in layered_import.objects
            if mesh_object.type == "MESH"
            for material in mesh_object.data.materials
            if material["mgs4_name_hash"] & 0xFFFFFFFF == name_hash
        ]
        assert layered_objects
        for mesh_object, material in layered_objects:
            uv_names = {layer.name for layer in mesh_object.data.uv_layers}
            assert all(
                node.uv_map in uv_names
                for node in material.node_tree.nodes
                if node.bl_idname == "ShaderNodeUVMap"
            )
        layered_material = layered_objects[0][1]
        assert layered_material["mgs4_layer_blend"] == expected_layers[0][0]
        layer_nodes = [
            layered_material.node_tree.nodes[node_name]
            for node_name in ("MGS4_Layer_Blend", "MGS4_Layer_Multiply")
            if node_name in layered_material.node_tree.nodes
        ]
        assert len(layer_nodes) == len(expected_layers)
        for node, (blend_type, uv_map) in zip(layer_nodes, expected_layers):
            assert node.blend_type == blend_type
            mapping = (
                node.inputs[2]
                .links[0]
                .from_node.inputs["Vector"]
                .links[0]
                .from_node
            )
            uv_node = mapping.inputs["Vector"].links[0].from_node
            assert uv_node.uv_map == uv_map
        specular = next(
            node
            for node in layered_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        ).inputs["Specular IOR Level"]
        assert specular.is_linked == (expected_dims is not None)
        for node_name in expected_dims or ():
            dim = specular.links[0].from_node
            assert dim.name == node_name
            weight = dim.inputs[0].links[0].from_node
            if node_name == first_dim:
                assert weight.name == "MGS4_Layer_Weight"
                assert dim.blend_type == "MIX"
                assert tuple(dim.inputs[2].default_value)[:3] == (0, 0, 0)
            else:
                assert weight.inputs[1].default_value == 0.5
                assert dim.blend_type == "MULTIPLY"
            specular = dim.inputs[1]
        if expected_dims is not None:
            source = specular.links[0].from_node.inputs[0].links[0].from_node
            assert source["mgs4_role"] == "specular"

    # Baked light maps are added to the surface color as emission.
    light_map_asset = next(
        asset
        for asset in cutout_catalog.assets
        if asset.virtual_path.endswith("/00c53f05.mdn")
    )
    light_map_import = import_mdn_model(
        bpy.context,
        parse_mdn(cutout_catalog.read(light_map_asset)),
        name="MGS4_LIGHT_MAP",
        resolver=resolver,
    )
    assert not light_map_import.warnings
    light_mapped = {
        material["mgs4_name_hash"] & 0xFFFFFFFF: material
        for mesh_object in light_map_import.objects
        if mesh_object.type == "MESH"
        for material in mesh_object.data.materials
        if material["mgs4_light_map"]
    }
    assert set(light_mapped) == {0x0017F7E1}
    light_map_material = light_mapped[0x0017F7E1]
    light_map_principled = next(
        node
        for node in light_map_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert light_map_principled.inputs["Emission Strength"].default_value == 1
    lit = light_map_principled.inputs["Emission Color"].links[0].from_node
    assert lit.name == "MGS4_Light_Map"
    assert lit.inputs[0].links[0].from_node["mgs4_role"] == "diffuse"
    baked_light = lit.inputs[1].links[0].from_node
    light_map_node = baked_light.inputs[0].links[0].from_node
    assert light_map_node["mgs4_role"] == "light_map"
    assert light_map_node.image.colorspace_settings.name == "Non-Color"
    light_map_uv = (
        light_map_node.inputs["Vector"]
        .links[0]
        .from_node.inputs["Vector"]
        .links[0]
        .from_node
    )
    assert light_map_uv.uv_map == "UV2"
    brightness = baked_light.inputs["Scale"].links[0].from_node
    assert brightness.operation == "POWER"
    assert abs(brightness.inputs[0].default_value - 1.06) < 1e-6
    exponent = brightness.inputs[1].links[0].from_node
    assert exponent.operation == "MULTIPLY_ADD"
    assert exponent.inputs[0].links[0].from_node == light_map_node
    assert exponent.inputs[0].links[0].from_socket.name == "Alpha"
    assert tuple(
        exponent.inputs[index].default_value for index in (1, 2)
    ) == (255.0, -128.0)

    cloud_catalog = GameCatalog(data_root)
    cloud_model = parse_mdn(
        cloud_catalog.read(
            next(
                asset
                for asset in cloud_catalog.assets
                if asset.virtual_path.endswith("s04a30l/cache/0044fe47.mdn")
            )
        )
    )
    cloud_source = cloud_model.materials[0]
    assert cloud_source.flags == 0x00100061
    assert _texture_roles(cloud_source) == (
        "diffuse",
        "cloud",
        "cloud",
        "cloud_mask",
    )
    cloud_import = import_mdn_model(
        bpy.context,
        cloud_model,
        name="MGS4_VARIANT_61_CLOUDS",
        resolver=resolver,
        material_options=MaterialImportOptions(
            use_vertex_color=True,
            use_vertex_alpha=True,
        ),
    )
    assert not cloud_import.warnings
    cloud_material = next(
        mesh_object.material_slots[0].material
        for mesh_object in cloud_import.objects
        if mesh_object.type == "MESH"
    )
    assert cloud_material["mgs4_cloud_dome_blend"]
    assert not cloud_material["mgs4_vertex_color_enabled"]
    assert not cloud_material["mgs4_vertex_alpha_enabled"]
    cloud_nodes = cloud_material.node_tree.nodes
    cloud_principled = next(
        node
        for node in cloud_nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    assert not cloud_principled.inputs["Alpha"].is_linked
    assert not cloud_principled.inputs["Normal"].is_linked
    assert not cloud_principled.inputs["Specular IOR Level"].is_linked
    parameters = cloud_source.parameters
    tint = cloud_principled.inputs["Base Color"].links[0].from_node
    assert tint.name == "MGS4_Cloud_Dome_Tint"
    assert all(
        abs(actual - expected) < 1e-6
        for actual, expected in zip(
            tint.inputs[2].default_value,
            parameters[0][:3],
        )
    )
    second_blend = tint.inputs[1].links[0].from_node
    first_blend = second_blend.inputs[1].links[0].from_node
    assert second_blend.name == "MGS4_Cloud_Dome_Blend_2"
    assert first_blend.name == "MGS4_Cloud_Dome_Blend_1"
    sky_node = first_blend.inputs[1].links[0].from_node
    assert abs(sky_node.inputs[1].default_value[0] - parameters[4][0]) < 1e-6
    assert abs(sky_node.inputs[2].default_value[0] - parameters[5][0]) < 1e-6
    for blend, channel, uv_map, scale, offset in (
        (first_blend, "Red", "UV1", parameters[4][1], parameters[2][2:4]),
        (second_blend, "Green", "UV2", parameters[4][2], parameters[3][:2]),
    ):
        coverage = blend.inputs[0].links[0].from_node
        cloud_alpha, mask_channel = (
            coverage.inputs[index].links[0] for index in range(2)
        )
        assert mask_channel.from_socket.name == channel
        brightness = blend.inputs[2].links[0].from_node
        assert abs(brightness.inputs[1].default_value[0] - scale) < 1e-6
        cloud_node = brightness.inputs[0].links[0].from_node
        assert cloud_alpha.from_node == cloud_node
        assert cloud_alpha.from_socket.name == "Alpha"
        assert cloud_node.image.alpha_mode == "CHANNEL_PACKED"
        assert cloud_node.image.colorspace_settings.name == "sRGB"
        mapping = cloud_node.inputs["Vector"].links[0].from_node
        location = mapping.inputs["Location"].default_value
        assert abs(location[0] - offset[0]) < 1e-6
        assert abs(location[1] + offset[1]) < 1e-6
        uv_node = mapping.inputs["Vector"].links[0].from_node
        assert uv_node.uv_map == uv_map

    detail_geometry_source = vegetation_model.meshes[48]
    assert detail_geometry_source.info.flags >> 24 == 0x15
    assert set(detail_geometry_source.triangle_materials) == {346, 347}
    detail_source_indices = (346, 347)
    detail_sources = tuple(
        vegetation_model.materials[index]
        for index in detail_source_indices
    )
    assert tuple(source.name_hash for source in detail_sources) == (
        0x00E335D2,
        0x00E335D4,
    )
    detail_texture_indices = tuple(
        dict.fromkeys(
            texture_index
            for source in detail_sources
            for texture_index in source.texture_indices[
                : source.texture_count
            ]
        )
    )
    detail_texture_map = {
        texture_index: local_index
        for local_index, texture_index in enumerate(detail_texture_indices)
    }
    reduced_detail_model = replace(
        vegetation_model,
        bones=(),
        groups=(),
        materials=tuple(
            replace(
                source,
                texture_indices=tuple(
                    detail_texture_map[texture_index]
                    if slot < source.texture_count
                    else texture_index
                    for slot, texture_index in enumerate(
                        source.texture_indices
                    )
                ),
            )
            for source in detail_sources
        ),
        textures=tuple(
            vegetation_model.textures[index]
            for index in detail_texture_indices
        ),
        skins=(),
        meshes=(
            replace(
                detail_geometry_source,
                triangle_materials=tuple(
                    detail_source_indices.index(material_index)
                    for material_index in (
                        detail_geometry_source.triangle_materials
                    )
                ),
            ),
        ),
    )
    detail_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    detail_import = import_mdn_model(
        bpy.context,
        reduced_detail_model,
        name="MGS4_DETAIL_DECAL_ALPHA",
        resolver=resolver,
    )
    assert not detail_import.warnings
    detail_materials = {
        material["mgs4_name_hash"]: material
        for material in bpy.data.materials
        if material.as_pointer() not in detail_existing
    }
    assert set(detail_materials) == {0x00E335D2, 0x00E335D4}
    for detail_material in detail_materials.values():
        assert detail_material["mgs4_inferred_detail_decal"]
        assert detail_material["mgs4_vertex_alpha_available"]
        assert detail_material["mgs4_vertex_alpha_enabled"]
        assert detail_material.surface_render_method == "BLENDED"
        assert not detail_material.use_transparency_overlap

    textured_detail = detail_materials[0x00E335D2]
    assert textured_detail["mgs4_diffuse_alpha_enabled"]
    assert textured_detail["mgs4_diffuse_alpha_mode"] == "BLENDED"
    textured_principled = next(
        node
        for node in textured_detail.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    textured_alpha = textured_principled.inputs["Alpha"].links[0].from_node
    assert textured_alpha.name == "MGS4_Vertex_Alpha_Multiply"
    assert {
        link.from_node.bl_idname
        for input_socket in textured_alpha.inputs
        for link in input_socket.links
    } == {"ShaderNodeTexImage", "ShaderNodeVertexColor"}

    vertex_only_detail = detail_materials[0x00E335D4]
    assert not vertex_only_detail["mgs4_diffuse_alpha_enabled"]
    assert vertex_only_detail["mgs4_diffuse_alpha_mode"] == "NONE"
    vertex_only_principled = next(
        node
        for node in vertex_only_detail.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    vertex_only_alpha = vertex_only_principled.inputs["Alpha"].links[0]
    assert vertex_only_alpha.from_node.bl_idname == "ShaderNodeVertexColor"
    assert vertex_only_alpha.from_socket.name == "Alpha"

    texture_hash = model.textures[0].name_hash
    image_path, texture_source = resolver.materialize(texture_hash, "common")
    color_image = _load_texture_image(
        image_path,
        texture_source,
        texture_hash,
        "diffuse",
    )
    data_image = _load_texture_image(
        image_path,
        texture_source,
        texture_hash,
        "normal",
    )
    assert color_image != data_image
    assert color_image.colorspace_settings.name == "sRGB"
    assert data_image.colorspace_settings.name == "Non-Color"
    assert color_image["mgs4_interpretation"] == "COLOR"
    assert data_image["mgs4_interpretation"] == "DATA"

    character_model = parse_mdn(
        archive.fetch("common/stage/stage01/s01a00l/cache/00e46845.mdn")
    )
    character_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    character = import_mdn_model(
        bpy.context,
        character_model,
        name="MGS4_CHARACTER_MATERIALS",
        resolver=resolver,
    )
    assert not character.warnings
    character_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in character_existing
    )
    assert character_materials
    assert all(
        not material["mgs4_vertex_color_available"]
        and not material["mgs4_vertex_color_enabled"]
        and material["mgs4_vertex_alpha_available"]
        and not material["mgs4_vertex_alpha_enabled"]
        for material in character_materials
    )
    character_diffuse_materials = [
        material
        for material in character_materials
        if any(
            node.get("mgs4_role") == "diffuse"
            for node in material.node_tree.nodes
        )
    ]
    assert character_diffuse_materials
    for character_material in character_diffuse_materials:
        character_principled = next(
            node
            for node in character_material.node_tree.nodes
            if node.bl_idname == "ShaderNodeBsdfPrincipled"
        )
        assert (
            character_principled.inputs["Base Color"]
            .links[0]
            .from_node.get("mgs4_role")
            == "diffuse"
        )

    layer_model = parse_mdn(
        archive.fetch("common/stage/slot/00000001/cache/0006860b.mdn")
    )
    layer_material_index = next(
        index
        for index, source_material in enumerate(layer_model.materials)
        if "layer" in _texture_roles(source_material)
    )

    conservative_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    conservative = import_mdn_model(
        bpy.context,
        layer_model,
        name="MGS4_LAYER_CONSERVATIVE",
        resolver=resolver,
    )
    assert not conservative.warnings
    conservative_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in conservative_existing
    )
    layer_material_hash = layer_model.materials[
        layer_material_index
    ].name_hash
    conservative_material = next(
        material
        for material in conservative_materials
        if material["mgs4_name_hash"] == layer_material_hash
    )
    conservative_principled = next(
        node
        for node in conservative_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    conservative_multiply = conservative_principled.inputs[
        "Base Color"
    ].links[0].from_node
    assert conservative_multiply.name == "MGS4_Vertex_Color_Multiply"
    layer_blend = conservative_multiply.inputs[1].links[0].from_node
    assert layer_blend.name == "MGS4_Layer_Blend"
    assert layer_blend.blend_type == "MIX"
    assert conservative_material["mgs4_layer_blend"] == "MIX"
    layer_weight = layer_blend.inputs[0].links[0].from_node
    assert layer_weight.inputs[0].links[0].from_node["mgs4_role"] == "layer"
    assert layer_weight.inputs[0].links[0].from_socket.name == "Alpha"
    assert (
        layer_weight.inputs[1].links[0].from_node.name == "MGS4_Vertex_Color"
    )
    assert layer_weight.inputs[1].links[0].from_socket.name == "Alpha"
    # Every slot of an environment shader samples its own UV set.
    for socket, role, uv_map in (
        (layer_blend.inputs[1], "diffuse", "UV0"),
        (layer_blend.inputs[2], "layer", "UV2"),
    ):
        image_node = socket.links[0].from_node
        assert image_node["mgs4_role"] == role
        mapping = image_node.inputs["Vector"].links[0].from_node
        uv_node = mapping.inputs["Vector"].links[0].from_node
        assert uv_node.uv_map == uv_map
    assert conservative_material["mgs4_vertex_color_enabled"]
    assert not conservative_material["mgs4_vertex_alpha_enabled"]
    assert not conservative_principled.inputs["Alpha"].is_linked
    assert any(
        node.get("mgs4_role") == "layer"
        for node in conservative_material.node_tree.nodes
    )

    preview_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    preview = import_mdn_model(
        bpy.context,
        layer_model,
        name="MGS4_LAYER_PREVIEW",
        resolver=resolver,
        material_options=MaterialImportOptions(
            layer_mode=LAYER_MODE_PREVIEW,
            use_vertex_alpha=True,
        ),
    )
    assert not preview.warnings
    preview_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in preview_existing
    )
    preview_material = next(
        material
        for material in preview_materials
        if material["mgs4_name_hash"] == layer_material_hash
    )
    preview_principled = next(
        node
        for node in preview_material.node_tree.nodes
        if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    preview_multiply = preview_principled.inputs[
        "Base Color"
    ].links[0].from_node
    preview_source = preview_multiply.inputs[1].links[0].from_node
    assert preview_source["mgs4_role"] == "layer"
    assert preview_source["mgs4_layer_preview_source"]
    assert preview_material["mgs4_layer_mode"] == LAYER_MODE_PREVIEW
    assert preview_material["mgs4_layer_blend"] == "NONE"
    assert preview_material["mgs4_vertex_color_enabled"]
    assert preview_material["mgs4_vertex_alpha_enabled"]
    assert preview_principled.inputs["Alpha"].is_linked
    assert (
        preview_principled.inputs["Alpha"].links[0].from_node.bl_idname
        == "ShaderNodeVertexColor"
    )
    assert preview_material.surface_render_method == "BLENDED"

    class MissingTextureResolver:
        def materialize(self, texture_hash, preferred_region):
            raise MGS4Error(
                f"Test texture {texture_hash:08X} missing in {preferred_region}"
            )

    missing_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    missing = import_mdn_model(
        bpy.context,
        model,
        name="MGS4_MISSING_CHECKERS",
        resolver=MissingTextureResolver(),
    )
    missing_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in missing_existing
    )
    missing_nodes = [
        node
        for material in missing_materials
        for node in material.node_tree.nodes
        if (
            node.bl_idname == "ShaderNodeTexImage"
            and node.get("mgs4_missing_texture")
        )
    ]
    assert missing.warnings
    assert missing_nodes
    assert all(node.image["mgs4_missing_texture"] for node in missing_nodes)
    assert sum(
        material["mgs4_missing_texture_count"]
        for material in missing_materials
    ) > 0

    skipped_existing = {
        material.as_pointer() for material in bpy.data.materials
    }
    skipped = import_mdn_model(
        bpy.context,
        model,
        name="MGS4_MISSING_SKIPPED",
        resolver=MissingTextureResolver(),
        material_options=MaterialImportOptions(
            highlight_missing_textures=False,
        ),
    )
    skipped_materials = tuple(
        material
        for material in bpy.data.materials
        if material.as_pointer() not in skipped_existing
    )
    assert skipped.warnings
    assert not any(
        node.get("mgs4_missing_texture")
        for material in skipped_materials
        for node in material.node_tree.nodes
    )
    assert sum(
        material["mgs4_missing_texture_count"]
        for material in skipped_materials
    ) > 0

    animated = import_motion_archive(
        bpy.context,
        imported.armature,
        motion,
        archive_name="0005bb6e.mtar",
    )
    assert len(animated.actions) == 3
    assert not animated.missing_bones
    assert imported.armature.animation_data.action in animated.actions
    assert animated.actions[0].name == "0005BB6E_0000_003542E7"
    assert all(action.use_frame_range for action in animated.actions)
    assert all(action.slots[0].select for action in animated.actions)
    assert all(action.slots[0].show_expanded for action in animated.actions)
    assert bpy.context.scene.frame_start == round(animated.actions[0].frame_start)
    assert bpy.context.scene.frame_end == round(animated.actions[0].frame_end)
    curves = [
        curve
        for action in animated.actions
        for layer in action.layers
        for strip in layer.strips
        for channel_bag in strip.channelbags
        for curve in channel_bag.fcurves
    ]
    assert curves
    assert all(
        point.interpolation == "LINEAR"
        for curve in curves
        for point in curve.keyframe_points
    )
    source_track = next(
        track for track in motion.clips[0].tracks if track.translations
    )
    source_translation = source_track.translations[0]
    expected_armature_translation = (
        source_translation.value[0] * 0.001,
        -source_translation.value[2] * 0.001,
        source_translation.value[1] * 0.001,
    )
    translation_path = (
        f'pose.bones["{hash_name(source_track.bone_hash)}"].location'
    )
    translation_curves = {
        curve.array_index: curve
        for layer in animated.actions[0].layers
        for strip in layer.strips
        for channel_bag in strip.channelbags
        for curve in channel_bag.fcurves
        if curve.data_path == translation_path
    }
    assert set(translation_curves) == {0, 1, 2}
    pose_bone = imported.armature.pose.bones[
        hash_name(source_track.bone_hash)
    ]
    expected_local_translation = (
        pose_bone.bone.matrix_local.to_3x3().inverted_safe()
        @ (
            Vector(expected_armature_translation)
            - pose_bone.bone.head_local
        )
    )
    for component, expected in enumerate(expected_local_translation):
        point = translation_curves[component].keyframe_points[0]
        assert abs(point.co[0] - source_translation.frame) < 1e-8
        assert abs(point.co[1] - expected) < 1e-8
    bpy.context.scene.frame_set(source_translation.frame)
    actual_translation = pose_bone.matrix.translation
    for actual, expected in zip(actual_translation, expected_armature_translation):
        assert abs(actual - expected) < 1e-7

    chapter_catalog = GameCatalog(install_root)
    chapter_model_asset = next(
        asset
        for asset in chapter_catalog.search(
            MODEL,
            "00aee46b.mdn",
            limit=0,
        )
        if asset.virtual_path
        == "common/stage/stage03/s03a00l/cache/00aee46b.mdn"
    )
    chapter_model = parse_mdn(chapter_catalog.read(chapter_model_asset))
    chapter_motion_asset = chapter_catalog.default_motion_for_model(
        chapter_model_asset,
        tuple(bone.name_hash for bone in chapter_model.bones),
    )
    assert chapter_motion_asset is not None
    assert (
        chapter_motion_asset.virtual_path
        == "common/stage/stage03/s03a35l/cache/0084802f.mtar"
    )
    chapter_import = import_mdn_model(
        bpy.context,
        chapter_model,
        name="MGS4_CHAPTER_MOTION_FALLBACK",
        resolver=None,
    )
    assert chapter_import.armature is not None
    chapter_motion = parse_mtar(
        chapter_catalog.read(chapter_motion_asset),
        max_clips=3,
    )
    chapter_animated = import_motion_archive(
        bpy.context,
        chapter_import.armature,
        chapter_motion,
        max_actions=3,
        archive_name=Path(chapter_motion_asset.virtual_path).name,
    )
    assert len(chapter_animated.actions) == 3
    assert chapter_animated.omitted_clips == (
        chapter_motion.source_motion_count - 3
    )
    assert chapter_animated.omitted_clips > 0
    assert not chapter_animated.missing_bones
    assert chapter_animated.actions[0].name == "0084802F_0000_0048326B"
    chapter_mesh_object = max(
        (
            scene_object
            for scene_object in chapter_import.objects
            if scene_object.type == "MESH"
        ),
        key=lambda scene_object: len(scene_object.data.vertices),
    )

    def evaluated_vertices(scene_object):
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = scene_object.evaluated_get(depsgraph)
        evaluated_mesh = evaluated.to_mesh()
        try:
            return tuple(
                tuple(vertex.co)
                for vertex in evaluated_mesh.vertices
            )
        finally:
            evaluated.to_mesh_clear()

    bpy.context.scene.frame_set(1)
    chapter_vertices_start = evaluated_vertices(chapter_mesh_object)
    bpy.context.scene.frame_set(60)
    chapter_vertices_middle = evaluated_vertices(chapter_mesh_object)
    chapter_deformation = max(
        abs(start_component - middle_component)
        for start_vertex, middle_vertex in zip(
            chapter_vertices_start,
            chapter_vertices_middle,
        )
        for start_component, middle_component in zip(
            start_vertex,
            middle_vertex,
        )
    )
    assert chapter_deformation > 0.01

    # Blender drops duplicate faces; the remaining ones must keep their own
    # source material.
    duplicate_face_asset = next(
        asset
        for asset in chapter_catalog.search(MODEL, limit=0)
        if asset.virtual_path
        == "common/stage/stage01/s00a00l/cache/00f3a334.mdn"
    )
    duplicate_face_model = parse_mdn(chapter_catalog.read(duplicate_face_asset))
    duplicate_face_import = import_mdn_model(
        bpy.context,
        duplicate_face_model,
        name="MGS4_DUPLICATE_FACES",
    )
    removed_faces = 0
    for scene_object in duplicate_face_import.objects:
        if scene_object.type != "MESH":
            continue
        geometry = duplicate_face_model.meshes[scene_object["mgs4_mesh_index"]]
        face_materials = {}
        for triangle, material_index in zip(
            geometry.triangles,
            geometry.triangle_materials,
        ):
            face_materials.setdefault(frozenset(triangle), set()).add(
                duplicate_face_model.materials[material_index].name_hash
            )
        polygons = scene_object.data.polygons
        removed_faces += len(geometry.triangles) - len(polygons)
        assert all(
            scene_object.data.materials[polygon.material_index][
                "mgs4_name_hash"
            ]
            & 0xFFFFFFFF
            in face_materials[frozenset(polygon.vertices)]
            for polygon in polygons
        )
    assert removed_faces > 0

# Straight alpha would darken opaque materials with packed alpha, such as eyes.
resolved_images = [
    image
    for image in bpy.data.images
    if image.get("mgs4_region") and not image.get("mgs4_missing_texture")
]
assert resolved_images
assert all(image.alpha_mode == "CHANNEL_PACKED" for image in resolved_images)

print(
    "MGS4_BLENDER_SMOKE_OK",
    len(imported.objects),
    len(animated.actions),
    len(bpy.data.materials),
    len(bpy.data.images),
)

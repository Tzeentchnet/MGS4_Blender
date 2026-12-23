# Models

[Technical reference index](./README.md)

Models are stored as `MDN` files. An MDN can represent static environment
geometry, a rigid prop, a skinned character, or a rigged stage object.

Implementations:

- Parser: [`formats/mdn.py`](../mgs4_remastered_importer/formats/mdn.py)
- Blender conversion:
  [`blender_import.py`](../mgs4_remastered_importer/blender_import.py)

## Discovery

The installed-game catalog finds:

- Loose `common/mesh/**/*.mdn` files.
- MDNs in `common` and `ww` stage VPAKs.

Only common-region stage MDNs are used as direct stage geometry sources.
Models referenced by scripts or manifests are resolved by their filename
hash. Loose files can also be imported through Blender's File > Import menu.

### Repeated stage-local copies

The catalog preserves every path-specific archive record. A reusable model can
therefore appear once in each stage cache that needs it, with the same filename
hash and friendly name. The name dictionary only labels the hash; it does not
create, clone, or merge catalog records.

For example, `shot_shell_cm` hashes to `00E1A168` and has one bundled
dictionary candidate, but the game contains 27 stage-local
`00e1a168.mdn` records. Their geometry, material, texture, and skin data are
identical. Only the MDN header's filename-hash field changes: the earliest copy
contains `00E1A168`, while later copies contain their enclosing stage hash.
These records are reusable copies, not inferred LOD levels.

The add-on preference **Hide Duplicate Entries** defaults to enabled for the
Models asset list. It keeps the first catalog occurrence of each model filename
hash and hides later occurrences without removing them from the underlying
catalog. Disable it to show every stage-local path. Friendly names are stored
by filename hash, so bundled and custom aliases appear on every occurrence
when the duplicates are visible.

## MDN header

The header is 128 bytes and begins with `MDN `. Both big- and little-endian
files are supported. Endianness is selected by interpreting the declared file
size at offset `0x5C` and comparing it with the available data.

The header records:

- Filename hash.
- Counts for bones, groups, meshes, face sections, vertex definitions,
  materials, textures, and skins.
- Offsets for each table.
- Vertex and face buffer offsets and sizes.
- Declared file size.
- Maximum and minimum bounds.

All counts and table spans are validated before records are read.

## Fixed-size tables

| Table | Stride | Imported data |
| --- | ---: | --- |
| Bone | 80 bytes | Name hash, flags, parent, parent/world positions, bounds |
| Group | 16 bytes | Name hash, flags, parent group |
| Mesh | 80 bytes | Group, flags, face range, vertex definition, skin, count, bounds, position |
| Face section | 16 bytes | Primitive type, index count/offset, material, start, size |
| Vertex definition | 48 bytes | Component count, vertex stride, buffer offset, semantic/type bytes |
| Material | 112 bytes | Flags, name hash, texture slots, half-float parameters |
| Texture | 32 bytes | Texture hash, flags, UV scale and offset |
| Skin | 40 bytes | Palette size and up to 32 global bone IDs |

See [Materials and textures](./materials-and-textures.md) for the material and
texture tables.

## Vertex data

Each vertex-definition component encodes its semantic in the low nibble and
its storage type in the high nibble.

### Imported semantics

| Semantic | Imported result |
| --- | --- |
| Position | Required three-component vertex position |
| Weight | Four normalized non-negative weights |
| Normal | Custom split normal |
| Color | Corner color attribute named `Color` |
| Bone index | Four indices, remapped through the skin palette when present |
| Texture 3DS / Texture 00-05 | Up to six UV layers, named `UV0` to `UV5` |
| Tangent | Point-domain vector attribute named `MGS4_Tangent` |

### Supported component encodings

- 32-bit float.
- Signed normalized 16-bit integer.
- 16-bit half float.
- Unsigned normalized byte.
- Signed normalized byte.
- Packed 11:11:10 normal.

Packed normals are sign-extended, normalized to floating point, and
renormalized to unit length.

If a model supplies any values for an optional attribute, missing values are
completed with safe defaults. A missing position is a format error.

Where an [environment surface](./materials-and-textures.md#environment-surface-slots)
samples a UV set that its mesh lacks, the importer adds a copy of `UV0` under
that name.

## Faces and materials

Face indices are 16-bit values stored in the shared face buffer.

- Sections containing `0xFFFF` restart markers, or whose index count is not a
  multiple of three, are decoded as triangle strips.
- Other sections are decoded as triangle lists. This rule agrees with the
  stored primitive type in every PC-release model: list sections carry bit
  `0x8000`, and the only four strip sections do not.
- Alternating strip winding is corrected.
- Degenerate triangles are discarded.
- Every emitted triangle retains its face-section material index.

The Blender mesh receives only the materials actually referenced by that
mesh. Source material indices are remapped to its local material slots. A
source material that is opaque, masked, and blended on different meshes becomes
one Blender material per mode.

Blender's mesh validation removes duplicate triangles, which 179 of the 4,068
distinct PC-release models contain. Material indices are assigned before
validation so that every remaining face keeps its own material.

## Skeleton and skinning

An armature is created whenever the MDN contains bones.

- Bone names are uppercase hexadecimal hashes.
- Duplicate hashes receive an index suffix.
- Bone heads use the MDN world positions.
- Parent relationships follow the MDN parent indices.
- Bone tails are synthetic display tails; the source does not currently
  provide a complete Blender rest orientation and length.
- Bone flags, source index, and name hash are preserved as custom properties.

Skin palettes map each mesh-local bone byte to a global MDN bone index.
Weights are normalized while parsing and again after invalid influences are
removed. A mesh with valid influences receives vertex groups, an Armature
modifier, and the armature as its parent.

## Automatic animations

Direct installed-game Model imports enable **Import Animations** by default.
When the MDN contains weighted skin data and creates an armature, the importer
searches the same virtual cache directory for MTAR archives whose complete
bone table exists in the model skeleton. It imports one best match, preferring
an exact skeleton, then greater bone coverage, then a larger clip library. If
that directory has no compatible archive, the search widens to the same stage
chapter and then to caches holding another copy of the model; see
[Animations](./animations.md#discovery-and-target-selection).

The shared **Action Limit** controls how many clips are decoded and imported.
Disable **Import Animations** for a model-only import. Stage, mission, and
loose MDN imports do not automatically add Actions.

## Inferred LOD chains

The extension bundles 105 model chains, covering 307 models, established from
matching rig, group, material, texture, bounds, stage-co-occurrence, and
geometry-reduction evidence. Only the structurally validated chains are used by
the UI; tentative structural-only candidates are not hidden or imported
automatically.

The add-on preference **Hide Inferred LOD** defaults to enabled. It removes all
known lower members from the Models asset list. Disabling the preference
restores lower-detail hashes; **Hide Duplicate Entries** independently controls
whether repeated paths for each remaining hash are shown.

For direct installed-game Model imports, **Import Inferred LOD** defaults to
disabled. When enabled:

- Selecting any member resolves the complete chain and imports it from highest
  to lowest detail.
- Resolution prefers sibling assets in the selected model's virtual directory,
  then falls back to the catalog's normal stage and loose-model preference.
- Every level uses a separate root collection.
- The highest-detail collection remains visible and is used for selection and
  automatic animation matching.
- Every lower-detail collection has viewport and render visibility disabled.

Stage Area, Mission, and loose MDN imports do not use this option.

## Coordinate and attribute conversion

Game coordinates are converted as:

```text
Blender X = Game X
Blender Y = -Game Z
Blender Z = Game Y
```

Positions use the configured scale, which defaults to `0.001`. Normals and
tangents use the axis conversion without scale.

MDN front faces are wound clockwise. The importer reverses each triangle to
Blender's counter-clockwise order so face normals agree with the imported
custom normals.

UV coordinates preserve U and flip V as `1.0 - v`. Meshes use smooth shading
and retain imported custom normals.

## Blender hierarchy

The model creates one root collection named from the MDN filename.

- One child collection is created for every MDN group.
- Group parent indices reproduce the source collection hierarchy.
- One Blender mesh object is created for every MDN mesh.
- Meshes are linked into their referenced group, or the model root when the
  group index is invalid.
- The armature, when present, is linked directly to the model root.
- Group collections with exact source flags `0x0000000F` are hidden from the
  viewport and render by default but remain available for manual unhiding.
  These groups store inactive scripted alternatives such as livery, equipment,
  and damage-state meshes. In `cwr_hel_def` (`00463172`), groups 8 and 10
  contain coincident alternate UV presentations while group 9 is the default.
- Some alternatives have no hidden flag and import stacked. For example,
  `stry_apc_def` (`001D698B`) stores three hull digits per position in groups
  1 through 6; hide the group collections that are not wanted.
- Meshes with source flag `0x00002000` whose materials have no textures are
  hidden the same way. These eight known helper hulls, such as
  `008D69BD_Mesh_003`, are crude solids that would cover the real model.

The MDN mesh position is retained as `mgs4_position`; it is not applied as a
separate object transform.

## Custom properties

Unsigned 32-bit hashes and flags retain their source bit pattern in Blender's
signed 32-bit integer representation. Use `value & 0xFFFFFFFF` when an
unsigned value is required.

| Owner | Property | Meaning |
| --- | --- | --- |
| Model collection | `mgs4_filename_hash` | MDN filename hash |
| Model collection | `mgs4_scale` | Import scale |
| Model collection | `mgs4_layer_mode` | **Layer Presentation** used for the import |
| Model collection | `mgs4_use_vertex_color` | **Vertex Color RGB** was enabled |
| Model collection | `mgs4_use_vertex_alpha` | **Vertex Color Alpha** was enabled |
| Model collection | `mgs4_highlight_missing_textures` | **Highlight Missing Textures** was enabled |
| Installed model collection | `mgs4_virtual_path` | Source archive path |
| Loose model collection | `mgs4_source_file` | Source filesystem path |
| Inferred LOD collection | `mgs4_inferred_lod` | Collection belongs to an imported inferred chain |
| Inferred LOD collection | `mgs4_inferred_lod_level` | Zero-based detail level; zero is highest |
| Inferred LOD collection | `mgs4_inferred_lod_count` | Number of imported levels in the chain |
| Inferred LOD collection | `mgs4_inferred_lod_high_hash` | Filename hash of the highest-detail model |
| Armature | `mgs4_filename_hash` | MDN filename hash |
| Bone | `mgs4_bone_index` | Source bone index |
| Bone | `mgs4_name_hash` | Source bone hash |
| Bone | `mgs4_flags` | Source bone flags |
| Group collection | `mgs4_group_index` | Source group index |
| Group collection | `mgs4_name_hash` | Source group hash |
| Group collection | `mgs4_flags` | Source group flags |
| Group collection | `mgs4_default_hidden` | Exact `0x0F` inactive variant group is hidden by default |
| Mesh object | `mgs4_mesh_index` | Source mesh index |
| Mesh object | `mgs4_flags` | Source mesh flags |
| Mesh object | `mgs4_group_index` | Source group index |
| Mesh object | `mgs4_skin_index` | Source skin palette index |
| Mesh object | `mgs4_position` | Source mesh position vector |
| Mesh object | `mgs4_default_hidden` | Untextured `0x00002000` helper hull is hidden by default |

## Current limits

- Only the documented vertex semantics and encodings above are converted.
- Bone rest orientation and source bone shape are not reconstructed beyond
  hierarchy and positions.
- MDN material shaders are approximated with Blender nodes rather than
  executing the game's shaders.
- The importer is read-only and does not export MDN.

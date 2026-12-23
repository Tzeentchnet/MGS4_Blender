# Materials and Textures

[Technical reference index](./README.md)

Materials and texture references are embedded in MDN models. Texture pixels
are resolved independently through the PC `PC_TXN_UP` indexes and
`TextureData.pak`.

Implementations:

- MDN records: [`formats/mdn.py`](../mgs4_remastered_importer/formats/mdn.py)
- Texture resolver:
  [`formats/texture.py`](../mgs4_remastered_importer/formats/texture.py)
- Blender nodes:
  [`blender_import.py`](../mgs4_remastered_importer/blender_import.py)

## Observed shader variants

The installed PC asset corpus contains 48 distinct low-byte material/shader
variants. These counts deduplicate repeated stage copies by model filename
hash and file size: 4,068 parseable model variants contain 46,907 material
table entries. The catalogued `00560E6D.mdn` is not an MDN and is excluded.
**Model variants** is the number of distinct models containing at least one
material with that shader variant.

| Variant | Material entries | Model variants |
| --- | ---: | ---: |
| `0x00` | 22,968 | 1,335 |
| `0x01` | 2,121 | 1,022 |
| `0x02` | 1,540 | 266 |
| `0x03` | 8,083 | 904 |
| `0x04` | 494 | 148 |
| `0x05` | 3,484 | 331 |
| `0x06` | 757 | 92 |
| `0x07` | 8 | 3 |
| `0x0A` | 1,057 | 139 |
| `0x0C` | 801 | 102 |
| `0x0D` | 291 | 26 |
| `0x10` | 539 | 362 |
| `0x13` | 88 | 42 |
| `0x14` | 7 | 7 |
| `0x20` | 3 | 3 |
| `0x21` | 2 | 2 |
| `0x24` | 9 | 6 |
| `0x2A` | 12 | 3 |
| `0x30` | 416 | 216 |
| `0x31` | 33 | 25 |
| `0x32` | 1 | 1 |
| `0x41` | 142 | 59 |
| `0x50` | 1,312 | 922 |
| `0x51` | 12 | 9 |
| `0x52` | 294 | 96 |
| `0x60` | 146 | 91 |
| `0x61` | 251 | 174 |
| `0x62` | 2 | 2 |
| `0x64` | 8 | 4 |
| `0x66` | 1 | 1 |
| `0x67` | 2 | 2 |
| `0xA0` | 550 | 137 |
| `0xA1` | 1 | 1 |
| `0xA2` | 117 | 100 |
| `0xA3` | 451 | 126 |
| `0xA4` | 30 | 21 |
| `0xA5` | 47 | 40 |
| `0xA6` | 64 | 53 |
| `0xA8` | 8 | 8 |
| `0xAB` | 20 | 11 |
| `0xE0` | 341 | 212 |
| `0xE1` | 268 | 198 |
| `0xF0` | 74 | 23 |
| `0xF1` | 25 | 16 |
| `0xF2` | 7 | 4 |
| `0xF3` | 9 | 4 |
| `0xF4` | 5 | 2 |
| `0xF5` | 6 | 3 |

## MDN material record

Each 112-byte material record contains:

| Field | Representation |
| --- | --- |
| Flags | `u32` |
| Name hash | `u32` |
| Texture count | `u32`, capped to eight |
| Parameter count | `u32`, capped to eight |
| Texture indices | Eight `u32` indices into the MDN texture table |
| Parameters | Eight vectors of four half floats |

The first parameter's RGB components are treated as diffuse color. Its fourth
component is not used as opacity; opaque materials commonly store zero there.
The second parameter is treated as legacy specular color plus shininess.

Each 32-byte MDN texture record contains a texture hash, flags, U/V scale,
U/V offset, and two currently unused words.

## Material flags used by the importer

| Bits | Current interpretation |
| --- | --- |
| `0-7` | Material/shader variant used to choose texture slot roles |
| `8-11` | Extend the variant on [environment surfaces](#environment-surface-slots) |
| `16` | Use `UV1` instead of `UV0`; on [environment surfaces](#environment-surface-slots), write full opacity instead |
| `17` | Disable specular response; on environment surfaces, also the environment map |
| `20` | Environment texture is present |

Environment surfaces use slot roles read from the game's shaders. For all
other materials, the roles below are inferred from known MGS4 material
variants, not taken from one compiled game shader.

### Base role sequence

Most variants begin with:

1. `diffuse`
2. `normal`, unless the variant disables normals
3. `specular`, unless flags or the variant disable specular
4. Variant-specific roles
5. `environment` when bit 20 is set and the variant permits it

Variant `0xA6` ignores this sequence and always uses `opacity`, `normal`, and
`environment`.

Normal is omitted for variants `0x30`, `0x31`, `0xA3`, `0xA5`, `0xA8`,
`0xE0`, and `0xE1`.

Specular is omitted when bit 17 is set or for variants `0x05`, `0xA5`,
`0xA8`, `0xAB`, `0xE0`, `0xE1`, and `0xF3`.

### Variant-specific roles

| Variant | Additional roles |
| --- | --- |
| `0x02` | `detail_normal` |
| `0x03` | `layer` |
| `0x05` | `layer` |
| `0x06` | `detail_normal`, `layer` |
| `0x0A` | `layer`, `detail_normal` |
| `0x0C` | `layer` |
| `0x10` | `environment` |
| `0x13` | `layer`, `unknown`, `unknown` |
| `0x14` | `environment`, `layer` |
| `0x21` | `detail_normal` |
| `0x24` | `detail_normal`, `layer` |
| `0x2A` | `incidence`, `layer`, `detail_normal` |
| `0x30` | `detail_normal` |
| `0x31` | `detail_normal` |
| `0x41` | `incidence`, `unknown` |
| `0x50` | `specular_gradient` |
| `0x51` | `specular_gradient` |
| `0x52` | `specular_gradient`, `environment` |
| `0x60` | `specular_gradient`, `environment` |
| `0x61` | `specular_gradient`, `environment` |
| `0xA0` | `unknown`, `unknown`, `unknown` |
| `0xA2` | `environment` |
| `0xA3` | `layer` |
| `0xA4` | `detail_normal`, `layer` |
| `0xA5` | `environment` |
| `0xAB` | `environment`, `specular_gradient` |
| `0xF0` | `specular_gradient`, `layer`, `layer_normal`, `incidence`, `unknown` |
| `0xF1` | `specular_gradient`, `incidence`, `unknown` |
| `0xF5` | `incidence`, `layer`, `detail_normal`, `detail_normal` |

### Environment surface slots

Materials with flag `0x00100000` and one of the variants below use slot roles
read from the game's shaders instead of the tables above. Here the variant is
`flags & 0xFFF`, and of the bits above it only `0x00010000` and `0x00020000`
may be set as well. Slots 0 and 1 are always `diffuse` and `normal`. Flag
`0x00020000` selects shaders without specular and environment map.

| Variant | Slots from 2 | Slots from 2 with `0x00020000` | Layer blend |
| --- | --- | --- | --- |
| `0x000`, `0x001`, `0x007` | `specular`, `environment` | None | None |
| `0x002` | `specular`, `detail_normal`, `environment` | `detail_normal` | None |
| `0x003` | `specular`, `layer`, `environment` | `layer` | Mix |
| `0x004` | `specular`, `layer`, `environment` | `layer` | Add |
| `0x005` | `specular`, `layer`, `environment` | `layer` | Multiply |
| `0x006` | `specular`, `light_map`, `environment` | `light_map` | None |
| `0x00A`, `0x101` | `specular`, `layer`, `environment`, `detail_normal` | `layer`, `detail_normal` | Mix |
| `0x00C`, `0x103` | `specular`, `layer`, `environment`, `detail_normal` | `layer`, `detail_normal` | Multiply |
| `0x00D` | `layer`, `layer_multiply`, `environment`, `specular` | `layer`, `layer_multiply` | Mix, then Multiply |
| `0x100` | `light_map`, `layer`, `environment` | `light_map`, `layer` | Mix |

The game's vertex shaders give each slot its own UV set, so slot 2 samples
`UV2`. The exceptions are environment maps, which are sampled by reflection,
slot 5 of variant `0x00D`, which uses `UV0`, and detail normals outside
variant `0x002`, which tile over `UV1`. Where a mesh lacks a UV set that its
material samples, the importer adds a copy of `UV0`.

The weight of a layer is `layer alpha * vertex alpha`:

```text
Mix:      color = mix(diffuse, layer, weight)
Add:      color = diffuse + layer * weight
Multiply: color = diffuse * mix(1, layer, weight)
```

The `layer_multiply` slot is multiplied in afterwards, weighted by its own
alpha alone. About 13,300 materials in the PC release have layers.

Layers also dim the specular map, except on variants `0x101` and `0x103`:

```text
specular = specular * (1 - weight)
specular = specular * mix(1, layer_multiply, alpha / 2)    0x00D only
```

Variants without layers scale their specular by vertex alpha, which the
importer does not reproduce.

A `light_map` texture holds baked light. RGB is its color, and alpha its
brightness on a logarithmic scale. The game adds it to the other light that
reaches the surface:

```text
light = light_map.rgb * 1.06 ^ (light_map.alpha * 255 - 128)
color = color + surface color * light
```

The surface color includes layers but not vertex color, which the game adds as
separate light. The importer connects the product to Emission Color, so baked
light shows without any lamp in the scene. In Cycles, these surfaces also cast
that light onto others. Set Emission Strength to zero to light a model from
scratch. The game's shaders apply no gamma to these textures, so the Images
are Non-Color.

Light maps occur on about 590 materials in seven models of the PC release:
`000B011D`, `001389FA`, `002DA753`, `00416BA4`, `00755FE0`, `008924A9`, and
`00C53F05`. Vertex color is almost black on most of them.

### Padding

The role list is padded with `unknown` or truncated to the material's declared
texture count. Unknown and advanced roles remain visible as labeled nodes
instead of being discarded.

Exact four-texture `0x00000050` materials whose first parameter is
`(3, 0, 0, 1)` use the observed slot order `secondary_color`, `normal`,
`diffuse`, `specular_gradient`. Slot 2 supplies Base Color while slot 0
remains available as an unconnected sRGB node. Across the model corpus this
signature occurs 15 times, covering six distinct texture sets.

This order is a stand-in, not the game's. The game's shader for flags
`0x00000050` reads the four slots as `diffuse`, `normal`, `specular`, and
`specular_gradient`, and uses the first component of parameter zero as the
specular exponent. The handprint and signature materials in `00B267E5` have an
almost black diffuse map and get their look from strong highlights, which the
importer does not reproduce, so it shows their specular map instead.

The claymore mine, `MGS4_MAT_000318EC` on `005E841B` and five other models, has
its full color in slot 0. It keeps the game's order.

Two-texture `0x00100060` materials are sky domes with slots `diffuse` and
`horizon`; see [Sky domes](#sky-domes).

Slot 4 of variants `0x60` and `0x61` is an environment map. TXN image records
mark environment images with mip flags `0x3`: no `diffuse` texture carries that
value, while all 135 five-texture `0x60` materials and all 245 five-texture
`0x61` materials carry it in slot 4. The other six `0x61` materials, with flags
`0x00100061` and four textures, are cloud domes with slots `diffuse`, `cloud`,
`cloud`, and `cloud_mask`; see [Cloud domes](#cloud-domes).

The three-texture `0x00100050` material on `00E1A168` (`shot_shell_cm`) uses
the ordinary `diffuse`, `normal`, `specular` order instead. Its diffuse
`00EEDCEF` is opaque DXT1 and contains the dark red and black shell colors;
that appearance is authored texture data, not a missing-texture fallback. Its
mesh has no alpha render-state bit and does not match the spatial vegetation
signature, so the material remains opaque.

## Principled material conversion

Every MDN material becomes a new Blender material named
`MGS4_MAT_<HASH>`.

### Diffuse

Parameter zero's RGB components become Base Color. Non-finite, effectively
zero, or invalid values fall back to `(0.8, 0.8, 0.8)`. Components are
clamped to Blender's zero-to-one range.

Object shaders `0x50`, `0x51`, `0x52`, `0x60`, and `0x61`, with or without flag
`0x00001000` and no other high flags, store control data there instead. The
game's shaders read its components as separate numbers. The first is the
specular exponent, usually from 1 to 512, so using the parameter as a color
would turn most of these materials red. All 1,734 of them use the neutral
fallback, which shows in Solid view and when textures are not imported.

Principled Alpha remains `1.0` unless an `opacity` texture role, a recognized
diffuse-alpha material, a variant-`0xA5` parameter, or vertex alpha supplies an
opacity link. The fourth legacy diffuse component is not a reliable opacity
value.

### Specular and roughness

The RGB luminance of parameter one is converted conservatively:

```text
specular_level = min(0.25, luminance * 0.12)
roughness = clamp(1.6 * (2 / (shininess + 2)) ^ 0.25, 0.45, 1.0)
```

Zero shininess produces roughness `1.0`. A no-specular material forces
Specular IOR Level to zero and roughness to one. Materials are always
non-metallic.

### Texture nodes

- Every resolved texture receives an Image Texture, UV Map, and Mapping node.
- MDN scale and offset values drive the Mapping node. Every model in the PC
  release stores the identity transform, so other values are untested.
- `cloud`, `diffuse`, `layer`, `layer_multiply`, `environment`, `horizon`,
  `opacity`, and `secondary_color` roles use sRGB Images. Normal, specular,
  incidence, gradient, light-map, mask, and unknown roles use Non-Color Images.
- Resolved Images use the Channel Packed alpha mode. Alpha often holds packed
  data instead of opacity, and with Blender's default Straight mode an
  unconnected Alpha output is multiplied into the color. That made opaque
  materials too dark, most visibly the eyes of character models.
- Blender Images are keyed by region, texture hash, dimensions, and
  `COLOR`/`DATA` interpretation. If one game texture hash is used in both
  classes, the importer deliberately creates separate Image datablocks so
  their Image-level color-space settings cannot overwrite one another.
- Diffuse color connects to Base Color in Conservative mode. Environment
  surfaces mix their layers over it first, as
  [described above](#environment-surface-slots). First Layer Preview
  substitutes the first `layer` texture instead.
- Two-texture materials with flags `0x00120000` use the diffuse image alpha as
  opacity when its source format carries a full alpha channel (`RGBA32`,
  `DXT3`, or `DXT5`). This covers bullet marks, grates, and similar transparent
  surfaces without treating their DXT1 counterparts as transparent. Materials
  used exclusively by mesh render-family `0x10` additionally require
  render-state bit `0x00001000` on at least one user mesh. Matching materials
  use dithered masks with transparency overlap enabled for grass and similar
  cards. Without that mesh state, the material is never blended and follows the
  environment cutout rule below. Materials that no family-`0x10` mesh uses are
  blended, with transparency overlap disabled.
- Single-texture materials with exact flags `0x00100010` use alpha-capable
  diffuse sources as blended opacity by default. This signature covers grime,
  drip, and smear decals such as `MGS4_MAT_001E4C5B`; DXT1 variants remain
  opaque. The importer separately recognizes dense spatial tree geometry within
  render-family `0x00`: a state-qualified material region with at least 512
  triangles and a smallest-to-largest axis-span ratio of at least 40% uses
  dithered opacity instead. Across all 393 materials with this signature, that
  rule selects only the six `s04a_tree_a[0-2]_loda[_t1]` variants. It restores
  the authored branch masks in diffuse atlases `00DDEC65` and `008D4334` while
  preserving blended decal behavior.
- Two-texture materials with exact flags `0x000000A5` use a shader-specific
  constant presentation when parameter 2 W lies strictly between zero and
  one. Parameter 2 W becomes blended opacity and parameter 3 W becomes
  Principled roughness. This covers environment-reflective glass such as
  `MGS4_MAT_00F31905` on `0033F269_Mesh_001`, where the white diffuse texture
  is intentionally opaque and the material parameters instead specify
  opacity `0.3999` and roughness `0.09998`. Corpus uses include glasses,
  visors, champagne glass, and vehicle windows. Parameter 2 W boundary values
  of zero and one remain unchanged because those occurrences represent
  distinct fully reflective or opaque presentations. Parameter 2 RGB tints
  the diffuse texture at every opacity: helicopter glass is green or
  blue-gray, while the opaque windows of truck `00F096F2` are black. The
  parameter meaning is inferred from its values across all uses. The
  environment node
  remains available but unconnected until its reflection mapping is known.
- Environment surfaces on meshes with render-state bit `0x00000010` are blended
  by diffuse alpha. This covers window and lantern glass, cracks, signs,
  plaster patches, snow, and grime. It also covers vehicle glass such as
  materials `004E2EE5` and `0048747B` in `00C3A92A`, whose flat-gray RGB is a
  base tint while alpha defines the window coverage. DXT1 sources add no
  opacity. Other meshes that share the material receive their own copy of it,
  which is never blended on render-family `0x10`. The rule for environment
  surfaces below lists their flags.
- Vertex alpha below one also fades blended environment surfaces, most often
  toward the edges of decals. It is connected even when the general **Vertex
  Color Alpha** option is off. An alpha-capable diffuse texture is multiplied
  by vertex alpha; DXT1 materials use vertex alpha alone.
- Vertex alpha never fades environment surfaces with flag `0x00010000`, such as
  the skylights on `0090CD19` and the control panel `00230750`. A table in the
  game's executable selects a shader by material flags. The `0x0010xxxx` and
  `0x0012xxxx` shaders write `diffuse alpha * vertex alpha` as opacity, while
  the `0x0011xxxx` and `0x0013xxxx` shaders always write one. There, vertex
  alpha only weights the [layers](#environment-surface-slots).
- Decals can be very faint. The sand on `0083FC48` averages 12% opacity. A few
  surfaces, such as `MGS4_MAT_00D04B41` on `00DA7E0C`, have zero vertex alpha
  everywhere and are invisible.
- Single-texture variant `0x30` and two-texture variant `0x31` materials with
  an alpha-capable source use the diffuse image alpha as a vegetation-card
  mask. They use Blender's dithered
  rendering with transparency overlap enabled so intersecting cards remain
  visible.
- Three-texture materials with exact flags `0x00100050` are also inferred as
  vegetation masks when they are used exclusively by render-family `0x80`,
  carry mesh render-state bit `0x00001000`, and their material geometry spans
  at least 10% of its largest dimension on every axis. This spatial-card
  signature selects plant clusters such as `0078B3B0` and `0078B3F0` while
  excluding thin planar effects with the same material flags. Alpha-capable
  diffuse sources use dithered masks with transparency overlap enabled.
- Environment surfaces use a dithered mask when the diffuse alpha runs the full
  range from transparent to opaque and at least one user mesh lacks
  render-state bit `0x00000010`. Here the test is `flags & 0xFFF00000` equal to
  `0x00100000` and a low byte of `0x00` to `0x07`, `0x0A`, or `0x0C`. This
  covers the railings of `00F56C0C`, the lattices of gas tank `00BE909E`,
  ladders, gates, chain-link fences, and shop signs. Many textures are atlases,
  so a material can be masked although its faces sample only opaque texels, as
  for `MGS4_MAT_00F9864C` on `s01a33a_Mesh_045`.
- The lowest alpha may be 0.01, or 0.05 on environment surfaces without flag
  `0x00010000`, whose shaders read alpha as opacity. The higher limit covers
  the frayed parasol cloth of `00F7877E`. The highest alpha must be at least
  0.89. The hedge `MGS4_MAT_00A874C0` on `009C9E56` stays solid: it is a closed
  box, and its UVs avoid the transparent strip of its texture.
- Some other cutouts sit on meshes that carry neither render-state bit
  `0x00001000` nor `0x00000010`. Variant `0x01` materials with three or four
  textures and three-texture `0x00100050` materials then use the same
  full-range test. This covers the branches of trees `00873CB3` and
  `00E5B2EE`, the wall pipes of `0085FF3C`, petals, nets, and barbed wire.
- Alpha that never reaches both ends, such as the gray alpha of texture
  `000991A3` on `0093E7B3`, is packed data and leaves the material opaque.
- Three-texture variant `0xA3` materials used exclusively by render-family
  `0x05` use alpha-capable diffuse sources as dithered hair or fur masks. The
  variant itself is the discriminator because verified hair can omit mesh
  render-state bit `0x00001000`, as on `00846B09_Mesh_011`. DXT1 sources
  remain opaque.
- Four-texture variant `0x03` materials use the same dithered hair-mask
  presentation only when they are exclusive to render-family `0x05` and at
  least one user mesh carries render-state bit `0x00001000`. This covers the
  low-range chest-hair alpha in `MGS4_MAT_009FDFB9` on
  `00846B09_Mesh_012` without changing the many opaque variant-`0x03`
  materials.
- Object shaders `0x01`, `0x02`, `0x03`, `0x04`, `0x06`, `0x10`, `0x13`,
  `0x32`, `0x41`, `0x50`, `0x51`, `0x52`, `0x60`, `0x61`, `0xA0`, `0xA3`, and
  `0xAB`, with or without flag `0x00001000` and no other high flags, take their
  diffuse-alpha mode from the mesh. Render-state bit `0x00000010` selects
  blending, with or without bit `0x00001000`; bit `0x00001000` alone selects a
  dithered mask. This covers the emblems of `humv_car_def_g` (`0091D1F0`), the
  brake discs of `bonn_bik_def` (`00126129`), the lace hem of `00D34AB6`, and
  fur cards on `cuy_def` (`00C136B7`). Except for the variant `0x01` cutouts
  above, meshes with neither bit stay opaque even when they share the material
  and overlap transparent texels, so a material used in several modes is
  imported as one Blender material per mode.
- Five-texture variant `0x60` covers glass, lamp lenses, gems, and blood or
  liquid overlays. In all 194 mesh uses, bit `0x00000010` is set exactly when
  the mesh samples transparent texels. Examples are the windows of `00403C1A`,
  the lamps of `00386203`, the beads and gems of `0039317E`, the puddle
  `00069E19`, and the blood on `00846B09_Mesh_009`.
- Hair cards using `0x03` or `0xA3` on family-`0x05` meshes stay masked to
  avoid sorting errors, including when an opaque mesh shares their material.
- Some models contain only such an overlay and look nearly invisible on their
  own, so import the base model as well. `00DD9C87` holds the residue on the
  blade of knife `00DDE1C5`. Variant `0x06` models from Act 4 hold snow, such
  as `00DAED2E` for rifle `00F925B3`, `006A0D75` for `00B0FC5C`, `0006B717`
  for `00173008`, and `000BF86B` for Snake model `00BA1C58`.
- Variant `0xA6` is a transparent coat with slots `opacity`, `normal`, and
  `environment`. Its opacity texture is read as sRGB; reading it as linear data
  makes dark coats, such as the clear badge plate on `00126129_Mesh_009`, look
  milky.
- Single-texture variants `0xE0` and `0xE1` use alpha-capable diffuse sources
  as blended effect opacity. The corpus has 609 material entries using these
  variants, with 266 unique textures: all 207 DXT5 sources contain nontrivial
  alpha, while the 59 DXT1 sources remain opaque. Variant `0xE1` also
  multiplies texture RGB by material parameter 0 RGB. Repeated reuse of
  identical masks with red, orange, green, and neutral parameters confirms this
  tint role. This restores the lights, glass, markings, and graded overlays on
  models such as `cwr_hel_def` (`00463172`).
- Opacity color connects to Alpha and enables blended rendering.
- Specular color is multiplied by the converted specular level before
  connecting to Specular IOR Level. The layers of
  [environment surfaces](#environment-surface-slots) then dim it.
- A packed normal reconstructs red from image alpha, preserves green, forces
  blue to one, and passes through a Normal Map node at strength `0.5`.
- Only the primary `normal` role is connected automatically. Detail,
  incidence, environment, gradient, and unknown nodes, and layers
  outside environment surfaces, remain available for inspection or manual node
  work.
- An outer frame identifies the complete material flags and shader variant.
  Nested slot frames identify role, slot, hash, and missing state.

### Sky domes

The six models with two-texture `0x00100060` materials are sky domes, such
as `003176FC` (`s00a10l`) and `00D47011` (`s30a00l`). Slot 0 is the sky seen
from below, projected through `UV0`. Slot 1 is a horizon panorama on `UV1`.
Vertex alpha is highest near the horizon and zero at the zenith, so the
importer uses it to mix from slot 0 to slot 1 before Base Color. It never
drives opacity, even with **Vertex Color Alpha** enabled.

The game's sky shader confirms this blend. It also shows that alpha in both
textures is a brightness exponent: color is multiplied by
`2 ^ (alpha * 7.285127)`, up to 156 times at the sun in `0046DD6F`.

Base Color keeps the plain texture color, and the brightness beyond it is
connected to Emission Color. Base Color values above one would make light gain
energy on every bounce inside the dome. Reduce the Principled BSDF's Emission
Strength to dim the effect, or set it to zero to remove it. `00D47011` stores
about four times the texture brightness across the whole sky and renders almost
entirely white at default exposure. Lower the scene exposure by about two
stops, or lower Emission Strength.

### Cloud domes

Six four-texture `0x00100061` materials on five models draw a sky with two
cloud layers: `0044FE47`, `00787051`, `007871D1`, and `003D04DA` from Act 4,
and `0065FE3A` (`s10a20l`), a sea of clouds seen from above. The importer
follows the matching pixel shader in the game's shader bundles:

```text
c     = sky * P4.x + P5.x
c     = mix(c, cloud1 * P4.y, mask.r * cloud1.alpha)
c     = mix(c, cloud2 * P4.z, mask.g * cloud2.alpha)
color = c * P0.rgb
```

`P0` to `P5` are the material parameters. The sky (slot 0) and mask (slot 3)
use `UV0`. Cloud slot 1 uses `UV1` offset by `P2.zw`, and cloud slot 2 uses
`UV2` offset by `P3.xy`. The clouds are imported as a still image; whether the
game animates these offsets is unknown. The shader reads no vertex colors, so
neither vertex color option affects these materials. Fog and the small
view-dependent cloud shift in one shader version are not reproduced.

### Missing textures

With **Highlight Missing Textures** enabled in the add-on preferences, an
unresolved texture gets an 8-by-8 magenta/dark checker Image. The expected
Image Texture, UV Map, and Mapping nodes remain in place, the warning is still
reported, and the Image and nodes carry missing-texture metadata. Color and
data roles receive appropriately configured checker datablocks.

Disable the preference to report the warning and omit the unresolved texture
node. The material's `mgs4_missing_texture_count` continues to record how many
declared slots could not be resolved.

### Vertex colors

When **Vertex Color RGB** is enabled, the `Color` corner attribute multiplies
the color that would otherwise reach Base Color, including blended layers and
tints. Cloud domes are the exception, as described above. The importer only
enables this connection when every mesh using that material has a valid color
layer with meaningful RGB values. Legacy character meshes that store uniform
zero in RGB but use alpha for separate data keep their diffuse texture
connected directly instead of being multiplied to black.

**Vertex Color Alpha** is independent and disabled by default. When enabled, it
drives Alpha, multiplying an existing opacity texture when present, and enables
blended rendering. The option does not affect sky and cloud domes. The fading
decals and glass described under [Texture nodes](#texture-nodes) do not need
it: their vertex alpha is always connected. RGB and alpha availability are
evaluated independently, so disabling or rejecting RGB does not discard valid
alpha.

## Texture lookup

The resolver scans both regions:

```text
<game>/common/textures/PC_TXN_UP
<game>/ww/textures/PC_TXN_UP
```

Each tree uses `txn_up.1.pak` and `txn_up.2.pak` as descriptor indexes and
`paks/TextureData.pak` for pixel payloads.

When the same hash exists in both regions, the model's preferred region wins;
otherwise the first available source is used.

The current stage is not considered. In 259 hash-and-region pairs, descriptors
for different stages give the same hash different dimensions. The first
descriptor in archive order is used, and in 58 of those pairs it is not the
largest version.

## TXN descriptor layout

TXN descriptors are big-endian.

- The 32-byte header identifies image and texture table counts and offsets.
- Each image record is 16 bytes and stores packed dimensions, format/mip
  flags, and payload start/end offsets.
- Each texture record is 48 bytes and maps a texture hash to an image-record
  reference.
- Every image has a 256-byte path slot after the tables.
- The payload size at slot offset `0xFC` is little-endian and must match the
  image record's declared range.

Blob paths are normalized before lookup in `TextureData.pak`.

## Supported pixel formats

| Format | ID | Cache output |
| --- | ---: | --- |
| 32-bit color | `0x03` | Uncompressed 32-bit TGA |
| DXT1 | `0x09` | DDS with generated header |
| DXT3 | `0x0A` | DDS with generated header |
| DXT5 | `0x0B` | DDS with generated header |

DDS mip count is inferred by summing expected mip sizes until the payload is
consumed. Compressed payload bytes are not recompressed.

## Cache behavior

Materialized files use:

```text
<cache>/<region>/<HASH>_<WIDTH>x<HEIGHT>_<FORMAT>.dds|tga
```

Existing non-empty files are reused. New files are written to a
process-specific temporary path and atomically replaced into the final
location. The cache folder is checked before an import creates any collections,
and an unwritable folder is reported as an error.

The cache root also contains `.mgs4-texture-sources-v1.json`, a versioned index
of TXN texture hashes and their `TextureData.pak` blob paths. It avoids
rescanning all TXN descriptors in each fresh Blender process. The index is
rebuilt automatically when the configured game root changes or an index/data
archive's size or modification time changes. The game archives remain
unchanged.

Loaded Blender Images use names shaped like:

```text
MGS4_<REGION>_<HASH>_<WIDTH>x<HEIGHT>_<COLOR|DATA>
```

Missing checker Images use
`MGS4_MISSING_<HASH>_<COLOR|DATA>`.

## Custom properties

Unsigned 32-bit hashes and flags retain their source bit pattern in Blender's
signed 32-bit integer representation. Use `value & 0xFFFFFFFF` when an
unsigned value is required.

| Owner | Property | Meaning |
| --- | --- | --- |
| Material | `mgs4_flags` | Complete MDN material flags |
| Material | `mgs4_name_hash` | Material name hash |
| Material | `mgs4_texture_count` | Declared active texture count |
| Material | `mgs4_layer_mode` | Conservative or first-layer presentation |
| Material | `mgs4_layer_blend` | `MIX`, `ADD`, `MULTIPLY`, or `NONE` for the first layer |
| Material | `mgs4_light_map` | A baked light map drives Emission Color |
| Material | `mgs4_vertex_color_available` | All users have meaningful vertex RGB |
| Material | `mgs4_vertex_alpha_available` | All users have meaningful vertex alpha |
| Material | `mgs4_inferred_detail_decal` | Decal or glass that vertex alpha fades out |
| Material | `mgs4_vertex_color_enabled` | Vertex RGB is connected |
| Material | `mgs4_vertex_alpha_enabled` | Vertex alpha is connected |
| Material | `mgs4_cloud_dome_blend` | Two cloud layers are mixed over the sky of a `0x00100061` cloud dome |
| Material | `mgs4_sky_brightness` | Sky-dome alpha adds brightness through Emission Color |
| Material | `mgs4_sky_horizon_blend` | Vertex alpha mixes the two textures of a `0x00100060` sky dome |
| Material | `mgs4_diffuse_alpha_enabled` | Recognized diffuse alpha is connected to opacity |
| Material | `mgs4_diffuse_alpha_mode` | `BLENDED`, `MASKED`, or `NONE` |
| Material | `mgs4_alpha_render_state` | At least one user mesh carries render-state bit `0x00001000` |
| Material | `mgs4_diffuse_alpha_suppressed` | Family-`0x10` diffuse alpha was kept opaque because the render-state bit is absent and no cutout was found |
| Material | `mgs4_inferred_tree_mask` | Exact variant-`0x10` dense spatial-tree signature matched |
| Material | `mgs4_inferred_variant_50_vegetation` | Exact variant-`0x50` spatial-card vegetation signature matched |
| Material | `mgs4_inferred_hair_mask` | Variant-`0xA3` or qualified variant-`0x03` character hair-mask signature matched |
| Material | `mgs4_inferred_cutout` | The material is masked because its diffuse alpha runs from transparent to opaque |
| Material | `mgs4_object_alpha_mode` | Alpha mode of the user meshes, for object shaders and environment surfaces: `NONE`, `MASKED`, or `BLENDED`. Environment cutouts report `NONE` here |
| Material | `mgs4_variant_50_color_presentation` | Exact variant-`0x50` slot-2 color presentation is active |
| Material | `mgs4_variant_a5_translucency` | Fractional variant-`0xA5` material-parameter opacity is active |
| Material | `mgs4_variant_a5_opacity` | Constant opacity read from variant-`0xA5` parameter 2 W |
| Material | `mgs4_variant_a5_roughness` | Principled roughness read from variant-`0xA5` parameter 3 W |
| Material | `mgs4_variant_a5_tint` | Variant-`0xA5` parameter-2 RGB tint is active; white tints are omitted |
| Material | `mgs4_variant_a5_tint_color` | RGB tint read from variant-`0xA5` parameter 2 |
| Material | `mgs4_variant_e1_tint` | Variant-`0xE1` parameter-0 RGB tint is active |
| Material | `mgs4_variant_e1_tint_color` | RGB tint read from variant-`0xE1` parameter 0 |
| Material | `mgs4_missing_texture_count` | Number of unresolved texture slots |
| Image | `mgs4_texture_hash` | Source texture hash |
| Image | `mgs4_region` | `common` or `ww`; absent on missing-texture checkers |
| Image | `mgs4_interpretation` | `COLOR` or `DATA` |
| Image | `mgs4_alpha_range` | Cached lowest and highest alpha, for the cutout test |
| Image | `mgs4_missing_texture` | Generated missing-texture checker |
| Image Texture node | `mgs4_texture_hash` | Referenced texture hash |
| Image Texture node | `mgs4_texture_flags` | MDN texture flags |
| Image Texture node | `mgs4_role` | Slot role |
| Image Texture node | `mgs4_interpretation` | `COLOR` or `DATA` |
| Image Texture node | `mgs4_missing_texture` | Texture could not be resolved |
| Image Texture node | `mgs4_layer_preview_source` | First Layer Preview connects this node to Base Color |
| Slot frame | `mgs4_slot` | Texture slot number |
| Slot frame | `mgs4_role`, `mgs4_texture_hash`, `mgs4_missing_texture` | Same as on the Image Texture node |
| Tint or opacity node | `mgs4_role` | `material_tint` or `opacity` |
| Tint or opacity node | `mgs4_parameter` | Source parameter, such as `parameter_2_rgb` |

## Game shader relationship

The PC game contains stage-oriented Shader Model 5 VFP bundles, but the
importer does not parse or execute those programs. These parts were read from
their disassembly during development:

- Slot roles, UV sets, and layer formulas of
  [environment surfaces](#environment-surface-slots).
- Which environment surfaces write opacity.
- Light-map brightness.
- Sky and cloud dome formulas.

Everything else is inferred from material data and texture content. A table in
the game's executable assigns shaders by material flags, but the final program
also depends on render pass, mesh layout, skinning, lighting, and runtime
state. The imported node graph is therefore a Blender approximation, not a
recreation of the game renderer.

## Current limits

- Unsupported texture formats raise an explicit error.
- Texture-role mappings are incomplete for unknown material variants.
- Environment surfaces with flag `0x00010000` are still blended on meshes with
  render-state bit `0x00000010`, although their shaders write full opacity. The
  vehicle glass of `00C3A92A` is one example.
- Layers are blended only on environment surfaces. Detail normals, environment
  maps, incidence, and gradients are not reconstructed automatically. First
  Layer Preview is a direct Base Color substitution, not blending.
- Cubemap or other runtime sampling behavior is not inferred from the image
  payload alone.
- Materials and converted textures are imported, not exported back to MDN or
  TXN.

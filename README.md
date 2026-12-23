# MGS4 Remastered Blender Importer

A Blender 5.2 extension for importing assets from the PC release of **METAL
GEAR SOLID 4**. It reads the installed game data directly with Python and does
not run the game executable, Solideye, or any other bundled executable.

## Showcase

### Character animation

![Solid Snake kneeling in an imported animation clip in Blender](docs/images/character-snake-animation.png)

The `sna_nosys_dmo` Solid Snake model with its armature and PC textures,
posed by clip 66 of the automatically matched `00715382.mtar` archive.
His hair is a separate model, `sna_item_hair_nosys_dmo` (`009984DE`), imported
and placed on the head bone by hand.

### Metal Gear

![Metal Gear REX in an imported animation clip in Blender](docs/images/metal-gear-rex.png)

Metal Gear REX (`006C6970`, from stage `s04a60l`), posed by the first of the
88 clips in its automatically matched `0001d518.mtar` archive.

### Level

![Street in the Red Zone stage area assembled in Blender](docs/images/level-s01a10l.png)

A street in the Red Zone (`s01a10l`), assembled from 68 model sources and 122
placed instances using the stage's GCX/GEOM layout.

### Prop

![Textured military truck imported into Blender](docs/images/prop-truck.png)

A military truck (`00F096F2`) from Ground Zero (`s01a00l`).

All four images were rendered in Blender 5.2 from assets imported directly by
the extension. Only lighting, cameras, and the studio backdrop were added.

## Features

- Reads PC `VPAK` archives and their chunked raw-LZ4 entries.
- Imports big- and little-endian `MDN` models.
- Imports static map geometry, rigid props, and skinned characters.
- Builds armatures with the MDN hierarchy and maps local skin palettes to the
  correct global bones.
- Converts the game's Y-up coordinates and millimeter-scale units to Blender's
  Z-up coordinates and meters.
- Resolves material texture hashes through the PC `PC_TXN_UP` index and
  `TextureData.pak`.
- Generates cached DDS/TGA files for DXT1, DXT3, DXT5, and ARGB32 textures,
  loading compressed DDS data directly through Blender 5.2. A persistent,
  archive-validated source index avoids rescanning every TXN descriptor when
  Blender starts.
- Uses Blender's bulk mesh/attribute APIs with Blender's bundled NumPy for
  accelerated geometry, UV, color, tangent, and material assignment.
- Builds Principled BSDF materials with diffuse, alpha, packed-normal, and
  conservative dielectric specular/shininess conversion. Opaque shaders do
  not route unused diffuse alpha into viewport dithering. Texture roles are
  grouped into labeled node frames, color and data interpretations use
  separate Blender Images, and optional checker images expose unresolved
  texture references. Opacity shaders and recognized diffuse-alpha decals use
  blended transparency, terrain-detail overlays combine texture and vertex
  alpha, and vegetation cards and dense tree-branch atlases use dithered masks
  with overlapping transparent layers preserved.
- Single-texture effect variants `0xE0` and `0xE1` use graded diffuse alpha;
  `0xE1` also multiplies texture color by its material-parameter tint.
- Source model groups flagged `0x0F` are retained in hidden collections as
  inactive scripted variants rather than displaying coincident meshes at once.
- Provides conservative or first-layer material presentation, vertex-color
  RGB multiplication, and separately opt-in vertex alpha.
- Imports `MTAR`/`MTCM` skeletal clips as Blender 5.2 layered Actions at 60 FPS.
- Reads stage GCX model-set and placement commands plus GEOM effect transforms.
- Resolves cross-stage model dependencies declared by each stage's `data.cnf`
  manifest instead of limiting map assembly to MDNs stored in the local cache.
- Provides a searchable archive browser for models, motion archives, complete
  stage areas, and multi-area mission groups.
- Maps Stage Area and Mission codes to their English retail names while
  retaining the original codes in labels and search results.
- Hides structurally validated lower model LODs from the asset browser by
  default and can import complete inferred LOD chains into separate
  collections.
- Resolves known asset hashes through Solideye's starter dictionary and supports
  searchable per-user names with JSON import and export.
- Includes read-only pure-Python DAR and QAR parsers based on the layouts
  documented by Solideye.

## Install

Blender 5.2 or newer is required. The integration tests pass on 5.2.2 and
5.3.0.

1. Download a ZIP from the
   [releases page](https://github.com/Tzeentchnet/MGS4_Blender/releases), or
   build one from source with `python .\build_extension.py`, which writes it to
   `dist/`. Version 1.3.0 and older lack the retail level names, the fixes
   for importing `s02a50l` and `s04a65l`, and corrected model placement. If
   1.6.0 is not on the releases page yet, build it from source.
2. In Blender, open **Edit > Preferences > Extensions**.
3. Use the menu in the upper-right and choose **Install from Disk**.
4. Select the ZIP and enable **MGS4 Remastered Importer**.

The extension defaults to:

```text
E:\SteamLibrary\steamapps\common\METAL GEAR SOLID 4
```

Change the path in the add-on preferences or the **MGS4** sidebar if needed.
Decoded textures and the derived texture source index are written only to the
configured Blender cache. The game installation is read-only.

## Use

### Installed-game assets

1. Open the **MGS4** tab in the 3D View sidebar.
2. Choose **Models**, **Animations**, **Stage Areas**, or **Missions**.
3. The selected asset type is indexed and listed automatically. Enter a stage
   code, retail level name, friendly asset name, virtual path fragment, or
   hexadecimal asset hash to refine the list. Stage Areas and Missions show
   their readable name together with the original code. The refresh button
   re-indexes the installed archives and reloads name dictionaries when
   needed.
4. Select a result and click **Import Selected MGS4 Asset**.

The bundled Solideye alias dictionary is loaded and validated automatically
when the extension is enabled, then applied to the initial asset catalog.
Resolved entries show the friendly identifier together with the original
hashed filename. A hash with multiple dictionary candidates displays every
candidate separated by `|` instead of silently choosing one.

To name an unresolved asset or override a bundled name:

1. Select the model or animation in the asset list.
2. Click **Set Name**, enter a friendly name, and confirm.
3. Use **Remove** to restore the bundled name or hashed filename.

Custom names take priority, apply to every occurrence of the same hash, and
are stored as `asset_names.json` under Blender's user configuration folder.
They do not modify the game installation. If that file is damaged, the panel
shows a warning and bundled names are used until it is repaired or removed; the
file is never overwritten in that state. **Import Names** merges another
exported JSON dictionary; enable **Overwrite Existing Names** in the file
browser when imported entries should replace current custom names. **Export
Names** writes only the user's custom entries, making additions easy to share.

### Duplicate model entries

The add-on preference **Hide Duplicate Entries** is enabled by default. For
Models, it retains the first catalog occurrence of each filename hash and
hides later stage-local copies from the asset list. The underlying catalog and
stage imports still retain every path-specific record. Disable the preference
to inspect or import a particular level's copy.

Bundled and custom names are attached to the filename hash rather than one
catalog path. When duplicate entries are visible, every occurrence therefore
shows and searches by the same alias.

### Inferred model LODs

The add-on preference **Hide Inferred LOD** is enabled by default. For Models,
it removes validated lower-detail variants from the asset list. Disable the
preference to inspect or import individual lower variants. **Hide Duplicate
Entries** is applied separately to the remaining model hashes.

Direct Model imports expose **Import Inferred LOD**, which is disabled by
default. Enabling it imports the complete validated chain from highest to
lowest detail, even if a lower member was selected while the browser filter
was disabled. Every model remains in its own root collection. The highest
detail collection stays visible and active; lower collections are disabled in
both the viewport and render. Stage Area, Mission, and loose MDN imports are
unchanged.

### Material presentation

Model, Stage Area, and Mission imports expose three presentation controls:

- **Layer Presentation > Conservative** connects the diffuse texture to Base
  Color. On stage surfaces such as terrain and walls, it first blends in the
  second texture by vertex alpha, with the game's own formula. Layers of other
  materials stay visible for inspection. This is the default.
- **Layer Presentation > First Layer Preview** connects the first layer
  texture to Base Color by itself.
- Exact four-texture variant-`0x50` materials with the verified
  `(3, 0, 0, 1)` control parameter present slot 2 as Base Color and retain
  slot 0 as an unconnected secondary-color node. This covers the handprint
  and signature surfaces in `00B267E5` without showing the control parameter
  as a red viewport material. The claymore mine shares the parameter but uses
  its ordinary diffuse texture in slot 0.
- Generic two-texture diffuse alpha on render-family `0x10` is never blended.
  Grass-card meshes with render-state bit `0x00001000` use dithered masks, and
  other surfaces follow the cutout rule below.
- Spatial render-family `0x80` card clusters using the verified three-texture
  variant-`0x50` signature also receive dithered diffuse-alpha masks. Thin
  planar effects with the same flags remain opaque.
- Dense spatial render-family `0x00` tree geometry using the one-texture
  `0x00100010` signature receives a dithered diffuse-alpha branch mask.
  Lower-density grime, drip, and smear geometry with the same material flags
  remains blended.
- Environment glass, signs, snow, plaster, and grime decals are blended when
  their mesh asks for it. Vertex alpha fades decals out toward their edges.
- Railings, lattices, fences, ladders, leaves, nets, and similar cutouts
  receive dithered masks when their diffuse alpha runs from fully transparent
  to fully opaque. Packed gray alpha leaves them opaque.
- Character hair and fur use dithered diffuse-alpha masks for verified
  family-`0x05` variant-`0xA3` materials and state-qualified variant-`0x03`
  materials.
- One-texture variants `0xE0` and `0xE1` use blended diffuse alpha whenever
  their source format carries alpha. Variant `0xE1` additionally applies
  material parameter 0 RGB as a color tint, restoring lights and effects such
  as those on `cwr_hel_def`.
- Object shaders without environment-layer flags follow each mesh's render
  state: opaque, masked, or blended. This covers vehicle emblems and windows,
  lamp lenses, motorcycle brake discs, visors, fur, and blood overlays. A
  material used in several modes is imported once per mode. Models that hold
  only a residue or snow overlay look nearly invisible without their base
  model.
- Sky domes with flags `0x00100060` mix their overhead sky and horizon
  panorama by vertex alpha, and emit the extra sun and sky brightness stored
  in texture alpha. Lower Emission Strength to dim it. Cloud domes with flags
  `0x00100061` layer two cloud textures over the sky with the game's own
  shader formula.
- Seven stage models, such as the warehouse `002DA753`, carry baked light
  maps. They are connected as emission, so lit areas show without any lamps.
  Set Emission Strength to zero to light them yourself.
- Two-texture variant-`0xA5` reflective materials use fractional material
  parameter 2 W as blended opacity and parameter 3 W as roughness. This
  restores translucent glasses, visors, and vehicle windows whose diffuse
  textures intentionally contain no alpha mask. Parameter 2 RGB tints the
  glass, including fully opaque windows.
- **Vertex Color RGB** multiplies Base Color by the mesh's `Color` attribute
  when every mesh using that material has compatible, meaningful RGB data.
  All-zero legacy RGB channels are ignored so they cannot black out resolved
  diffuse textures. It is enabled by default. **Vertex Color Alpha** is an
  independent opacity option and is disabled by default.

The same options are available for loose MDN imports. The add-on preference
**Highlight Missing Textures** creates magenta checker Images and keeps the
expected texture nodes visible when a referenced texture cannot be resolved.
Disable it to retain warning-and-skip behavior. Color roles and data roles use
separate Blender Image datablocks even when they reference the same game
texture hash, preventing one material from changing another material's color
space.

Installed-game Model imports enable **Import Animations** by default. For a
skinned MDN, the importer searches MTARs in the same virtual cache directory
and requires every motion bone to exist in the model skeleton. When that cache
has no compatible archive, it falls back to MTARs elsewhere in the same stage
chapter, and then to caches holding another copy of the same model. It imports
one best match, preferring an exact skeleton, then the
greatest bone coverage, and then the largest clip library. **Action Limit**
controls how many Actions are created from that archive; it defaults to 100,
and 0 imports every clip. The import message says how many clips the limit left
out. Disable **Import Animations** to import only the model.

For animation results, select the matching imported armature first. MTAR names
and model names are hashes; matching archives normally live in the same stage
cache. Human-readable clip names are not stored in MTAR, so imported Actions
use `ARCHIVE_CLIPINDEX_CLIPHASH`, retain the source fields as custom
properties, and define their own playback frame ranges. The importer skips
tracks whose hashed bone is not present.

Automatic animation matching applies only to direct installed-game Model
imports. Stage Areas, Missions, and loose MDN files do not import animations
automatically.

For stage areas, **Use GCX/GEOM Layout** imports the static model set and placed
models referenced by the stage scripts. The importer also resolves `data.cnf`
model dependencies, including assets reused from other stage archives.
**Auxiliary Cached Environment** adds conservative static local or
manifest-declared models whose geometry is already authored in world
coordinates next to the explicit stage. These inferred sources are kept in a
named `MGS4_Auxiliary_Environment` collection instead of mixing in local props,
characters, alternate skies, or whole-map exterior LODs. For example, this
restores S20A10L's manifest-only `00674471` detailed ship section from
S04A75L. GEOM-backed transforms and direct script positions are converted into
Blender collection instances. **Exterior / Cinematic Models** preserves large
rigged structure or vehicle shells, including manifest dependencies, in a
disabled `MGS4_Exterior_Environment` collection; enable that collection when
the exterior representation is needed, since it can overlap the detailed
playable model. The default bone limit of `32` includes rigged doors and map
props while excluding most characters; classified exteriors are retained
independently of that limit. Disable layout mode only when intentionally
inspecting every MDN cached under a stage path.

Mission results group every area sharing a mission code within one stage
chapter. For example, `common/stage/stage05/s20` imports both `s20a00l` and
`s20a10l` into named child collections.

### Loose files

Use **File > Import > Metal Gear Solid 4 Model (.mdn)** or **Metal Gear Solid 4
Motion Archive (.mtar)**. Loose MDNs still resolve remastered textures through
the configured game installation.

## Technical reference

Detailed format and Blender conversion notes are available in the
[technical asset reference](./docs/README.md):

- [Models and rigs (MDN)](./docs/models.md)
- [Materials and textures](./docs/materials-and-textures.md)
- [Animations (MTAR/MTCM)](./docs/animations.md)
- [Stage areas (GCX/GEOM/data.cnf)](./docs/stage-areas.md)
- [Missions](./docs/missions.md)
- [Archive containers (VPAK/DAR/QAR)](./docs/archive-containers.md)

## Format coverage and limits

- Stage import covers direct and `foreach` GCX model references, direct
  positions/directions, and transforms addressed through GEOM property
  effects, including those of streamed sections. A reference that cannot be found
  leaves the model at its origin, marked with `mgs4_unresolved_transform`.
- Auxiliary environment inference is deliberately conservative: local and
  `data.cnf`-declared candidates must be static, spatially authored away from
  the model origin, and contiguous with explicit stage geometry. Local runtime
  props still require a resolved GCX/GEOM transform before they can be
  assembled automatically.
- Large rigged exterior/cinematic representations are preserved separately and
  disabled in the viewport and render by default because their lower-detail
  surfaces can obscure the detailed stage.
- GEOM collision meshes, navmesh/routes, lights, particles, and gameplay logic
  are not converted to Blender scene data.
- MTAR import covers MTCM bone rotations and root translations. MTEX events and
  motion-point tracks are preserved in the source archive but are not converted
  to Blender markers. Absolute root positions are transformed from game space
  into the target root bone's local basis so the original floor height and
  horizontal root motion are preserved.
- MGS4 has many shader variants. The importer maps the known diffuse, normal,
  specular, opacity, layer, detail-normal, and environment slot ordering and
  keeps unconnected/unknown slots visible as labeled nodes.
- The default scale is `0.001`. Change it before import if a different scene
  unit convention is required.

## Development and validation

The tests read real assets from the default installation path. Set `MGS4_ROOT`
to use another location. Run all commands from the repository root.

Run the standalone parser tests:

```powershell
python -m unittest discover -s tests -v
```

Run the Blender integration smoke test. Without `--python-exit-code 1`,
Blender exits with code 0 even when an assertion fails:

```powershell
$blender = 'D:\Blender Foundation\Blender 5.2\blender.exe'
& $blender --background --factory-startup --python-exit-code 1 `
  --python .\tests\blender_smoke.py
```

Build the installable ZIP:

```powershell
python .\build_extension.py
```

Validate the ZIP, then test it as an installed extension. The test changes
add-on preferences and saves custom asset names, so point
`BLENDER_USER_RESOURCES` at a scratch profile first:

```powershell
$env:BLENDER_USER_RESOURCES = Join-Path $env:TEMP 'mgs4-blender-test'
$zip = '.\dist\mgs4_remastered_importer-1.6.0.zip'
& $blender --command extension validate $zip
& $blender --command extension install-file -r user_default -e $zip
& $blender --background --python-exit-code 1 `
  --python .\tests\blender_extension_smoke.py
Remove-Item Env:BLENDER_USER_RESOURCES
```

The integration tests read real assets from the configured installation but do
not modify it.

## References

Format research and behavior were cross-checked against:

- [Jayveer/Solideye](https://github.com/Jayveer/Solideye)
- [cipherxof/MGS4-MDN](https://github.com/cipherxof/MGS4-MDN)
- [Jayveer/MGS-MDN-Noesis](https://github.com/Jayveer/MGS-MDN-Noesis)
- [cipherxof/Haven](https://github.com/cipherxof/Haven)
- [LittleBitUA/GUNS-OF-THE-PATRIOTS-LOCALIZATION-TOOL](https://github.com/LittleBitUA/GUNS-OF-THE-PATRIOTS-LOCALIZATION-TOOL)

No binary game assets are included. The extension bundles Solideye's
identifier-only starter dictionary with attribution in
`THIRD_PARTY_NOTICES`.

from __future__ import annotations

from dataclasses import dataclass, field, replace
import math
from pathlib import Path
from typing import Iterable

import bpy
from mathutils import Euler, Matrix, Vector
import numpy as np

from .errors import MGS4Error
from .formats.common import hash_name, uint32_to_int32
from .formats.mdn import MdnMaterial, MdnModel
from .formats.mtar import MotionArchive, QuaternionKey
from .formats.texture import (
    FORMAT_DXT3,
    FORMAT_DXT5,
    FORMAT_RGBA32,
    TextureResolver,
    TextureSource,
)


LAYER_MODE_CONSERVATIVE = "CONSERVATIVE"
LAYER_MODE_PREVIEW = "LAYER_PREVIEW"
LAYER_MODES = frozenset({LAYER_MODE_CONSERVATIVE, LAYER_MODE_PREVIEW})
_ALPHA_CAPABLE_TEXTURE_FORMATS = frozenset(
    {FORMAT_RGBA32, FORMAT_DXT3, FORMAT_DXT5}
)
# The game's sky shader multiplies color by 2 ^ (alpha * 7.285127).
_SKY_BRIGHTNESS_BASE = 2.0**7.285127
# Light maps store brightness as 1.06 ^ (alpha * 255 - 128).
_LIGHT_MAP_BASE = 1.06
_DIFFUSE_ALPHA_BLENDED = "BLENDED"
_DIFFUSE_ALPHA_MASKED = "MASKED"
# Object shaders whose diffuse alpha follows the mesh render state, keyed by
# material flags without bit 0x1000, with their texture counts.
_OBJECT_ALPHA_TEXTURE_COUNTS = {
    0x01: (3, 4),
    0x02: (4,),
    0x03: (4,),
    0x04: (2, 3),
    0x06: (5,),
    0x10: (4,),
    0x13: (6,),
    0x32: (4,),
    0x41: (5,),
    0x50: (4,),
    0x51: (4,),
    0x52: (5,),
    0x60: (5,),
    0x61: (5,),
    0xA0: (4, 6),
    0xA3: (2, 3),
    0xAB: (4,),
}
_DETAIL_DECAL_SIGNATURES = frozenset(
    {
        (0x00120000, 2),
        (0x00120002, 3),
    }
)
# Flags without bit 0x1000, and texture counts, of materials whose alpha cuts
# out leaves, grates, and pipes on meshes that carry no alpha state.
_STATELESS_CUTOUT_SIGNATURES = frozenset(
    {
        (0x00000001, 3),
        (0x00000001, 4),
        (0x00100050, 3),
    }
)
# Variants of the environment shaders, which set flag 0x00100000, that build
# stage surfaces such as railings, gates, and lattices.
_ENVIRONMENT_SURFACE_SHADERS = frozenset(
    {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x0A, 0x0C}
)
# Texture slots of the environment shaders after diffuse and normal, keyed by
# flags & 0xFFF. The second entry is for materials with flag 0x00020000, whose
# shaders have no specular and no environment map.
_ENVIRONMENT_TEXTURE_ROLES = {
    0x000: (("specular", "environment"), ()),
    0x001: (("specular", "environment"), ()),
    0x002: (("specular", "detail_normal", "environment"), ("detail_normal",)),
    0x003: (("specular", "layer", "environment"), ("layer",)),
    0x004: (("specular", "layer", "environment"), ("layer",)),
    0x005: (("specular", "layer", "environment"), ("layer",)),
    0x006: (("specular", "light_map", "environment"), ("light_map",)),
    0x007: (("specular", "environment"), ()),
    0x00A: (
        ("specular", "layer", "environment", "detail_normal"),
        ("layer", "detail_normal"),
    ),
    0x00C: (
        ("specular", "layer", "environment", "detail_normal"),
        ("layer", "detail_normal"),
    ),
    0x00D: (
        ("layer", "layer_multiply", "environment", "specular"),
        ("layer", "layer_multiply"),
    ),
    # The first shader also uses the light map's color as its specular map.
    0x100: (("light_map", "layer", "environment"), ("light_map", "layer")),
    0x101: (
        ("specular", "layer", "environment", "detail_normal"),
        ("layer", "detail_normal"),
    ),
    0x103: (
        ("specular", "layer", "environment", "detail_normal"),
        ("layer", "detail_normal"),
    ),
}
# How those shaders put the layer over the diffuse color. The weight is layer
# alpha times vertex alpha, and Blender's Mix modes use the same formulas. The
# second entry tells whether the layer also hides the specular below it.
_ENVIRONMENT_LAYER_BLENDS = {
    0x003: ("MIX", True),
    0x004: ("ADD", True),
    0x005: ("MULTIPLY", True),
    0x00A: ("MIX", True),
    0x00C: ("MULTIPLY", True),
    0x00D: ("MIX", True),
    0x100: ("MIX", True),
    0x101: ("MIX", False),
    0x103: ("MULTIPLY", False),
}
_TREE_MASK_MIN_AXIS_RATIO = 0.4
_TREE_MASK_MIN_TRIANGLES = 512
_VARIANT_50_VEGETATION_MIN_AXIS_RATIO = 0.1
# The claymore mine's material, whose diffuse slot already holds its full color.
_CLAYMORE_MATERIAL_HASH = 0x000318EC
# Object shaders, keyed by flags without bit 0x1000, that read the first
# parameter as separate numbers, such as the specular exponent.
_CONTROL_PARAMETER_0_SHADERS = frozenset({0x50, 0x51, 0x52, 0x60, 0x61})


@dataclass(frozen=True, slots=True)
class MaterialImportOptions:
    layer_mode: str = LAYER_MODE_CONSERVATIVE
    highlight_missing_textures: bool = True
    use_vertex_color: bool = True
    use_vertex_alpha: bool = False

    def __post_init__(self) -> None:
        if self.layer_mode not in LAYER_MODES:
            raise ValueError(f"Unknown MGS4 layer mode: {self.layer_mode}")


@dataclass(frozen=True, slots=True)
class ModelImportResult:
    collection: bpy.types.Collection
    armature: bpy.types.Object | None
    objects: tuple[bpy.types.Object, ...]
    warnings: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class MotionImportResult:
    actions: tuple[bpy.types.Action, ...]
    skipped_clips: int
    missing_bones: tuple[str, ...]
    # Clips in the source archive that were never decoded, such as those
    # beyond the Action Limit.
    omitted_clips: int = 0


@dataclass(slots=True)
class _MaterialTextureOutputs:
    base_color: bpy.types.NodeSocket | None = None
    horizon_color: bpy.types.NodeSocket | None = None
    cloud_nodes: list[bpy.types.Node] = field(default_factory=list)
    cloud_mask: bpy.types.NodeSocket | None = None
    layer_nodes: list[bpy.types.Node] = field(default_factory=list)
    light_map: bpy.types.Node | None = None
    opacity: bpy.types.NodeSocket | None = None
    diffuse_alpha: bool = False
    diffuse_alpha_mode: str | None = None
    inferred_cutout: bool = False
    missing_count: int = 0


@dataclass(frozen=True, slots=True)
class _MaterialVertexColorSupport:
    rgb: bool
    alpha: bool
    alpha_fade: bool
    # All users have vertex colors, and some alpha is below one.
    alpha_partial: bool = False


def _game_vector(
    value: tuple[float, float, float] | tuple[float, float, float, float],
    scale: float = 1.0,
) -> tuple[float, float, float]:
    return value[0] * scale, -value[2] * scale, value[1] * scale


def _game_vectors(
    values: Iterable[tuple[float, ...]],
    scale: float = 1.0,
) -> np.ndarray:
    source = np.asarray(values, dtype=np.float32)
    if source.size == 0:
        return np.empty((0, 3), dtype=np.float32)
    if source.ndim != 2 or source.shape[1] < 3:
        raise ValueError("MGS4 vectors must have at least three components")
    converted = np.empty((source.shape[0], 3), dtype=np.float32)
    converted[:, 0] = source[:, 0] * scale
    converted[:, 1] = -source[:, 2] * scale
    converted[:, 2] = source[:, 1] * scale
    return converted


def game_transform_matrix(
    position: tuple[float, float, float] | None,
    rotation: tuple[float, float, float] | None,
    scale: float = 0.001,
) -> Matrix:
    translation = Matrix.Translation(
        Vector(_game_vector(position, scale)) if position is not None else Vector()
    )
    if rotation is None:
        return translation
    conversion = Matrix(
        (
            (1.0, 0.0, 0.0),
            (0.0, 0.0, -1.0),
            (0.0, 1.0, 0.0),
        )
    )
    game_rotation = Euler(rotation, "XYZ").to_matrix()
    blender_rotation = conversion @ game_rotation @ conversion.transposed()
    return translation @ blender_rotation.to_4x4()


def _safe_diffuse_color(
    value: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    if not all(math.isfinite(component) for component in value):
        return 0.8, 0.8, 0.8, 1.0
    if max(abs(component) for component in value) < 1e-8:
        return 0.8, 0.8, 0.8, 1.0
    return (
        max(0.0, min(1.0, value[0])),
        max(0.0, min(1.0, value[1])),
        max(0.0, min(1.0, value[2])),
        1.0,
    )


def _legacy_specular(
    value: tuple[float, float, float, float],
) -> tuple[float, float]:
    if not all(math.isfinite(component) for component in value):
        return 0.25, 0.5
    red, green, blue = (
        max(0.0, min(1.0, component)) for component in value[:3]
    )
    luminance = red * 0.2126 + green * 0.7152 + blue * 0.0722
    specular_level = min(0.25, luminance * 0.12)
    shininess = max(0.0, value[3])
    # Principled exposes perceptual roughness, whose square is the GGX alpha.
    roughness = 1.6 * (
        (2.0 / (shininess + 2.0)) ** 0.25
        if shininess > 0.0
        else 1.0
    )
    return specular_level, max(0.45, min(1.0, roughness))


def _set_transparent(material: bpy.types.Material) -> None:
    if hasattr(material, "surface_render_method"):
        material.surface_render_method = "BLENDED"
        if hasattr(material, "use_transparency_overlap"):
            material.use_transparency_overlap = False
    elif hasattr(material, "blend_method"):
        material.blend_method = "BLEND"


def _set_masked(material: bpy.types.Material) -> None:
    if hasattr(material, "surface_render_method"):
        material.surface_render_method = "DITHERED"
        if hasattr(material, "use_transparency_overlap"):
            material.use_transparency_overlap = True
    elif hasattr(material, "blend_method"):
        material.blend_method = "CLIP"
        if hasattr(material, "alpha_threshold"):
            material.alpha_threshold = 0.5


def _environment_texture_roles(
    material: MdnMaterial,
) -> tuple[str, ...] | None:
    """Return the slot roles of a known environment shader."""
    roles = _ENVIRONMENT_TEXTURE_ROLES.get(material.flags & 0xFFF)
    if roles is None or material.flags & 0xFFFC0000 != 0x00100000:
        return None
    no_specular = bool(material.flags & 0x00020000)
    return ("diffuse", "normal", *roles[no_specular])


def _texture_uv_indices(
    material: MdnMaterial,
    roles: tuple[str, ...],
) -> tuple[int, ...]:
    """Return the UV set that each texture slot samples.

    The game's environment shaders give each slot its own UV set. They sample
    environment maps by reflection and tile most detail normals over UV1.
    """
    if _environment_texture_roles(material) is None:
        use_uv_1 = bool((material.flags >> 16) & 1)
        return tuple(int(use_uv_1 or role == "horizon") for role in roles)
    return tuple(
        1
        if role == "detail_normal" and material.flags & 0xFFF != 0x002
        else slot
        if slot < 4 and role != "environment"
        else 0
        for slot, role in enumerate(roles)
    )


def _texture_roles(material: MdnMaterial) -> tuple[str, ...]:
    if _uses_variant_50_color_presentation(material):
        return (
            "secondary_color",
            "normal",
            "diffuse",
            "specular_gradient",
        )
    if _uses_sky_dome_presentation(material):
        return ("diffuse", "horizon")
    if _uses_cloud_dome_presentation(material):
        return ("diffuse", "cloud", "cloud", "cloud_mask")
    environment_roles = _environment_texture_roles(material)
    if environment_roles is not None:
        padding = ("unknown",) * material.texture_count
        return (*environment_roles, *padding)[: material.texture_count]
    shader = material.flags & 0xFF
    no_specular = bool((material.flags >> 17) & 1)
    has_environment = bool((material.flags >> 20) & 1)
    no_normal = shader in {0x30, 0x31, 0xA3, 0xA5, 0xA8, 0xE0, 0xE1}
    no_specular = no_specular or shader in {
        0x05,
        0xA5,
        0xA8,
        0xAB,
        0xE0,
        0xE1,
        0xF3,
    }
    roles: list[str] = []

    if shader == 0xA6:
        roles.extend(("opacity", "normal", "environment"))
    else:
        roles.append("diffuse")
        if not no_normal:
            roles.append("normal")
        if not no_specular:
            roles.append("specular")

        extra_roles: dict[int, tuple[str, ...]] = {
        0x02: ("detail_normal",),
        0x03: ("layer",),
        0x05: ("layer",),
        0x06: ("detail_normal", "layer"),
        0x0A: ("layer", "detail_normal"),
        0x0C: ("layer",),
        0x10: ("environment",),
        0x13: ("layer", "unknown", "unknown"),
        0x14: ("environment", "layer"),
        0x21: ("detail_normal",),
        0x24: ("detail_normal", "layer"),
        0x2A: ("incidence", "layer", "detail_normal"),
        0x30: ("detail_normal",),
        0x31: ("detail_normal",),
        0x41: ("incidence", "unknown"),
        0x50: ("specular_gradient",),
        0x51: ("specular_gradient",),
        0x52: ("specular_gradient", "environment"),
        0x60: ("specular_gradient", "environment"),
        0x61: ("specular_gradient", "environment"),
        0xA0: ("unknown", "unknown", "unknown"),
        0xA2: ("environment",),
        0xA3: ("layer",),
        0xA4: ("detail_normal", "layer"),
        0xA5: ("environment",),
        0xAB: ("environment", "specular_gradient"),
        0xF0: (
            "specular_gradient",
            "layer",
            "layer_normal",
            "incidence",
            "unknown",
        ),
        0xF1: ("specular_gradient", "incidence", "unknown"),
        0xF5: ("incidence", "layer", "detail_normal", "detail_normal"),
        }
        roles.extend(extra_roles.get(shader, ()))
        if has_environment and shader not in {0x30, 0x31}:
            roles.append("environment")

    while len(roles) < material.texture_count:
        roles.append("unknown")
    return tuple(roles[: material.texture_count])


def _uses_variant_50_color_presentation(material: MdnMaterial) -> bool:
    """Match materials that show their specular map as Base Color.

    The game's shader reads slot 0 as diffuse and slot 2 as specular. These
    materials have an almost black diffuse map and get their look from strong
    highlights, which Blender would not show.
    """
    return (
        material.flags == 0x00000050
        and material.texture_count == 4
        and material.name_hash != _CLAYMORE_MATERIAL_HASH
        and bool(material.parameters)
        and all(
            abs(component - expected) < 1e-6
            for component, expected in zip(
                material.parameters[0],
                (3.0, 0.0, 0.0, 1.0),
            )
        )
    )


def _variant_a5_translucency(
    material: MdnMaterial,
) -> tuple[float, float] | None:
    if (
        material.flags != 0x000000A5
        or material.texture_count != 2
        or len(material.parameters) < 4
    ):
        return None
    opacity = material.parameters[2][3]
    roughness = material.parameters[3][3]
    if (
        not math.isfinite(opacity)
        or not math.isfinite(roughness)
        or not 0.0 < opacity < 1.0
    ):
        return None
    return opacity, max(0.0, min(1.0, roughness))


def _variant_a5_tint(
    material: MdnMaterial,
) -> tuple[float, float, float] | None:
    if (
        material.flags != 0x000000A5
        or material.texture_count != 2
        or len(material.parameters) < 3
    ):
        return None
    color = material.parameters[2][:3]
    if not all(math.isfinite(component) for component in color):
        return None
    tint = tuple(max(0.0, min(1.0, component)) for component in color)
    return None if tint == (1.0, 1.0, 1.0) else tint


def _variant_e1_tint(
    material: MdnMaterial,
) -> tuple[float, float, float] | None:
    if (
        material.flags & 0xFF != 0xE1
        or material.texture_count != 1
        or not material.parameters
    ):
        return None
    color = material.parameters[0][:3]
    if not all(math.isfinite(component) for component in color):
        return None
    return tuple(max(0.0, min(1.0, component)) for component in color)


def _uses_diffuse_alpha(
    material: MdnMaterial,
    texture_source: TextureSource,
    *,
    detail_decal: bool = False,
) -> bool:
    return (
        _diffuse_alpha_mode(
            material,
            texture_source,
            detail_decal=detail_decal,
        )
        is not None
    )


def _uses_sky_dome_presentation(material: MdnMaterial) -> bool:
    return material.flags == 0x00100060 and material.texture_count == 2


def _uses_cloud_dome_presentation(material: MdnMaterial) -> bool:
    return (
        material.flags == 0x00100061
        and material.texture_count == 4
        and len(material.parameters) >= 6
        and all(
            math.isfinite(component)
            for parameter in material.parameters[:6]
            for component in parameter
        )
    )


def _uses_control_parameter_0(material: MdnMaterial) -> bool:
    """Match materials whose first parameter is control data, not a color."""
    return material.flags & ~0x00001000 in _CONTROL_PARAMETER_0_SHADERS


def _diffuse_alpha_mode(
    material: MdnMaterial,
    texture_source: TextureSource,
    *,
    masked: bool = False,
    suppress_generic: bool = False,
    detail_decal: bool = False,
    inferred_tree_mask: bool = False,
    variant_50_vegetation: bool = False,
    inferred_hair_mask: bool = False,
    object_alpha_mode: str | None = None,
) -> str | None:
    if texture_source.format not in _ALPHA_CAPABLE_TEXTURE_FORMATS:
        return None
    shader = material.flags & 0xFF
    no_specular = bool((material.flags >> 17) & 1)
    has_environment = bool((material.flags >> 20) & 1)
    if (shader, material.texture_count) in {(0x30, 1), (0x31, 2)}:
        return _DIFFUSE_ALPHA_MASKED
    if object_alpha_mode is not None:
        return object_alpha_mode
    if inferred_tree_mask or variant_50_vegetation or inferred_hair_mask:
        return _DIFFUSE_ALPHA_MASKED
    if shader in {0xE0, 0xE1} and material.texture_count == 1:
        return _DIFFUSE_ALPHA_BLENDED
    if material.flags == 0x00100010 and material.texture_count == 1:
        return _DIFFUSE_ALPHA_BLENDED
    if (
        masked
        and material.flags == 0x00110000
        and material.texture_count == 4
    ):
        return _DIFFUSE_ALPHA_BLENDED
    if (
        detail_decal
        and shader == 0x02
        and no_specular
        and has_environment
        and material.texture_count == 3
    ):
        return _DIFFUSE_ALPHA_BLENDED
    if (
        shader == 0x00
        and no_specular
        and has_environment
        and material.texture_count == 2
        and not suppress_generic
    ):
        return (
            _DIFFUSE_ALPHA_MASKED
            if masked
            else _DIFFUSE_ALPHA_BLENDED
        )
    return None


_COLOR_TEXTURE_ROLES = frozenset(
    {
        "cloud",
        "diffuse",
        "environment",
        "horizon",
        "layer",
        "layer_multiply",
        "opacity",
        "secondary_color",
    }
)


def _texture_interpretation(role: str) -> str:
    return "COLOR" if role in _COLOR_TEXTURE_ROLES else "DATA"


def _configure_image_color_space(image: bpy.types.Image, role: str) -> None:
    image.colorspace_settings.name = (
        "sRGB" if role in _COLOR_TEXTURE_ROLES else "Non-Color"
    )


def _load_texture_image(
    image_path: Path,
    source: TextureSource,
    texture_hash: int,
    role: str,
) -> bpy.types.Image:
    interpretation = _texture_interpretation(role)
    image_name = (
        f"MGS4_{source.region.upper()}_{texture_hash:08X}_"
        f"{source.width}x{source.height}_{interpretation}"
    )
    image = bpy.data.images.get(image_name)
    if image is None:
        image = bpy.data.images.load(str(image_path), check_existing=False)
        image.name = image_name
    # Alpha often holds packed data. Straight alpha would make Blender multiply
    # it into the color of materials that leave the Alpha output unconnected.
    image.alpha_mode = "CHANNEL_PACKED"
    _configure_image_color_space(image, role)
    image["mgs4_texture_hash"] = uint32_to_int32(texture_hash)
    image["mgs4_region"] = source.region
    image["mgs4_interpretation"] = interpretation
    return image


def _has_full_alpha_range(
    material: MdnMaterial,
    image: bpy.types.Image,
) -> bool:
    """Tell cutouts from packed gray alpha, which never reaches both ends."""
    alpha_range = image.get("mgs4_alpha_range")
    if alpha_range is None:
        alpha_range = (1.0, 1.0)
        if image.channels == 4 and image.size[0] and image.size[1]:
            pixels = np.empty(len(image.pixels), dtype=np.float32)
            image.pixels.foreach_get(pixels)
            alpha = pixels[3::4]
            alpha_range = (float(alpha.min()), float(alpha.max()))
        image["mgs4_alpha_range"] = alpha_range
    # Environment shaders without flag 0x00010000 read alpha as opacity, so
    # nearly transparent texels are enough there. The limit stays below the
    # hedge of 009C9E56 (0.098), a solid box that samples no such texels.
    reads_alpha = (
        _is_environment_surface(material) and not material.flags & 0x00010000
    )
    return (
        alpha_range[0] <= (0.05 if reads_alpha else 0.01)
        and alpha_range[1] >= 0.89
    )


def _missing_texture_image(
    texture_hash: int,
    role: str,
) -> bpy.types.Image:
    interpretation = _texture_interpretation(role)
    image_name = f"MGS4_MISSING_{texture_hash:08X}_{interpretation}"
    image = bpy.data.images.get(image_name)
    if image is None:
        image = bpy.data.images.new(
            image_name,
            width=8,
            height=8,
            alpha=True,
        )
        pixels = []
        for y in range(8):
            for x in range(8):
                pixels.extend(
                    (1.0, 0.0, 1.0, 1.0)
                    if ((x // 2) + (y // 2)) % 2 == 0
                    else (0.03, 0.0, 0.03, 1.0)
                )
        image.pixels[:] = pixels
        image.update()
    _configure_image_color_space(image, role)
    image["mgs4_missing_texture"] = True
    image["mgs4_texture_hash"] = uint32_to_int32(texture_hash)
    image["mgs4_interpretation"] = interpretation
    return image


def _new_texture_slot_frame(
    nodes,
    parent,
    *,
    slot: int,
    role: str,
    texture_hash: int,
    missing: bool,
):
    frame = nodes.new("NodeFrame")
    frame.name = f"MGS4_Slot_{slot:02d}_{role}"
    frame.label = (
        f"Slot {slot}: {role.replace('_', ' ').title()} "
        f"{texture_hash:08X}"
        + (" (Missing)" if missing else "")
    )
    frame.parent = parent
    frame.location = (0.0, -slot * 260.0)
    frame.use_custom_color = True
    if missing:
        frame.color = (0.55, 0.04, 0.08)
    elif role in _COLOR_TEXTURE_ROLES:
        frame.color = (0.12, 0.28, 0.48)
    else:
        frame.color = (0.28, 0.16, 0.42)
    frame["mgs4_slot"] = slot
    frame["mgs4_role"] = role
    frame["mgs4_texture_hash"] = uint32_to_int32(texture_hash)
    frame["mgs4_missing_texture"] = missing
    return frame


def _new_texture_nodes(
    material: bpy.types.Material,
    model: MdnModel,
    source_material: MdnMaterial,
    resolver: TextureResolver,
    preferred_region: str,
    specular_level: float,
    warnings: list[str],
    options: MaterialImportOptions,
    masked_diffuse_alpha: bool,
    suppressed_diffuse_alpha: bool,
    inferred_detail_decal: bool,
    inferred_tree_mask: bool,
    inferred_variant_50_vegetation: bool,
    inferred_hair_mask: bool,
    object_alpha_mode: str | None,
    cutout_candidate: bool,
    solid_surface: bool,
) -> _MaterialTextureOutputs:
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    principled = next(
        node for node in nodes if node.bl_idname == "ShaderNodeBsdfPrincipled"
    )
    roles = _texture_roles(source_material)
    uv_indices = _texture_uv_indices(source_material, roles)
    outputs = _MaterialTextureOutputs()
    layer_preview_selected = False
    texture_frame = nodes.new("NodeFrame")
    texture_frame.name = f"MGS4_Texture_Roles_{source_material.name_hash:08X}"
    texture_frame.label = (
        f"MGS4 Texture Roles | Shader 0x{source_material.flags & 0xFF:02X} "
        f"| Flags 0x{source_material.flags:08X}"
    )
    texture_frame.location = (-1050.0, 420.0)
    texture_frame.use_custom_color = True
    texture_frame.color = (0.08, 0.12, 0.18)

    for slot, role in enumerate(roles):
        texture_index = source_material.texture_indices[slot]
        if texture_index == 0xFFFFFFFF or texture_index >= len(model.textures):
            warnings.append(
                f"Material {source_material.name_hash:08X} has invalid "
                f"texture index {texture_index}"
            )
            continue
        texture = model.textures[texture_index]
        missing = False
        try:
            image_path, texture_source = resolver.materialize(
                texture.name_hash, preferred_region
            )
            image = _load_texture_image(
                image_path,
                texture_source,
                texture.name_hash,
                role,
            )
        except MGS4Error as exc:
            warnings.append(str(exc))
            outputs.missing_count += 1
            if not options.highlight_missing_textures:
                continue
            image = _missing_texture_image(texture.name_hash, role)
            missing = True

        slot_frame = _new_texture_slot_frame(
            nodes,
            texture_frame,
            slot=slot,
            role=role,
            texture_hash=texture.name_hash,
            missing=missing,
        )

        image_node = nodes.new("ShaderNodeTexImage")
        image_node.name = f"{role}_{texture.name_hash:08X}"
        image_node.label = f"{role.replace('_', ' ').title()} {texture.name_hash:08X}"
        image_node.image = image
        image_node.parent = slot_frame
        image_node.location = (400.0, 0.0)
        image_node["mgs4_texture_hash"] = uint32_to_int32(texture.name_hash)
        image_node["mgs4_texture_flags"] = uint32_to_int32(texture.flags)
        image_node["mgs4_role"] = role
        image_node["mgs4_interpretation"] = _texture_interpretation(role)
        image_node["mgs4_missing_texture"] = missing

        uv_node = nodes.new("ShaderNodeUVMap")
        uv_node.uv_map = f"UV{uv_indices[slot]}"
        uv_node.parent = slot_frame
        uv_node.location = (0.0, 0.0)
        mapping = nodes.new("ShaderNodeMapping")
        mapping.parent = slot_frame
        mapping.location = (200.0, 0.0)
        mapping.inputs["Scale"].default_value[0] = texture.scale_u
        mapping.inputs["Scale"].default_value[1] = texture.scale_v
        mapping.inputs["Location"].default_value[0] = texture.offset_u
        mapping.inputs["Location"].default_value[1] = texture.offset_v
        if role == "cloud":
            # Slots 1 and 2 use UV1 and UV2, offset by parameters 2 ZW and
            # 3 XY. V offsets change sign because imported V is flipped.
            uv_node.uv_map = f"UV{slot}"
            offset_u, offset_v = (
                source_material.parameters[2][2:4]
                if slot == 1
                else source_material.parameters[3][0:2]
            )
            mapping.inputs["Location"].default_value[0] += offset_u
            mapping.inputs["Location"].default_value[1] -= offset_v
        links.new(uv_node.outputs["UV"], mapping.inputs["Vector"])
        links.new(mapping.outputs["Vector"], image_node.inputs["Vector"])

        if role == "diffuse":
            if outputs.base_color is None:
                outputs.base_color = image_node.outputs["Color"]
            diffuse_alpha_mode = (
                None
                if missing
                else _diffuse_alpha_mode(
                    source_material,
                    texture_source,
                    masked=masked_diffuse_alpha,
                    suppress_generic=suppressed_diffuse_alpha,
                    detail_decal=inferred_detail_decal,
                    inferred_tree_mask=inferred_tree_mask,
                    variant_50_vegetation=inferred_variant_50_vegetation,
                    inferred_hair_mask=inferred_hair_mask,
                    object_alpha_mode=object_alpha_mode,
                )
            )
            if solid_surface and diffuse_alpha_mode == _DIFFUSE_ALPHA_BLENDED:
                diffuse_alpha_mode = None
            if (
                diffuse_alpha_mode is None
                and cutout_candidate
                and not missing
                and texture_source.format in _ALPHA_CAPABLE_TEXTURE_FORMATS
                and _has_full_alpha_range(source_material, image)
            ):
                diffuse_alpha_mode = _DIFFUSE_ALPHA_MASKED
                outputs.inferred_cutout = True
            if outputs.opacity is None and diffuse_alpha_mode is not None:
                outputs.opacity = image_node.outputs["Alpha"]
                outputs.diffuse_alpha = True
                outputs.diffuse_alpha_mode = diffuse_alpha_mode
        elif role == "horizon":
            if not missing:
                outputs.horizon_color = image_node.outputs["Color"]
        elif role == "cloud":
            if not missing:
                outputs.cloud_nodes.append(image_node)
        elif role == "cloud_mask":
            if not missing:
                outputs.cloud_mask = image_node.outputs["Color"]
        elif (
            role == "layer"
            and options.layer_mode == LAYER_MODE_PREVIEW
            and not layer_preview_selected
        ):
            outputs.base_color = image_node.outputs["Color"]
            image_node["mgs4_layer_preview_source"] = True
            layer_preview_selected = True
        elif role in {"layer", "layer_multiply"}:
            if not missing:
                outputs.layer_nodes.append(image_node)
        elif role == "light_map":
            if not missing:
                outputs.light_map = image_node
        elif role == "opacity":
            if outputs.opacity is None:
                outputs.opacity = image_node.outputs["Color"]
        elif role in {"normal", "detail_normal", "layer_normal"}:
            separate = nodes.new("ShaderNodeSeparateColor")
            combine = nodes.new("ShaderNodeCombineColor")
            normal_map = nodes.new("ShaderNodeNormalMap")
            normal_map.inputs["Strength"].default_value = 0.5
            separate.parent = slot_frame
            combine.parent = slot_frame
            normal_map.parent = slot_frame
            separate.location = (620.0, 0.0)
            combine.location = (820.0, 0.0)
            normal_map.location = (1020.0, 0.0)
            combine.inputs["Blue"].default_value = 1.0
            links.new(image_node.outputs["Color"], separate.inputs["Color"])
            links.new(image_node.outputs["Alpha"], combine.inputs["Red"])
            links.new(separate.outputs["Green"], combine.inputs["Green"])
            links.new(combine.outputs["Color"], normal_map.inputs["Color"])
            if role == "normal" and not principled.inputs["Normal"].is_linked:
                links.new(normal_map.outputs["Normal"], principled.inputs["Normal"])
        elif role == "specular":
            multiply = nodes.new("ShaderNodeMath")
            multiply.operation = "MULTIPLY"
            multiply.use_clamp = True
            multiply.inputs[1].default_value = specular_level
            multiply.parent = slot_frame
            multiply.location = (620.0, 0.0)
            links.new(
                image_node.outputs["Color"],
                multiply.inputs[0],
            )
            links.new(
                multiply.outputs["Value"],
                principled.inputs["Specular IOR Level"],
            )
    return outputs


def _material_vertex_color_support(
    model: MdnModel,
) -> tuple[_MaterialVertexColorSupport, ...]:
    usage: list[list[_MaterialVertexColorSupport]] = [
        [] for _material in model.materials
    ]
    has_colors = [True] * len(model.materials)
    for geometry in model.meshes:
        material_triangles: dict[int, list[tuple[int, int, int]]] = {}
        for triangle, material_index in zip(
            geometry.triangles,
            geometry.triangle_materials,
        ):
            if 0 <= material_index < len(usage):
                material_triangles.setdefault(material_index, []).append(
                    triangle
                )

        has_vertex_colors = (
            bool(geometry.colors)
            and len(geometry.colors) == len(geometry.vertices)
        )
        for material_index, triangles in material_triangles.items():
            if not has_vertex_colors:
                has_colors[material_index] = False
                support = _MaterialVertexColorSupport(False, False, False)
            else:
                vertex_indices = {
                    vertex_index
                    for triangle in triangles
                    for vertex_index in triangle
                }
                colors = (
                    geometry.colors[vertex_index]
                    for vertex_index in vertex_indices
                )
                color_values = tuple(colors)
                support = _MaterialVertexColorSupport(
                    rgb=any(
                        any(abs(component) > 1e-6 for component in color[:3])
                        for color in color_values
                    ),
                    alpha=any(abs(color[3]) > 1e-6 for color in color_values),
                    alpha_fade=any(
                        max(geometry.colors[index][3] for index in triangle)
                        - min(geometry.colors[index][3] for index in triangle)
                        > 1e-6
                        for triangle in triangles
                    ),
                    alpha_partial=any(
                        color[3] < 0.999 for color in color_values
                    ),
                )
            usage[material_index].append(support)
    return tuple(
        _MaterialVertexColorSupport(
            rgb=bool(values) and all(value.rgb for value in values),
            alpha=bool(values) and all(value.alpha for value in values),
            alpha_fade=bool(values) and any(
                value.alpha_fade for value in values
            ),
            alpha_partial=(
                has_colors[material_index]
                and any(value.alpha_partial for value in values)
            ),
        )
        for material_index, values in enumerate(usage)
    )


def _material_render_families(
    model: MdnModel,
) -> tuple[frozenset[int], ...]:
    usage: list[set[int]] = [set() for _material in model.materials]
    for geometry in model.meshes:
        render_family = geometry.info.flags >> 24
        for material_index in set(geometry.triangle_materials):
            if 0 <= material_index < len(usage):
                usage[material_index].add(render_family)
    return tuple(frozenset(values) for values in usage)


def _material_alpha_render_states(
    model: MdnModel,
) -> tuple[bool, ...]:
    states = [False] * len(model.materials)
    for geometry in model.meshes:
        if not geometry.info.flags & 0x00001000:
            continue
        for material_index in set(geometry.triangle_materials):
            if 0 <= material_index < len(states):
                states[material_index] = True
    return tuple(states)


def _is_environment_surface(material: MdnMaterial) -> bool:
    return (
        material.flags & 0xFFF00000 == 0x00100000
        and material.flags & 0xFF in _ENVIRONMENT_SURFACE_SHADERS
    )


def _material_cutout_candidates(model: MdnModel) -> tuple[bool, ...]:
    """Match materials that are cut out if their alpha has the full range.

    Environment surfaces qualify unless every user mesh is blended. The other
    signatures qualify only while no user mesh carries an alpha state bit.
    """
    mesh_flags: list[set[int]] = [set() for _material in model.materials]
    for geometry in model.meshes:
        for material_index in set(geometry.triangle_materials):
            if 0 <= material_index < len(mesh_flags):
                mesh_flags[material_index].add(geometry.info.flags)
    return tuple(
        any(not flags & 0x00000010 for flags in users)
        if _is_environment_surface(material)
        else (
            (material.flags & ~0x00001000, material.texture_count)
            in _STATELESS_CUTOUT_SIGNATURES
            and not any(flags & 0x00001010 for flags in users)
        )
        for material, users in zip(model.materials, mesh_flags)
    )


def _complete_environment_uv_layers(model: MdnModel) -> MdnModel:
    """Repeat UV0 where a mesh lacks a UV set that its material samples."""
    needed = [
        1 + max(_texture_uv_indices(material, _texture_roles(material)))
        if _environment_texture_roles(material) is not None
        and material.texture_count
        else 0
        for material in model.materials
    ]
    meshes = []
    for geometry in model.meshes:
        count = max(
            (
                needed[material_index]
                for material_index in set(geometry.triangle_materials)
                if 0 <= material_index < len(needed)
            ),
            default=0,
        )
        missing = count - len(geometry.uv_layers)
        if geometry.uv_layers and missing > 0:
            geometry = replace(
                geometry,
                uv_layers=(
                    *geometry.uv_layers,
                    *(geometry.uv_layers[:1] * missing),
                ),
            )
        meshes.append(geometry)
    return replace(model, meshes=tuple(meshes))


def _uses_object_alpha(material: MdnMaterial) -> bool:
    return material.texture_count in _OBJECT_ALPHA_TEXTURE_COUNTS.get(
        material.flags & ~0x00001000,
        (),
    )


def _mesh_alpha_mode(material: MdnMaterial, mesh_flags: int) -> str | None:
    if _is_environment_surface(material):
        # Other meshes are solid, or cut out if the texture is a cutout.
        return _DIFFUSE_ALPHA_BLENDED if mesh_flags & 0x00000010 else None
    # Hair cards stay masked, which avoids sorting errors. Variant 0xA3 is
    # always hair on this family, even without the alpha state.
    shader = material.flags & 0xFF
    hair_family = mesh_flags >> 24 == 0x05
    if hair_family and shader == 0xA3:
        return _DIFFUSE_ALPHA_MASKED
    if not mesh_flags & 0x00001010:
        return None
    if hair_family and shader == 0x03:
        return _DIFFUSE_ALPHA_MASKED
    return (
        _DIFFUSE_ALPHA_BLENDED
        if mesh_flags & 0x00000010
        else _DIFFUSE_ALPHA_MASKED
    )


def _is_helper_mesh(model: MdnModel, geometry) -> bool:
    """Match untextured hulls that the game never draws as visible surfaces."""
    material_indices = set(geometry.triangle_materials)
    return (
        bool(geometry.info.flags & 0x00002000)
        and bool(material_indices)
        and all(
            0 <= material_index < len(model.materials)
            and model.materials[material_index].texture_count == 0
            for material_index in material_indices
        )
    )


def _split_object_alpha_materials(
    model: MdnModel,
) -> tuple[MdnModel, tuple[str | None, ...]]:
    """Resolve the alpha modes that the game stores per mesh.

    One material can be opaque, masked, and blended on different meshes, so
    each additional mode in use receives its own copy of the material.
    """
    materials = list(model.materials)
    modes: list[str | None] = [None] * len(materials)
    assigned: dict[tuple[int, str | None], int] = {}
    meshes = []
    for geometry in model.meshes:
        remap: dict[int, int] = {}
        for material_index in sorted(set(geometry.triangle_materials)):
            if not (
                0 <= material_index < len(model.materials)
                and (
                    _uses_object_alpha(model.materials[material_index])
                    or _is_environment_surface(model.materials[material_index])
                )
            ):
                continue
            mode = _mesh_alpha_mode(
                model.materials[material_index],
                geometry.info.flags,
            )
            key = (material_index, mode)
            if key not in assigned:
                if any(index == material_index for index, _mode in assigned):
                    assigned[key] = len(materials)
                    materials.append(model.materials[material_index])
                    modes.append(mode)
                else:
                    assigned[key] = material_index
                    modes[material_index] = mode
            remap[material_index] = assigned[key]
        if any(source != target for source, target in remap.items()):
            geometry = replace(
                geometry,
                triangle_materials=tuple(
                    remap.get(material_index, material_index)
                    for material_index in geometry.triangle_materials
                ),
            )
        meshes.append(geometry)
    if len(materials) == len(model.materials):
        return model, tuple(modes)
    return (
        replace(model, materials=tuple(materials), meshes=tuple(meshes)),
        tuple(modes),
    )


def _material_masked_diffuse_alpha(
    render_families: tuple[frozenset[int], ...],
    alpha_render_states: tuple[bool, ...],
) -> tuple[bool, ...]:
    return tuple(
        families == frozenset({0x10}) and alpha_render_state
        for families, alpha_render_state in zip(
            render_families,
            alpha_render_states,
        )
    )


def _material_suppressed_diffuse_alpha(
    render_families: tuple[frozenset[int], ...],
    alpha_render_states: tuple[bool, ...],
) -> tuple[bool, ...]:
    return tuple(
        families == frozenset({0x10}) and not alpha_render_state
        for families, alpha_render_state in zip(
            render_families,
            alpha_render_states,
        )
    )


def _material_geometry_metrics(
    model: MdnModel,
    candidates: set[int],
) -> Iterable[tuple[int, int, tuple[float, float, float]]]:
    for geometry in model.meshes:
        material_vertices: dict[int, set[int]] = {}
        material_triangle_counts: dict[int, int] = {}
        for triangle, material_index in zip(
            geometry.triangles,
            geometry.triangle_materials,
        ):
            if material_index not in candidates:
                continue
            material_vertices.setdefault(material_index, set()).update(
                triangle
            )
            material_triangle_counts[material_index] = (
                material_triangle_counts.get(material_index, 0) + 1
            )
        for material_index, vertex_indices in material_vertices.items():
            spans = tuple(
                max(geometry.vertices[index][axis] for index in vertex_indices)
                - min(
                    geometry.vertices[index][axis]
                    for index in vertex_indices
                )
                for axis in range(3)
            )
            yield (
                material_index,
                material_triangle_counts[material_index],
                spans,
            )


def _material_inferred_tree_masks(
    model: MdnModel,
    render_families: tuple[frozenset[int], ...],
    alpha_render_states: tuple[bool, ...],
) -> tuple[bool, ...]:
    candidates = {
        material_index
        for material_index, material in enumerate(model.materials)
        if material.flags == 0x00100010
        and material.texture_count == 1
        and render_families[material_index] == frozenset({0x00})
        and alpha_render_states[material_index]
    }
    inferred = [False] * len(model.materials)
    for material_index, triangle_count, spans in _material_geometry_metrics(
        model,
        candidates,
    ):
        largest_span = max(spans)
        if (
            triangle_count >= _TREE_MASK_MIN_TRIANGLES
            and largest_span > 0.0
            and min(spans) >= largest_span * _TREE_MASK_MIN_AXIS_RATIO
        ):
            inferred[material_index] = True
    return tuple(inferred)


def _material_inferred_variant_50_vegetation(
    model: MdnModel,
    render_families: tuple[frozenset[int], ...],
    alpha_render_states: tuple[bool, ...],
) -> tuple[bool, ...]:
    candidates = {
        material_index
        for material_index, material in enumerate(model.materials)
        if material.flags == 0x00100050
        and material.texture_count == 3
        and render_families[material_index] == frozenset({0x80})
        and alpha_render_states[material_index]
    }
    inferred = [False] * len(model.materials)
    for material_index, _triangle_count, spans in _material_geometry_metrics(
        model,
        candidates,
    ):
        largest_span = max(spans)
        if (
            largest_span > 0.0
            and min(spans)
            >= largest_span * _VARIANT_50_VEGETATION_MIN_AXIS_RATIO
        ):
            inferred[material_index] = True
    return tuple(inferred)


def _material_inferred_hair_masks(
    model: MdnModel,
    render_families: tuple[frozenset[int], ...],
    alpha_render_states: tuple[bool, ...],
) -> tuple[bool, ...]:
    return tuple(
        render_families[material_index] == frozenset({0x05})
        and (
            (
                material.flags == 0x000000A3
                and material.texture_count == 3
            )
            or (
                material.flags == 0x00000003
                and material.texture_count == 4
                and alpha_render_states[material_index]
            )
        )
        for material_index, material in enumerate(model.materials)
    )


def _material_inferred_detail_decals(
    model: MdnModel,
    render_families: tuple[frozenset[int], ...],
    vertex_support: tuple[_MaterialVertexColorSupport, ...],
    mesh_alpha_modes: tuple[str | None, ...],
) -> tuple[bool, ...]:
    """Match decals and glass that vertex alpha fades out.

    The game picks environment shaders by material flags. With flag 0x00010000
    they write an opacity of one, and vertex alpha only mixes layers. Without
    it they write diffuse alpha times vertex alpha.
    """
    return tuple(
        (
            _is_environment_surface(material)
            and not material.flags & 0x00010000
            and mesh_alpha_modes[material_index] == _DIFFUSE_ALPHA_BLENDED
            and vertex_support[material_index].alpha_partial
        )
        or (
            (material.flags, material.texture_count)
            in _DETAIL_DECAL_SIGNATURES
            and render_families[material_index] == frozenset({0x15})
            and vertex_support[material_index].alpha
            and vertex_support[material_index].alpha_fade
        )
        for material_index, material in enumerate(model.materials)
    )


def _connect_sky_brightness(
    material: bpy.types.Material,
    parent,
    principled,
    texture_outputs: _MaterialTextureOutputs,
    vertex_node: bpy.types.Node,
    use_vertex_color: bool,
) -> None:
    """Emit the brightness that sky alpha adds beyond the texture color.

    Base Color keeps the plain texture color. Raising it above one instead
    would make light gain energy on every bounce inside the dome.
    """
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    blend = nodes.new("ShaderNodeMixRGB")
    blend.name = "MGS4_Sky_Brightness_Blend"
    blend.label = "Added Brightness by Vertex Alpha"
    blend.blend_type = "MIX"
    blend.parent = parent
    blend.location = (660.0, -420.0)
    links.new(vertex_node.outputs["Alpha"], blend.inputs[0])

    for index, (name, color) in enumerate(
        (
            ("Zenith", texture_outputs.base_color),
            ("Horizon", texture_outputs.horizon_color),
        )
    ):
        y = -420.0 - index * 200.0
        factor = nodes.new("ShaderNodeMath")
        factor.name = f"MGS4_Sky_Brightness_{name}"
        factor.label = "2 ^ (Alpha x 7.285127)"
        factor.operation = "POWER"
        factor.inputs[0].default_value = _SKY_BRIGHTNESS_BASE
        factor.parent = parent
        factor.location = (0.0, y)
        links.new(color.node.outputs["Alpha"], factor.inputs[1])

        excess = nodes.new("ShaderNodeMath")
        excess.name = f"MGS4_Sky_Brightness_Excess_{name}"
        excess.label = "Brightness beyond Base Color"
        excess.operation = "SUBTRACT"
        excess.inputs[1].default_value = 1.0
        excess.parent = parent
        excess.location = (220.0, y)
        links.new(factor.outputs["Value"], excess.inputs[0])

        scale = nodes.new("ShaderNodeVectorMath")
        scale.name = f"MGS4_Sky_Brightness_Color_{name}"
        scale.label = f"{name} Added Brightness"
        scale.operation = "SCALE"
        scale.parent = parent
        scale.location = (440.0, y)
        links.new(color, scale.inputs[0])
        links.new(excess.outputs["Value"], scale.inputs["Scale"])
        links.new(scale.outputs["Vector"], blend.inputs[index + 1])

    emission = blend.outputs["Color"]
    if use_vertex_color:
        multiply = nodes.new("ShaderNodeMixRGB")
        multiply.name = "MGS4_Sky_Brightness_Vertex_Color"
        multiply.label = "Added Brightness x Vertex Color"
        multiply.blend_type = "MULTIPLY"
        multiply.inputs[0].default_value = 1.0
        multiply.parent = parent
        multiply.location = (880.0, -420.0)
        links.new(emission, multiply.inputs[1])
        links.new(vertex_node.outputs["Color"], multiply.inputs[2])
        emission = multiply.outputs["Color"]
    links.new(emission, principled.inputs["Emission Color"])
    principled.inputs["Emission Strength"].default_value = 1.0


def _connect_cloud_dome(
    material: bpy.types.Material,
    parent,
    texture_outputs: _MaterialTextureOutputs,
    parameters: tuple[tuple[float, float, float, float], ...],
) -> bpy.types.NodeSocket:
    """Layer two cloud textures over a sky, as the game's sky shader does."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links

    base = nodes.new("ShaderNodeVectorMath")
    base.name = "MGS4_Cloud_Dome_Sky"
    base.label = "Sky x Parameter 4 X + Parameter 5 X"
    base.operation = "MULTIPLY_ADD"
    base.inputs[1].default_value = (parameters[4][0],) * 3
    base.inputs[2].default_value = (parameters[5][0],) * 3
    base.parent = parent
    base.location = (0.0, 180.0)
    links.new(texture_outputs.base_color, base.inputs[0])
    color = base.outputs["Vector"]

    mask = nodes.new("ShaderNodeSeparateColor")
    mask.name = "MGS4_Cloud_Dome_Mask"
    mask.label = "Cloud Layer Masks"
    mask.parent = parent
    mask.location = (0.0, -120.0)
    links.new(texture_outputs.cloud_mask, mask.inputs["Color"])

    for index, (cloud, channel) in enumerate(
        zip(texture_outputs.cloud_nodes, ("Red", "Green")),
        start=1,
    ):
        brightness = nodes.new("ShaderNodeVectorMath")
        brightness.name = f"MGS4_Cloud_Dome_Brightness_{index}"
        brightness.label = f"Cloud {index} x Parameter 4 {'XYZ'[index]}"
        brightness.operation = "MULTIPLY"
        brightness.inputs[1].default_value = (parameters[4][index],) * 3
        brightness.parent = parent
        brightness.location = (index * 440.0 - 220.0, 0.0)
        links.new(cloud.outputs["Color"], brightness.inputs[0])

        coverage = nodes.new("ShaderNodeMath")
        coverage.name = f"MGS4_Cloud_Dome_Coverage_{index}"
        coverage.label = f"Cloud {index} Alpha x Mask {channel}"
        coverage.operation = "MULTIPLY"
        coverage.parent = parent
        coverage.location = (index * 440.0 - 220.0, -180.0)
        links.new(cloud.outputs["Alpha"], coverage.inputs[0])
        links.new(mask.outputs[channel], coverage.inputs[1])

        blend = nodes.new("ShaderNodeMixRGB")
        blend.name = f"MGS4_Cloud_Dome_Blend_{index}"
        blend.label = f"Cloud {index} over Sky"
        blend.blend_type = "MIX"
        blend.parent = parent
        blend.location = (index * 440.0, 180.0)
        links.new(coverage.outputs["Value"], blend.inputs[0])
        links.new(color, blend.inputs[1])
        links.new(brightness.outputs["Vector"], blend.inputs[2])
        color = blend.outputs["Color"]

    tint = nodes.new("ShaderNodeMixRGB")
    tint.name = "MGS4_Cloud_Dome_Tint"
    tint.label = "Clouds x Parameter 0 RGB"
    tint.blend_type = "MULTIPLY"
    tint.inputs[0].default_value = 1.0
    tint.inputs[2].default_value = (*parameters[0][:3], 1.0)
    tint.parent = parent
    tint.location = (1100.0, 180.0)
    links.new(color, tint.inputs[1])
    return tint.outputs["Color"]


def _dim_layer_specular(
    material: bpy.types.Material,
    parent,
    specular: bpy.types.NodeSocket,
    layer: bpy.types.Node,
    weight: bpy.types.NodeSocket,
) -> None:
    """Reduce the specular level where a layer covers the surface."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    multiply_layer = layer["mgs4_role"] == "layer_multiply"
    dim = nodes.new("ShaderNodeMixRGB")
    dim.parent = parent
    if multiply_layer:
        # The game applies half of this layer's darkening to specular.
        half = nodes.new("ShaderNodeMath")
        half.name = "MGS4_Layer_Multiply_Specular_Weight"
        half.label = "Half of Layer Alpha"
        half.operation = "MULTIPLY"
        half.inputs[1].default_value = 0.5
        half.parent = parent
        half.location = (220.0, 640.0)
        links.new(weight, half.inputs[0])
        weight = half.outputs["Value"]
        dim.name = "MGS4_Layer_Multiply_Specular"
        dim.label = "Specular x Half of Layer"
        dim.blend_type = "MULTIPLY"
        dim.location = (440.0, 420.0)
        links.new(layer.outputs["Color"], dim.inputs[2])
    else:
        dim.name = "MGS4_Layer_Specular"
        dim.label = "Specular x (1 - Layer Weight)"
        dim.blend_type = "MIX"
        dim.location = (220.0, 420.0)
        dim.inputs[2].default_value = (0.0, 0.0, 0.0, 1.0)
    links.new(weight, dim.inputs[0])
    if specular.is_linked:
        links.new(specular.links[0].from_socket, dim.inputs[1])
    else:
        dim.inputs[1].default_value = (*(specular.default_value,) * 3, 1.0)
    links.new(dim.outputs["Color"], specular)


def _connect_environment_layers(
    material: bpy.types.Material,
    parent,
    base_color: bpy.types.NodeSocket,
    layer_nodes: list[bpy.types.Node],
    blend_type: str,
    vertex_node: bpy.types.Node,
    specular: bpy.types.NodeSocket | None,
) -> bpy.types.NodeSocket:
    """Put the layers over the diffuse color, as the game's shaders do."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    color = base_color
    for index, layer in enumerate(layer_nodes):
        # Only the first layer is weighted by vertex alpha.
        multiply_layer = layer["mgs4_role"] == "layer_multiply"
        weight = layer.outputs["Alpha"]
        if not multiply_layer:
            factor = nodes.new("ShaderNodeMath")
            factor.name = "MGS4_Layer_Weight"
            factor.label = "Layer Alpha x Vertex Alpha"
            factor.operation = "MULTIPLY"
            factor.use_clamp = True
            factor.parent = parent
            factor.location = (0.0, 180.0)
            links.new(weight, factor.inputs[0])
            links.new(vertex_node.outputs["Alpha"], factor.inputs[1])
            weight = factor.outputs["Value"]

        blend = nodes.new("ShaderNodeMixRGB")
        blend.name = (
            "MGS4_Layer_Multiply" if multiply_layer else "MGS4_Layer_Blend"
        )
        blend.blend_type = "MULTIPLY" if multiply_layer else blend_type
        blend.label = f"Layer over Diffuse ({blend.blend_type.title()})"
        blend.parent = parent
        blend.location = (220.0 + index * 220.0, 180.0)
        links.new(weight, blend.inputs[0])
        links.new(color, blend.inputs[1])
        links.new(layer.outputs["Color"], blend.inputs[2])
        color = blend.outputs["Color"]
        if specular is not None and (
            specular.is_linked or specular.default_value > 0.0
        ):
            _dim_layer_specular(material, parent, specular, layer, weight)
    return color


def _connect_light_map(
    material: bpy.types.Material,
    parent,
    principled,
    base_color: bpy.types.NodeSocket,
    light_map: bpy.types.Node,
) -> None:
    """Emit the baked light that the game's shaders add to a surface."""
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    exponent = nodes.new("ShaderNodeMath")
    exponent.name = "MGS4_Light_Map_Exponent"
    exponent.label = "Alpha x 255 - 128"
    exponent.operation = "MULTIPLY_ADD"
    exponent.inputs[1].default_value = 255.0
    exponent.inputs[2].default_value = -128.0
    exponent.parent = parent
    exponent.location = (0.0, -640.0)
    links.new(light_map.outputs["Alpha"], exponent.inputs[0])

    brightness = nodes.new("ShaderNodeMath")
    brightness.name = "MGS4_Light_Map_Brightness"
    brightness.label = "1.06 ^ Exponent"
    brightness.operation = "POWER"
    brightness.inputs[0].default_value = _LIGHT_MAP_BASE
    brightness.parent = parent
    brightness.location = (220.0, -640.0)
    links.new(exponent.outputs["Value"], brightness.inputs[1])

    light = nodes.new("ShaderNodeVectorMath")
    light.name = "MGS4_Light_Map_Light"
    light.label = "Light Map Color x Brightness"
    light.operation = "SCALE"
    light.parent = parent
    light.location = (440.0, -640.0)
    links.new(light_map.outputs["Color"], light.inputs[0])
    links.new(brightness.outputs["Value"], light.inputs["Scale"])

    lit = nodes.new("ShaderNodeVectorMath")
    lit.name = "MGS4_Light_Map"
    lit.label = "Surface Color x Baked Light"
    lit.operation = "MULTIPLY"
    lit.parent = parent
    lit.location = (660.0, -640.0)
    links.new(base_color, lit.inputs[0])
    links.new(light.outputs["Vector"], lit.inputs[1])
    links.new(lit.outputs["Vector"], principled.inputs["Emission Color"])
    principled.inputs["Emission Strength"].default_value = 1.0


def _connect_material_presentation(
    material: bpy.types.Material,
    principled,
    diffuse: tuple[float, float, float, float],
    texture_outputs: _MaterialTextureOutputs,
    options: MaterialImportOptions,
    vertex_support: _MaterialVertexColorSupport,
    inferred_detail_decal: bool,
    variant_e1_tint: tuple[float, float, float] | None,
    variant_a5_tint: tuple[float, float, float] | None,
    cloud_dome_parameters: (
        tuple[tuple[float, float, float, float], ...] | None
    ),
    environment_layers: tuple[str, bool] | None,
) -> None:
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    use_cloud_dome = (
        cloud_dome_parameters is not None
        and texture_outputs.base_color is not None
        and texture_outputs.cloud_mask is not None
        and len(texture_outputs.cloud_nodes) == 2
    )
    # The game's cloud dome shader reads no vertex colors.
    use_vertex_color = (
        options.use_vertex_color
        and vertex_support.rgb
        and cloud_dome_parameters is None
    )
    # Sky domes store the horizon blend weight in vertex alpha, not opacity.
    use_horizon_blend = (
        texture_outputs.base_color is not None
        and texture_outputs.horizon_color is not None
        and vertex_support.alpha
    )
    # A missing-texture checker is opaque, which would read as full brightness.
    use_sky_brightness = (
        use_horizon_blend and texture_outputs.missing_count == 0
    )
    # A decal may have zero alpha everywhere, which hides it as in the game.
    use_vertex_alpha = (
        (
            inferred_detail_decal
            or options.use_vertex_alpha and vertex_support.alpha
        )
        and not use_horizon_blend
        and cloud_dome_parameters is None
    )
    use_layers = (
        environment_layers is not None
        and options.layer_mode == LAYER_MODE_CONSERVATIVE
        and texture_outputs.base_color is not None
        and bool(texture_outputs.layer_nodes)
    )
    use_light_map = (
        texture_outputs.base_color is not None
        and texture_outputs.light_map is not None
    )
    vertex_node = None
    presentation_frame = None

    if (
        use_vertex_color
        or use_light_map
        or use_layers
        or use_vertex_alpha
        or use_horizon_blend
        or use_cloud_dome
        or variant_e1_tint is not None
        or variant_a5_tint is not None
    ):
        presentation_frame = nodes.new("NodeFrame")
        presentation_frame.name = "MGS4_Material_Presentation"
        presentation_frame.label = "MGS4 Material Presentation"
        presentation_frame.location = (-250.0, -500.0)
        presentation_frame.use_custom_color = True
        presentation_frame.color = (0.18, 0.34, 0.16)

    base_color_output = texture_outputs.base_color
    if use_cloud_dome:
        base_color_output = _connect_cloud_dome(
            material,
            presentation_frame,
            texture_outputs,
            cloud_dome_parameters,
        )
    if variant_e1_tint is not None and base_color_output is not None:
        tint = nodes.new("ShaderNodeMixRGB")
        tint.name = "MGS4_Variant_E1_Tint"
        tint.label = "Variant E1 Texture x Parameter Tint"
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1.0
        tint.inputs[2].default_value = (*variant_e1_tint, 1.0)
        tint.parent = presentation_frame
        tint.location = (0.0, 180.0)
        tint["mgs4_role"] = "material_tint"
        tint["mgs4_parameter"] = "parameter_0_rgb"
        links.new(base_color_output, tint.inputs[1])
        base_color_output = tint.outputs["Color"]
    if variant_a5_tint is not None and base_color_output is not None:
        tint = nodes.new("ShaderNodeMixRGB")
        tint.name = "MGS4_Variant_A5_Tint"
        tint.label = "Variant A5 Texture x Parameter Tint"
        tint.blend_type = "MULTIPLY"
        tint.inputs[0].default_value = 1.0
        tint.inputs[2].default_value = (*variant_a5_tint, 1.0)
        tint.parent = presentation_frame
        tint.location = (0.0, 180.0)
        tint["mgs4_role"] = "material_tint"
        tint["mgs4_parameter"] = "parameter_2_rgb"
        links.new(base_color_output, tint.inputs[1])
        base_color_output = tint.outputs["Color"]

    if use_vertex_color or use_vertex_alpha or use_horizon_blend or use_layers:
        vertex_node = nodes.new("ShaderNodeVertexColor")
        vertex_node.name = "MGS4_Vertex_Color"
        vertex_node.label = "MGS4 Vertex Color"
        vertex_node.layer_name = "Color"
        vertex_node.parent = presentation_frame
        vertex_node.location = (0.0, 0.0)

    layer_blend = "NONE"
    if use_layers and vertex_node is not None:
        layer_blend, dims_specular = environment_layers
        base_color_output = _connect_environment_layers(
            material,
            presentation_frame,
            base_color_output,
            texture_outputs.layer_nodes,
            layer_blend,
            vertex_node,
            principled.inputs["Specular IOR Level"] if dims_specular else None,
        )

    if use_horizon_blend and vertex_node is not None:
        blend = nodes.new("ShaderNodeMixRGB")
        blend.name = "MGS4_Sky_Horizon_Blend"
        blend.label = "Zenith to Horizon by Vertex Alpha"
        blend.blend_type = "MIX"
        blend.parent = presentation_frame
        blend.location = (0.0, 180.0)
        links.new(vertex_node.outputs["Alpha"], blend.inputs[0])
        links.new(base_color_output, blend.inputs[1])
        links.new(texture_outputs.horizon_color, blend.inputs[2])
        base_color_output = blend.outputs["Color"]

    if use_sky_brightness and vertex_node is not None:
        _connect_sky_brightness(
            material,
            presentation_frame,
            principled,
            texture_outputs,
            vertex_node,
            use_vertex_color,
        )

    # The game adds baked light and vertex color, so neither scales the other.
    if use_light_map:
        _connect_light_map(
            material,
            presentation_frame,
            principled,
            base_color_output,
            texture_outputs.light_map,
        )

    if use_vertex_color and vertex_node is not None:
        multiply = nodes.new("ShaderNodeMixRGB")
        multiply.name = "MGS4_Vertex_Color_Multiply"
        multiply.label = "Base Color x Vertex Color"
        multiply.blend_type = "MULTIPLY"
        multiply.inputs[0].default_value = 1.0
        multiply.parent = presentation_frame
        multiply.location = (220.0, 0.0)
        if base_color_output is not None:
            links.new(base_color_output, multiply.inputs[1])
        else:
            multiply.inputs[1].default_value = diffuse
        links.new(vertex_node.outputs["Color"], multiply.inputs[2])
        links.new(multiply.outputs["Color"], principled.inputs["Base Color"])
    elif base_color_output is not None:
        links.new(base_color_output, principled.inputs["Base Color"])

    alpha_output = texture_outputs.opacity
    if use_vertex_alpha and vertex_node is not None:
        if alpha_output is not None:
            multiply_alpha = nodes.new("ShaderNodeMath")
            multiply_alpha.name = "MGS4_Vertex_Alpha_Multiply"
            multiply_alpha.label = "Opacity x Vertex Alpha"
            multiply_alpha.operation = "MULTIPLY"
            multiply_alpha.use_clamp = True
            multiply_alpha.parent = presentation_frame
            multiply_alpha.location = (220.0, -180.0)
            links.new(alpha_output, multiply_alpha.inputs[0])
            links.new(vertex_node.outputs["Alpha"], multiply_alpha.inputs[1])
            alpha_output = multiply_alpha.outputs["Value"]
        else:
            alpha_output = vertex_node.outputs["Alpha"]

    if alpha_output is not None:
        links.new(alpha_output, principled.inputs["Alpha"])
        if texture_outputs.diffuse_alpha_mode == _DIFFUSE_ALPHA_MASKED:
            _set_masked(material)
        else:
            _set_transparent(material)

    material["mgs4_layer_mode"] = options.layer_mode
    material["mgs4_vertex_color_available"] = vertex_support.rgb
    material["mgs4_vertex_alpha_available"] = vertex_support.alpha
    material["mgs4_inferred_detail_decal"] = inferred_detail_decal
    material["mgs4_vertex_color_enabled"] = use_vertex_color
    material["mgs4_vertex_alpha_enabled"] = use_vertex_alpha
    material["mgs4_sky_horizon_blend"] = use_horizon_blend
    material["mgs4_sky_brightness"] = use_sky_brightness
    material["mgs4_cloud_dome_blend"] = use_cloud_dome
    material["mgs4_layer_blend"] = layer_blend
    material["mgs4_light_map"] = use_light_map
    material["mgs4_diffuse_alpha_enabled"] = texture_outputs.diffuse_alpha
    material["mgs4_diffuse_alpha_mode"] = (
        texture_outputs.diffuse_alpha_mode or "NONE"
    )
    material["mgs4_missing_texture_count"] = texture_outputs.missing_count


def _build_materials(
    model: MdnModel,
    resolver: TextureResolver | None,
    preferred_region: str,
    warnings: list[str],
    options: MaterialImportOptions,
    object_alpha_modes: tuple[str | None, ...],
) -> tuple[bpy.types.Material, ...]:
    materials = []
    vertex_color_support = _material_vertex_color_support(model)
    render_families = _material_render_families(model)
    alpha_render_states = _material_alpha_render_states(model)
    masked_diffuse_alpha = _material_masked_diffuse_alpha(
        render_families,
        alpha_render_states,
    )
    suppressed_diffuse_alpha = _material_suppressed_diffuse_alpha(
        render_families,
        alpha_render_states,
    )
    inferred_tree_masks = _material_inferred_tree_masks(
        model,
        render_families,
        alpha_render_states,
    )
    inferred_variant_50_vegetation = (
        _material_inferred_variant_50_vegetation(
            model,
            render_families,
            alpha_render_states,
        )
    )
    inferred_hair_masks = _material_inferred_hair_masks(
        model,
        render_families,
        alpha_render_states,
    )
    inferred_detail_decals = _material_inferred_detail_decals(
        model,
        render_families,
        vertex_color_support,
        object_alpha_modes,
    )
    cutout_candidates = _material_cutout_candidates(model)
    for material_index, source in enumerate(model.materials):
        variant_50_color_presentation = (
            _uses_variant_50_color_presentation(source)
        )
        variant_a5_translucency = _variant_a5_translucency(source)
        variant_a5_tint = _variant_a5_tint(source)
        variant_e1_tint = _variant_e1_tint(source)
        name = f"MGS4_MAT_{source.name_hash:08X}"
        material = bpy.data.materials.new(name)
        material.use_nodes = True
        material["mgs4_flags"] = uint32_to_int32(source.flags)
        material["mgs4_name_hash"] = uint32_to_int32(source.name_hash)
        material["mgs4_texture_count"] = source.texture_count
        material["mgs4_alpha_render_state"] = alpha_render_states[
            material_index
        ]
        material["mgs4_diffuse_alpha_suppressed"] = (
            suppressed_diffuse_alpha[material_index]
        )
        material["mgs4_inferred_tree_mask"] = inferred_tree_masks[
            material_index
        ]
        material["mgs4_inferred_variant_50_vegetation"] = (
            inferred_variant_50_vegetation[material_index]
        )
        material["mgs4_inferred_hair_mask"] = inferred_hair_masks[
            material_index
        ]
        material["mgs4_object_alpha_mode"] = (
            object_alpha_modes[material_index] or "NONE"
        )
        material["mgs4_variant_50_color_presentation"] = (
            variant_50_color_presentation
        )
        material["mgs4_variant_a5_translucency"] = (
            variant_a5_translucency is not None
        )
        material["mgs4_variant_a5_tint"] = variant_a5_tint is not None
        if variant_a5_tint is not None:
            material["mgs4_variant_a5_tint_color"] = variant_a5_tint
        material["mgs4_variant_e1_tint"] = variant_e1_tint is not None
        if variant_e1_tint is not None:
            material["mgs4_variant_e1_tint_color"] = variant_e1_tint
        if variant_a5_translucency is not None:
            material["mgs4_variant_a5_opacity"] = (
                variant_a5_translucency[0]
            )
            material["mgs4_variant_a5_roughness"] = (
                variant_a5_translucency[1]
            )

        nodes = material.node_tree.nodes
        nodes.clear()
        output = nodes.new("ShaderNodeOutputMaterial")
        principled = nodes.new("ShaderNodeBsdfPrincipled")
        output.location = (500.0, 200.0)
        principled.location = (200.0, 200.0)
        material.node_tree.links.new(
            principled.outputs["BSDF"], output.inputs["Surface"]
        )

        diffuse = (
            (0.8, 0.8, 0.8, 1.0)
            if _uses_control_parameter_0(source)
            else _safe_diffuse_color(source.parameters[0])
        )
        if variant_a5_tint is not None:
            diffuse = (
                *(
                    component * tint
                    for component, tint in zip(diffuse[:3], variant_a5_tint)
                ),
                diffuse[3],
            )
        if variant_a5_translucency is not None:
            diffuse = (*diffuse[:3], variant_a5_translucency[0])
        specular_level, roughness = _legacy_specular(source.parameters[1])
        if variant_a5_translucency is not None:
            roughness = variant_a5_translucency[1]
        principled.inputs["Base Color"].default_value = diffuse
        principled.inputs["Alpha"].default_value = diffuse[3]
        principled.inputs["Metallic"].default_value = 0.0
        principled.inputs["Specular IOR Level"].default_value = specular_level
        principled.inputs["Roughness"].default_value = roughness
        material.diffuse_color = diffuse
        material.metallic = 0.0
        material.roughness = roughness
        if (source.flags >> 17) & 1:
            principled.inputs["Specular IOR Level"].default_value = 0.0
            principled.inputs["Roughness"].default_value = 1.0
            material.roughness = 1.0
        texture_outputs = _MaterialTextureOutputs()
        if resolver is not None and source.texture_count:
            texture_outputs = _new_texture_nodes(
                material,
                model,
                source,
                resolver,
                preferred_region,
                specular_level,
                warnings,
                options,
                masked_diffuse_alpha[material_index],
                suppressed_diffuse_alpha[material_index],
                inferred_detail_decals[material_index],
                inferred_tree_masks[material_index],
                inferred_variant_50_vegetation[material_index],
                inferred_hair_masks[material_index],
                object_alpha_modes[material_index],
                cutout_candidates[material_index],
                # Family 0x10 holds walls and floors. Only meshes with the
                # blend state may be blended there.
                _is_environment_surface(source)
                and 0x10 in render_families[material_index]
                and object_alpha_modes[material_index] is None,
            )
        material["mgs4_inferred_cutout"] = texture_outputs.inferred_cutout
        if texture_outputs.inferred_cutout:
            material["mgs4_diffuse_alpha_suppressed"] = False
        if variant_a5_translucency is not None:
            opacity_node = nodes.new("ShaderNodeValue")
            opacity_node.name = "MGS4_Variant_A5_Opacity"
            opacity_node.label = "Variant A5 Parameter 2 W Opacity"
            opacity_node.location = (-200.0, -500.0)
            opacity_node["mgs4_role"] = "opacity"
            opacity_node["mgs4_parameter"] = "parameter_2_w"
            opacity_node.outputs["Value"].default_value = (
                variant_a5_translucency[0]
            )
            texture_outputs.opacity = opacity_node.outputs["Value"]
        _connect_material_presentation(
            material,
            principled,
            diffuse,
            texture_outputs,
            options,
            vertex_color_support[material_index],
            inferred_detail_decals[material_index],
            variant_e1_tint,
            variant_a5_tint,
            (
                source.parameters
                if _uses_cloud_dome_presentation(source)
                else None
            ),
            (
                _ENVIRONMENT_LAYER_BLENDS.get(source.flags & 0xFFF)
                if _environment_texture_roles(source) is not None
                else None
            ),
        )
        materials.append(material)
    return tuple(materials)


def _ensure_object_mode() -> None:
    active = bpy.context.view_layer.objects.active
    if active is not None and active.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


def _create_armature(
    model: MdnModel,
    name: str,
    scale: float,
    collection: bpy.types.Collection,
) -> tuple[bpy.types.Object, tuple[str, ...]] | tuple[None, tuple[()]]:
    if not model.bones:
        return None, ()

    _ensure_object_mode()
    armature_data = bpy.data.armatures.new(f"{name}_Armature")
    armature_object = bpy.data.objects.new(f"{name}_Armature", armature_data)
    collection.objects.link(armature_object)
    armature_object.show_in_front = False
    armature_object["mgs4_filename_hash"] = uint32_to_int32(
        model.header.filename_hash
    )

    bpy.context.view_layer.objects.active = armature_object
    armature_object.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    edit_bones = []
    bone_names = []
    used_names: set[str] = set()
    display_length = max(0.01, abs(scale) * 50.0)
    for bone_index, source in enumerate(model.bones):
        base_name = hash_name(source.name_hash)
        bone_name = (
            base_name
            if base_name not in used_names
            else f"{base_name}_{bone_index:03d}"
        )
        used_names.add(bone_name)
        bone_names.append(bone_name)
        edit_bone = armature_data.edit_bones.new(bone_name)
        edit_bone.head = _game_vector(source.world_position, scale)
        edit_bone.tail = (
            edit_bone.head.x,
            edit_bone.head.y,
            edit_bone.head.z + display_length,
        )
        edit_bone.roll = 0.0
        edit_bone.use_connect = False
        edit_bones.append(edit_bone)

    for bone_index, source in enumerate(model.bones):
        if 0 <= source.parent_index < len(edit_bones):
            edit_bones[bone_index].parent = edit_bones[source.parent_index]

    bpy.ops.object.mode_set(mode="OBJECT")
    for bone_index, bone_name in enumerate(bone_names):
        bone = armature_data.bones[bone_name]
        source = model.bones[bone_index]
        bone["mgs4_bone_index"] = bone_index
        bone["mgs4_name_hash"] = uint32_to_int32(source.name_hash)
        bone["mgs4_flags"] = uint32_to_int32(source.flags)
    return armature_object, tuple(bone_names)


def _create_group_collections(
    model: MdnModel,
    root: bpy.types.Collection,
) -> tuple[bpy.types.Collection, ...]:
    groups = [
        bpy.data.collections.new(f"Group_{hash_name(group.name_hash)}")
        for group in model.groups
    ]
    for group_index, (group, collection) in enumerate(zip(model.groups, groups)):
        default_hidden = group.flags == 0x0000000F
        collection["mgs4_group_index"] = group_index
        collection["mgs4_name_hash"] = uint32_to_int32(group.name_hash)
        collection["mgs4_flags"] = uint32_to_int32(group.flags)
        collection["mgs4_default_hidden"] = default_hidden
        collection.hide_viewport = default_hidden
        collection.hide_render = default_hidden
        if 0 <= group.parent_index < len(groups) and group.parent_index != group_index:
            groups[group.parent_index].children.link(collection)
        else:
            root.children.link(collection)
    return tuple(groups)


def _assign_skin(
    mesh_object: bpy.types.Object,
    geometry,
    bone_names: tuple[str, ...],
    armature_object: bpy.types.Object | None,
) -> None:
    if (
        armature_object is None
        or not geometry.weights
        or not geometry.bone_indices
    ):
        return

    groups: dict[int, bpy.types.VertexGroup] = {}
    for vertex_index, (weights, bone_indices) in enumerate(
        zip(geometry.weights, geometry.bone_indices)
    ):
        valid = [
            (bone_index, max(0.0, weight))
            for bone_index, weight in zip(bone_indices, weights)
            if 0 <= bone_index < len(bone_names) and weight > 0.0
        ]
        total = sum(weight for _bone_index, weight in valid)
        if total <= 1e-12:
            continue
        for bone_index, weight in valid:
            group = groups.get(bone_index)
            if group is None:
                group = mesh_object.vertex_groups.new(name=bone_names[bone_index])
                groups[bone_index] = group
            group.add((vertex_index,), weight / total, "REPLACE")

    if not groups:
        return
    modifier = mesh_object.modifiers.new("MGS4 Armature", "ARMATURE")
    modifier.object = armature_object
    mesh_object.parent = armature_object


def _apply_mesh_attributes(
    mesh: bpy.types.Mesh,
    geometry,
) -> None:
    if mesh.polygons:
        mesh.polygons.foreach_set(
            "use_smooth",
            np.ones(len(mesh.polygons), dtype=np.bool_),
        )

    if geometry.normals and len(geometry.normals) == len(mesh.vertices):
        normals = _game_vectors(geometry.normals)
        mesh.normals_split_custom_set_from_vertices(normals)

    loop_vertex_indices = np.empty(len(mesh.loops), dtype=np.int32)
    if mesh.loops:
        mesh.loops.foreach_get("vertex_index", loop_vertex_indices)

    for layer_index, source_uvs in enumerate(geometry.uv_layers):
        uv_layer = mesh.uv_layers.new(name=f"UV{layer_index}")
        source = np.asarray(source_uvs, dtype=np.float32)
        corner_uvs = np.ascontiguousarray(source[loop_vertex_indices])
        corner_uvs[:, 1] = 1.0 - corner_uvs[:, 1]
        uv_layer.data.foreach_set("uv", corner_uvs.ravel())

    if geometry.colors:
        color_attribute = mesh.color_attributes.new(
            name="Color",
            type="FLOAT_COLOR",
            domain="CORNER",
        )
        source_colors = np.asarray(geometry.colors, dtype=np.float32)
        corner_colors = np.ascontiguousarray(
            source_colors[loop_vertex_indices]
        )
        color_attribute.data.foreach_set("color", corner_colors.ravel())

    if geometry.tangents:
        tangent_attribute = mesh.attributes.new(
            name="MGS4_Tangent",
            type="FLOAT_VECTOR",
            domain="POINT",
        )
        tangents = _game_vectors(geometry.tangents)
        tangent_attribute.data.foreach_set("vector", tangents.ravel())


def _create_mesh_data(
    name: str,
    geometry,
    scale: float,
    material_slots: dict[int, int],
) -> bpy.types.Mesh:
    mesh = bpy.data.meshes.new(name)
    vertices = _game_vectors(geometry.vertices, scale)
    triangles = np.asarray(
        geometry.triangles,
        dtype=np.int32,
    ).reshape((-1, 3))
    # MDN front faces are clockwise; Blender expects counter-clockwise. Without
    # this, face normals oppose the imported custom normals.
    triangles = triangles[:, (0, 2, 1)]

    mesh.vertices.add(len(vertices))
    if len(vertices):
        mesh.vertices.foreach_set("co", vertices.ravel())

    loop_count = triangles.size
    mesh.loops.add(loop_count)
    if loop_count:
        mesh.loops.foreach_set("vertex_index", triangles.ravel())

    polygon_count = len(triangles)
    mesh.polygons.add(polygon_count)
    if polygon_count:
        mesh.polygons.foreach_set(
            "loop_start",
            np.arange(0, loop_count, 3, dtype=np.int32),
        )
        mesh.polygons.foreach_set(
            "loop_total",
            np.full(polygon_count, 3, dtype=np.int32),
        )
        # Assign materials before validation, which removes duplicate faces and
        # would otherwise leave the remaining indices out of step.
        mesh.polygons.foreach_set(
            "material_index",
            np.fromiter(
                (
                    material_slots.get(material_index, 0)
                    for material_index in geometry.triangle_materials
                ),
                dtype=np.int32,
                count=polygon_count,
            ),
        )

    mesh.validate(clean_customdata=False)
    mesh.update(calc_edges=True)
    _apply_mesh_attributes(mesh, geometry)
    return mesh


def import_mdn_model(
    context: bpy.types.Context,
    model: MdnModel,
    *,
    name: str,
    scale: float = 0.001,
    resolver: TextureResolver | None = None,
    preferred_region: str = "common",
    parent_collection: bpy.types.Collection | None = None,
    material_options: MaterialImportOptions | None = None,
) -> ModelImportResult:
    material_options = material_options or MaterialImportOptions()
    model, object_alpha_modes = _split_object_alpha_materials(model)
    model = _complete_environment_uv_layers(model)
    warnings: list[str] = []
    root = bpy.data.collections.new(name)
    (parent_collection or context.collection).children.link(root)
    root["mgs4_filename_hash"] = uint32_to_int32(model.header.filename_hash)
    root["mgs4_scale"] = scale
    root["mgs4_layer_mode"] = material_options.layer_mode
    root["mgs4_use_vertex_color"] = material_options.use_vertex_color
    root["mgs4_use_vertex_alpha"] = material_options.use_vertex_alpha
    root["mgs4_highlight_missing_textures"] = (
        material_options.highlight_missing_textures
    )

    materials = _build_materials(
        model,
        resolver,
        preferred_region,
        warnings,
        material_options,
        object_alpha_modes,
    )
    armature_object, bone_names = _create_armature(model, name, scale, root)
    group_collections = _create_group_collections(model, root)
    objects = []

    for mesh_index, geometry in enumerate(model.meshes):
        mesh_name = f"{name}_Mesh_{mesh_index:03d}"
        used_materials = sorted(
            {
                material_index
                for material_index in geometry.triangle_materials
                if 0 <= material_index < len(materials)
            }
        )
        mesh = _create_mesh_data(
            mesh_name,
            geometry,
            scale,
            {
                material_index: slot
                for slot, material_index in enumerate(used_materials)
            },
        )
        for material_index in used_materials:
            mesh.materials.append(materials[material_index])

        mesh_object = bpy.data.objects.new(mesh_name, mesh)
        target_collection = (
            group_collections[geometry.info.group_index]
            if 0 <= geometry.info.group_index < len(group_collections)
            else root
        )
        target_collection.objects.link(mesh_object)
        mesh_object["mgs4_mesh_index"] = mesh_index
        mesh_object["mgs4_flags"] = uint32_to_int32(geometry.info.flags)
        mesh_object["mgs4_group_index"] = geometry.info.group_index
        mesh_object["mgs4_skin_index"] = geometry.info.skin_index
        mesh_object["mgs4_position"] = list(geometry.info.position)
        default_hidden = _is_helper_mesh(model, geometry)
        mesh_object["mgs4_default_hidden"] = default_hidden
        mesh_object.hide_viewport = default_hidden
        mesh_object.hide_render = default_hidden
        _assign_skin(mesh_object, geometry, bone_names, armature_object)
        objects.append(mesh_object)

    if armature_object is not None:
        objects.insert(0, armature_object)
    return ModelImportResult(
        collection=root,
        armature=armature_object,
        objects=tuple(objects),
        warnings=tuple(dict.fromkeys(warnings)),
    )


def _set_fcurve_keys(
    channel_bag,
    data_path: str,
    values: Iterable[tuple[float, tuple[float, ...]]],
    component_count: int,
    group_name: str,
) -> int:
    rows = tuple(values)
    if not rows:
        return 0
    for component in range(component_count):
        curve = channel_bag.fcurves.new(
            data_path,
            index=component,
            group_name=group_name,
        )
        curve.keyframe_points.add(len(rows))
        coordinates = []
        for frame, value in rows:
            coordinates.extend((frame, value[component]))
        curve.keyframe_points.foreach_set("co", coordinates)
        for point in curve.keyframe_points:
            point.interpolation = "LINEAR"
        curve.update()
    return component_count


def _continuous_quaternions(
    keys: tuple[QuaternionKey, ...],
) -> tuple[tuple[float, tuple[float, float, float, float]], ...]:
    output = []
    previous = None
    for key in keys:
        quaternion = key.value
        if previous is not None:
            dot = sum(left * right for left, right in zip(previous, quaternion))
            if dot < 0.0:
                quaternion = tuple(-component for component in quaternion)
        output.append((float(key.frame), quaternion))
        previous = quaternion
    return tuple(output)


def _pose_translation(
    pose_bone: bpy.types.PoseBone,
    value: tuple[float, float, float],
    scale: float,
) -> tuple[float, float, float]:
    target = Vector(_game_vector(value, scale))
    delta = target - pose_bone.bone.head_local
    local = pose_bone.bone.matrix_local.to_3x3().inverted_safe() @ delta
    return tuple(local)


def _action_name(archive_name: str | None, clip) -> str:
    archive_label = (
        Path(archive_name).stem.upper()
        if archive_name
        else "MGS4"
    )
    return (
        f"{archive_label}_{clip.source_index:04d}_"
        f"{clip.name_hash:08X}"
    )


def _clip_frame_range(clip) -> tuple[float, float]:
    frames = [
        key.frame
        for track in clip.tracks
        for keys in (track.translations, track.rotations)
        for key in keys
    ]
    start = float(min(frames)) if frames else 0.0
    end = max(float(clip.frame_count), float(max(frames)) if frames else 0.0)
    return start, end


def import_motion_archive(
    context: bpy.types.Context,
    armature_object: bpy.types.Object,
    archive: MotionArchive,
    *,
    scale: float = 0.001,
    max_actions: int = 0,
    archive_name: str | None = None,
) -> MotionImportResult:
    if armature_object.type != "ARMATURE":
        raise ValueError("MGS4 motions require an armature object")

    animation_data = armature_object.animation_data_create()
    available_bones = set(armature_object.pose.bones.keys())
    missing_bones: set[str] = set()
    actions = []
    skipped_clips = 0
    animated_bones: set[str] = set()

    for clip in archive.clips:
        if max_actions > 0 and len(actions) >= max_actions:
            skipped_clips += 1
            continue

        frame_start, frame_end = _clip_frame_range(clip)
        action = bpy.data.actions.new(_action_name(archive_name, clip))
        action.use_fake_user = True
        action.use_frame_range = True
        action.frame_start = frame_start
        action.frame_end = frame_end
        action["mgs4_archive_name"] = Path(archive_name).stem if archive_name else ""
        action["mgs4_clip_index"] = clip.source_index
        action["mgs4_name_hash"] = uint32_to_int32(clip.name_hash)
        action["mgs4_flags"] = uint32_to_int32(clip.flags)
        action["mgs4_base_tick"] = clip.base_tick
        action["mgs4_frame_start"] = frame_start
        action["mgs4_frame_count"] = clip.frame_count
        action["mgs4_fps"] = 60
        slot = action.slots.new(id_type="OBJECT", name=armature_object.name)
        slot.select = True
        slot.show_expanded = True
        layer = action.layers.new("MGS4 Motion")
        strip = layer.strips.new(type="KEYFRAME")
        channel_bag = strip.channelbags.new(slot)
        curve_count = 0

        for track in clip.tracks:
            bone_name = hash_name(track.bone_hash)
            if bone_name not in available_bones:
                missing_bones.add(bone_name)
                continue
            pose_bone = armature_object.pose.bones[bone_name]
            pose_bone.rotation_mode = "QUATERNION"
            animated_bones.add(bone_name)
            escaped_name = bpy.utils.escape_identifier(bone_name)
            base_path = f'pose.bones["{escaped_name}"]'

            translations = tuple(
                (
                    float(key.frame),
                    _pose_translation(pose_bone, key.value, scale),
                )
                for key in track.translations
            )
            curve_count += _set_fcurve_keys(
                channel_bag,
                f"{base_path}.location",
                translations,
                3,
                bone_name,
            )
            curve_count += _set_fcurve_keys(
                channel_bag,
                f"{base_path}.rotation_quaternion",
                _continuous_quaternions(track.rotations),
                4,
                bone_name,
            )

        if curve_count == 0:
            bpy.data.actions.remove(action)
            skipped_clips += 1
            continue
        for group in channel_bag.groups:
            group.show_expanded = True
        actions.append(action)

    if actions:
        animation_data.action = actions[0]
        animation_data.action_slot = actions[0].slots[0]
        context.scene.render.fps = 60
        context.scene.frame_start = round(actions[0].frame_start)
        context.scene.frame_end = round(actions[0].frame_end)
        context.scene.frame_set(context.scene.frame_start)
        for pose_bone in armature_object.pose.bones:
            pose_bone.select = pose_bone.name in animated_bones

    return MotionImportResult(
        actions=tuple(actions),
        skipped_clips=skipped_clips,
        missing_bones=tuple(sorted(missing_bones)),
        omitted_clips=max(0, archive.source_motion_count - len(archive.clips)),
    )

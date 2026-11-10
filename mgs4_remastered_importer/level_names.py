from __future__ import annotations

from typing import Final


STAGE_AREA_NAMES: Final[dict[str, str]] = {
    "stage00/mg_extra": "Internal: Extra Shared Assets",
    "stage00/r_sna01": "Internal: Snake Resident Assets",
    "stage00/s00a10l": "Cemetery (Epilogue)",
    "stage00/s10a10l": "Act 1: Liquid Sun Mission Briefing",
    "stage00/s10a20l": "Act 2: Solid Sun Mission Briefing",
    "stage00/s10a30l": "Act 3: Third Sun Mission Briefing",
    "stage00/s10a40l": "Act 4: Twin Suns Mission Briefing",
    "stage00/s30a00l": "Wedding",
    "stage00/s30a10l": "Hospital",
    "stage01/s00a00l": "Cemetery (Prologue)",
    "stage01/s01a00l": "Ground Zero",
    "stage01/s01a05l": "Red Zone NW Sector",
    "stage01/s01a10l": "Red Zone",
    "stage01/s01a20l": "Militia Safe House",
    "stage01/s01a30l": "Urban Ruins",
    "stage01/s01a40l": "Advent Palace / Advent Palace Garage",
    "stage01/s01a50l": "Crescent Meridian",
    "stage01/s01a55l": "Crescent Meridian",
    "stage01/s01a57l": "Millennium Park",
    "stage01/s01a60l": "Base Camp",
    "stage02/s02a10l": "Cove Valley Village",
    "stage02/s02a20l": "Power Station",
    "stage02/s02a25l": "Power Station",
    "stage02/s02a30l": "Confinement Facility",
    "stage02/s02a40l": "Vista Mansion",
    "stage02/s02a50l": "Research Lab",
    "stage02/s02a60l": "Mountain Trail / Mountain Trail Riverside",
    "stage02/s02a70l": "Vamp Ambush",
    "stage02/s02a73l": "Stryker Escape",
    "stage02/s02a75l": "Stryker Escape",
    "stage02/s02a78l": "Stryker Escape",
    "stage02/s02a80l": "High Woodlands Highway",
    "stage02/s02a85l": "Marketplace Entrance",
    "stage02/s02a90l": "Marketplace",
    "stage02/s02a95l": "Marketplace Plaza",
    "stage03/s03a00l": "Eastern Europe Station",
    "stage03/s03a10l": "Midtown: Resistance Tail",
    "stage03/s03a15l": "Midtown: Resistance Tail",
    "stage03/s03a16l": "Midtown: Canals",
    "stage03/s03a20l": "Midtown: Plaza",
    "stage03/s03a25l": "Midtown N Sector",
    "stage03/s03a30l": "Church Courtyard",
    "stage03/s03a35l": "Motorcycle Chase",
    "stage03/s03a40l": "Motorcycle Chase",
    "stage03/s03a50l": "Raging Raven Ambush",
    "stage03/s03a60l": "Motorcycle Chase",
    "stage03/s03a65l": "Echo's Beacon",
    "stage03/s03a70l": "Echo's Beacon",
    "stage03/s03a90l": "Volta River",
    "stage04/s04a05l": "Metal Gear Solid Flashback",
    "stage04/s04a10l": "Snowfield / Heliport / Tank Hangar / Canyon",
    "stage04/s04a20l": "Nuclear Warhead Storage Building",
    "stage04/s04a30l": "Snowfield & Communications Tower",
    "stage04/s04a40l": (
        "Blast Furnace / Casting Facility South / Casting Facility North"
    ),
    "stage04/s04a50l": "Underground Base",
    "stage04/s04a60l": "Underground Supply Tunnel",
    "stage04/s04a65l": "Surface Tunnel: REX Escape",
    "stage04/s04a68l": "Port Area",
    "stage04/s04a70l": "Port Area: REX vs. RAY",
    "stage04/s04a75l": "Outer Haven Arrival",
    "stage05/s05a10l": "Ship Bow",
    "stage05/s05a20l": "Command Center / Missile Hangar",
    "stage05/s05a30l": "Microwave Corridor",
    "stage05/s05a40l": "GW",
    "stage05/s05a45l": "Liquid Ocelot: Prelude",
    "stage05/s05a50l": "Liquid Ocelot",
    "stage05/s05a55l": "Liquid Ocelot: Aftermath",
    "stage05/s20a00l": "USS Missouri",
    "stage05/s20a10l": "USS Missouri vs. Outer Haven",
    "stage05/s20a20l": "Campbell's Room",
}

STAGE_AREA_ALIASES: Final[dict[str, tuple[str, ...]]] = {
    "stage00/s00a10l": ("Ending Cemetery",),
    "stage00/s10a10l": ("Nomad Mission Briefing",),
    "stage00/s10a20l": ("Nomad: South America Briefing",),
    "stage00/s10a30l": ("Nomad: Eastern Europe Briefing",),
    "stage00/s10a40l": ("Nomad: Shadow Moses Briefing",),
    "stage01/s00a00l": ("Prologue Cemetery",),
    "stage01/s01a00l": ("Middle East Infiltration",),
    "stage01/s01a05l": (
        "Middle East Infiltration",
        "Red Zone Outskirts",
    ),
    "stage01/s01a20l": ("Militia Safehouse",),
    "stage01/s01a40l": ("Advent Palace",),
    "stage01/s01a60l": ("Liquid's Encampment",),
    "stage03/s03a25l": ("Midtown: North Sector",),
    "stage04/s04a65l": ("REX Escape",),
}

MISSION_NAMES: Final[dict[str, str]] = {
    "stage00/s00": "Epilogue: Cemetery",
    "stage00/s10": "Mission Briefings",
    "stage00/s30": "Epilogue",
    "stage01/s00": "Prologue: Cemetery",
    "stage01/s01": "Act 1: Liquid Sun",
    "stage02/s02": "Act 2: Solid Sun",
    "stage03/s03": "Act 3: Third Sun",
    "stage04/s04": "Act 4: Twin Suns",
    "stage05/s05": "Act 5: Old Sun",
    "stage05/s20": "USS Missouri / Outer Haven",
}


def _level_key(virtual_path: str) -> str:
    parts = virtual_path.replace("\\", "/").rstrip("/").lower().split("/")
    if len(parts) < 2:
        return ""
    return "/".join(parts[-2:])


def stage_area_name(virtual_path: str) -> str:
    return STAGE_AREA_NAMES.get(_level_key(virtual_path), "")


def stage_area_aliases(virtual_path: str) -> tuple[str, ...]:
    return STAGE_AREA_ALIASES.get(_level_key(virtual_path), ())


def mission_name(virtual_path: str) -> str:
    return MISSION_NAMES.get(_level_key(virtual_path), "")


def mission_name_for_stage(virtual_path: str) -> str:
    key = _level_key(virtual_path)
    if not key:
        return ""
    chapter, code = key.split("/", 1)
    mission_code, separator, _area = code.partition("a")
    if not separator:
        return ""
    return MISSION_NAMES.get(f"{chapter}/{mission_code}", "")


def stage_area_label(virtual_path: str) -> str:
    parts = virtual_path.replace("\\", "/").rstrip("/").split("/")
    if len(parts) < 2:
        return virtual_path
    chapter, code = parts[-2:]
    name = stage_area_name(virtual_path)
    if not name:
        return f"{chapter} / {code}"
    context = mission_name_for_stage(virtual_path) or chapter
    return f"{name}  ({code})  [{context}]"


def mission_label(virtual_path: str) -> str:
    parts = virtual_path.replace("\\", "/").rstrip("/").split("/")
    if len(parts) < 2:
        return virtual_path
    chapter, code = parts[-2:]
    name = mission_name(virtual_path)
    if not name:
        return f"{chapter} / {code} mission"
    return f"{name}  ({code})  [{chapter}]"

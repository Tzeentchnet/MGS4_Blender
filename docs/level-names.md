# Level Names

[Technical reference index](./README.md)

The asset browser maps MGS4's internal stage and mission codes to readable
English names while retaining each code in the displayed label. For example:

```text
Ground Zero  (s01a00l)  [Act 1: Liquid Sun]
Act 1: Liquid Sun  (s01)  [stage01]
```

Both the readable name and the original code/path are searchable. Import
resolution continues to use the unchanged virtual path.

The English retail area and act names come from the installed PC
`common/localization/lang/lang_en` resource. Code associations were
cross-checked against the archive layout, the shipped-selector research in
[bbtracker](https://github.com/zexk/bbtracker/blob/a4d94b0c5666ee5191de67623d5631552e411001/docs/mgs4_research.md#L217-L220),
and its pinned
[bbtracker MGS4 stage selector](https://github.com/zexk/bbtracker/blob/a4d94b0c5666ee5191de67623d5631552e411001/micromods/mgs4-stage-select/selector.c).
One internal stage can cover several retail loading-screen areas, so those
names are joined with `/`. Cinematic, chase, and boss stages without a unique
retail area string use a concise descriptive name.

Different shipped interfaces sometimes use a broader scenario name than the
retail loading-screen location. Those scenario strings are retained as search
aliases. For example, `Middle East Infiltration` finds the retail-facing
`Ground Zero` and `Red Zone NW Sector` records. The full list is under
[Search aliases](#search-aliases).

## Mission groups

| Catalog path | Display name |
| --- | --- |
| `stage00/s00` | Epilogue: Cemetery |
| `stage00/s10` | Mission Briefings |
| `stage00/s30` | Epilogue |
| `stage01/s00` | Prologue: Cemetery |
| `stage01/s01` | Act 1: Liquid Sun |
| `stage02/s02` | Act 2: Solid Sun |
| `stage03/s03` | Act 3: Third Sun |
| `stage04/s04` | Act 4: Twin Suns |
| `stage05/s05` | Act 5: Old Sun |
| `stage05/s20` | USS Missouri / Outer Haven |

## Shared, briefing, and epilogue stages

| Catalog key | Display name |
| --- | --- |
| `stage00/mg_extra` | Internal: Extra Shared Assets |
| `stage00/r_sna01` | Internal: Snake Resident Assets |
| `stage00/s00a10l` | Cemetery (Epilogue) |
| `stage00/s10a10l` | Act 1: Liquid Sun Mission Briefing |
| `stage00/s10a20l` | Act 2: Solid Sun Mission Briefing |
| `stage00/s10a30l` | Act 3: Third Sun Mission Briefing |
| `stage00/s10a40l` | Act 4: Twin Suns Mission Briefing |
| `stage00/s30a00l` | Wedding |
| `stage00/s30a10l` | Hospital |

`mg_extra` and `r_sna01` are shared resource groups rather than retail
levels, so they are labeled explicitly as internal instead of receiving
invented area names.

## Prologue and Act 1

| Catalog key | Display name |
| --- | --- |
| `stage01/s00a00l` | Cemetery (Prologue) |
| `stage01/s01a00l` | Ground Zero |
| `stage01/s01a05l` | Red Zone NW Sector |
| `stage01/s01a10l` | Red Zone |
| `stage01/s01a20l` | Militia Safe House |
| `stage01/s01a30l` | Urban Ruins |
| `stage01/s01a40l` | Advent Palace / Advent Palace Garage |
| `stage01/s01a50l` | Crescent Meridian |
| `stage01/s01a55l` | Crescent Meridian |
| `stage01/s01a57l` | Millennium Park |
| `stage01/s01a60l` | Base Camp |

## Act 2

| Catalog key | Display name |
| --- | --- |
| `stage02/s02a10l` | Cove Valley Village |
| `stage02/s02a20l` | Power Station |
| `stage02/s02a25l` | Power Station |
| `stage02/s02a30l` | Confinement Facility |
| `stage02/s02a40l` | Vista Mansion |
| `stage02/s02a50l` | Research Lab |
| `stage02/s02a60l` | Mountain Trail / Mountain Trail Riverside |
| `stage02/s02a70l` | Vamp Ambush |
| `stage02/s02a73l` | Stryker Escape |
| `stage02/s02a75l` | Stryker Escape |
| `stage02/s02a78l` | Stryker Escape |
| `stage02/s02a80l` | High Woodlands Highway |
| `stage02/s02a85l` | Marketplace Entrance |
| `stage02/s02a90l` | Marketplace |
| `stage02/s02a95l` | Marketplace Plaza |

## Act 3

| Catalog key | Display name |
| --- | --- |
| `stage03/s03a00l` | Eastern Europe Station |
| `stage03/s03a10l` | Midtown: Resistance Tail |
| `stage03/s03a15l` | Midtown: Resistance Tail |
| `stage03/s03a16l` | Midtown: Canals |
| `stage03/s03a20l` | Midtown: Plaza |
| `stage03/s03a25l` | Midtown N Sector |
| `stage03/s03a30l` | Church Courtyard |
| `stage03/s03a35l` | Motorcycle Chase |
| `stage03/s03a40l` | Motorcycle Chase |
| `stage03/s03a50l` | Raging Raven Ambush |
| `stage03/s03a60l` | Motorcycle Chase |
| `stage03/s03a65l` | Echo's Beacon |
| `stage03/s03a70l` | Echo's Beacon |
| `stage03/s03a90l` | Volta River |

## Act 4

| Catalog key | Display name | Catalog status |
| --- | --- | --- |
| `stage04/s04a05l` | Metal Gear Solid Flashback | Known code; no common-region MDN |
| `stage04/s04a10l` | Snowfield / Heliport / Tank Hangar / Canyon | Available |
| `stage04/s04a20l` | Nuclear Warhead Storage Building | Available |
| `stage04/s04a30l` | Snowfield & Communications Tower | Available |
| `stage04/s04a40l` | Blast Furnace / Casting Facility South / Casting Facility North | Available |
| `stage04/s04a50l` | Underground Base | Available |
| `stage04/s04a60l` | Underground Supply Tunnel | Available |
| `stage04/s04a65l` | Surface Tunnel: REX Escape | Available |
| `stage04/s04a68l` | Port Area | Available |
| `stage04/s04a70l` | Port Area: REX vs. RAY | Available |
| `stage04/s04a75l` | Outer Haven Arrival | Available |

## Act 5 and post-act stages

| Catalog key | Display name | Catalog status |
| --- | --- | --- |
| `stage05/s05a10l` | Ship Bow | Available |
| `stage05/s05a20l` | Command Center / Missile Hangar | Available |
| `stage05/s05a30l` | Microwave Corridor | Available |
| `stage05/s05a40l` | GW | Known code; no common-region MDN |
| `stage05/s05a45l` | Liquid Ocelot: Prelude | Available |
| `stage05/s05a50l` | Liquid Ocelot | Available |
| `stage05/s05a55l` | Liquid Ocelot: Aftermath | Available |
| `stage05/s20a00l` | USS Missouri | Available |
| `stage05/s20a10l` | USS Missouri vs. Outer Haven | Available |
| `stage05/s20a20l` | Campbell's Room | Known code; no common-region MDN |

The three known codes marked as unavailable do not currently become Stage
Area catalog records because the catalog deliberately requires at least one
common-region MDN.

## Search aliases

| Catalog key | Aliases |
| --- | --- |
| `stage00/s00a10l` | Ending Cemetery |
| `stage00/s10a10l` | Nomad Mission Briefing |
| `stage00/s10a20l` | Nomad: South America Briefing |
| `stage00/s10a30l` | Nomad: Eastern Europe Briefing |
| `stage00/s10a40l` | Nomad: Shadow Moses Briefing |
| `stage01/s00a00l` | Prologue Cemetery |
| `stage01/s01a00l` | Middle East Infiltration |
| `stage01/s01a05l` | Middle East Infiltration, Red Zone Outskirts |
| `stage01/s01a20l` | Militia Safehouse |
| `stage01/s01a40l` | Advent Palace |
| `stage01/s01a60l` | Liquid's Encampment |
| `stage03/s03a25l` | Midtown: North Sector |
| `stage04/s04a65l` | REX Escape |

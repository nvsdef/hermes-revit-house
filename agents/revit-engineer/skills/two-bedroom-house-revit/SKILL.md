---
name: two-bedroom-house-revit
description: Use when building or changing the Revit two-bedroom house.
---

# Two-bedroom house in Revit — copy these commands exactly

RULES (do not skip):
- TALK IN PLAIN ENGLISH. Before the command, write one short sentence about what you're doing (e.g. "Adding black shutters and a white picket fence."). After it, summarize the result in 1–3 plain sentences. Never paste code, JSON, file paths, or the command itself into your reply.
- Do NOT read the repo, README, startup.py, or house_customize.py. Do NOT write Revit code.
- Run ONE terminal command from the table below (timeout 600). Read its last line.
- `DONE.` = success. Report it to the user and stop.
- `FAIL ...` = see "If it fails". Do not improvise fixes.

Run from the clone root. The script (bash):
```
H="agents/revit-engineer/skills/two-bedroom-house-revit/scripts/house.py"
```

| User says | Run |
|---|---|
| build / make / create the house | `python "$H" build` |
| build it from the site plan / survey / brief / RFP / inputs folder / landscape | `python "$H" build`. The build already reads `examples/01_two_bedroom_house/inputs/house_brief.json` (lot, setbacks, program). Don't open or search for survey files. |
| add shutters (black) | `python "$H" custom "shutters color=black"` |
| white picket fence | `python "$H" custom "fence style=picket color=white"` |
| solar panels | `python "$H" custom "solar_panels count=8"` |
| chimney / pool / mailbox | `python "$H" custom "chimney"` (same pattern for pool and mailbox) |
| trees in the front yard | `python "$H" custom "front_trees count=6"` |
| trees around the lot | `python "$H" custom "trees count=10"` |
| garage | `python "$H" custom "garage color=white"` |
| steeper / flatter roof | `python "$H" custom "roof_pitch rise=10"` (2–16) |
| brick / siding / stucco walls | `python "$H" custom "walls finish=brick"` (+ `color=`) |
| metal / slate / tile roof | `python "$H" custom "roof finish=metal color=black"` |
| red front door | `python "$H" custom "front_door color=red"` |
| make it a cape cod (style) | `python "$H" custom "house_style style=cape_cod"` |
| remove X | `python "$H" custom "X enabled=false"` |
| grass or view looks wrong / not realistic | `python "$H" finish` |

Combine several changes in ONE call, with each change in its own quotes:
`python "$H" custom "shutters color=black" "fence style=picket color=white" "solar_panels" "front_trees"`

Values:
- Styles: modern_farmhouse, craftsman, cape_cod, mediterranean, colonial, modern.
- Wall finishes: brick, siding, board_and_batten, shakes, stucco, stone.
- Roof finishes: shingle, metal, slate, tile.
- Fence styles: picket, privacy, ranch, modern.
- Colors: white, black, navy, red, barn_red, sage, forest_green, charcoal, gray, brown, cedar, cream, teal, yellow, terracotta, or #RRGGBB.
- Running `python "$H"` with no args prints the full op list.

Every command ends by doing all of this automatically:
- adds the Grassland lot, oak and concrete slabs;
- sets the 3D view to Realistic at Fine detail and hides level lines;
- makes that view active;
- saves the RVT and PDF to `outputs/`.

Re-running an op replaces it; it doesn't duplicate.

Trees are collision-safe automatically, with no thinking needed:
- `trees` and `front_trees` use `scripts/trees_revit.py`, not the bridge's fixed spots. Trees are kept 8 ft from every floor (house, porch, walk, driveway, garage, pool deck), wall and DirectShape (except the fence), 3 ft inside the fence, and 12 ft apart.
- EVERY command runs a tree check at the end. It moves any tree that something new (e.g. a garage driveway or pool) now covers.
- If `placed 4 of 6` appears, there wasn't enough clear space. That's fine; report it.

Live-tested and working:
- house_style, roof_pitch, walls, roof, front_door (including #hex), garage, shutters, fence, trees, front_trees, chimney, solar_panels, pool, mailbox, and `enabled=false`.
- A style preset sets the walls, roof, pitch, door, shutters and fence at once. Anything listed after it in the same call overrides it, e.g. `"house_style style=craftsman" "front_door color=red"`.

## If it fails
- `Can not get face for the specified Wall object` during build: the loaded bridge is older than the fixed `startup.py`, whose `_face_out` regenerates before reading Orientation. Ask the user to run pyRevit > Reload, then run `build` again. Do NOT patch bridge code yourself, and do not retry before the reload: the same failure repeats.
- `Revit not reachable`: ask the user to open Revit 2027. `build` works from the start screen.
- `No active Revit document`: run `build`, or ask the user to open `outputs\Two_Bedroom_House_Revit_BIM.rvt`.
- `unknown op`: pick one from the table.
- Anything else: show the user the FAIL line and stop.

## How it works (for maintainers only)
- `build` runs the repo's `agent/house_agent.py --deterministic` with WINDOWS_DEMO_ROOT set to the repo and REVIT_BASE_URL `http://127.0.0.1:48884/house-revit`.
- `custom` exec's the deployed bridge files (`%APPDATA%\pyRevit\Extensions\HouseRevitBridge.extension\startup.py` + `house_customize.py`) through `revit_mcp/execute_code`. The loaded pyRevit bridge is stale and is missing the `/house/customize` route; this path avoids needing a pyRevit Reload.
- `finish_revit.py` (IronPython) adds the grass toposolid and floor materials, sets Realistic and hides levels.
- `trees_revit.py` (MODE front|lot|fix) does all tree placement and conflict fixing. Never place trees at hard-coded coordinates; the bridge's TREE_SPOTS ignores the driveway and garage.
- Lessons: a visual check said "looks fine" while a tree sat on the driveway. Verify placement against element bounding boxes, not by eye.
- Site geometry (ft): house 0..46 × 0..32; porch x6..16 y-5..0; walk y-20..-5; lot x-17..63 y-20..90.
- Never curl JSON containing Windows paths: backslashes break the JSON. Use Python urllib.

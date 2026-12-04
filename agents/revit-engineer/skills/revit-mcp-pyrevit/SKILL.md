---
name: revit-mcp-pyrevit
description: Use when connecting to or diagnosing the Revit MCP.
---

# Revit MCP via pyRevit

> Building or customizing THE HOUSE (shutters, fence, trees, solar, roof, style...)? Stop here. Load `two-bedroom-house-revit` and run ONE command from its table.

Chain: Hermes --stdio--> `mcp/revit-mcp-server/main.py` (Demolinator/revit-mcp-server, MIT) --HTTP :48884--> pyRevit Routes --> extension `%APPDATA%\pyRevit\Extensions\revit-mcp-python.extension` (startup.py + revit_mcp/) --> Revit API.

## Reference setup (see docs/SETUP.md)
- Revit 2027; pyRevit 7.1.0 per-user (`%APPDATA%\pyRevit-Master`), CLI `%APPDATA%\pyRevit-Master\bin\pyrevit.exe`.
- Server repo: `mcp/revit-mcp-server` (uv venv; `uv run --group dev pytest`).
- Hermes profile `house-demo`: mcp server `revit` added via `hermes -p house-demo mcp add` (agent cannot edit config.yaml directly).

## Health check (do first)
`curl http://localhost:48884/revit_mcp/status/` -> expect `status: active`, `failed_modules: []`.
- Connection refused: Revit closed or Routes off (`pyrevit configs routes enable`).
- `RouteHandlerNotDefinedException`: extension not loaded -> see pitfalls, then pyRevit tab > Reload.
- Tools need an open project, not the start screen.

## Pitfalls
- pyRevit 7 does NOT load an extension that is a directory junction. Copy the files (extension.json, startup.py, revit_mcp/) into `%APPDATA%\pyRevit\Extensions\revit-mcp-python.extension`; re-copy after `git pull`.
- extension.json has `default_enabled: False`: run `pyrevit extensions enable revit-mcp-python`.
- Folder name must be `<name>.extension`; config key is `[revit-mcp-python.extension]`.
- pyRevit installer needs Revit closed; silent: `pyRevit_x_signed.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`.
- Reload is a user GUI action (pyRevit tab > Reload); ask the user.
- 3D views look like wireframe/flat outlines when (a) the view's DisplayStyle isn't Realistic, or (b) elements use materials-less types ("Generic - 12" floor) or are just model lines (a lot boundary is lines, not grass). Fix: `view.DisplayStyle = DB.DisplayStyle.Realistic` (detach ViewTemplateId first), Fine detail; use a Grassland `DB.Toposolid.Create(doc, loops, points, type, level)` for lawn; duplicate a floor type and `SetMaterialId(0, mat)` for concrete. `FloorType` can't be applied via ChangeTypeId to a Toposolid (and vice versa).
- TwoBedroomHouseDemo bridge (`HouseRevitBridge`) deploys to `%APPDATA%\pyRevit\Extensions\HouseRevitBridge.extension` (copy of repo `revit/HouseRevitBridge.extension`); after editing, copy and ask user to pyRevit Reload. Its `_ensure_3d`/`/house/refresh` enforce Realistic; `/house/validate` checks `realistic_3d` and `grass_site`.
- House customization lives in `house_customize.py` (exec'd per call by `/house/customize`; no reload needed). Custom geometry = DirectShape (GenericModel) with `ApplicationId='HouseDemo'`, `ApplicationDataId=<feature>` so re-runs delete+rebuild. Revit-element features (garage walls/roof/floors) carry Mark `HOUSE-GARAGE`.
- Recoloring materials: Prism library appearance assets (siding/metal/slate) LOCK `common_Tint_*` on the connected bitmap. Instead, check `IsEditable()`, then `RemoveConnectedAsset()` on `opaque_albedo`/`surface_albedo` and `SetValueAsColor`. Generic assets: set `generic_diffuse`. Find library assets by their `description` property (e.g. 'Clapboards - Smooth - 6"'), not by `Name` (Prism-xxxx). Stale appearance elements keep old colors, so delete and recreate them when the logic changes.
- Walls drawn counter-clockwise put Finish1 (exterior) facing INWARD: the cladding is invisible and you see gypsum. Flip any wall whose `Orientation` points toward the footprint centre.
- Verify visuals: `doc.ExportImage` of the 3D view to PNG, then sample pixels with PIL (vision answers about colors are unreliable).
- Ad-hoc code: POST JSON `{code}` to `http://localhost:48884/revit_mcp/execute_code/` from a Python helper (curl --data-binary @file fails on MSYS paths). Variables `doc`, `DB` are pre-bound.
- execute_revit_code is IronPython 2.7: no f-strings, feet units (mm/304.8), `DB.ElementId(System.Int64(n))`, runs in one transaction (don't open your own).

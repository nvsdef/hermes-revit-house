# Workstation setup

## Offline checks

From the repository root in PowerShell with Python 3.11+, Git and [uv](https://docs.astral.sh/uv/) installed:

```powershell
python -m unittest discover -s tests -v
Push-Location mcp/revit-mcp-server
uv sync --locked --group dev
uv run --locked pytest -q
uv run --locked python ../../scripts/check_stdio.py
Pop-Location
```

The first dependency sync may need internet. No Autodesk license, model API key, Hermes account or running Revit is needed for these checks. Tool discovery is not proof of a live Revit connection.

## Licensed workstation only

1. Use Windows, licensed Revit 2027 with the English-Imperial architectural template, doors/windows and material libraries, and [pyRevit](https://github.com/pyrevitlabs/pyRevit/releases) attached to Revit 2027 (reference version 7.1.0). Install with Revit closed. For chat install [Hermes](https://hermes-agent.nousresearch.com/docs/) with MCP support; reference CLI v0.21.3. Choose a local writable checkout. Use only one Revit process and one agent at a time.
2. Complete the offline dependency sync. Create a separate Hermes profile (`hermes profile create house-demo --no-alias`), configure your own model (`hermes -p house-demo setup`), and locate the new profile with `hermes profile show house-demo`. From the clone root run `python scripts/install.py --profile-home "<actual profile directory>"`. For deterministic replay without Hermes, use `python scripts/install.py` instead. It copies the two extensions under `%APPDATA%\pyRevit\Extensions`, and optionally the two skills. It refuses to replace differing installations. If upgrading, first move old copies outside **all** registered extension/skill folders. Do not use junctions or leave duplicate MCP extensions registered.
3. Enable Routes (`pyrevit configs routes enable`) and the MCP extension (`pyrevit extensions enable revit-mcp-python`). Ensure pyRevit is scanning the per-user Extensions directory, then restart Revit or use pyRevit > Reload. Open a disposable blank architectural project and dismiss dialogs. Run `python scripts/preflight.py`; both routes must pass. Connection refused: check Routes and restart. HTTP 404: check extension names and pyRevit startup output. Registration failures: resolve them before proceeding.
4. Register the stdio MCP from the repo root (PowerShell). The command is the pinned environment's Python executable, **not** the pyRevit Routes URL:

```powershell
$mcp = (Resolve-Path 'mcp/revit-mcp-server').Path
hermes -p house-demo mcp add revit --command "$mcp\.venv\Scripts\python.exe" --args "$mcp\main.py"
hermes -p house-demo mcp test revit
hermes -p house-demo chat
```

   Approve tool discovery, then ask for `get_revit_app_status` and `get_revit_status`. Expect a document-open state and no failed modules. If the checkout moves, recreate the registration. The client talks **stdio** to `main.py`; the server talks HTTP to `127.0.0.1:48884/revit_mcp/`. The house CLI uses `/house-revit/` directly for build/save and `/revit_mcp/execute_code/` for reviewed customizations. That endpoint executes code with your Revit user's privileges: keep Routes local, use trusted clients and do not expose or forward the port.
5. Follow the [replay and acceptance checklist](../examples/01_two_bedroom_house/prompt.md). Use a disposable project, not a production file. If the replay fails, keep output locally for diagnosis. Do not publish logs containing usernames, project paths or model metadata.

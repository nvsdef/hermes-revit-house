# Revit MCP runtime snapshot

Derived from https://github.com/Demolinator/revit-mcp-server at `1111179ed2975cf78a7841a1a2047694a039d097` (MIT, see LICENSE). Includes the locally tested session tools, registration, status handling and corresponding tests/contract. Do not replace with upstream HEAD. The vendored `uv.lock` and `.python-version` are the dependency source of truth. `main.py` and `tools/` run on the host; `startup.py`, `extension.json` and `revit_mcp/` run inside pyRevit. See ../../docs/SETUP.md.

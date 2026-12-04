# Hermes Revit House

A repeatable two-bedroom house demonstration for Autodesk Revit 2027. Hermes selects operations from a project skill; reviewed Python scripts build and customize the model. This is not a general-purpose design generator or a code-compliance check.

**No Revit license?** Run the [offline checks](docs/SETUP.md#offline-checks). They exercise the agent, MCP protocol and package without touching Autodesk software. A licensed Windows workstation is required only for the actual model and drawing export. The packaged workflow has not been accepted on a second licensed machine.

| Location | Contents |
|---|---|
| `agents/revit-engineer/skills/` | House operations, finishing, tree placement and MCP troubleshooting |
| `agent/`, `revit/` | Deterministic build sequence and house-specific pyRevit extension |
| `mcp/revit-mcp-server/` | Matching stdio server and generic Revit extension; source, upstream MIT notice and dependency lock |
| `examples/01_two_bedroom_house/` | Example prompt, JSON brief, concept drawing and spreadsheet |
| `scripts/`, `tests/` | Setup, preflight, replay and offline checks |
| `outputs/` | Local generated RVT and two-sheet PDF, never tracked |

[Workstation setup and MCP registration](docs/SETUP.md) · [Example and acceptance checklist](examples/01_two_bedroom_house/prompt.md)

The original workstation's models, PDFs, backups, profiles, credentials and logs are deliberately not shipped. The example workbook and illustration were regenerated from demo data. Keep required third-party license attribution intact. No license for the original house workflow is selected by this package; obtain owner approval before public distribution.

#!/usr/bin/env python3
"""Qwen tool-calling orchestrator for the deterministic Revit house demo.

Runs inside OpenShell or directly on the Windows host. It never sends arbitrary
Python to Revit: every tool maps to a reviewed HouseRevitBridge HTTP route.
"""
import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRIEF = json.loads((ROOT / "examples/01_two_bedroom_house/inputs" / "house_brief.json").read_text(encoding="utf-8"))
INFERENCE_URL = os.getenv("OPENAI_BASE_URL", "https://inference.local/v1").rstrip("/")
API_KEY = os.getenv("OPENAI_API_KEY", "unused")
MODEL = os.getenv("QWEN_MODEL", "auto")
REVIT_URL = os.getenv("REVIT_BASE_URL", "http://127.0.0.1:48884/house-revit").rstrip("/")
WINDOWS_ROOT = os.getenv("WINDOWS_DEMO_ROOT", str(ROOT))


def request_json(url, method="GET", body=None, timeout=240, headers=None):
    data = None if body is None else json.dumps(body).encode("utf-8")
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    req = urllib.request.Request(url, data=data, method=method, headers=merged)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read().decode("utf-8")
            return json.loads(raw)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError("HTTP %s from %s: %s" % (exc.code, url, detail))
    except urllib.error.URLError as exc:
        raise RuntimeError("Cannot reach %s: %s" % (url, exc.reason))


def revit(path, body=None):
    method = "POST" if body is not None else "GET"
    result = request_json(REVIT_URL + path, method=method, body=body)
    if result.get("ok") is False:
        raise RuntimeError("Revit operation failed at %s: %s" % (path, result.get("message", result)))
    return result


def discover_model():
    global MODEL
    if MODEL != "auto":
        return MODEL
    result = request_json(INFERENCE_URL + "/models", headers={"Authorization": "Bearer " + API_KEY})
    ids = []
    for item in result.get("data", []):
        model_id = item.get("id")
        if model_id:
            ids.append(model_id)
    for model_id in ids:
        lowered = model_id.lower()
        if "qwen" in lowered and ("3.6" in lowered or "3-6" in lowered) and "27" in lowered:
            MODEL = model_id
            return MODEL
    for model_id in ids:
        if "qwen" in model_id.lower():
            MODEL = model_id
            return MODEL
    if ids:
        MODEL = ids[0]
        return MODEL
    raise RuntimeError("The inference endpoint returned no model IDs.")


def tool_specs():
    def spec(name, description, properties=None, required=None):
        return {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": properties or {},
                    "required": required or [],
                    "additionalProperties": False,
                },
            },
        }
    return [
        spec("new_project", "Create a fresh Architectural project from the Revit start screen and make it active."),
        spec("check_revit", "Verify the live HouseRevitBridge and active Revit document."),
        spec("reset_demo", "Remove only elements tagged as belonging to a previous house demo."),
        spec("setup_project", "Create project metadata, three levels, lot/setbacks, and the floor-plan view."),
        spec("build_envelope", "Create exterior walls, house floor, porch, driveway, and roof."),
        spec("build_interior", "Create partitions, two bedrooms, service rooms, doors, and windows."),
        spec("create_documentation", "Create plan, elevations, 3D view, and sheets A-101/A-201."),
        spec("refresh_view", "Switch and zoom the visible Revit viewport after a stage.", {
            "view_name": {"type": "string", "description": "Optional Revit view name."}
        }),
        spec("validate_model", "Validate required levels, elements, rooms, views, and sheets."),
        spec("save_revit", "Save the completed RVT to the required output path."),
        spec("export_pdf", "Export A-101 and A-201 using Revit's native PDF exporter."),
    ]


CUSTOMIZE_OPS = {
    "house_style": "Apply a whole-house preset: style = modern_farmhouse | craftsman | cape_cod | mediterranean | colonial | modern.",
    "roof_pitch": "Change roof steepness: rise = inches of rise per 12 in run (2-16; base build is 5).",
    "walls": "Exterior cladding: finish = brick | siding | board_and_batten | shakes | stucco | stone; optional color.",
    "roof": "Roof material: finish = shingle | metal | slate | tile; optional color.",
    "front_door": "Paint the front door: color.",
    "garage": "Add (or rebuild) an attached 13x22 ft garage + concrete driveway; optional color (garage door); enabled=false removes it.",
    "shutters": "Add louvered shutters beside every exterior window; optional color; enabled=false removes them.",
    "fence": "Fence the lot: style = picket | privacy | ranch | modern; optional color; enabled=false removes it.",
    "trees": "Plant trees around the lot: count (1-16).",
    "chimney": "Add a fieldstone chimney through the roof; enabled=false removes it.",
    "solar_panels": "Add solar panels to the south roof slope: count (2-8); enabled=false removes them.",
    "pool": "Add a backyard pool with deck; enabled=false removes it.",
    "mailbox": "Add a curbside mailbox; optional color.",
}
COLORS = ("white, cream, beige, tan, light_gray, gray, charcoal, black, red, barn_red, burgundy, orange, "
          "yellow, sage, green, forest_green, olive, teal, turquoise, blue, light_blue, navy, purple, pink, "
          "brown, cedar, terracotta, or #RRGGBB")


def customize_spec():
    return {
        "type": "function",
        "function": {
            "name": "customize_house",
            "description": ("Apply design changes to the finished house in Revit. Translate the user's request "
                            "into one or more actions. Ops:\n" +
                            "\n".join("- %s: %s" % (k, v) for k, v in CUSTOMIZE_OPS.items()) +
                            "\nColors: " + COLORS + ". Explicit requests override a house_style preset."),
            "parameters": {
                "type": "object",
                "properties": {
                    "actions": {
                        "type": "array",
                        "minItems": 1,
                        "items": {
                            "type": "object",
                            "properties": {
                                "op": {"type": "string", "enum": list(CUSTOMIZE_OPS)},
                                "style": {"type": "string"},
                                "finish": {"type": "string"},
                                "color": {"type": "string"},
                                "rise": {"type": "number"},
                                "count": {"type": "integer"},
                                "enabled": {"type": "boolean"},
                            },
                            "required": ["op"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["actions"],
                "additionalProperties": False,
            },
        },
    }


def execute_tool(name, arguments):
    print("\n[tool] %s %s" % (name, json.dumps(arguments, sort_keys=True)))
    if name == "new_project":
        path = WINDOWS_ROOT + r"\outputs\Two_Bedroom_House_Revit_BIM.rvt"
        result = revit("/house/new_project", {"path": path})
    elif name == "check_revit":
        result = revit("/status")
    elif name == "reset_demo":
        result = revit("/house/reset", {})
    elif name == "setup_project":
        project = BRIEF["project"]
        result = revit("/house/project", {
            "project_name": project["name"],
            "project_number": project["number"],
            "client": project["client"],
            "organization": project["organization"],
        })
    elif name == "build_envelope":
        result = revit("/house/envelope", BRIEF["building"])
    elif name == "build_interior":
        result = revit("/house/interior", {"program": BRIEF["program"]})
    elif name == "create_documentation":
        result = revit("/house/documentation", BRIEF["documentation"])
    elif name == "refresh_view":
        result = revit("/house/refresh", {"view_name": arguments.get("view_name")})
    elif name == "validate_model":
        result = revit("/house/validate")
        if not result.get("ok"):
            raise RuntimeError("House validation failed: %s" % json.dumps(result, indent=2))
    elif name == "save_revit":
        path = WINDOWS_ROOT + r"\outputs\Two_Bedroom_House_Revit_BIM.rvt"
        result = revit("/house/save", {"path": path})
    elif name == "export_pdf":
        path = WINDOWS_ROOT + r"\outputs\Two_Bedroom_House_Drawings.pdf"
        result = revit("/house/export/pdf", {"path": path})
    elif name == "customize_house":
        actions = arguments.get("actions") or []
        for action in actions:
            if action.get("op") not in CUSTOMIZE_OPS:
                raise RuntimeError("Unknown customization op: %s" % action.get("op"))
        result = revit("/house/customize", {"actions": actions})
    else:
        raise RuntimeError("Unknown tool requested by model: %s" % name)
    print(json.dumps(result, indent=2))
    time.sleep(0.7)  # enough time for the audience to see each Revit viewport update
    return result


def chat(messages, tools):
    payload = {
        "model": discover_model(),
        "messages": messages,
        "tools": tools,
        "tool_choice": "auto",
        "temperature": 0.0,
        "max_tokens": 1200,
        "stream": False,
    }
    return request_json(
        INFERENCE_URL + "/chat/completions",
        method="POST",
        body=payload,
        timeout=300,
        headers={"Authorization": "Bearer " + API_KEY},
    )


def smoke_test(include_model=True):
    print("Revit endpoint: %s" % REVIT_URL)
    print(json.dumps(revit("/house/app_status"), indent=2))
    if include_model:
        print("Inference endpoint: %s" % INFERENCE_URL)
        print("Selected model: %s" % discover_model())
    print("Preflight passed.")


def run_agent():
    tools = tool_specs()
    order = [
        "new_project", "check_revit", "reset_demo", "setup_project", "refresh_view",
        "build_envelope", "refresh_view", "build_interior", "refresh_view",
        "create_documentation", "refresh_view", "validate_model",
        "save_revit", "export_pdf",
    ]
    system = """You are the local NVIDIA AEC demo agent running Qwen inside OpenShell.
Revit is the single source of truth. Build the two-bedroom house by calling the
provided tools in exactly this order: %s. Call one tool at a time. Do not emit
Python, invent tools, skip validation, or compose a PDF outside Revit. For each
refresh_view call use, in order: 'HOUSE - Ground Floor Plan', 'HOUSE - Overall 3D',
'HOUSE - Ground Floor Plan', and 'A-101 - Ground Floor Plan' if available; an empty
view_name is acceptable. After export, summarize the two output paths.""" % ", ".join(order)
    user = "Build the OpenShell Two-Bedroom House from this authoritative brief:\n" + json.dumps(BRIEF, indent=2)
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    completed = []

    for iteration in range(24):
        response = chat(messages, tools)
        choices = response.get("choices") or []
        if not choices:
            raise RuntimeError("Qwen returned no choices: %s" % json.dumps(response))
        message = choices[0].get("message") or {}
        messages.append(message)
        calls = message.get("tool_calls") or []
        if not calls:
            content = message.get("content") or ""
            if "export_pdf" in completed:
                print("\nQwen summary:\n%s" % content)
                return
            expected = order[len(completed)] if len(completed) < len(order) else "finish"
            messages.append({"role": "user", "content": "Continue. Your next required tool is %s." % expected})
            continue
        for call in calls:
            function = call.get("function") or {}
            name = function.get("name")
            expected = order[len(completed)] if len(completed) < len(order) else None
            if name != expected:
                raise RuntimeError("Qwen requested %s but deterministic next tool is %s." % (name, expected))
            raw_args = function.get("arguments") or "{}"
            arguments = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            result = execute_tool(name, arguments)
            completed.append(name)
            messages.append({
                "role": "tool",
                "tool_call_id": call.get("id"),
                "content": json.dumps(result),
            })
            if name == "export_pdf":
                print("\nDemo complete. Qwen orchestrated %d reviewed Revit tool calls." % len(completed))
                print(WINDOWS_ROOT + r"\outputs\Two_Bedroom_House_Revit_BIM.rvt")
                print(WINDOWS_ROOT + r"\outputs\Two_Bedroom_House_Drawings.pdf")
                return
    raise RuntimeError("Agent exceeded the tool-call limit. Completed: %s" % completed)


def run_deterministic():
    sequence = [
        ("new_project", {}), ("check_revit", {}), ("reset_demo", {}), ("setup_project", {}),
        ("refresh_view", {"view_name": "HOUSE - Ground Floor Plan"}),
        ("build_envelope", {}), ("refresh_view", {"view_name": "HOUSE - Overall 3D"}),
        ("build_interior", {}), ("refresh_view", {"view_name": "HOUSE - Ground Floor Plan"}),
        ("create_documentation", {}), ("refresh_view", {}),
        ("validate_model", {}), ("save_revit", {}), ("export_pdf", {}),
    ]
    for name, args in sequence:
        execute_tool(name, args)
    print("Deterministic fallback completed.")


def run_customize(prompt):
    """One follow-up design request: Qwen maps it to customize_house actions,
    then the RVT is re-saved and the PDF re-exported."""
    tools = [customize_spec()]
    system = ("You are the NVIDIA AEC demo agent. The two-bedroom house is already built in Revit. "
              "Translate the user's design request into ONE customize_house call containing every "
              "requested change. Use only the listed ops and values. If the user asks for something "
              "unsupported, pick the closest supported op and mention it in your summary.")
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    for _ in range(3):
        response = chat(messages, tools)
        message = (response.get("choices") or [{}])[0].get("message") or {}
        calls = message.get("tool_calls") or []
        if calls:
            break
        messages.append(message)
        messages.append({"role": "user", "content": "Call customize_house now."})
    else:
        raise RuntimeError("Qwen did not call customize_house for: %s" % prompt)
    call = calls[0]
    function = call.get("function") or {}
    if function.get("name") != "customize_house":
        raise RuntimeError("Qwen requested %s instead of customize_house." % function.get("name"))
    raw_args = function.get("arguments") or "{}"
    arguments = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
    result = execute_tool("customize_house", arguments)
    execute_tool("save_revit", {})
    execute_tool("export_pdf", {})
    messages.append(message)
    messages.append({"role": "tool", "tool_call_id": call.get("id"), "content": json.dumps(result)})
    summary = chat(messages, tools)
    content = ((summary.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
    print("\nQwen summary:\n%s" % content)
    return result


def customize_loop(prompts=None):
    if prompts:
        for prompt in prompts:
            run_customize(prompt)
        return
    if not sys.stdin.isatty():
        return
    print("\nThe house is built. Describe changes (e.g. 'add a garage, a white picket fence and "
          "black shutters' or 'make it a modern farmhouse'). Press Enter on an empty line to finish.")
    while True:
        try:
            prompt = input("customize> ").strip()
        except EOFError:
            return
        if not prompt:
            return
        try:
            run_customize(prompt)
        except Exception as exc:  # keep the demo alive; report and let the user retry
            print("Customization failed: %s" % exc, file=sys.stderr)


def main():
    parser = argparse.ArgumentParser(description="Run the Qwen + OpenShell + Revit house demo.")
    parser.add_argument("--smoke-test", action="store_true", help="Check Qwen and Revit without changing the model.")
    parser.add_argument("--revit-only-test", action="store_true", help="Check only the HouseRevitBridge status route.")
    parser.add_argument("--deterministic", action="store_true", help="Run reviewed tools directly without Qwen.")
    parser.add_argument("--customize", action="append", metavar="PROMPT",
                        help="Apply a design-change prompt to the existing house (repeatable). "
                             "With a build mode it runs after the build.")
    parser.add_argument("--customize-only", action="store_true",
                        help="Skip the build; customize the house already open in Revit.")
    parser.add_argument("--no-interactive", action="store_true",
                        help="Do not prompt for follow-up changes after the build.")
    args = parser.parse_args()
    if args.revit_only_test:
        smoke_test(include_model=False)
        return
    if args.smoke_test:
        smoke_test(include_model=True)
        return
    if not args.customize_only:
        if args.deterministic:
            run_deterministic()
        else:
            run_agent()
    if args.customize or not args.no_interactive:
        customize_loop(args.customize)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("ERROR: %s" % exc, file=sys.stderr)
        sys.exit(1)

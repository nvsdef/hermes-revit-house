"""Two-bedroom house in Revit — ONE CLI for build + every customization.

  python house.py build                         # new project, full house, grass, Realistic 3D, save RVT+PDF
  python house.py custom "OP key=val ..." ...   # apply one or more changes, then save RVT+PDF
  python house.py finish                        # re-apply grass/materials/Realistic, save RVT+PDF

OPS (keys optional):
  house_style style=modern_farmhouse|craftsman|cape_cod|mediterranean|colonial|modern
  roof_pitch  rise=2..16
  walls       finish=brick|siding|board_and_batten|shakes|stucco|stone color=C
  roof        finish=shingle|metal|slate|tile color=C
  front_door  color=C
  garage      color=C
  shutters    color=C
  fence       style=picket|privacy|ranch|modern color=C
  trees       count=1..16          (whole lot)
  front_trees                      (6 trees in front yard only)
  chimney | solar_panels count=N | pool | mailbox color=C
  Add enabled=false to remove a feature, e.g. "fence enabled=false".
COLORS: white black navy barn_red red sage forest_green charcoal gray brown cedar
        cream teal yellow terracotta, or #RRGGBB.
Example: python house.py custom "shutters color=black" "fence style=picket color=white" "solar_panels"
"""
import json, os, subprocess, sys, urllib.error, urllib.request

from pathlib import Path
ROOT = str(next(p for p in (Path.cwd(), *Path(__file__).resolve().parents) if (p / "agent/house_agent.py").is_file()))
HOUSE = "http://127.0.0.1:48884/house-revit"
EXEC = "http://127.0.0.1:48884/revit_mcp/execute_code/"
RVT = os.path.join(ROOT, "outputs", "Two_Bedroom_House_Revit_BIM.rvt")
PDF = os.path.join(ROOT, "outputs", "Two_Bedroom_House_Drawings.pdf")
HERE = os.path.dirname(os.path.abspath(__file__))
OPS = ["house_style", "roof_pitch", "walls", "roof", "front_door", "garage", "shutters", "fence",
       "trees", "front_trees", "chimney", "solar_panels", "pool", "mailbox"]

# Runs the bridge's own reviewed op code via revit_mcp execute_code. That works even when
# the loaded bridge lacks the /house/customize route, so no pyRevit Reload is needed.
CUSTOM = r'''
import os
EXT = os.path.join(os.environ["APPDATA"], "pyRevit", "Extensions", "HouseRevitBridge.extension")
ns = {"__file__": os.path.join(EXT, "startup.py"), "__name__": "house_bridge"}
exec(compile(open(os.path.join(EXT, "startup.py")).read(), "startup.py", "exec"), ns)
exec(compile(open(os.path.join(EXT, "house_customize.py")).read(), "house_customize.py", "exec"), ns)
print("APPLIED %s" % ns["customize"](doc, __ACTIONS__))
'''


def post(url, body, timeout=300):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        out = json.loads(urllib.request.urlopen(req, timeout=timeout).read().decode())
    except urllib.error.HTTPError as e:
        out = {"ok": False, "http": e.code, "error": e.read().decode()[:800]}
    except urllib.error.URLError as e:
        sys.exit("FAIL: Revit not reachable (%s). Open Revit 2027; enable pyRevit Routes." % e.reason)
    out.pop("code_executed", None)
    return out


def run_code(code, label):
    r = post(EXEC, {"code": code})
    if r.get("status") != "success":
        sys.exit("FAIL %s: %s" % (label, json.dumps(r)[:1500]))
    out = r.get("output", "").strip()
    print(friendly(label, out))
    return out


def friendly(label, out):
    """Plain-English one-liners so the chat shows results, not data dumps."""
    if label == "customize" and out.startswith("APPLIED "):
        import ast
        try:
            lines = []
            for item in ast.literal_eval(out[len("APPLIED "):]):
                res = item.get("result") or {}
                if res.get("removed"):
                    lines.append("- Removed %s" % item["op"].replace("_", " "))
                else:
                    detail = ", ".join("%s %s" % (k.replace("_", " "), v) for k, v in res.items())
                    lines.append("- Updated %s (%s)" % (item["op"].replace("_", " "), detail))
            return "\n".join(lines)
        except Exception:
            return out
    if label == "finish":
        return "- Grass, materials and Realistic 3D view applied"
    return "- %s" % out.strip("()").replace("'", "")


def parse(spec):
    parts = spec.split()
    op, action = parts[0], {"op": parts[0]}
    if op not in OPS:
        sys.exit("FAIL: unknown op '%s'. Valid: %s" % (op, ", ".join(OPS)))
    for kv in parts[1:]:
        k, _, v = kv.partition("=")
        if v.lower() in ("true", "false"):
            v = v.lower() == "true"
        elif v.lstrip("-").isdigit():
            v = int(v)
        action[k] = v
    return action


def finish():
    out = run_code(open(os.path.join(HERE, "finish_revit.py"), encoding="utf-8").read(), "finish")
    if "Realistic" not in out or "topos=0" in out:
        sys.exit("FAIL finish: %s" % out)
    post(HOUSE + "/house/refresh", {"view_name": "HOUSE - Overall 3D"})
    for path, body in (("/house/save", {"path": RVT}), ("/house/export/pdf", {"path": PDF})):
        r = post(HOUSE + path, body)
        if not r.get("ok"):
            sys.exit("FAIL %s: %s" % (path, r))
    print("DONE. The house model and PDF drawings are saved in the outputs folder.")


def build():
    env = dict(os.environ, WINDOWS_DEMO_ROOT=ROOT, REVIT_BASE_URL=HOUSE)
    subprocess.check_call([sys.executable, os.path.join(ROOT, "agent", "house_agent.py"),
                           "--deterministic", "--no-interactive"], cwd=ROOT, env=env)


def trees_code(mode, count=0):
    code = open(os.path.join(HERE, "trees_revit.py"), encoding="utf-8").read()
    return code.replace("__MODE__", mode).replace("__COUNT__", str(int(count)))


def custom(specs):
    actions = [parse(s) for s in specs]
    tree_ops = [a for a in actions if a["op"] in ("trees", "front_trees")]
    bridge = [a for a in actions if a["op"] not in ("trees", "front_trees")]
    # Bridge sorts walls/roof before garage; build the garage first so it gets the finishes.
    garage = [a for a in bridge if a["op"] == "garage"]
    rest = [a for a in bridge if a["op"] != "garage"]
    if garage and rest:
        run_code(CUSTOM.replace("__ACTIONS__", repr(garage)), "customize")
        bridge = rest
    if bridge:
        run_code(CUSTOM.replace("__ACTIONS__", repr(bridge)), "customize")
    # Trees: own collision-aware placer (never on driveway/walk/porch/pool/garage/house).
    for a in tree_ops:
        if a.get("enabled") is False:
            run_code(trees_code("front" if a["op"] == "front_trees" else "lot", 0), a["op"])
        elif a["op"] == "front_trees":
            run_code(trees_code("front", a.get("count", 6)), "front_trees")
        else:
            run_code(trees_code("lot", a.get("count", 8)), "trees")


def tree_check():
    """After ANY change, move trees that now sit on new paving/buildings (e.g. garage driveway)."""
    run_code(trees_code("fix"), "tree_check")


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ("build", "custom", "finish"):
        sys.exit(__doc__)
    cmd = sys.argv[1]
    if cmd != "build":
        current = post(EXEC, {"code": "print(doc.PathName)"})
        if os.path.normcase(os.path.abspath(current.get("output", "").strip())) != os.path.normcase(RVT):
            sys.exit("FAIL: Open this checkout's generated house before customizing or finishing it.")
    if cmd == "build":
        build()
    elif cmd == "custom":
        if len(sys.argv) < 3:
            sys.exit(__doc__)
        custom(sys.argv[2:])
    tree_check()
    finish()


if __name__ == "__main__":
    main()

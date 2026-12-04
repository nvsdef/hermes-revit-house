# IronPython via revit_mcp execute_code. Collision-aware tree placement.
# __MODE__: "front" (front yard, y<0) | "lot" (whole lot) | "fix" (move any tree that conflicts)
# __COUNT__: trees to place for front/lot. Re-running front/lot replaces trees this script placed.
from Autodesk.Revit.DB import Structure
MODE, COUNT = "__MODE__", __COUNT__
MARK = "HOUSE-TREE"
LOT = (-17.0, -20.0, 63.0, 90.0)       # x0, y0, x1, y1 (ft); fence on the boundary
EDGE, CLEAR, SPACING = 3.0, 8.0, 12.0  # from fence, from hardscape/buildings (canopy overhang), between trees
SPECIES = ["Red Maple - 30'", "Japanese Maple - 10'", "Kousa Dogwood - 10'", "Honey Locust - 25'",
           "Japanese Cherry - 15'", "Red Ash - 25'", "American Beech - 20'", "Gray Birch - 10'"]

def mark(e):
    p = e.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
    return p.AsString() if p else None

trees = list(DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Planting).WhereElementIsNotElementType())
if MODE in ("front", "lot"):
    # replace trees in the target zone only (front keeps back-yard trees), any mark, so nothing stacks
    for t in trees:
        if MODE == "lot" or t.Location.Point.Y < 0:
            doc.Delete(t.Id)
    trees = [t for t in trees if t.IsValidObject and t.Location.Point.Y >= 0 and MODE != "lot"]

# Keep-out boxes: every floor (house, porch, walk, driveway, garage, pool deck) and every
# custom DirectShape except the fence.
boxes = []
for e in list(DB.FilteredElementCollector(doc).OfClass(DB.Floor)) + list(DB.FilteredElementCollector(doc).OfClass(DB.DirectShape)):
    if isinstance(e, DB.DirectShape) and "fence" in (e.ApplicationDataId or "").lower():
        continue
    bb = e.get_BoundingBox(None)
    if bb is not None:
        boxes.append((bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y))
for w in DB.FilteredElementCollector(doc).OfClass(DB.Wall):  # garage walls etc.
    bb = w.get_BoundingBox(None)
    boxes.append((bb.Min.X, bb.Min.Y, bb.Max.X, bb.Max.Y))

def box_dist(x, y, b):
    dx = max(b[0] - x, 0, x - b[2]); dy = max(b[1] - y, 0, y - b[3])
    return (dx * dx + dy * dy) ** 0.5

def ok(x, y, others):
    if not (LOT[0] + EDGE <= x <= LOT[2] - EDGE and LOT[1] + EDGE <= y <= LOT[3] - EDGE):
        return False
    if any(box_dist(x, y, b) < CLEAR for b in boxes):
        return False
    return all(((x - a) ** 2 + (y - b) ** 2) ** 0.5 >= SPACING for a, b in others)

def zone(front):
    # front=True: front yard (street side, y<-2). front=False: back/side yard. MODE "lot": everything.
    pts = []
    y = LOT[1] + EDGE
    while y <= LOT[3] - EDGE:
        x = LOT[0] + EDGE
        while x <= LOT[2] - EDGE:
            if MODE == "lot" or (y < -2) == front:
                pts.append((x, y))
            x += 3.0
        y += 3.0
    return pts

def spread(cands, n, taken):
    # farthest-point picking => evenly spread trees, never on paving/buildings
    chosen = []
    for _ in range(n):
        best, bd = None, -1
        for c in cands:
            if not ok(c[0], c[1], taken + chosen):
                continue
            d = min([((c[0] - a) ** 2 + (c[1] - b) ** 2) for a, b in taken + chosen] or [1e9])
            if d > bd:
                best, bd = c, d
        if best is None:
            break
        chosen.append(best)
    return chosen

lvl = [l for l in DB.FilteredElementCollector(doc).OfClass(DB.Level) if l.Name == "House Ground Floor"][0]
syms = dict((s.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString(), s)
            for s in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Planting).WhereElementIsElementType())
names = [n for n in SPECIES if n in syms] or list(syms.keys())

if MODE in ("front", "lot"):
    others = [(t.Location.Point.X, t.Location.Point.Y) for t in trees]  # trees kept elsewhere
    spots = spread(zone(MODE == "front"), COUNT, others)
    for i, (x, y) in enumerate(spots):
        s = syms[names[i % len(names)]]
        if not s.IsActive:
            s.Activate(); doc.Regenerate()
        t = doc.Create.NewFamilyInstance(DB.XYZ(x, y, lvl.Elevation), s, lvl, Structure.StructuralType.NonStructural)
        t.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK).Set(MARK)
    print("trees placed %d of %d (%s)" % (len(spots), COUNT, MODE))
else:
    moved, removed, kept = 0, 0, []
    for t in trees:
        p = t.Location.Point
        if ok(p.X, p.Y, kept):
            kept.append((p.X, p.Y)); continue
        new = spread(zone(p.Y < 0), 1, kept)
        if not new:
            new = spread(zone(p.Y >= 0), 1, kept)
        if new:
            t.Location.Move(DB.XYZ(new[0][0] - p.X, new[0][1] - p.Y, 0)); kept.append(new[0]); moved += 1
        else:
            doc.Delete(t.Id); removed += 1
    print("tree check: %d ok, %d moved, %d removed" % (len(kept) - moved, moved, removed))

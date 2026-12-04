# IronPython; run via revit_mcp execute_code. Grass toposolid, oak/concrete slabs, Realistic 3D.
from System.Collections.Generic import List
def nm(e):
    return e.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString()
def mat(name):
    for m in DB.FilteredElementCollector(doc).OfClass(DB.Material):
        if m.Name == name:
            return m
def ftype(type_name, mat_name, thick):
    fts = list(DB.FilteredElementCollector(doc).OfClass(DB.FloorType))
    for t in fts:
        if nm(t) == type_name:
            return t
    base = [t for t in fts if nm(t).startswith("Generic") and t.GetCompoundStructure()][0]
    t = base.Duplicate(type_name)
    cs = t.GetCompoundStructure()
    cs.SetLayerWidth(0, thick)
    cs.SetMaterialId(0, mat(mat_name).Id)
    t.SetCompoundStructure(cs)
    return t
lvl = [l for l in DB.FilteredElementCollector(doc).OfClass(DB.Level) if l.Name == "House Ground Floor"][0]
# Grass over the lot: Grassland toposolid (older loaded bridge skips it)
if DB.FilteredElementCollector(doc).OfClass(DB.Toposolid).GetElementCount() == 0:
    gt = [t for t in DB.FilteredElementCollector(doc).OfClass(DB.ToposolidType) if "grass" in nm(t).lower()][0]
    pts = [(-17, -20), (63, -20), (63, 90), (-17, 90)]
    loop = DB.CurveLoop()
    for i in range(4):
        a, b = pts[i], pts[(i + 1) % 4]
        loop.Append(DB.Line.CreateBound(DB.XYZ(a[0], a[1], 0), DB.XYZ(b[0], b[1], 0)))
    loops = List[DB.CurveLoop](); loops.Add(loop)
    xyz = List[DB.XYZ]()
    for x, y in pts:
        xyz.Add(DB.XYZ(x, y, -0.2))
    DB.Toposolid.Create(doc, loops, xyz, gt.Id, lvl.Id)
# Material-less Generic slabs -> house = oak, porch/walk/drive = concrete
wood = ftype("HOUSE - Oak Floor", "Oak Flooring", 1.0)
conc = ftype("HOUSE - Concrete Paving", "Concrete, Cast-in-Place gray", 0.5)
for f in DB.FilteredElementCollector(doc).OfClass(DB.Floor):
    if nm(doc.GetElement(f.GetTypeId())).startswith("Generic"):
        bb = f.get_BoundingBox(None)
        big = (bb.Max.X - bb.Min.X) * (bb.Max.Y - bb.Min.Y) > 1000
        f.ChangeTypeId(wood.Id if big else conc.Id)
v = [x for x in DB.FilteredElementCollector(doc).OfClass(DB.View3D) if x.Name == "HOUSE - Overall 3D"][0]
v.ViewTemplateId = DB.ElementId.InvalidElementId
v.DisplayStyle = DB.DisplayStyle.Realistic
v.DetailLevel = DB.ViewDetailLevel.Fine
v.SetCategoryHidden(DB.ElementId(DB.BuiltInCategory.OST_Levels), True)  # no level datums cluttering 3D
print("%s topos=%d" % (v.DisplayStyle, DB.FilteredElementCollector(doc).OfClass(DB.Toposolid).GetElementCount()))

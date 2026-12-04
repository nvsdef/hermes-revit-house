# -*- coding: utf-8 -*-
"""Post-build customization of the two-bedroom house (IronPython 2.7).

Exec'd into startup.py's namespace, so it reuses its helpers (_tag, _name,
_material, _find_level, _create_floor, _floor_type_with_material, _wall,
_attach_walls_to_roof, TAG, DB, ...). `customize(doc, actions)` does NOT open a
transaction; the /house/customize route wraps it in one.
"""
from Autodesk.Revit.DB import Visual
from System.Collections.Generic import List
import Autodesk.Revit.DB.Structure as _Structure

APP_ID = 'HouseDemo'
GARAGE_MARK = 'HOUSE-GARAGE'

PALETTE = {
    'white': (245, 245, 240), 'cream': (238, 226, 196), 'beige': (215, 195, 160),
    'tan': (205, 180, 140), 'light_gray': (200, 200, 200), 'gray': (150, 150, 150),
    'charcoal': (60, 62, 66), 'black': (25, 25, 25), 'red': (170, 30, 30),
    'barn_red': (124, 22, 18), 'burgundy': (110, 20, 35), 'orange': (220, 110, 30),
    'yellow': (235, 190, 50), 'sage': (150, 170, 130), 'green': (60, 120, 60),
    'forest_green': (34, 80, 45), 'olive': (110, 110, 60), 'teal': (0, 120, 120),
    'turquoise': (60, 180, 180), 'blue': (40, 80, 160), 'light_blue': (150, 190, 220),
    'navy': (25, 40, 80), 'purple': (100, 60, 130), 'pink': (230, 150, 170),
    'brown': (110, 75, 45), 'cedar': (160, 100, 60), 'terracotta': (190, 90, 60),
}

# finish -> (library appearance description, in-document appearance to copy, default color)
WALL_FINISHES = {
    'brick': (None, 'Non-Uniform Running - Burgundy', None),
    'siding': ('Clapboards - Smooth - 6"', None, 'white'),
    'board_and_batten': ('Board and Batten', None, 'white'),
    'shakes': ('Wood Shakes - Hand Split - Siding', None, 'gray'),
    'stucco': ('Wall Textures - Stucco', None, 'cream'),
    'stone': ('Field Stone Wall', None, None),
}
ROOF_FINISHES = {
    'shingle': ('Asphalt Shingles - Architectural Grade - Grey', 'Shingle - Composition Gray', None),
    'metal': ('Standing Seam - Metal - Dark Grey', None, 'charcoal'),
    'slate': ('Slate Shingles - Grey', None, None),
    'tile': ('Slate Shingles - Red', None, 'terracotta'),
}
FENCE_STYLES = ['picket', 'privacy', 'ranch', 'modern']
STYLES = {
    'modern_farmhouse': [{'op': 'walls', 'finish': 'board_and_batten', 'color': 'white'},
                         {'op': 'roof', 'finish': 'metal', 'color': 'black'},
                         {'op': 'roof_pitch', 'rise': 10}, {'op': 'front_door', 'color': 'black'},
                         {'op': 'shutters', 'color': 'black'},
                         {'op': 'fence', 'style': 'ranch', 'color': 'white'}],
    'craftsman': [{'op': 'walls', 'finish': 'shakes', 'color': 'sage'},
                  {'op': 'roof', 'finish': 'shingle', 'color': 'brown'},
                  {'op': 'roof_pitch', 'rise': 6}, {'op': 'front_door', 'color': 'cedar'},
                  {'op': 'shutters', 'enabled': False},
                  {'op': 'fence', 'style': 'privacy', 'color': 'cedar'}],
    'cape_cod': [{'op': 'walls', 'finish': 'shakes', 'color': 'gray'},
                 {'op': 'roof', 'finish': 'shingle', 'color': 'charcoal'},
                 {'op': 'roof_pitch', 'rise': 12}, {'op': 'front_door', 'color': 'navy'},
                 {'op': 'shutters', 'color': 'white'},
                 {'op': 'fence', 'style': 'picket', 'color': 'white'}],
    'mediterranean': [{'op': 'walls', 'finish': 'stucco', 'color': 'cream'},
                      {'op': 'roof', 'finish': 'tile', 'color': 'terracotta'},
                      {'op': 'roof_pitch', 'rise': 4}, {'op': 'front_door', 'color': 'brown'},
                      {'op': 'shutters', 'color': 'teal'}, {'op': 'fence', 'enabled': False}],
    'colonial': [{'op': 'walls', 'finish': 'brick'},
                 {'op': 'roof', 'finish': 'slate', 'color': 'gray'},
                 {'op': 'roof_pitch', 'rise': 9}, {'op': 'front_door', 'color': 'black'},
                 {'op': 'shutters', 'color': 'black'},
                 {'op': 'fence', 'style': 'picket', 'color': 'white'}],
    'modern': [{'op': 'walls', 'finish': 'stucco', 'color': 'white'},
               {'op': 'roof', 'finish': 'metal', 'color': 'charcoal'},
               {'op': 'roof_pitch', 'rise': 3}, {'op': 'front_door', 'color': 'yellow'},
               {'op': 'shutters', 'enabled': False},
               {'op': 'fence', 'style': 'modern', 'color': 'charcoal'}],
}
ORDER = ['roof_pitch', 'walls', 'roof', 'front_door', 'garage', 'shutters', 'fence',
         'trees', 'chimney', 'solar_panels', 'pool', 'mailbox']
OPS = ['house_style'] + ORDER


# ---------------------------------------------------------------- materials
def _rgb(color):
    if color is None:
        return None
    text = str(color).strip().lower().replace(' ', '_').replace('-', '_')
    if text.startswith('#') and len(text) == 7:
        return (int(text[1:3], 16), int(text[3:5], 16), int(text[5:7], 16))
    if text in PALETTE:
        return PALETTE[text]
    raise Exception('Unknown color %r. Use #RRGGBB or one of: %s' % (color, ', '.join(sorted(PALETTE))))


_ASSETS = {}


def _library_asset(app, description):
    if not _ASSETS:
        for asset in app.GetAssets(Visual.AssetType.Appearance):
            prop = asset.FindByName('description')
            if prop is not None and prop.Value and prop.Value not in _ASSETS:
                _ASSETS[prop.Value] = asset
    return _ASSETS.get(description)


def _tint_targets(asset):
    """Yield (toggle, color) tint pairs on the asset and on any bitmap texture
    connected to its color/albedo slot (Prism assets keep color in the bitmap)."""
    pairs = [(asset.FindByName('common_Tint_toggle'), asset.FindByName('common_Tint_color'))]
    for slot in ('generic_diffuse', 'opaque_albedo', 'surface_albedo'):
        prop = asset.FindByName(slot)
        if prop is not None and prop.NumberOfConnectedProperties > 0:
            texture = prop.GetSingleConnectedAsset()
            if texture is not None:
                pairs.append((texture.FindByName('common_Tint_toggle'), texture.FindByName('common_Tint_color')))
    return [(t, c) for t, c in pairs if t is not None and c is not None]


def _appearance(doc, name, description, base_name, rgb):
    elem = DB.AppearanceAssetElement.GetAppearanceAssetElementByName(doc, name)
    textured = bool(description or base_name)
    if elem is None:
        asset = _library_asset(doc.Application, description) if description else None
        if asset is not None:
            elem = DB.AppearanceAssetElement.Create(doc, name, asset)
        else:
            base = DB.AppearanceAssetElement.GetAppearanceAssetElementByName(doc, base_name or 'Generic')
            if base is None:
                base = DB.AppearanceAssetElement.GetAppearanceAssetElementByName(doc, 'Generic')
                textured = False
            elem = base.Duplicate(name)
    if rgb is not None:
        color = DB.Color(rgb[0], rgb[1], rgb[2])
        with Visual.AppearanceAssetEditScope(doc) as scope:
            asset = scope.Start(elem.Id)
            diffuse = asset.FindByName('generic_diffuse')
            tints = _tint_targets(asset)
            if textured and tints:
                tinted = 0
                for toggle, tint in tints:
                    try:
                        toggle.Value = True
                        tint.SetValueAsColor(color)
                        tinted += 1
                    except Exception:
                        pass  # Prism library textures lock their tint
                if tinted == 0:
                    # Recolor the albedo directly; relief/bump maps keep the texture readable.
                    for slot in ('opaque_albedo', 'surface_albedo', 'generic_diffuse'):
                        prop = asset.FindByName(slot)
                        if prop is not None and prop.IsEditable():
                            if prop.NumberOfConnectedProperties > 0:
                                prop.RemoveConnectedAsset()
                            prop.SetValueAsColor(color)
            elif diffuse is not None:
                diffuse.SetValueAsColor(color)
            else:
                for toggle, tint in tints:
                    toggle.Value = True
                    tint.SetValueAsColor(color)
            scope.Commit(True)
    return elem


def _house_material(doc, name, rgb=None, description=None, base_name=None):
    mat = _material(doc, name)
    if mat is None:
        mat = doc.GetElement(DB.Material.Create(doc, name))
    if rgb is not None:
        mat.Color = DB.Color(rgb[0], rgb[1], rgb[2])
    mat.AppearanceAssetId = _appearance(doc, name, description, base_name, rgb).Id
    mat.UseRenderAppearanceForShading = True
    return mat


def _paint(doc, label, color, default='white'):
    name = str(color or default).lower().replace(' ', '_')
    return _house_material(doc, 'HOUSE - %s - %s' % (label, name), _rgb(color or default))


# ---------------------------------------------------------------- geometry
def _loop(points):
    curves = List[DB.Curve]()
    for i in range(len(points)):
        curves.Add(DB.Line.CreateBound(points[i], points[(i + 1) % len(points)]))
    return DB.CurveLoop.Create(curves)


def _extrude(points, direction, distance, mat):
    loops = List[DB.CurveLoop]()
    loops.Add(_loop(points))
    options = DB.SolidOptions(mat.Id, DB.ElementId.InvalidElementId)
    return DB.GeometryCreationUtilities.CreateExtrusionGeometry(loops, direction, distance, options)


def _box(x0, y0, x1, y1, z0, z1, mat):
    pts = [DB.XYZ(x0, y0, z0), DB.XYZ(x1, y0, z0), DB.XYZ(x1, y1, z0), DB.XYZ(x0, y1, z0)]
    return _extrude(pts, DB.XYZ.BasisZ, z1 - z0, mat)


def _seg_box(origin, u, s0, s1, half_t, z0, z1, mat):
    """Box running along unit vector u from s0 to s1, half_t either side of the line."""
    n = DB.XYZ(-u.Y, u.X, 0)
    a = DB.XYZ(origin.X, origin.Y, z0) + u * s0
    b = DB.XYZ(origin.X, origin.Y, z0) + u * s1
    return _extrude([a + n * half_t, b + n * half_t, b - n * half_t, a - n * half_t],
                    DB.XYZ.BasisZ, z1 - z0, mat)


def _shape(doc, key, solids, category=DB.BuiltInCategory.OST_GenericModel):
    shape = DB.DirectShape.CreateElement(doc, DB.ElementId(category))
    shape.ApplicationId = APP_ID
    shape.ApplicationDataId = key
    shape.SetShape(List[DB.GeometryObject](solids))
    return _tag(shape)


def _shapes(doc, prefix):
    found = []
    for shape in DB.FilteredElementCollector(doc).OfClass(DB.DirectShape).ToElements():
        if shape.ApplicationId == APP_ID and (shape.ApplicationDataId or '').startswith(prefix):
            found.append(shape)
    return found


def _clear(doc, prefix):
    shapes = _shapes(doc, prefix)
    for shape in shapes:
        doc.Delete(shape.Id)
    return len(shapes)


def _tagged(doc, category):
    result = []
    for element in (DB.FilteredElementCollector(doc).OfCategory(category)
                    .WhereElementIsNotElementType().ToElements()):
        parameter = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if parameter is not None and parameter.AsString() == TAG:
            result.append(element)
    return result


def _mark(element):
    parameter = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
    return parameter.AsString() if parameter is not None else None


def _set_mark(element, value):
    parameter = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_MARK)
    if parameter is not None and not parameter.IsReadOnly:
        parameter.Set(value)
    return element


def _finish1_index(structure):
    layers = structure.GetLayers()
    for i in range(layers.Count):
        if layers[i].Function == DB.MaterialFunctionAssignment.Finish1:
            return i
    return 0


def _house_roof(doc):
    roofs = [r for r in _tagged(doc, DB.BuiltInCategory.OST_Roofs) if _mark(r) != GARAGE_MARK]
    if not roofs:
        raise Exception('No house roof found; run the base build first.')
    return roofs[0]


def _roof_top_z(doc):
    return _house_roof(doc).get_BoundingBox(None).Max.Z


def _current_rise(doc):
    roof = _house_roof(doc)
    if isinstance(roof, DB.FootPrintRoof):
        for profile in roof.GetProfiles():
            for curve in profile:
                if roof.get_DefinesSlope(curve):
                    return 12.0 * math.tan(roof.get_SlopeAngle(curve))
    return 5.0


def _parse_name(name, prefix):
    """'HOUSE - Wall - siding - sage' -> ('siding', 'sage')."""
    if name and name.startswith(prefix):
        parts = name[len(prefix):].split(' - ')
        if len(parts) == 2:
            return parts[0], (None if parts[1] == 'natural' else parts[1])
    return None, None


# ---------------------------------------------------------------- operations
def op_roof_pitch(doc, a):
    rise = float(a.get('rise') or 8)
    rise = max(2.0, min(16.0, rise))
    changed = 0
    for roof in _tagged(doc, DB.BuiltInCategory.OST_Roofs):
        if not isinstance(roof, DB.FootPrintRoof):
            continue
        for profile in roof.GetProfiles():
            for curve in profile:
                if roof.get_DefinesSlope(curve):
                    roof.set_SlopeAngle(curve, math.atan(rise / 12.0))
                    changed += 1
    doc.Regenerate()
    return {'rise_per_12': rise, 'sloped_edges': changed}


def _exterior_walls(doc):
    return [w for w in _tagged(doc, DB.BuiltInCategory.OST_Walls)
            if isinstance(w, DB.Wall) and w.WallType.Function == DB.WallFunction.Exterior]


def op_walls(doc, a):
    walls = _exterior_walls(doc)
    if not walls:
        raise Exception('No exterior walls found.')
    wall_type = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.WallType).ToElements():
        if _name(t) == 'HOUSE - Exterior Walls':
            wall_type = t
    if wall_type is None:
        wall_type = walls[0].WallType.Duplicate('HOUSE - Exterior Walls')
    structure = wall_type.GetCompoundStructure()
    index = _finish1_index(structure)
    current = doc.GetElement(structure.GetMaterialId(index))
    cur_finish, cur_color = _parse_name(current.Name if current else '', 'HOUSE - Wall - ')
    finish = (a.get('finish') or cur_finish or 'brick').lower().replace(' ', '_')
    if finish not in WALL_FINISHES:
        raise Exception('Unknown wall finish %r; use %s' % (finish, ', '.join(sorted(WALL_FINISHES))))
    description, base, default = WALL_FINISHES[finish]
    color = a.get('color') or (cur_color if finish == cur_finish else None) or default
    rgb = _rgb(color)
    if finish == 'brick' and rgb is None:
        mat = _material(doc, 'Brick, Common')
    else:
        mat = _house_material(doc, 'HOUSE - Wall - %s - %s' % (finish, color or 'natural'),
                              rgb, description, base)
    structure.SetMaterialId(index, mat.Id)
    wall_type.SetCompoundStructure(structure)
    for wall in walls:
        if wall.WallType.Id != wall_type.Id:
            wall.ChangeTypeId(wall_type.Id)
        if _mark(wall) == GARAGE_MARK:
            _face_out(wall, (GARAGE[0] + GARAGE[2]) / 2.0, (GARAGE[1] + GARAGE[3]) / 2.0)
        else:
            _face_out(wall, 23.0, 16.0)
    return {'finish': finish, 'color': color, 'walls': len(walls)}


def op_roof(doc, a):
    roofs = _tagged(doc, DB.BuiltInCategory.OST_Roofs)
    roof_type = None
    for t in DB.FilteredElementCollector(doc).OfClass(DB.RoofType).ToElements():
        if _name(t) == 'HOUSE - Roof':
            roof_type = t
    if roof_type is None:
        roof_type = doc.GetElement(_house_roof(doc).GetTypeId()).Duplicate('HOUSE - Roof')
    structure = roof_type.GetCompoundStructure()
    index = _finish1_index(structure)
    current = doc.GetElement(structure.GetMaterialId(index))
    cur_finish, cur_color = _parse_name(current.Name if current else '', 'HOUSE - Roof - ')
    finish = (a.get('finish') or cur_finish or 'shingle').lower()
    if finish not in ROOF_FINISHES:
        raise Exception('Unknown roof finish %r; use %s' % (finish, ', '.join(sorted(ROOF_FINISHES))))
    description, base, default = ROOF_FINISHES[finish]
    color = a.get('color') or (cur_color if finish == cur_finish else None) or default
    mat = _house_material(doc, 'HOUSE - Roof - %s - %s' % (finish, color or 'natural'),
                          _rgb(color), description, base)
    structure.SetMaterialId(index, mat.Id)
    roof_type.SetCompoundStructure(structure)
    for roof in roofs:
        if roof.GetTypeId() != roof_type.Id:
            roof.ChangeTypeId(roof_type.Id)
    return {'finish': finish, 'color': color, 'roofs': len(roofs)}


def op_front_door(doc, a):
    color = a.get('color') or 'red'
    door = None
    for candidate in _tagged(doc, DB.BuiltInCategory.OST_Doors):
        host = candidate.Host
        if isinstance(host, DB.Wall) and host.WallType.Function == DB.WallFunction.Exterior:
            door = candidate
    if door is None:
        raise Exception('Front door not found.')
    door_type = None
    for t in (DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Doors)
              .WhereElementIsElementType().ToElements()):
        if _name(t) == 'HOUSE - Front Door':
            door_type = t
    if door_type is None:
        door_type = door.Symbol.Duplicate('HOUSE - Front Door')
    mat = _paint(doc, 'Door', color, 'red')
    parameter = door_type.LookupParameter('Door Material')
    if parameter is None or parameter.IsReadOnly:
        raise Exception('Door family has no editable Door Material parameter.')
    parameter.Set(mat.Id)
    if door.Symbol.Id != door_type.Id:
        door.Symbol = door_type
    return {'color': color}


def op_shutters(doc, a):
    removed = _clear(doc, 'shutters')
    if a.get('enabled') is False:
        return {'removed': removed}
    color = a.get('color') or 'black'
    mat = _paint(doc, 'Shutter', color, 'black')
    solids = []
    for window in _tagged(doc, DB.BuiltInCategory.OST_Windows):
        host = window.Host
        if not isinstance(host, DB.Wall) or host.WallType.Function != DB.WallFunction.Exterior:
            continue
        curve = host.Location.Curve
        u = (curve.GetEndPoint(1) - curve.GetEndPoint(0)).Normalize()
        n = host.Orientation
        p = window.Location.Point
        if (p - DB.XYZ(23, 16, p.Z)).DotProduct(n) < 0:
            n = n.Negate()
        width = window.Symbol.LookupParameter('Width')
        height = window.Symbol.LookupParameter('Height')
        w = width.AsDouble() if width is not None else 3.0
        h = height.AsDouble() if height is not None else 4.0
        sill_param = window.get_Parameter(DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)
        z0 = doc.GetElement(window.LevelId).Elevation + (sill_param.AsDouble() if sill_param else 3.0)
        face = p + n * (host.Width / 2.0 + 0.05)
        sw = w * 0.42
        for side in (-1, 1):
            s0 = side * (w / 2.0 + 0.15)
            s1 = side * (w / 2.0 + 0.15 + sw)
            lo, hi = min(s0, s1), max(s0, s1)
            mid = z0 + h / 2.0
            solids.append(_seg_box(face, u, lo, hi, 0.05, z0, mid - 0.04, mat))
            solids.append(_seg_box(face, u, lo, hi, 0.05, mid + 0.04, z0 + h, mat))
    if solids:
        _shape(doc, 'shutters', solids)
    return {'color': color, 'shutter_panels': len(solids)}


FENCE_X0, FENCE_X1, FENCE_Y0, FENCE_Y1 = -16.2, 62.5, -19.2, 89.2
FENCE_RUNS = [((FENCE_X0, FENCE_Y0), (FENCE_X0, FENCE_Y1)), ((FENCE_X0, FENCE_Y1), (FENCE_X1, FENCE_Y1)),
              ((FENCE_X1, FENCE_Y1), (FENCE_X1, FENCE_Y0)), ((FENCE_X0, FENCE_Y0), (5.0, FENCE_Y0)),
              ((17.0, FENCE_Y0), (47.5, FENCE_Y0)), ((61.5, FENCE_Y0), (FENCE_X1, FENCE_Y0))]


def _fence_run(start, end, style, mat):
    a = DB.XYZ(start[0], start[1], 0)
    b = DB.XYZ(end[0], end[1], 0)
    length = a.DistanceTo(b)
    u = (b - a).Normalize()
    solids = []
    height = {'picket': 3.5, 'privacy': 6.0, 'ranch': 4.0, 'modern': 5.5}[style]
    bays = max(1, int(math.ceil(length / 8.0)))
    for i in range(bays + 1):  # posts
        s = min(length, i * length / bays)
        solids.append(_seg_box(a, u, s - 0.17, s + 0.17, 0.17, -0.2, height + 0.25, mat))
    if style == 'picket':
        for z in (0.8, 2.6):
            solids.append(_seg_box(a, u, 0, length, 0.06, z, z + 0.25, mat))
        s = 0.25
        while s + 0.25 < length:
            solids.append(_seg_box(a, u, s, s + 0.25, 0.04, 0.3, height, mat))
            s += 0.55
    elif style == 'privacy':
        s = 0.0
        while s < length:
            solids.append(_seg_box(a, u, s, min(length, s + 0.46), 0.05, 0.1, height, mat))
            s += 0.5
        solids.append(_seg_box(a, u, 0, length, 0.12, height, height + 0.12, mat))
    elif style == 'ranch':
        for z in (1.0, 2.2, 3.4):
            solids.append(_seg_box(a, u, 0, length, 0.1, z, z + 0.45, mat))
    else:  # modern horizontal slats
        z = 0.3
        while z + 0.35 <= height:
            solids.append(_seg_box(a, u, 0, length, 0.06, z, z + 0.35, mat))
            z += 0.5
    return solids


def op_fence(doc, a):
    removed = _clear(doc, 'fence')
    if a.get('enabled') is False:
        return {'removed': removed}
    style = (a.get('style') or 'picket').lower()
    if style not in FENCE_STYLES:
        raise Exception('Unknown fence style %r; use %s' % (style, ', '.join(FENCE_STYLES)))
    default = {'picket': 'white', 'privacy': 'cedar', 'ranch': 'white', 'modern': 'charcoal'}[style]
    color = a.get('color') or default
    mat = _paint(doc, 'Fence', color, default)
    pieces = 0
    for i, (start, end) in enumerate(FENCE_RUNS):
        solids = _fence_run(start, end, style, mat)
        pieces += len(solids)
        _shape(doc, 'fence-%d' % i, solids)
    return {'style': style, 'color': color, 'pieces': pieces}


TREE_SPOTS = [(-12, -13), (28, -12), (40, -14), (-12, 12), (-11, 32), (-12, 55), (-9, 80),
              (10, 82), (32, 80), (52, 82), (57, 62), (54, 40), (36, 52), (-3, -9), (28, 70), (44, 66)]


def op_trees(doc, a):
    for tree in _tagged(doc, DB.BuiltInCategory.OST_Planting):
        doc.Delete(tree.Id)
    count = max(0, min(len(TREE_SPOTS), int(a.get('count') or 8)))
    symbols = list(DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Planting)
                   .WhereElementIsElementType().ToElements())
    if not symbols:
        raise Exception('No planting families are loaded in this template.')
    level = _find_level(doc, 'House Ground Floor')
    placed = []
    for i in range(count):
        symbol = symbols[(i * 5) % len(symbols)]
        if not symbol.IsActive:
            symbol.Activate()
            doc.Regenerate()
        x, y = TREE_SPOTS[i]
        tree = doc.Create.NewFamilyInstance(DB.XYZ(x, y, level.Elevation), symbol, level,
                                            _Structure.StructuralType.NonStructural)
        _tag(tree)
        placed.append(_name(symbol))
    return {'trees': len(placed), 'species': sorted(set(placed))}


GARAGE = (48.0, 2.0, 61.0, 24.0)


def _garage_roof(doc, level, roof_type, rise):
    x0, y0, x1, y1 = GARAGE
    o = 1.0
    pts = [(x0 - o, y0 - o), (x1 + o, y0 - o), (x1 + o, y1 + o), (x0 - o, y1 + o)]
    outline = DB.CurveArray()
    for i in range(4):
        p, q = pts[i], pts[(i + 1) % 4]
        outline.Append(DB.Line.CreateBound(DB.XYZ(p[0], p[1], level.Elevation),
                                           DB.XYZ(q[0], q[1], level.Elevation)))
    reference = clr.Reference[DB.ModelCurveArray](DB.ModelCurveArray())
    roof = doc.Create.NewFootPrintRoof(outline, level, roof_type, reference)
    curves = reference.Value
    for i in range(curves.Size):
        mc = curves.get_Item(i)
        line = mc.GeometryCurve
        side = abs(line.GetEndPoint(0).X - line.GetEndPoint(1).X) < 0.01  # gable faces the street
        roof.set_DefinesSlope(mc, side)
        if side:
            roof.set_SlopeAngle(mc, math.atan(rise / 12.0))
    return _set_mark(_tag(roof), GARAGE_MARK)


def op_garage(doc, a):
    existing = []
    for cat in (DB.BuiltInCategory.OST_Walls, DB.BuiltInCategory.OST_Roofs, DB.BuiltInCategory.OST_Floors):
        existing += [e for e in _tagged(doc, cat) if _mark(e) == GARAGE_MARK]
    if a.get('enabled') is False or existing:
        for e in existing:
            if doc.GetElement(e.Id) is not None:
                doc.Delete(e.Id)
        _clear(doc, 'garage')
        if a.get('enabled') is False:
            return {'removed': len(existing)}
        doc.Regenerate()
    ground = _find_level(doc, 'House Ground Floor')
    ceiling = _find_level(doc, 'House Ceiling')
    house_walls = _exterior_walls(doc)
    wall_type = house_walls[0].WallType
    x0, y0, x1, y1 = GARAGE
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    walls = []
    for i in range(4):
        walls.append(_set_mark(_wall(doc, ground, wall_type, corners[i], corners[(i + 1) % 4], 9.0), GARAGE_MARK))
    paving = _floor_type_with_material(doc, 'HOUSE - Concrete Paving 6"', 'Concrete, Cast-in-Place gray',
                                       0.5, ['concrete', 'generic'])
    _set_mark(_create_floor(doc, ground, corners, None, paving), GARAGE_MARK)
    _set_mark(_create_floor(doc, ground, [(49, -20), (60, -20), (60, y0), (49, y0)], None, paving), GARAGE_MARK)
    doc.Regenerate()
    doc.Create.NewOpening(walls[0], DB.XYZ(50, y0, ground.Elevation), DB.XYZ(59, y0, ground.Elevation + 7.5))
    roof = _garage_roof(doc, ceiling, doc.GetElement(_house_roof(doc).GetTypeId()), _current_rise(doc))
    doc.Regenerate()
    _attach_walls_to_roof(doc, walls, roof)
    color = a.get('color') or 'white'
    mat = _paint(doc, 'Garage Door', color, 'white')
    panels = []
    for z0, z1 in ((0.05, 1.85), (1.9, 3.7), (3.75, 5.55), (5.6, 7.45)):
        panels.append(_box(50.05, y0 - 0.12, 58.95, y0 + 0.05, ground.Elevation + z0, ground.Elevation + z1, mat))
    _shape(doc, 'garage-door', panels)
    return {'garage_ft': [x1 - x0, y1 - y0], 'driveway': True, 'door_color': color}


def op_chimney(doc, a):
    _clear(doc, 'chimney')
    if a.get('enabled') is False:
        return {'removed': True}
    stone = _house_material(doc, 'HOUSE - Chimney Stone', None, 'Field Stone Wall', None)
    cap = _material(doc, 'Concrete, Cast-in-Place gray')
    top = _roof_top_z(doc) + 2.5
    _shape(doc, 'chimney', [_box(6.5, 24.0, 9.5, 27.0, 0.0, top, stone),
                            _box(6.2, 23.7, 9.8, 27.3, top, top + 0.35, cap)])
    return {'top_ft': round(top + 0.35, 2)}


def _south_roof_plane(doc):
    best = None
    for geo in _house_roof(doc).get_Geometry(DB.Options()):
        if not isinstance(geo, DB.Solid):
            continue
        for face in geo.Faces:
            if isinstance(face, DB.PlanarFace) and face.FaceNormal.Z > 0.2 and face.FaceNormal.Y < -0.1:
                if best is None or face.Area > best.Area:
                    best = face
    if best is None:
        raise Exception('Could not find the south roof slope.')
    return best.Origin, best.FaceNormal


def op_solar_panels(doc, a):
    _clear(doc, 'solar')
    if a.get('enabled') is False:
        return {'removed': True}
    origin, n = _south_roof_plane(doc)
    mat = _house_material(doc, 'HOUSE - Solar Panel', (20, 30, 55))

    def on_roof(x, y):
        return DB.XYZ(x, y, origin.Z - n.Y * (y - origin.Y) / n.Z + 0.25)

    solids = []
    count = int(a.get('count') or 8)
    cols = max(1, min(4, int(math.ceil(count / 2.0))))
    placed = 0
    for row in range(2):
        ya = 1.0 + row * 5.6
        for col in range(cols):
            if placed >= count:
                break
            xa = 29.0 + col * 3.5
            pts = [on_roof(xa, ya), on_roof(xa + 3.25, ya), on_roof(xa + 3.25, ya + 5.3), on_roof(xa, ya + 5.3)]
            solids.append(_extrude(pts, n, 0.12, mat))
            placed += 1
    _shape(doc, 'solar', solids)
    return {'panels': placed}


def op_pool(doc, a):
    _clear(doc, 'pool')
    for floor in _tagged(doc, DB.BuiltInCategory.OST_Floors):
        if _mark(floor) == 'HOUSE-POOL':
            doc.Delete(floor.Id)
    if a.get('enabled') is False:
        return {'removed': True}
    ground = _find_level(doc, 'House Ground Floor')
    paving = _floor_type_with_material(doc, 'HOUSE - Concrete Paving 6"', 'Concrete, Cast-in-Place gray',
                                       0.5, ['concrete', 'generic'])
    _set_mark(_create_floor(doc, ground, [(2, 40), (26, 40), (26, 64), (2, 64)], None, paving), 'HOUSE-POOL')
    water = _house_material(doc, 'HOUSE - Pool Water', (60, 160, 215))
    coping = _house_material(doc, 'HOUSE - Pool Coping', (225, 220, 205))
    _shape(doc, 'pool', [_box(5, 44, 23, 60, 0.0, 0.08, water),
                         _box(4.2, 43.2, 23.8, 44, 0.0, 0.25, coping), _box(4.2, 60, 23.8, 60.8, 0.0, 0.25, coping),
                         _box(4.2, 44, 5, 60, 0.0, 0.25, coping), _box(23, 44, 23.8, 60, 0.0, 0.25, coping)])
    return {'pool_ft': [18, 16]}


def op_mailbox(doc, a):
    _clear(doc, 'mailbox')
    if a.get('enabled') is False:
        return {'removed': True}
    color = a.get('color') or 'black'
    post = _material(doc, 'Softwood, Lumber') or _paint(doc, 'Post', 'white')
    box = _paint(doc, 'Mailbox', color, 'black')
    _shape(doc, 'mailbox', [_box(18.83, -18.67, 19.17, -18.33, -0.2, 3.6, post),
                            _box(18.7, -19.3, 19.3, -17.7, 3.6, 4.2, box)])
    return {'color': color}


def _expand(actions):
    expanded = []
    for action in actions:
        op = action.get('op')
        if op == 'house_style':
            style = (action.get('style') or '').lower().replace(' ', '_').replace('-', '_')
            if style not in STYLES:
                raise Exception('Unknown house style %r; use %s' % (style, ', '.join(sorted(STYLES))))
            expanded.extend([dict(x) for x in STYLES[style]])
        elif op in ORDER:
            expanded.append(action)
        else:
            raise Exception('Unknown customization op %r; use %s' % (op, ', '.join(OPS)))
    # Later actions override earlier ones for the same op (explicit asks beat a style preset).
    merged = {}
    for action in expanded:
        merged.setdefault(action['op'], {}).update(action)
    if 'roof_pitch' in merged:  # roof-mounted items must be rebuilt on the new slope
        if _shapes(doc_holder[0], 'solar') and 'solar_panels' not in merged:
            merged['solar_panels'] = {'op': 'solar_panels'}
        if _shapes(doc_holder[0], 'chimney') and 'chimney' not in merged:
            merged['chimney'] = {'op': 'chimney'}
    return [merged[op] for op in ORDER if op in merged]


doc_holder = [None]
HANDLERS = {
    'roof_pitch': op_roof_pitch, 'walls': op_walls, 'roof': op_roof, 'front_door': op_front_door,
    'garage': op_garage, 'shutters': op_shutters, 'fence': op_fence, 'trees': op_trees,
    'chimney': op_chimney, 'solar_panels': op_solar_panels, 'pool': op_pool, 'mailbox': op_mailbox,
}


def customize(doc, actions):
    doc_holder[0] = doc
    if _find_level(doc, 'House Ground Floor') is None:
        raise Exception('Build the base house before customizing it.')
    applied = []
    for action in _expand(actions):
        applied.append({'op': action['op'], 'result': HANDLERS[action['op']](doc, action)})
        doc.Regenerate()
    view = _find_view(doc, VIEW_PREFIX + 'Overall 3D')
    if view is not None:
        _make_realistic(view)
    return applied

# -*- coding: utf-8 -*-
"""Deterministic two-bedroom house API for pyRevit Routes + Revit 2027."""
from pyrevit import routes, DB
import traceback
import os
import math
import clr

api = routes.API('house-revit')
TAG = 'NVIDIA_OPEN_SHELL_HOUSE_DEMO'
VIEW_PREFIX = 'HOUSE - '


def _doc(uiapp):
    return uiapp.ActiveUIDocument.Document


def _uidoc(uiapp):
    return uiapp.ActiveUIDocument


def _error(ex):
    return routes.Response(status=500, data={
        'ok': False,
        'message': str(ex),
        'trace': traceback.format_exc()
    })


def _name(element):
    try:
        return DB.Element.Name.GetValue(element)
    except Exception:
        try:
            return element.Name
        except Exception:
            return ''


class _SwallowWarnings(DB.IFailuresPreprocessor):
    """Delete warning-level failures so no modal dialog stalls an unattended demo."""
    __namespace__ = 'HouseRevitBridge'

    def PreprocessFailures(self, accessor):
        for message in list(accessor.GetFailureMessages()):
            if message.GetSeverity() == DB.FailureSeverity.Warning:
                accessor.DeleteWarning(message)
        return DB.FailureProcessingResult.Continue


def _tx(doc, name, fn):
    transaction = DB.Transaction(doc, name)
    options = transaction.GetFailureHandlingOptions()
    options.SetFailuresPreprocessor(_SwallowWarnings())
    options.SetClearAfterRollback(True)
    transaction.SetFailureHandlingOptions(options)
    transaction.Start()
    try:
        value = fn()
        transaction.Commit()
        return value
    except Exception:
        if transaction.HasStarted() and not transaction.HasEnded():
            transaction.RollBack()
        raise


def _tag(element):
    try:
        parameter = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
        if parameter is not None and not parameter.IsReadOnly:
            parameter.Set(TAG)
    except Exception:
        pass
    return element


def _first_type(doc, category):
    items = (DB.FilteredElementCollector(doc)
             .OfCategory(category)
             .WhereElementIsElementType()
             .ToElements())
    for item in items:
        return item
    return None


def _type_named(doc, category, preferred_words):
    items = (DB.FilteredElementCollector(doc)
             .OfCategory(category)
             .WhereElementIsElementType()
             .ToElements())
    lowered = []
    for word in preferred_words:
        lowered.append(word.lower())
    for item in items:
        item_name = _name(item).lower()
        for word in lowered:
            if word in item_name:
                return item
    for item in items:
        return item
    return None


def _find_level(doc, name):
    levels = DB.FilteredElementCollector(doc).OfClass(DB.Level).ToElements()
    for level in levels:
        if level.Name == name:
            return level
    return None


def _ensure_level(doc, name, elevation):
    level = _find_level(doc, name)
    if level is None:
        level = DB.Level.Create(doc, elevation)
        level.Name = name
        _tag(level)
    return level


def _view_family_type(doc, family):
    types = DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType).ToElements()
    for view_type in types:
        if view_type.ViewFamily == family:
            return view_type
    return None


def _find_view(doc, name):
    views = DB.FilteredElementCollector(doc).OfClass(DB.View).ToElements()
    for view in views:
        if not view.IsTemplate and view.Name == name:
            return view
    return None


def _ensure_plan(doc, level, name):
    view = _find_view(doc, name)
    if view is None:
        family_type = _view_family_type(doc, DB.ViewFamily.FloorPlan)
        view = DB.ViewPlan.Create(doc, family_type.Id, level.Id)
        view.Name = name
        view.Scale = 48
        _tag(view)
    return view


def _make_realistic(view):
    """3D views must always show real materials, never wireframe/hidden-line.
    Detaches any view template that would otherwise lock the display style."""
    if view is None or not isinstance(view, DB.View3D) or view.IsTemplate:
        return False
    if view.ViewTemplateId != DB.ElementId.InvalidElementId:
        view.ViewTemplateId = DB.ElementId.InvalidElementId
    view.DisplayStyle = DB.DisplayStyle.Realistic
    view.DetailLevel = DB.ViewDetailLevel.Fine
    return view.DisplayStyle == DB.DisplayStyle.Realistic


def _ensure_3d(doc, name):
    view = _find_view(doc, name)
    if view is None:
        family_type = _view_family_type(doc, DB.ViewFamily.ThreeDimensional)
        view = DB.View3D.CreateIsometric(doc, family_type.Id)
        view.Name = name
        _tag(view)
    _make_realistic(view)
    return view


def _make_realistic_in_tx(doc, view):
    """Set the Realistic style from outside a transaction (route handlers)."""
    if view is None or not isinstance(view, DB.View3D) or view.IsTemplate:
        return False
    if view.DisplayStyle == DB.DisplayStyle.Realistic:
        return True
    return _tx(doc, 'House - realistic 3D display', lambda: _make_realistic(view))


def _material(doc, name):
    for material in DB.FilteredElementCollector(doc).OfClass(DB.Material).ToElements():
        if material.Name == name:
            return material
    return None


def _floor_type_with_material(doc, type_name, material_name, thickness_ft, fallback_words):
    """Return a single-layer floor type finished in a named material, so the
    3D view renders real material (concrete, wood) instead of a blank Generic slab."""
    floor_types = list(DB.FilteredElementCollector(doc).OfClass(DB.FloorType).ToElements())
    for floor_type in floor_types:
        if _name(floor_type) == type_name:
            return floor_type
    material = _material(doc, material_name)
    base = None
    for floor_type in floor_types:
        if _name(floor_type).lower().startswith('generic') and floor_type.GetCompoundStructure() is not None:
            base = floor_type
            break
    if material is None or base is None:
        return _type_named(doc, DB.BuiltInCategory.OST_Floors, fallback_words)
    new_type = base.Duplicate(type_name)
    structure = new_type.GetCompoundStructure()
    structure.SetLayerWidth(0, thickness_ft)
    structure.SetMaterialId(0, material.Id)
    new_type.SetCompoundStructure(structure)
    return new_type


LOT_POINTS = [(-17, -20), (63, -20), (63, 90), (-17, 90)]
GRADE_FT = -0.2  # lawn sits just below the slab and paving tops so they read cleanly


def _create_lawn(doc, level):
    """Grass site surface over the whole lot. Prefers a Grassland toposolid;
    falls back to a thin floor finished in the Grass material."""
    from System.Collections.Generic import List
    loops = List[DB.CurveLoop]()
    loops.Add(_curve_loop(LOT_POINTS, 0.0))
    topo_types = []
    if hasattr(DB, 'ToposolidType'):
        topo_types = list(DB.FilteredElementCollector(doc).OfClass(DB.ToposolidType).ToElements())
    grass_type = None
    for topo_type in topo_types:
        if 'grass' in _name(topo_type).lower():
            grass_type = topo_type
            break
    if grass_type is not None:
        points = List[DB.XYZ]()
        for x, y in LOT_POINTS:
            points.Add(DB.XYZ(x, y, GRADE_FT))
        return _tag(DB.Toposolid.Create(doc, loops, points, grass_type.Id, level.Id)), 'toposolid'
    lawn_type = _floor_type_with_material(doc, 'HOUSE - Lawn', 'Grass', 0.25, ['generic'])
    floor = DB.Floor.Create(doc, loops, lawn_type.Id, level.Id)
    offset = floor.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM)
    if offset is not None and not offset.IsReadOnly:
        offset.Set(GRADE_FT)
    return _tag(floor), 'floor'


def _curve_loop(points, z):
    loop = DB.CurveLoop()
    count = len(points)
    index = 0
    while index < count:
        a = points[index]
        b = points[(index + 1) % count]
        loop.Append(DB.Line.CreateBound(DB.XYZ(a[0], a[1], z), DB.XYZ(b[0], b[1], z)))
        index += 1
    return loop


def _create_floor(doc, level, points, preferred_names, floor_type=None):
    if floor_type is None:
        floor_type = _type_named(doc, DB.BuiltInCategory.OST_Floors, preferred_names)
    if floor_type is None:
        raise Exception('No floor type is loaded in the active Revit template.')
    from System.Collections.Generic import List
    loops = List[DB.CurveLoop]()
    loops.Add(_curve_loop(points, level.Elevation))
    floor = DB.Floor.Create(doc, loops, floor_type.Id, level.Id)
    return _tag(floor)


def _face_out(wall, cx, cy):
    """Flip a wall so its exterior finish faces away from (cx, cy).
    Counter-clockwise wall loops otherwise put the gypsum on the street side."""
    # New walls have no geometry until the document regenerates; reading
    # Orientation/Flip before that throws "Can not get face for the specified Wall".
    try:
        wall.Document.Regenerate()
    except Exception:
        pass
    curve = wall.Location.Curve
    mid = curve.Evaluate(0.5, True)
    try:
        facing = wall.Orientation
    except Exception:
        return wall  # leave unflipped rather than abort the whole envelope
    if (mid.X - cx) * facing.X + (mid.Y - cy) * facing.Y < 0:
        try:
            wall.Flip()
        except Exception:
            pass
    return wall


def _wall(doc, level, wall_type, a, b, height, structural=False):
    line = DB.Line.CreateBound(DB.XYZ(a[0], a[1], level.Elevation),
                               DB.XYZ(b[0], b[1], level.Elevation))
    wall = DB.Wall.Create(doc, line, wall_type.Id, level.Id, height, 0.0, False, structural)
    return _tag(wall)


# House footprint is (0,0)-(46,32); the gable ridge runs east-west.
ROOF_OVERHANG = 1.5
ROOF_PITCH = 5.0 / 12.0
WINDOW_SILL_FT = 3.0          # standard residential sill height
WALK_X0, WALK_X1 = 6.0, 16.0  # one consistent 10 ft porch + front walk


def _roof_types(doc):
    """Roof types to try, preferring a residential shingle roof; never sloped glazing."""
    types = list(DB.FilteredElementCollector(doc)
                 .OfCategory(DB.BuiltInCategory.OST_Roofs)
                 .WhereElementIsElementType()
                 .ToElements())
    ranked = []
    for words in (['shingle', 'asphalt', 'rafter'], ['generic'], ['']):
        for item in types:
            name = _name(item).lower()
            if 'glaz' in name or item in ranked or not isinstance(item, DB.RoofType):
                continue
            for word in words:
                if word in name:
                    ranked.append(item)
                    break
    return ranked


def _footprint_gable(doc, level, roof_type):
    o = ROOF_OVERHANG
    points = [(-o, -o), (46 + o, -o), (46 + o, 32 + o), (-o, 32 + o)]
    outline = DB.CurveArray()
    index = 0
    while index < len(points):
        a = points[index]
        b = points[(index + 1) % len(points)]
        outline.Append(DB.Line.CreateBound(DB.XYZ(a[0], a[1], level.Elevation),
                                           DB.XYZ(b[0], b[1], level.Elevation)))
        index += 1
    reference = clr.Reference[DB.ModelCurveArray](DB.ModelCurveArray())  # Revit 2027 rejects a null ref
    roof = doc.Create.NewFootPrintRoof(outline, level, roof_type, reference)
    curves = reference.Value
    sloped = 0
    index = 0
    while index < curves.Size:
        model_curve = curves.get_Item(index)
        line = model_curve.GeometryCurve
        # Long (east-west) eaves slope; short gable-end edges stay vertical.
        is_eave = abs(line.GetEndPoint(0).Y - line.GetEndPoint(1).Y) < 0.01
        roof.set_DefinesSlope(model_curve, is_eave)
        if is_eave:
            roof.set_SlopeAngle(model_curve, math.atan(ROOF_PITCH))
            sloped += 1
        index += 1
    if sloped != 2:
        raise Exception('Footprint roof produced %d sloped eaves, expected 2.' % sloped)
    return roof


def _extrusion_gable(doc, level, roof_type, view):
    """Gable drawn as a pitched profile in the west gable plane, extruded east."""
    o = ROOF_OVERHANG
    z = level.Elevation
    ridge = z + (16.0 + o) * ROOF_PITCH
    plane = doc.Create.NewReferencePlane(DB.XYZ(-o, -o, z), DB.XYZ(-o, 32 + o, z),
                                         DB.XYZ.BasisZ, view)
    _tag(plane)
    profile = DB.CurveArray()
    profile.Append(DB.Line.CreateBound(DB.XYZ(-o, -o, z), DB.XYZ(-o, 16.0, ridge)))
    profile.Append(DB.Line.CreateBound(DB.XYZ(-o, 16.0, ridge), DB.XYZ(-o, 32 + o, z)))
    roof = doc.Create.NewExtrusionRoof(profile, plane, level, roof_type, 0.0, 46 + 2 * o)
    doc.Regenerate()
    box = roof.get_BoundingBox(None)
    if box is None or box.Max.X < 40.0:  # extruded the wrong way along the plane normal
        doc.Delete(roof.Id)
        roof = doc.Create.NewExtrusionRoof(profile, plane, level, roof_type, 0.0, -(46 + 2 * o))
    return roof


def _gable_roof(doc, level, view):
    """Always produce a pitched (angled) roof. Tries footprint, then extrusion,
    across every usable roof type; raises rather than falling back to flat."""
    attempts = []
    for roof_type in _roof_types(doc):
        for kind, build in (('gable-footprint', lambda t: _footprint_gable(doc, level, t)),
                            ('gable-extrusion', lambda t: _extrusion_gable(doc, level, t, view))):
            sub = DB.SubTransaction(doc)
            sub.Start()
            try:
                roof = build(roof_type)
                doc.Regenerate()
                box = roof.get_BoundingBox(None)
                if box is None or box.Max.Z - level.Elevation < 3.0:
                    raise Exception('Roof is not pitched (height %.2f ft).' %
                                    (0 if box is None else box.Max.Z - level.Elevation))
                sub.Commit()
                return _tag(roof), kind, attempts
            except Exception as ex:
                if sub.HasStarted() and not sub.HasEnded():
                    sub.RollBack()
                attempts.append('%s / %s: %s' % (_name(roof_type), kind, ex))
    raise Exception('Could not create a pitched roof: %s' % '; '.join(attempts))


def _attach_walls_to_roof(doc, walls, roof):
    attached = 0
    for wall in walls:
        try:
            wall.AddAttachment(roof.Id, DB.AttachmentLocation.Top)
            attached += 1
        except Exception:
            pass
    return attached


def _activate(doc, symbol):
    if symbol is not None and not symbol.IsActive:
        symbol.Activate()
        doc.Regenerate()


def _symbol(doc, category, preferred_words):
    return _type_named(doc, category, preferred_words)


def _place_hosted(doc, symbol, host, level, point):
    if symbol is None or host is None:
        return None
    _activate(doc, symbol)
    import Autodesk.Revit.DB.Structure as Structure
    instance = doc.Create.NewFamilyInstance(
        DB.XYZ(point[0], point[1], level.Elevation), symbol, host, level,
        Structure.StructuralType.NonStructural)
    return _tag(instance)


def _set_room(room, number, name):
    try:
        room.Number = number
    except Exception:
        pass
    try:
        room.Name = name
    except Exception:
        parameter = room.get_Parameter(DB.BuiltInParameter.ROOM_NAME)
        if parameter is not None and not parameter.IsReadOnly:
            parameter.Set(name)
    _tag(room)


def _create_section(doc, name, origin, view_direction, width, height, depth):
    existing = _find_view(doc, name)
    if existing is not None:
        return existing
    section_type = _view_family_type(doc, DB.ViewFamily.Section)
    transform = DB.Transform.Identity
    up = DB.XYZ.BasisZ
    direction = view_direction.Normalize()
    right = up.CrossProduct(direction).Normalize()
    transform.Origin = origin
    transform.BasisX = right
    transform.BasisY = up
    transform.BasisZ = direction
    box = DB.BoundingBoxXYZ()
    box.Transform = transform
    box.Min = DB.XYZ(-width / 2.0, -2.0, 0.0)
    box.Max = DB.XYZ(width / 2.0, height, depth)
    view = DB.ViewSection.CreateSection(doc, section_type.Id, box)
    view.Name = name
    view.Scale = 48
    return _tag(view)


def _make_sheet(doc, number, name):
    sheets = DB.FilteredElementCollector(doc).OfClass(DB.ViewSheet).ToElements()
    for sheet in sheets:
        if sheet.SheetNumber == number:
            return sheet
    titleblock = _first_type(doc, DB.BuiltInCategory.OST_TitleBlocks)
    titleblock_id = titleblock.Id if titleblock is not None else DB.ElementId.InvalidElementId
    sheet = DB.ViewSheet.Create(doc, titleblock_id)
    sheet.SheetNumber = number
    sheet.Name = name
    return _tag(sheet)


def _place_view(doc, sheet, view, point):
    if view is None:
        return False
    if DB.Viewport.CanAddViewToSheet(doc, sheet.Id, view.Id):
        DB.Viewport.Create(doc, sheet.Id, view.Id, DB.XYZ(point[0], point[1], 0.0))
        return True
    return False


def _counts(doc):
    categories = {
        'walls': DB.BuiltInCategory.OST_Walls,
        'floors': DB.BuiltInCategory.OST_Floors,
        'roofs': DB.BuiltInCategory.OST_Roofs,
        'doors': DB.BuiltInCategory.OST_Doors,
        'windows': DB.BuiltInCategory.OST_Windows,
        'rooms': DB.BuiltInCategory.OST_Rooms,
    }
    if hasattr(DB.BuiltInCategory, 'OST_Toposolid'):
        categories['site'] = DB.BuiltInCategory.OST_Toposolid
    result = {}
    for key in categories:
        count = 0
        elements = (DB.FilteredElementCollector(doc)
                    .OfCategory(categories[key])
                    .WhereElementIsNotElementType()
                    .ToElements())
        for element in elements:
            parameter = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
            if parameter is not None and parameter.AsString() == TAG:
                count += 1
        result[key] = count
    return result


@api.route('/status', methods=['GET'])
def status(uiapp):
    try:
        document = _doc(uiapp)
        return {
            'ok': True,
            'bridge': 'HouseRevitBridge',
            'api': 'house-revit',
            'revit_version': uiapp.Application.VersionName,
            'document': document.Title,
            'active_view': _uidoc(uiapp).ActiveView.Name,
        }
    except Exception as ex:
        return _error(ex)


def _default_template(app, explicit=None):
    if explicit:
        if not os.path.isfile(explicit):
            raise Exception('Template not found: %s' % explicit)
        return explicit
    root = r'C:\ProgramData\Autodesk\RVT %s\Templates' % app.VersionNumber
    for rel in [r'English-Imperial\default.rte', r'English\DefaultUS-Canada.rte']:
        candidate = os.path.join(root, rel)
        if os.path.isfile(candidate):
            return candidate
    configured = app.DefaultProjectTemplate
    if configured and os.path.isfile(configured):
        return configured
    raise Exception('No Architectural project template found; pass template_path.')


@api.route('/house/app_status', methods=['GET'])
def app_status(uiapp):
    """Works from the Revit start screen (no active document required)."""
    try:
        uidoc = uiapp.ActiveUIDocument
        return {
            'ok': True,
            'bridge': 'HouseRevitBridge',
            'revit_version': uiapp.Application.VersionName,
            'state': 'document_open' if uidoc is not None else 'start_screen',
            'document': uidoc.Document.Title if uidoc is not None else None,
        }
    except Exception as ex:
        return _error(ex)


@api.route('/house/new_project', methods=['POST'])
def new_project(request, uiapp):
    """Create a fresh Architectural project and make it active (start-screen safe).

    Body: {"path": "...\\outputs\\Two_Bedroom_House_Revit_BIM.rvt", "template_path": optional}
    Revit can only activate a document that exists on disk, so the new project
    is saved to `path` first. /house/save later saves in place to the same path.
    """
    try:
        body = request.data or {}
        path = body.get('path')
        if not path:
            return routes.Response(status=400, data={'ok': False, 'message': 'path is required'})
        app = uiapp.Application
        template = _default_template(app, body.get('template_path'))
        folder = os.path.dirname(path)
        if folder and not os.path.isdir(folder):
            os.makedirs(folder)
        # Any document already open at the target path (e.g. a previous run)
        # is replaced: build at a staging path, activate it, close the old one,
        # then save over the target.
        stale = [d for d in app.Documents
                 if not d.IsLinked and (d.PathName or '').lower() == path.lower()]
        staging = os.path.splitext(path)[0] + '_staging.rvt'
        new_doc = app.NewProjectDocument(template)
        options = DB.SaveAsOptions()
        options.OverwriteExistingFile = True
        new_doc.SaveAs(staging if stale else path, options)
        uidoc = uiapp.OpenAndActivateDocument(staging if stale else path)
        if stale:
            for old in stale:
                old.Close(False)
            uidoc.Document.SaveAs(path, options)
            try:
                os.remove(staging)
            except Exception:
                pass
        return {'ok': True, 'template': template, 'path': path, 'document': uidoc.Document.Title,
                'replaced_open_document': bool(stale)}
    except Exception as ex:
        return _error(ex)


@api.route('/house/reset', methods=['POST'])
def reset_house(request, uiapp):
    try:
        document = _doc(uiapp)
        active_id = _uidoc(uiapp).ActiveView.Id

        def action():
            deleted = 0
            elements = list(DB.FilteredElementCollector(document).WhereElementIsNotElementType().ToElements())
            # Sheets first so their viewports do not prevent view cleanup.
            ordered = []
            for element in elements:
                if isinstance(element, DB.ViewSheet):
                    ordered.append(element)
            for element in elements:
                if not isinstance(element, DB.ViewSheet):
                    ordered.append(element)
            for element in ordered:
                if element.Id == active_id:
                    continue
                remove = False
                try:
                    parameter = element.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
                    remove = parameter is not None and parameter.AsString() == TAG
                except Exception:
                    remove = False
                if not remove and isinstance(element, DB.View) and not element.IsTemplate:
                    remove = element.Name.startswith(VIEW_PREFIX)
                if not remove and isinstance(element, DB.ViewSheet):
                    remove = element.SheetNumber in ['A-101', 'A-201']
                if remove and document.GetElement(element.Id) is not None:
                    try:
                        document.Delete(element.Id)
                        deleted += 1
                    except Exception:
                        pass
            return deleted

        deleted_count = _tx(document, 'Reset OpenShell house demo', action)
        return {'ok': True, 'deleted': deleted_count}
    except Exception as ex:
        return _error(ex)


@api.route('/house/project', methods=['POST'])
def build_project(request, uiapp):
    try:
        document = _doc(uiapp)
        body = request.data or {}

        def action():
            info = document.ProjectInformation
            values = [
                (DB.BuiltInParameter.PROJECT_NAME, body.get('project_name', 'OpenShell Two-Bedroom House')),
                (DB.BuiltInParameter.PROJECT_NUMBER, body.get('project_number', 'NV-AU-001')),
                (DB.BuiltInParameter.CLIENT_NAME, body.get('client', 'Autodesk Conference Demonstration')),
                (DB.BuiltInParameter.PROJECT_ORGANIZATION_NAME, body.get('organization', 'NVIDIA')),
            ]
            for built_in, value in values:
                try:
                    parameter = info.get_Parameter(built_in)
                    if parameter is not None and not parameter.IsReadOnly:
                        parameter.Set(value)
                except Exception:
                    pass

            ground = _ensure_level(document, 'House Ground Floor', 0.0)
            ceiling = _ensure_level(document, 'House Ceiling', 9.0)
            roof = _ensure_level(document, 'House Roof', 14.0)
            plan = _ensure_plan(document, ground, VIEW_PREFIX + 'Ground Floor Plan')

            # Lot boundary and setbacks as visible Revit model lines.
            plane = DB.Plane.CreateByNormalAndOrigin(DB.XYZ.BasisZ, DB.XYZ.Zero)
            sketch_plane = DB.SketchPlane.Create(document, plane)
            _tag(sketch_plane)
            line_sets = [
                [(-17, -20), (63, -20), (63, 90), (-17, 90)],
                [(-9, 0), (55, 0), (55, 70), (-9, 70)],
            ]
            for points in line_sets:
                index = 0
                while index < len(points):
                    a = points[index]
                    b = points[(index + 1) % len(points)]
                    curve = DB.Line.CreateBound(DB.XYZ(a[0], a[1], 0.0), DB.XYZ(b[0], b[1], 0.0))
                    model_curve = document.Create.NewModelCurve(curve, sketch_plane)
                    _tag(model_curve)
                    index += 1

            return {
                'levels': [ground.Name, ceiling.Name, roof.Name],
                'plan_view': plan.Name,
                'lot_ft': [80, 110],
            }

        result = _tx(document, 'House stage 1 - project and site', action)
        _uidoc(uiapp).ActiveView = _find_view(document, VIEW_PREFIX + 'Ground Floor Plan')
        _uidoc(uiapp).RefreshActiveView()
        return {'ok': True, 'stage': 'project', 'result': result}
    except Exception as ex:
        return _error(ex)


@api.route('/house/envelope', methods=['POST'])
def build_envelope(request, uiapp):
    try:
        document = _doc(uiapp)

        def action():
            ground = _find_level(document, 'House Ground Floor')
            ceiling = _find_level(document, 'House Ceiling')
            roof_level = _find_level(document, 'House Roof')
            if ground is None or ceiling is None or roof_level is None:
                raise Exception('Run /house/project before /house/envelope.')

            exterior_type = _type_named(document, DB.BuiltInCategory.OST_Walls,
                                        ['exterior', 'generic - 8', 'brick'])
            if exterior_type is None:
                raise Exception('No basic wall type is loaded in the active Revit template.')
            walls = {}
            walls['south'] = _wall(document, ground, exterior_type, (0, 0), (46, 0), 9.0)
            walls['east'] = _wall(document, ground, exterior_type, (46, 0), (46, 32), 9.0)
            walls['north'] = _wall(document, ground, exterior_type, (46, 32), (0, 32), 9.0)
            walls['west'] = _wall(document, ground, exterior_type, (0, 32), (0, 0), 9.0)
            for wall in walls.values():
                _face_out(wall, 23.0, 16.0)
            _create_floor(document, ground, [(0, 0), (46, 0), (46, 32), (0, 32)],
                          ['wood finish', 'wood', 'residential', 'generic'])
            # Entry porch and front walk share one width (centered on the
            # x=11 front door) so the path reads as a single walkway.
            paving = _floor_type_with_material(document, 'HOUSE - Concrete Paving 6"',
                                               'Concrete, Cast-in-Place gray', 0.5,
                                               ['foundation slab', 'concrete', 'generic'])
            _create_floor(document, ground, [(WALK_X0, -5), (WALK_X1, -5), (WALK_X1, 0), (WALK_X0, 0)],
                          None, paving)
            _create_floor(document, ground, [(WALK_X0, -20), (WALK_X1, -20), (WALK_X1, -5), (WALK_X0, -5)],
                          None, paving)
            lawn, lawn_kind = _create_lawn(document, ground)

            plan = _find_view(document, VIEW_PREFIX + 'Ground Floor Plan')
            roof, roof_kind, attempts = _gable_roof(document, ceiling, plan)
            document.Regenerate()
            # Close the triangular gable ends: extend every exterior wall up
            # to the underside of the sloped roof.
            attached = _attach_walls_to_roof(document, walls.values(), roof)
            document.Regenerate()
            _ensure_3d(document, VIEW_PREFIX + 'Overall 3D')  # view creation needs the open transaction
            return {'exterior_walls': 4, 'floor_plates': 3, 'roof': roof_kind,
                    'lawn': lawn_kind, 'lawn_id': lawn.Id.ToString(),
                    'display_style': 'Realistic',
                    'roof_type': _name(document.GetElement(roof.GetTypeId())),
                    'walls_attached_to_roof': attached, 'roof_failed_attempts': attempts}

        result = _tx(document, 'House stage 2 - envelope', action)
        view = _find_view(document, VIEW_PREFIX + 'Overall 3D')
        _uidoc(uiapp).ActiveView = view
        _uidoc(uiapp).RefreshActiveView()
        return {'ok': True, 'stage': 'envelope', 'result': result}
    except Exception as ex:
        return _error(ex)


@api.route('/house/interior', methods=['POST'])
def build_interior(request, uiapp):
    try:
        document = _doc(uiapp)

        def action():
            ground = _find_level(document, 'House Ground Floor')
            if ground is None:
                raise Exception('Run /house/project before /house/interior.')
            interior_type = _type_named(document, DB.BuiltInCategory.OST_Walls,
                                        ['interior', 'partition', 'generic - 4'])
            if interior_type is None:
                interior_type = _first_type(document, DB.BuiltInCategory.OST_Walls)
            partitions = {}
            partitions['public_private'] = _wall(document, ground, interior_type, (28, 0), (28, 32), 9.0)
            partitions['bedrooms'] = _wall(document, ground, interior_type, (28, 14), (46, 14), 9.0)
            partitions['service'] = _wall(document, ground, interior_type, (28, 23), (46, 23), 9.0)
            partitions['bath_utility'] = _wall(document, ground, interior_type, (37, 23), (37, 32), 9.0)

            exterior = {}
            walls = (DB.FilteredElementCollector(document)
                     .OfCategory(DB.BuiltInCategory.OST_Walls)
                     .WhereElementIsNotElementType().ToElements())
            for wall in walls:
                location = wall.Location
                if location is None or not hasattr(location, 'Curve'):
                    continue
                a = location.Curve.GetEndPoint(0)
                b = location.Curve.GetEndPoint(1)
                if abs(a.Y) < 0.01 and abs(b.Y) < 0.01:
                    exterior['south'] = wall
                elif abs(a.Y - 32.0) < 0.01 and abs(b.Y - 32.0) < 0.01:
                    exterior['north'] = wall
                elif abs(a.X) < 0.01 and abs(b.X) < 0.01:
                    exterior['west'] = wall
                elif abs(a.X - 46.0) < 0.01 and abs(b.X - 46.0) < 0.01:
                    exterior['east'] = wall

            door_symbol = _symbol(document, DB.BuiltInCategory.OST_Doors, ['36', 'single', 'flush'])
            window_symbol = _symbol(document, DB.BuiltInCategory.OST_Windows, ['36', 'fixed', 'casement'])
            doors = 0
            windows = 0
            placements = [
                (door_symbol, exterior.get('south'), (11, 0)),
                (door_symbol, partitions['public_private'], (28, 7)),
                (door_symbol, partitions['public_private'], (28, 18)),
                (door_symbol, partitions['service'], (32, 23)),
                (door_symbol, partitions['service'], (41, 23)),
            ]
            for symbol, host, point in placements:
                if _place_hosted(document, symbol, host, ground, point) is not None:
                    doors += 1
            window_placements = [
                (exterior.get('west'), (0, 9)),
                (exterior.get('west'), (0, 23)),
                (exterior.get('east'), (46, 7)),
                (exterior.get('east'), (46, 18)),
                (exterior.get('north'), (32.5, 32)),  # centered on bathroom; clear of the x=37 partition join
                (exterior.get('south'), (21, 0)),
            ]
            for host, point in window_placements:
                window = _place_hosted(document, window_symbol, host, ground, point)
                if window is not None:
                    sill = window.get_Parameter(DB.BuiltInParameter.INSTANCE_SILL_HEIGHT_PARAM)
                    if sill is not None and not sill.IsReadOnly:
                        sill.Set(WINDOW_SILL_FT)
                    windows += 1

            document.Regenerate()
            rooms = [
                ('101', 'Living / Dining / Kitchen', 14, 16),
                ('102', 'Bedroom 1', 37, 7),
                ('103', 'Bedroom 2', 37, 18),
                ('104', 'Bathroom', 32, 27),
                ('105', 'Utility / Storage', 41, 27),
            ]
            created_rooms = 0
            for number, name, x, y in rooms:
                try:
                    room = document.Create.NewRoom(ground, DB.UV(x, y))
                    _set_room(room, number, name)
                    created_rooms += 1
                except Exception:
                    pass
            return {
                'partitions': len(partitions),
                'doors': doors,
                'windows': windows,
                'rooms': created_rooms,
                'family_note': 'Door/window counts depend on families loaded by the Architectural template.',
            }

        result = _tx(document, 'House stage 3 - rooms and openings', action)
        plan = _find_view(document, VIEW_PREFIX + 'Ground Floor Plan')
        if plan is not None:
            _uidoc(uiapp).ActiveView = plan
        _uidoc(uiapp).RefreshActiveView()
        return {'ok': True, 'stage': 'interior', 'result': result}
    except Exception as ex:
        return _error(ex)


@api.route('/house/documentation', methods=['POST'])
def build_documentation(request, uiapp):
    try:
        document = _doc(uiapp)

        def action():
            ground = _find_level(document, 'House Ground Floor')
            plan = _ensure_plan(document, ground, VIEW_PREFIX + 'Ground Floor Plan')
            view3d = _ensure_3d(document, VIEW_PREFIX + 'Overall 3D')
            south = _create_section(document, VIEW_PREFIX + 'South Elevation',
                                    DB.XYZ(23, -12, 0), DB.XYZ(0, 1, 0), 70, 25, 60)
            east = _create_section(document, VIEW_PREFIX + 'East Elevation',
                                   DB.XYZ(58, 16, 0), DB.XYZ(-1, 0, 0), 55, 25, 70)
            sheet_plan = _make_sheet(document, 'A-101', 'Ground Floor Plan')
            sheet_elev = _make_sheet(document, 'A-201', 'Elevations and 3D View')
            placed = 0
            if _place_view(document, sheet_plan, plan, (1.35, 0.9)):
                placed += 1
            if _place_view(document, sheet_elev, south, (0.85, 1.25)):
                placed += 1
            if _place_view(document, sheet_elev, east, (0.85, 0.55)):
                placed += 1
            if _place_view(document, sheet_elev, view3d, (2.15, 0.9)):
                placed += 1
            return {
                'views': [plan.Name, south.Name, east.Name, view3d.Name],
                'sheets': [sheet_plan.SheetNumber, sheet_elev.SheetNumber],
                'viewports_placed': placed,
            }

        result = _tx(document, 'House stage 4 - views and sheets', action)
        sheets = DB.FilteredElementCollector(document).OfClass(DB.ViewSheet).ToElements()
        for sheet in sheets:
            if sheet.SheetNumber == 'A-101':
                _uidoc(uiapp).ActiveView = sheet
                break
        _uidoc(uiapp).RefreshActiveView()
        return {'ok': True, 'stage': 'documentation', 'result': result}
    except Exception as ex:
        return _error(ex)


@api.route('/house/customize', methods=['POST'])
def customize_house(request, uiapp):
    """Apply post-build design changes. Body: {"actions": [{"op": "...", ...}, ...]}
    See house_customize.py for the op vocabulary."""
    try:
        document = _doc(uiapp)
        body = request.data or {}
        actions = body.get('actions') or []
        if not actions:
            return routes.Response(status=400, data={'ok': False, 'message': 'actions is required'})
        source = os.path.join(os.path.dirname(__file__), 'house_customize.py')
        namespace = dict(globals())
        with open(source) as handle:  # re-read each call so edits apply without a pyRevit reload
            exec(compile(handle.read(), source, 'exec'), namespace)
        applied = _tx(document, 'House - customize', lambda: namespace['customize'](document, actions))
        view = _find_view(document, VIEW_PREFIX + 'Overall 3D')
        if view is not None:
            _uidoc(uiapp).ActiveView = view
        _uidoc(uiapp).RefreshActiveView()
        return {'ok': True, 'stage': 'customize', 'applied': applied}
    except Exception as ex:
        return _error(ex)


@api.route('/house/refresh', methods=['POST'])
def refresh_view(request, uiapp):
    try:
        body = request.data or {}
        view_name = body.get('view_name')
        if view_name:
            view = _find_view(_doc(uiapp), view_name)
            if view is not None:
                _make_realistic_in_tx(_doc(uiapp), view)
                _uidoc(uiapp).ActiveView = view
        _uidoc(uiapp).RefreshActiveView()
        for ui_view in _uidoc(uiapp).GetOpenUIViews():
            ui_view.ZoomToFit()
        return {'ok': True, 'active_view': _uidoc(uiapp).ActiveView.Name}
    except Exception as ex:
        return _error(ex)


@api.route('/house/validate', methods=['GET'])
def validate_house(uiapp):
    try:
        document = _doc(uiapp)
        counts = _counts(document)
        levels = []
        for name in ['House Ground Floor', 'House Ceiling', 'House Roof']:
            if _find_level(document, name) is not None:
                levels.append(name)
        sheets = []
        all_sheets = DB.FilteredElementCollector(document).OfClass(DB.ViewSheet).ToElements()
        for sheet in all_sheets:
            if sheet.SheetNumber in ['A-101', 'A-201']:
                sheets.append(sheet.SheetNumber)
        view3d = _find_view(document, VIEW_PREFIX + 'Overall 3D')
        checks = {
            'three_levels': len(levels) == 3,
            'exterior_and_interior_walls': counts['walls'] >= 8,
            'floor_and_site_slabs': counts['floors'] >= 3,
            'grass_site': counts.get('site', 0) >= 1 or counts['floors'] >= 4,
            'roof_present': counts['roofs'] >= 1,
            'five_rooms': counts['rooms'] >= 5,
            'two_sheets': len(sheets) == 2,
            'realistic_3d': view3d is not None and view3d.DisplayStyle == DB.DisplayStyle.Realistic,
        }
        all_passed = True
        for key in checks:
            if not checks[key]:
                all_passed = False
        return {
            'ok': all_passed,
            'checks': checks,
            'counts': counts,
            'levels': levels,
            'sheets': sheets,
        }
    except Exception as ex:
        return _error(ex)


@api.route('/house/save', methods=['POST'])
def save_house(request, uiapp):
    try:
        document = _doc(uiapp)
        body = request.data or {}
        path = body.get('path')
        if not path:
            return routes.Response(status=400, data={'ok': False, 'message': 'path is required'})
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        if (document.PathName or '').lower() == path.lower():
            document.Save()   # created by /house/new_project at this path
        else:
            options = DB.SaveAsOptions()
            options.OverwriteExistingFile = True
            document.SaveAs(path, options)
        return {'ok': True, 'path': path}
    except Exception as ex:
        return _error(ex)


@api.route('/house/export/pdf', methods=['POST'])
def export_pdf(request, uiapp):
    try:
        from System.Collections.Generic import List
        document = _doc(uiapp)
        body = request.data or {}
        path = body.get('path')
        if not path:
            return routes.Response(status=400, data={'ok': False, 'message': 'path is required'})
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            os.makedirs(folder)
        sheet_map = {}
        sheets = DB.FilteredElementCollector(document).OfClass(DB.ViewSheet).ToElements()
        for sheet in sheets:
            sheet_map[sheet.SheetNumber] = sheet
        ids = List[DB.ElementId]()
        for number in ['A-101', 'A-201']:
            if number in sheet_map:
                ids.Add(sheet_map[number].Id)
        if ids.Count != 2:
            raise Exception('A-101 and A-201 must exist before PDF export.')
        options = DB.PDFExportOptions()
        options.Combine = True
        options.FileName = os.path.splitext(os.path.basename(path))[0]
        success = document.Export(folder, ids, options)
        return {'ok': bool(success), 'path': path, 'sheet_count': ids.Count}
    except Exception as ex:
        return _error(ex)

#!/usr/bin/env python3
"""Regenerate the house brief XLSX and concept PNG without Excel dependencies."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
from xml.sax.saxutils import escape
import json

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "examples/01_two_bedroom_house/inputs"
BRIEF = json.loads((INPUTS / "house_brief.json").read_text())


def col_name(index):
    out = ""
    while index:
        index, rem = divmod(index - 1, 26)
        out = chr(65 + rem) + out
    return out


def worksheet_xml(rows):
    xml_rows = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in enumerate(row, 1):
            ref = "%s%d" % (col_name(c), r)
            if isinstance(value, (int, float)):
                cells.append('<c r="%s"><v>%s</v></c>' % (ref, value))
            else:
                cells.append('<c r="%s" t="inlineStr"><is><t>%s</t></is></c>' % (ref, escape(str(value))))
        xml_rows.append('<row r="%d">%s</row>' % (r, "".join(cells)))
    return '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' \
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">' \
        '<sheetData>%s</sheetData></worksheet>' % "".join(xml_rows)


def make_xlsx():
    p = BRIEF["project"]
    s = BRIEF["site"]
    b = BRIEF["building"]
    rows = [
        ["OpenShell Two-Bedroom House — Project Brief"],
        ["Field", "Value", "Unit / Notes"],
        ["Project Name", p["name"], ""],
        ["Project Number", p["number"], ""],
        ["Client", p["client"], ""],
        ["Organization", p["organization"], ""],
        ["Date", p["date"], "ISO date"],
        ["Lot Width", s["width_ft"], "ft"],
        ["Lot Depth", s["depth_ft"], "ft"],
        ["Front Setback", s["front_setback_ft"], "ft"],
        ["Rear Setback", s["rear_setback_ft"], "ft"],
        ["Side Setback", s["side_setback_ft"], "ft"],
        ["House Width", b["width_ft"], "ft"],
        ["House Depth", b["depth_ft"], "ft"],
        ["Stories", b["stories"], ""],
        ["Wall Height", b["wall_height_ft"], "ft"],
        ["Ridge Height", b["ridge_height_ft"], "ft"],
        ["Gross Area", b["gross_area_sf"], "sf"],
        [],
        ["Room Number", "Room Name", "Target Area (sf)"],
    ]
    for room in BRIEF["program"]:
        rows.append([room["number"], room["name"], room["target_area_sf"]])
    rows.extend([
        [],
        ["Sheet Number", "Sheet Name", "Scale"],
        ["A-101", "Ground Floor Plan", BRIEF["documentation"]["floor_plan_scale"]],
        ["A-201", "Elevations and 3D View", BRIEF["documentation"]["elevation_scale"]],
    ])

    content_types = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
</Types>'''
    root_rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>'''
    workbook = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="House Brief" sheetId="1" r:id="rId1"/></sheets></workbook>'''
    workbook_rels = '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>'''
    target = INPUTS / "Two_Bedroom_House.xlsx"
    with ZipFile(target, "w", ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", root_rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", workbook_rels)
        zf.writestr("xl/worksheets/sheet1.xml", worksheet_xml(rows))
    return target


def make_png():
    from PIL import Image, ImageDraw, ImageFont
    w, h = 1500, 950
    im = Image.new("RGB", (w, h), "#f4f0e8")
    d = ImageDraw.Draw(im)
    try:
        title = ImageFont.truetype("arialbd.ttf", 42)
        label = ImageFont.truetype("arial.ttf", 25)
        small = ImageFont.truetype("arial.ttf", 19)
    except Exception:
        title = label = small = None

    d.text((60, 35), "OpenShell Two-Bedroom House — Concept Plan", fill="#10233e", font=title)
    d.text((60, 90), "46' × 32' single-story BIM concept | Revit demonstration", fill="#4a5a6a", font=small)

    x0, y0, scale = 140, 180, 20
    x1, y1 = x0 + 46 * scale, y0 + 32 * scale
    d.rectangle((x0, y0, x1, y1), outline="#0b1f3a", width=10)
    d.line((x0 + 28*scale, y0, x0 + 28*scale, y1), fill="#0b1f3a", width=7)
    d.line((x0 + 28*scale, y0 + 14*scale, x1, y0 + 14*scale), fill="#0b1f3a", width=7)
    d.line((x0 + 28*scale, y0 + 23*scale, x1, y0 + 23*scale), fill="#0b1f3a", width=7)
    d.line((x0 + 37*scale, y0 + 23*scale, x0 + 37*scale, y1), fill="#0b1f3a", width=7)

    def room(cx, cy, name, area):
        bbox = d.multiline_textbbox((0, 0), name + "\n" + area, font=label, align="center", spacing=5)
        tw, th = bbox[2]-bbox[0], bbox[3]-bbox[1]
        d.multiline_text((cx-tw/2, cy-th/2), name + "\n" + area, fill="#183a61", font=label, align="center", spacing=5)

    room(x0+14*scale, y0+16*scale, "LIVING / DINING /\nKITCHEN", "open plan")
    room(x0+37*scale, y0+7*scale, "BEDROOM 1", "primary")
    room(x0+37*scale, y0+18.5*scale, "BEDROOM 2", "")
    room(x0+32.5*scale, y0+27.5*scale, "BATH", "")
    room(x0+41.5*scale, y0+27.5*scale, "UTILITY", "")

    # Entry and window markers
    d.line((x0+8*scale, y1, x0+13*scale, y1), fill="#76b900", width=12)
    d.text((x0+8*scale, y1+18), "MAIN ENTRY / PORCH", fill="#507d00", font=small)
    for a, b in [((x0, y0+7*scale),(x0,y0+12*scale)), ((x0,y0+20*scale),(x0,y0+25*scale)),
                 ((x1,y0+4*scale),(x1,y0+9*scale)), ((x1,y0+16*scale),(x1,y0+20*scale)),
                 ((x0+34*scale,y0),(x0+40*scale,y0))]:
        d.line((a[0],a[1],b[0],b[1]), fill="#0696d7", width=12)

    d.text((1120, 220), "DESIGN INTENT", fill="#10233e", font=label)
    notes = [
        "• Simple rectangular envelope",
        "• Two bedrooms / one bath",
        "• Open living, dining + kitchen",
        "• Gable roof with modest overhang",
        "• South-facing covered entry",
        "• Minimal lot, driveway + setbacks",
        "• Revit-native plans, elevations, 3D",
    ]
    d.multiline_text((1120, 275), "\n\n".join(notes), fill="#34495e", font=small, spacing=4)
    d.rectangle((1120, 650, 1420, 800), outline="#76b900", width=4)
    d.text((1160, 685), "LOCAL AI", fill="#5a8f00", font=label)
    d.text((1155, 735), "Hermes + Revit", fill="#10233e", font=small, align="center")

    target = INPUTS / "Two_Bedroom_House_Concept.png"
    im.save(target)
    return target


if __name__ == "__main__":
    print(make_xlsx())
    print(make_png())

# /// script
# requires-python = ">=3.10"
# dependencies = ["python-pptx", "pillow"]
# ///
"""Audit the deck and render its native layout with Pillow on Windows."""
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import re

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE

HERE = Path(__file__).resolve().parent
PREVIEW = HERE / "preview"
FONTS = Path(r"C:\Windows\Fonts")
EMU = 914400
SCALE = 120
SIZE = (1600, 900)


def px(length):
    return length * SCALE / EMU


def rgb(value):
    return "#" + str(value.rgb)


@lru_cache
def font(size, bold, chinese):
    if chinese:
        name = "msyhbd.ttc" if bold else "msyh.ttc"
    else:
        name = "segoeuib.ttf" if bold else "segoeui.ttf"
    return ImageFont.truetype(str(FONTS / name), size)


def wrapped(value, width, size, bold):
    # Keep Latin words together, with CJK break opportunities between glyphs.
    tokens = re.findall(r"[\u2e80-\u9fff\uff00-\uffef]|[^\s\u2e80-\u9fff\uff00-\uffef]+|\s+", value)
    lines = []
    line = []
    advance = 0
    for token in tokens:
        face = font(size, bold, ord(token[0]) >= 0x2e80 and ord(token[0]) != 0x2212)
        length = face.getlength(token)
        if line and advance + length > width and not token.isspace():
            lines.append(line)
            line, advance = [], 0
        if line or not token.isspace():
            line.append((token, face, length))
            advance += length
    lines.append(line)
    return lines


def paint_text(draw, frame, box, issues, name, margins=None):
    if frame.auto_size != MSO_AUTO_SIZE.NONE or frame.word_wrap is not True:
        issues.append(f"{name}: text frame sizing flags")
    if not frame.text.strip():
        return
    x0, y0, x1, y1 = box
    if margins is None:
        margins = frame.margin_left, frame.margin_top, frame.margin_right, frame.margin_bottom
    left, top, right, bottom = map(px, margins)
    width = x1 - x0 - left - right
    height = y1 - y0 - top - bottom
    rows = []
    for p in frame.paragraphs:
        for run in p.runs:
            spec = run.font
            size = round(px(spec.size))
            step = size * (p.line_spacing or 1.2)
            for line in wrapped(run.text, width, size, bool(spec.bold)):
                if sum(token[2] for token in line if not token[0].isspace()) > width + .75:
                    issues.append(f"{name}: unbreakable text exceeds width")
                rows.append((line, size, step, rgb(spec.color)))
    needed = sum(row[2] for row in rows)
    if needed > height + 1.5:
        issues.append(f"{name}: text needs {needed:.1f}px in {height:.1f}px")
    y = y0 + top
    if frame.vertical_anchor == MSO_ANCHOR.MIDDLE:
        y += (height - needed) / 2
    for line, size, step, ink in rows:
        x = x0 + left
        for token, face, length in line:
            draw.text((x, y + size), token, fill=ink, font=face, anchor="ls")
            x += length
        y += step


def box_for(shape):
    return tuple(map(px, (shape.left, shape.top, shape.left+shape.width, shape.top+shape.height)))


def render_slide(slide, audit, shapes):
    image = Image.new("RGB", SIZE, rgb(slide.background.fill.fore_color))
    draw = ImageDraw.Draw(image)
    for shape, box in shapes:
        name = shape.name
        x0, y0, x1, y1 = box
        if shape.shape_type == MSO_SHAPE_TYPE.PICTURE:
            with Image.open(BytesIO(shape.image.blob)) as source:
                width, height = source.size
                deviation = abs((x1-x0)/(y1-y0)/(width/height)-1)
                audit["pictures"] += 1
                audit["max_picture_aspect_error_pct"] = max(audit["max_picture_aspect_error_pct"], deviation*100)
                if deviation > .01 or any((shape.crop_left, shape.crop_right, shape.crop_top, shape.crop_bottom)):
                    audit["errors"].append(f"{name}: picture aspect or crop")
                thumb = source.convert("RGBA")
                thumb.thumbnail((round(x1-x0), round(y1-y0)), Image.Resampling.LANCZOS)
                # Resize uniformly when a small equation asset is displayed larger.
                if thumb.width < round(x1-x0)-1 and thumb.height < round(y1-y0)-1:
                    scale = min((x1-x0)/width, (y1-y0)/height)
                    thumb = thumb.resize((round(width*scale), round(height*scale)), Image.Resampling.LANCZOS)
                image.paste(thumb, (round((x0+x1-thumb.width)/2), round((y0+y1-thumb.height)/2)), thumb)
        elif shape.has_table:
            y = y0
            audit["tables"] += 1
            for ri, row in enumerate(shape.table.rows):
                x = x0
                for ci, col in enumerate(shape.table.columns):
                    cell = shape.table.cell(ri, ci)
                    bounds = (x, y, x+px(col.width), y+px(row.height))
                    draw.rectangle(bounds, fill=rgb(cell.fill.fore_color), outline="#D9E2EC")
                    margins = cell.margin_left, cell.margin_top, cell.margin_right, cell.margin_bottom
                    paint_text(draw, cell.text_frame, bounds, audit["errors"], f"{name} [{ri},{ci}]", margins)
                    audit["text_frames"] += 1
                    x += px(col.width)
                y += px(row.height)
        elif shape.shape_type == MSO_SHAPE_TYPE.LINE:
            ax, ay, bx, by = map(px, (shape.begin_x, shape.begin_y, shape.end_x, shape.end_y))
            ink = rgb(shape.line.color)
            draw.line((ax, ay, bx, by), fill=ink, width=max(1, round(px(shape.line.width))))
            draw.polygon(((bx, by), (bx-8, by-4), (bx-8, by+4)), fill=ink)
        elif shape.has_text_frame:
            if name.startswith("Container |"):
                draw.rectangle(box, fill=rgb(shape.fill.fore_color), outline=rgb(shape.line.color))
            paint_text(draw, shape.text_frame, box, audit["errors"], name)
            audit["text_frames"] += 1
        else:
            audit["errors"].append(f"{name}: unsupported shape")
    return image


def check_geometry(shapes, limit, issues):
    foreground = []
    for shape, box in shapes:
        x0, y0, x1, y1 = box
        if x0 < 0 or y0 < 0 or x1 > limit[0] or y1 > limit[1]:
            issues.append(f"{shape.name}: outside slide")
        if not shape.name.startswith("Container |"):
            # A horizontal connector has zero height in OOXML. Test its stroke.
            if shape.shape_type == MSO_SHAPE_TYPE.LINE:
                half = px(shape.line.width)/2
                box = x0-half, y0-half, x1+half, y1+half
            foreground.append((shape, box))
    for i, (shape, a) in enumerate(foreground):
        for other, b in foreground[i+1:]:
            overlap_x = min(a[2], b[2]) - max(a[0], b[0])
            overlap_y = min(a[3], b[3]) - max(a[1], b[1])
            if overlap_x > .1 and overlap_y > .1:
                issues.append(f"{shape.name} overlaps {other.name}")


def main():
    deck = Presentation(HERE / "DW_MTJ_Progress_Report.pptx")
    PREVIEW.mkdir(exist_ok=True)
    limit = px(deck.slide_width), px(deck.slide_height)
    report = {"slide_count": len(deck.slides), "slide_size_in": [round(v/SCALE, 3) for v in limit],
              "preview_size_px": list(SIZE), "errors": [], "slides": []}
    if report["slide_count"] != 17:
        report["errors"].append("Expected 17 slides")
    if report["slide_size_in"] != [13.333, 7.5]:
        report["errors"].append("Expected 13.333 × 7.5 in")
    for i, slide in enumerate(deck.slides, 1):
        shapes = [(shape, box_for(shape)) for shape in slide.shapes]
        audit = {"slide": i, "shapes": len(shapes), "text_frames": 0, "tables": 0,
                 "pictures": 0, "max_picture_aspect_error_pct": 0.0, "errors": []}
        check_geometry(shapes, limit, audit["errors"])
        render_slide(slide, audit, shapes).save(PREVIEW / f"slide_{i:02d}.png")
        report["slides"].append(audit)
    for start, end in ((1, 9), (10, 17)):
        sheet = Image.new("RGB", (1600, 920), "#D9E2EC")
        for j, i in enumerate(range(start, end+1)):
            with Image.open(PREVIEW / f"slide_{i:02d}.png") as slide:
                slide.thumbnail((520, 293), Image.Resampling.LANCZOS)
                sheet.paste(slide, (10+j%3*530, 10+j//3*302))
        sheet.save(PREVIEW / f"contact_sheet_{start}_{end}.png")
    for key in ("shapes", "text_frames", "tables", "pictures"):
        report[key] = sum(slide[key] for slide in report["slides"])
    report["max_picture_aspect_error_pct"] = max(slide["max_picture_aspect_error_pct"] for slide in report["slides"])
    report["error_count"] = len(report["errors"]) + sum(len(slide["errors"]) for slide in report["slides"])
    (HERE / "audit_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(f"{report['slide_count']} slides, {report['error_count']} errors, {report['pictures']} pictures")
    if report["error_count"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
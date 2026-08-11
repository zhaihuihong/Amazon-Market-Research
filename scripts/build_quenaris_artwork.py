from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable
from xml.sax.saxutils import escape


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tmp" / "python_packages"))

from fontTools.pens.basePen import BasePen
from fontTools.ttLib import TTFont
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, NameObject
from reportlab.lib.colors import Color, PCMYKColorSep
from reportlab.pdfgen import canvas


OUT = ROOT / "output" / "pdf"
OUT.mkdir(parents=True, exist_ok=True)

SVG_OUT = OUT / "Quenaris_ARTWORK.svg"
PRINT_OUT = OUT / "Quenaris_PRINT.pdf"
PROOF_OUT = OUT / "Quenaris_FACTORY_PROOF.pdf"

MM = 72.0 / 25.4
ART_W = 30.0
ART_H = 40.0

FONT_SERIF = Path(r"C:\Windows\Fonts\georgia.ttf")
FONT_SANS = Path(r"C:\Windows\Fonts\ARIALN.TTF")
FONT_SANS_BOLD = Path(r"C:\Windows\Fonts\ARIALNB.TTF")


@dataclass(frozen=True)
class Ink:
    number: int
    short_name: str
    spot_name: str
    hex_color: str
    cmyk: tuple[float, float, float, float]
    mapping: str

    @property
    def pdf_color(self) -> PCMYKColorSep:
        return PCMYKColorSep(*self.cmyk, spotName=self.spot_name, density=100)


INKS = {
    1: Ink(
        1,
        "Copper Brown",
        "Spot Color 1 - Copper Brown",
        "#A64B2A",
        (0, 70, 82, 35),
        "Quenaris; Odor Control & Itch Relief; lotus underline",
    ),
    2: Ink(
        2,
        "Dusty Rose",
        "Spot Color 2 - Dusty Rose",
        "#D87B86",
        (0, 54, 33, 10),
        "female line icon; lotus; ornamental flourish",
    ),
    3: Ink(
        3,
        "Deep Brown-Black",
        "Spot Color 3 - Deep Brown-Black",
        "#2B211D",
        (35, 47, 52, 78),
        "product descriptor; feature statements; net contents",
    ),
}


@dataclass
class Shape:
    ink: int
    commands: list[tuple]
    fill: bool = True
    stroke_width: float = 0.0
    label: str = ""


class OutlinePen(BasePen):
    """Converts a font glyph into absolute millimetre paths in y-down coordinates."""

    def __init__(self, glyph_set, commands, x0, baseline, sx, sy):
        super().__init__(glyph_set)
        self.commands = commands
        self.x0 = x0
        self.baseline = baseline
        self.sx = sx
        self.sy = sy

    def t(self, p):
        return (self.x0 + p[0] * self.sx, self.baseline - p[1] * self.sy)

    def _moveTo(self, p0):
        x, y = self.t(p0)
        self.commands.append(("M", x, y))

    def _lineTo(self, p1):
        x, y = self.t(p1)
        self.commands.append(("L", x, y))

    def _curveToOne(self, p1, p2, p3):
        c1 = self.t(p1)
        c2 = self.t(p2)
        p = self.t(p3)
        self.commands.append(("C", *c1, *c2, *p))

    def _qCurveToOne(self, p1, p2):
        p0 = self._getCurrentPoint()
        c1_raw = (p0[0] + (p1[0] - p0[0]) * 2 / 3, p0[1] + (p1[1] - p0[1]) * 2 / 3)
        c2_raw = (p2[0] + (p1[0] - p2[0]) * 2 / 3, p2[1] + (p1[1] - p2[1]) * 2 / 3)
        c1 = self.t(c1_raw)
        c2 = self.t(c2_raw)
        p = self.t(p2)
        self.commands.append(("C", *c1, *c2, *p))

    def _closePath(self):
        self.commands.append(("Z",))

    def _endPath(self):
        pass


class OutlineFont:
    def __init__(self, path: Path):
        self.path = path
        self.font = TTFont(str(path))
        self.glyph_set = self.font.getGlyphSet()
        self.cmap = self.font.getBestCmap()
        self.hmtx = self.font["hmtx"].metrics
        self.upm = self.font["head"].unitsPerEm

    def advance_units(self, text: str, tracking_units: float = 0.0) -> float:
        total = 0.0
        for i, ch in enumerate(text):
            glyph_name = self.cmap.get(ord(ch))
            if glyph_name is None:
                raise ValueError(f"Character {ch!r} missing from {self.path.name}")
            total += self.hmtx[glyph_name][0]
            if i + 1 < len(text):
                total += tracking_units
        return total

    def text_shape(
        self,
        text: str,
        ink: int,
        baseline: float,
        desired_size_mm: float,
        max_width_mm: float,
        x_center: float = ART_W / 2,
        tracking_em: float = 0.0,
        label: str = "",
    ) -> tuple[Shape, float, float]:
        tracking_units = tracking_em * self.upm
        advance = self.advance_units(text, tracking_units)
        size_mm = min(desired_size_mm, max_width_mm * self.upm / advance)
        unit_scale = size_mm / self.upm
        width_mm = advance * unit_scale
        x = x_center - width_mm / 2
        commands: list[tuple] = []

        cursor_units = 0.0
        for i, ch in enumerate(text):
            glyph_name = self.cmap[ord(ch)]
            glyph = self.glyph_set[glyph_name]
            pen = OutlinePen(
                self.glyph_set,
                commands,
                x + cursor_units * unit_scale,
                baseline,
                unit_scale,
                unit_scale,
            )
            glyph.draw(pen)
            cursor_units += self.hmtx[glyph_name][0]
            if i + 1 < len(text):
                cursor_units += tracking_units
        return Shape(ink, commands, fill=True, label=label or text), width_mm, size_mm


SERIF = OutlineFont(FONT_SERIF)
SANS = OutlineFont(FONT_SANS)
SANS_BOLD = OutlineFont(FONT_SANS_BOLD)


def path(ink: int, d: list[tuple], stroke_width=0.0, fill=True, label="") -> Shape:
    return Shape(ink, d, fill=fill, stroke_width=stroke_width, label=label)


def circle(ink: int, cx: float, cy: float, r: float, label="") -> Shape:
    k = 0.5522847498 * r
    return path(
        ink,
        [
            ("M", cx + r, cy),
            ("C", cx + r, cy + k, cx + k, cy + r, cx, cy + r),
            ("C", cx - k, cy + r, cx - r, cy + k, cx - r, cy),
            ("C", cx - r, cy - k, cx - k, cy - r, cx, cy - r),
            ("C", cx + k, cy - r, cx + r, cy - k, cx + r, cy),
            ("Z",),
        ],
        label=label,
    )


def capsule(ink: int, x: float, y: float, w: float, h: float, label="") -> Shape:
    r = h / 2
    k = 0.5522847498 * r
    return path(
        ink,
        [
            ("M", x + r, y),
            ("L", x + w - r, y),
            ("C", x + w - r + k, y, x + w, y + r - k, x + w, y + r),
            ("C", x + w, y + r + k, x + w - r + k, y + h, x + w - r, y + h),
            ("L", x + r, y + h),
            ("C", x + r - k, y + h, x, y + r + k, x, y + r),
            ("C", x, y + r - k, x + r - k, y, x + r, y),
            ("Z",),
        ],
        label=label,
    )


def artwork_shapes() -> list[Shape]:
    shapes: list[Shape] = []

    # Female line icon: 0.24 mm minimum stroke, no fill.
    shapes.append(
        path(
            2,
            [
                ("M", 15.05, 1.15),
                ("C", 14.18, 1.22, 13.70, 2.05, 13.78, 2.91),
                ("C", 13.84, 3.56, 13.56, 3.96, 13.36, 4.45),
                ("C", 13.04, 5.25, 13.27, 6.03, 13.86, 6.67),
                ("C", 14.32, 7.17, 14.54, 7.80, 14.66, 8.37),
                ("M", 15.05, 1.15),
                ("C", 15.82, 1.38, 16.12, 2.08, 15.91, 2.69),
                ("C", 15.72, 3.22, 15.30, 3.45, 14.88, 3.37),
                ("C", 14.60, 3.99, 14.63, 4.57, 15.04, 5.05),
                ("C", 15.63, 5.72, 16.05, 6.58, 16.30, 7.49),
                ("C", 16.78, 7.16, 17.15, 6.66, 17.42, 6.07),
            ],
            stroke_width=0.24,
            fill=False,
            label="female line icon",
        )
    )
    shapes.append(circle(2, 17.64, 5.56, 0.31, "female icon accent dot"))

    brand, _, _ = SERIF.text_shape(
        "Quenaris", 1, baseline=12.45, desired_size_mm=5.20, max_width_mm=27.4, label="Quenaris"
    )
    shapes.append(brand)

    descriptor, _, _ = SANS.text_shape(
        "Feminine Intimate Skin Spray",
        3,
        baseline=15.15,
        desired_size_mm=1.65,
        max_width_mm=27.2,
        label="Feminine Intimate Skin Spray",
    )
    shapes.append(descriptor)

    # Lotus petals.
    shapes.extend(
        [
            path(
                2,
                [
                    ("M", 15.00, 16.15),
                    ("C", 13.84, 17.15, 13.73, 18.42, 15.00, 19.34),
                    ("C", 16.27, 18.42, 16.16, 17.15, 15.00, 16.15),
                    ("Z",),
                ],
                label="lotus center petal",
            ),
            path(
                2,
                [
                    ("M", 14.74, 19.39),
                    ("C", 13.37, 19.24, 12.58, 18.43, 12.56, 17.29),
                    ("C", 13.74, 17.42, 14.55, 18.22, 14.74, 19.39),
                    ("Z",),
                ],
                label="lotus left petal",
            ),
            path(
                2,
                [
                    ("M", 15.26, 19.39),
                    ("C", 16.63, 19.24, 17.42, 18.43, 17.44, 17.29),
                    ("C", 16.26, 17.42, 15.45, 18.22, 15.26, 19.39),
                    ("Z",),
                ],
                label="lotus right petal",
            ),
        ]
    )
    shapes.append(
        path(
            2,
            [
                ("M", 2.20, 19.56),
                ("C", 1.45, 18.83, 2.25, 17.93, 3.67, 18.02),
                ("C", 7.04, 18.22, 8.72, 20.48, 12.43, 20.48),
                ("C", 13.33, 20.48, 14.06, 20.29, 14.77, 19.82),
                ("M", 27.80, 19.56),
                ("C", 28.55, 18.83, 27.75, 17.93, 26.33, 18.02),
                ("C", 22.96, 18.22, 21.28, 20.48, 17.57, 20.48),
                ("C", 16.67, 20.48, 15.94, 20.29, 15.23, 19.82),
            ],
            stroke_width=0.22,
            fill=False,
            label="ornamental flourish",
        )
    )
    shapes.append(capsule(1, 13.62, 20.08, 2.76, 0.24, "lotus underline"))

    line1, _, _ = SANS.text_shape(
        "pH Balanced • Hypochlorous Acid",
        3,
        baseline=23.20,
        desired_size_mm=1.47,
        max_width_mm=27.4,
        label="pH Balanced • Hypochlorous Acid",
    )
    shapes.append(line1)
    line2, _, _ = SANS.text_shape(
        "• Fragrance-Free",
        3,
        baseline=25.12,
        desired_size_mm=1.47,
        max_width_mm=27.4,
        label="• Fragrance-Free",
    )
    shapes.append(line2)

    emphasis, _, _ = SANS_BOLD.text_shape(
        "Odor Control & Itch Relief",
        1,
        baseline=28.12,
        desired_size_mm=1.92,
        max_width_mm=27.4,
        label="Odor Control & Itch Relief",
    )
    shapes.append(emphasis)

    hypo, _, _ = SANS.text_shape(
        "Hypoallergenic • Sensitive Skin Friendly",
        3,
        baseline=31.13,
        desired_size_mm=1.48,
        max_width_mm=27.4,
        label="Hypoallergenic • Sensitive Skin Friendly",
    )
    shapes.append(hypo)

    volume, _, _ = SANS.text_shape(
        "2.4 fl oz / 70 mL",
        3,
        baseline=36.42,
        desired_size_mm=2.20,
        max_width_mm=27.4,
        label="2.4 fl oz / 70 mL",
    )
    shapes.append(volume)
    return shapes


def format_num(n: float) -> str:
    s = f"{n:.4f}".rstrip("0").rstrip(".")
    return s if s else "0"


def svg_path_d(commands: Iterable[tuple]) -> str:
    out = []
    for cmd in commands:
        if cmd[0] == "Z":
            out.append("Z")
        else:
            out.append(cmd[0] + " " + " ".join(format_num(v) for v in cmd[1:]))
    return " ".join(out)


def write_svg(shapes: list[Shape]) -> None:
    lines = [
        '<?xml version="1.0" encoding="UTF-8" standalone="no"?>',
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape"',
        '     width="30mm" height="40mm" viewBox="0 0 30 40" version="1.1">',
        "  <title>Quenaris 3-color screen print artwork - 30 x 40 mm</title>",
        "  <desc>ALL ARTWORK IS VECTOR. DO NOT SCALE. Substrate knockout is unprinted. Fonts converted to outlines.</desc>",
        "  <metadata>",
        "    Ink 1: Spot Color 1 - Copper Brown; Ink 2: Spot Color 2 - Dusty Rose; Ink 3: Spot Color 3 - Deep Brown-Black",
        "  </metadata>",
    ]
    for ink_no in (1, 2, 3):
        ink = INKS[ink_no]
        lines.append(
            f'  <g id="Ink_{ink_no}_{ink.short_name.replace(" ", "_")}" inkscape:groupmode="layer" '
            f'inkscape:label="Ink {ink_no}: {escape(ink.spot_name)}">'
        )
        for shape in [s for s in shapes if s.ink == ink_no]:
            attrs = [f'd="{svg_path_d(shape.commands)}"']
            attrs.append(f'fill="{ink.hex_color}"' if shape.fill else 'fill="none"')
            if shape.stroke_width > 0:
                attrs.extend(
                    [
                        f'stroke="{ink.hex_color}"',
                        f'stroke-width="{format_num(shape.stroke_width)}"',
                        'stroke-linecap="round"',
                        'stroke-linejoin="round"',
                    ]
                )
            else:
                attrs.append('stroke="none"')
            lines.append(f'    <path aria-label="{escape(shape.label)}" ' + " ".join(attrs) + "/>")
        lines.append("  </g>")
    lines.append("</svg>")
    content = "\n".join(lines) + "\n"
    SVG_OUT.write_text(content, encoding="utf-8")


def reportlab_path(c: canvas.Canvas, commands: Iterable[tuple], page_h_mm: float, tx=0.0, ty=0.0, scale=1.0):
    p = c.beginPath()
    for cmd in commands:
        op = cmd[0]
        vals = cmd[1:]
        if op == "Z":
            p.close()
            continue
        coords = []
        for i in range(0, len(vals), 2):
            x = tx + vals[i] * scale
            y_down = ty + vals[i + 1] * scale
            coords.extend([x * MM, (page_h_mm - y_down) * MM])
        if op == "M":
            p.moveTo(*coords)
        elif op == "L":
            p.lineTo(*coords)
        elif op == "C":
            p.curveTo(*coords)
        else:
            raise ValueError(op)
    return p


def draw_shapes(c: canvas.Canvas, shapes: list[Shape], page_h_mm: float, tx=0.0, ty=0.0, scale=1.0):
    for shape in shapes:
        ink = INKS[shape.ink]
        c.setFillColor(ink.pdf_color)
        c.setStrokeColor(ink.pdf_color)
        if shape.stroke_width:
            c.setLineWidth(shape.stroke_width * scale * MM)
            c.setLineCap(1)
            c.setLineJoin(1)
        p = reportlab_path(c, shape.commands, page_h_mm, tx=tx, ty=ty, scale=scale)
        c.drawPath(p, stroke=1 if shape.stroke_width else 0, fill=1 if shape.fill else 0, fillMode=0)


def make_print_pdf(shapes: list[Shape]):
    c = canvas.Canvas(str(PRINT_OUT), pagesize=(ART_W * MM, ART_H * MM), pageCompression=1)
    c.setTitle("Quenaris 3-color screen print production artwork - 30 x 40 mm")
    c.setSubject("1:1 actual size; 3 spot colors; substrate knockout; outlined vector artwork; DO NOT SCALE")
    c.setAuthor("OpenAI Codex production artwork")
    draw_shapes(c, shapes, ART_H)
    c.showPage()
    c.save()
    strip_unused_default_font(PRINT_OUT)


def strip_unused_default_font(pdf_path: Path):
    """ReportLab initializes /F1 even when every visible glyph is an outline."""
    reader = PdfReader(str(pdf_path))
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    for page in writer.pages:
        contents = page.get_contents()
        data = contents.get_data()
        data = data.replace(b"BT /F1 12 Tf 14.4 TL ET\n", b"")
        clean_stream = DecodedStreamObject()
        clean_stream.set_data(data)
        page[NameObject("/Contents")] = writer._add_object(clean_stream)
        resources = page.get("/Resources")
        if resources:
            resources.pop(NameObject("/Font"), None)
            procset = resources.get("/ProcSet")
            if procset:
                resources[NameObject("/ProcSet")] = type(procset)(
                    item for item in procset if str(item) != "/Text"
                )
    temp_path = pdf_path.with_suffix(".clean.pdf")
    with temp_path.open("wb") as stream:
        writer.write(stream)
    temp_path.replace(pdf_path)


def proof_text_shape(text: str, x: float, baseline: float, size: float, bold=False, max_width=100.0, ink=3):
    font = SANS_BOLD if bold else SANS
    return font.text_shape(
        text,
        ink,
        baseline=baseline,
        desired_size_mm=size,
        max_width_mm=max_width,
        x_center=x + max_width / 2,
        label=text,
    )[0]


def draw_proof_text(c, page_h, text, x, baseline, size, bold=False, max_width=100.0, ink=3):
    shape = proof_text_shape(text, x, baseline, size, bold=bold, max_width=max_width, ink=ink)
    # text_shape centers within max_width, so shift it back to a left-aligned measured box.
    xs = [v for cmd in shape.commands for v in cmd[1::2]]
    if xs:
        shift = x - min(xs)
        shifted = []
        for cmd in shape.commands:
            if cmd[0] == "Z":
                shifted.append(cmd)
            else:
                vals = list(cmd[1:])
                for i in range(0, len(vals), 2):
                    vals[i] += shift
                shifted.append((cmd[0], *vals))
        shape.commands = shifted
    draw_shapes(c, [shape], page_h)


def proof_box(c, page_h, x, y, w, h, fill=None, stroke=Color(0.65, 0.62, 0.59), line=0.18):
    if fill:
        c.setFillColor(fill)
    c.setStrokeColor(stroke)
    c.setLineWidth(line * MM)
    c.rect(x * MM, (page_h - y - h) * MM, w * MM, h * MM, stroke=1, fill=1 if fill else 0)


def make_proof_pdf(shapes: list[Shape]):
    page_w, page_h = 297.0, 210.0
    c = canvas.Canvas(str(PROOF_OUT), pagesize=(page_w * MM, page_h * MM), pageCompression=1)
    c.setTitle("Quenaris factory proof - 3-color screen print")
    c.setSubject("100% actual size and 300% inspection view; 30 x 40 mm production art")
    c.setAuthor("OpenAI Codex production artwork")

    draw_proof_text(c, page_h, "QUENARIS 3-COLOR SCREEN PRINT FACTORY PROOF", 12, 13, 4.5, True, 210)
    draw_proof_text(c, page_h, "FINAL PRINT AREA: 30 x 40 mm   |   SCALE: 1:1   |   PAGE 1 OF 1", 12, 19, 2.2, False, 190)

    draw_proof_text(c, page_h, "100% ACTUAL SIZE", 15, 31, 2.7, True, 48)
    draw_proof_text(c, page_h, "30 x 40 mm", 15, 35, 2.0, False, 48)
    proof_box(c, page_h, 20, 42, 30, 40, fill=Color(0.975, 0.955, 0.925))
    draw_shapes(c, shapes, page_h, tx=20, ty=42, scale=1.0)

    draw_proof_text(c, page_h, "300% ENLARGED INSPECTION VIEW", 69, 31, 2.7, True, 105)
    draw_proof_text(c, page_h, "90 x 120 mm (inspection only)", 69, 35, 2.0, False, 105)
    proof_box(c, page_h, 72, 42, 90, 120, fill=Color(0.975, 0.955, 0.925))
    draw_shapes(c, shapes, page_h, tx=72, ty=42, scale=3.0)

    draw_proof_text(c, page_h, "INK / PLATE MAPPING", 177, 31, 3.0, True, 105)
    y = 41.0
    for n in (1, 2, 3):
        ink = INKS[n]
        c.setFillColor(ink.pdf_color)
        c.rect(178 * MM, (page_h - y - 6) * MM, 12 * MM, 6 * MM, stroke=0, fill=1)
        draw_proof_text(c, page_h, f"INK {n}: {ink.short_name}", 194, y + 2.5, 2.25, True, 85, ink=n)
        draw_proof_text(c, page_h, ink.spot_name, 194, y + 5.5, 1.75, False, 85)
        mapping_lines = {
            1: ["Quenaris; Odor Control & Itch Relief;", "lotus underline"],
            2: ["female line icon; lotus;", "ornamental flourish"],
            3: ["product descriptor; feature statements;", "net contents"],
        }[n]
        draw_proof_text(c, page_h, mapping_lines[0], 178, y + 11.0, 1.75, False, 104)
        draw_proof_text(c, page_h, mapping_lines[1], 178, y + 14.0, 1.75, False, 104)
        y += 29.0

    proof_box(c, page_h, 175, 132, 109, 30, fill=Color(0.96, 0.96, 0.96), stroke=Color(0.45, 0.45, 0.45))
    draw_proof_text(c, page_h, "SUBSTRATE KNOCKOUT: YES", 179, 140, 2.6, True, 100)
    draw_proof_text(c, page_h, "Bottle body color remains unprinted.", 179, 145, 2.0, False, 100)
    draw_proof_text(c, page_h, "NO WHITE INK PLATE.", 179, 151, 2.4, True, 100, ink=1)
    draw_proof_text(c, page_h, "All Pantone references pending factory confirmation.", 179, 157, 1.75, False, 100)

    proof_box(c, page_h, 12, 174, 273, 24, fill=Color(0.94, 0.94, 0.94), stroke=Color(0.25, 0.25, 0.25), line=0.25)
    draw_proof_text(c, page_h, "ALL ARTWORK IS VECTOR", 18, 183, 4.2, True, 105, ink=1)
    draw_proof_text(c, page_h, "DO NOT SCALE", 193, 183, 4.2, True, 80, ink=1)
    draw_proof_text(c, page_h, "Production PDF page is physically 30 x 40 mm. Output at 100% / Actual Size only.", 18, 191, 2.1, False, 220)
    draw_proof_text(c, page_h, "No gradients. No transparency. No shadows. Three spot colors only.", 18, 196, 2.1, False, 220)

    c.showPage()
    c.save()
    strip_unused_default_font(PROOF_OUT)


def validate(shapes: list[Shape]):
    # All artwork geometry must remain inside a 1.0 mm safety inset.
    for shape in shapes:
        xs, ys = [], []
        for cmd in shape.commands:
            vals = cmd[1:]
            xs.extend(vals[0::2])
            ys.extend(vals[1::2])
        if not xs:
            continue
        half_stroke = shape.stroke_width / 2
        if min(xs) - half_stroke < 1.0 or max(xs) + half_stroke > 29.0:
            raise ValueError(f"Horizontal safety margin failed: {shape.label}")
        if min(ys) - half_stroke < 1.0 or max(ys) + half_stroke > 39.0:
            raise ValueError(f"Vertical safety margin failed: {shape.label}")

    svg = SVG_OUT.read_text(encoding="utf-8")
    assert 'width="30mm"' in svg and 'height="40mm"' in svg
    assert "<text" not in svg
    assert "<image" not in svg
    assert "linearGradient" not in svg and "radialGradient" not in svg
    assert svg.count('inkscape:groupmode="layer"') == 3

    print_reader = PdfReader(str(PRINT_OUT))
    assert len(print_reader.pages) == 1
    page = print_reader.pages[0]
    w_pt = float(page.mediabox.width)
    h_pt = float(page.mediabox.height)
    if abs(w_pt / MM - 30.0) > 0.01 or abs(h_pt / MM - 40.0) > 0.01:
        raise ValueError(f"Production PDF is {w_pt / MM:.4f} x {h_pt / MM:.4f} mm")
    resources = page.get("/Resources", {})
    if "/Font" in resources and resources["/Font"]:
        raise ValueError("Production PDF unexpectedly contains font resources")
    raw = PRINT_OUT.read_bytes()
    for ink in INKS.values():
        if ink.spot_name.encode("latin-1") not in raw:
            # ReportLab escapes spaces in PDF names; verify the separation names via text form too.
            escaped = ink.spot_name.replace(" ", "#20").encode("latin-1")
            if escaped not in raw:
                raise ValueError(f"Missing spot color resource: {ink.spot_name}")

    proof_reader = PdfReader(str(PROOF_OUT))
    assert len(proof_reader.pages) == 1
    print("Validated:")
    print(f"  {SVG_OUT}")
    print(f"  {PRINT_OUT} = {w_pt / MM:.4f} x {h_pt / MM:.4f} mm")
    print(f"  {PROOF_OUT}")


def main():
    shapes = artwork_shapes()
    write_svg(shapes)
    make_print_pdf(shapes)
    make_proof_pdf(shapes)
    validate(shapes)


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
Dimensioned drawing for the ESP32-CAM case (docs/esp32cam_case.md).

Generates docs/esp32cam_case_drawing.html from the SAME constants as
cad/esp32cam_case.py, at one true scale for every element, so the
board (36 x 39 mm) and the case (46 x 49 mm) appear in their real
proportion, overlapped. The previous hand-made drawing showed only
the case outline (and a stale 11 mm aperture label), which made the
board look far smaller than it is; the owner could not judge the
design from it (review, 2026-12-06). Never edit the HTML by hand -
regenerate it here.

Run with the CadQuery venv python (it imports esp32cam_case for the
constants):  python cad/esp32cam_case_drawing.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import esp32cam_case as C  # noqa: E402  (constants only; no export run)

S = 8.0  # px per mm, identical for both views
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                   "docs", "esp32cam_case_drawing.html")


def front_view(ox, oy):
    """Front view: case outline with the board overlapped inside.
    SVG y grows downward; case coords (x right, z up) map as
    px = ox + x*S, py = oy + (OUTER_H - z)*S."""
    def X(x): return ox + x * S
    def Y(z): return oy + (C.OUTER_H - z) * S
    e = []
    # board first (filled), then pocket, then the case on top
    e.append(f'<rect x="{X(C.PCB_X):.1f}" y="{Y(C.PCB_Y + C.PCB_H):.1f}" '
             f'width="{C.PCB_W * S:.1f}" height="{C.PCB_H * S:.1f}" class="pcb"/>')
    e.append(f'<rect x="{X(C.PCB_X - C.CLEAR):.1f}" '
             f'y="{Y(C.PCB_Y + C.PCB_H + C.CLEAR):.1f}" '
             f'width="{(C.PCB_W + 2 * C.CLEAR) * S:.1f}" '
             f'height="{(C.PCB_H + 2 * C.CLEAR) * S:.1f}" class="dash"/>')
    # camera module on the board (barrel ~9.5 mm) at the lens center
    e.append(f'<rect x="{X(C.LENS_X - 4.25):.1f}" y="{Y(C.LENS_Z + 4.25):.1f}" '
             f'width="{8.5 * S:.1f}" height="{8.5 * S:.1f}" class="module"/>')
    e.append(f'<circle cx="{X(C.LENS_X):.1f}" cy="{Y(C.LENS_Z):.1f}" '
             f'r="{4.75 * S:.1f}" class="barrel"/>')
    # case outline
    e.append(f'<rect x="{X(0):.1f}" y="{Y(C.OUTER_H):.1f}" '
             f'width="{C.OUTER_W * S:.1f}" height="{C.OUTER_H * S:.1f}" class="part"/>')
    # lens aperture (through the front wall)
    e.append(f'<circle cx="{X(C.LENS_X):.1f}" cy="{Y(C.LENS_Z):.1f}" '
             f'r="{C.LENS_APERTURE / 2 * S:.1f}" class="hole"/>')
    # LED window
    e.append(f'<circle cx="{X(C.LED_X):.1f}" cy="{Y(C.LED_Z):.1f}" '
             f'r="{C.LED_WIN / 2 * S:.1f}" class="hole"/>')
    # vents: 3 slots top and bottom (7.5 mm wide, centers 13/23/33)
    for cxm in (13.0, 23.0, 33.0):
        for z0 in (C.OUTER_H - 3.4, 1.0):
            e.append(f'<rect x="{X(cxm - 3.75):.1f}" y="{Y(z0 + 2.4):.1f}" '
                     f'width="{7.5 * S:.1f}" height="{2.4 * S:.1f}" class="hole"/>')
    # cable notch on the right wall (z 20..24), open at the back
    e.append(f'<rect x="{X(C.OUTER_W - 5.5):.1f}" y="{Y(24.0):.1f}" '
             f'width="{5.5 * S:.1f}" height="{4.0 * S:.1f}" class="hole"/>')
    # corner screw holes (axis inset from the outer faces)
    for sx in (C.SCREW_INSET, C.OUTER_W - C.SCREW_INSET):
        for sz in (C.SCREW_INSET, C.OUTER_H - C.SCREW_INSET):
            e.append(f'<circle cx="{X(sx):.1f}" cy="{Y(sz):.1f}" '
                     f'r="{1.1 * S:.1f}" class="hole"/>')
    # dimensions: overall width / height, board width, side margin
    e.append(f'<line x1="{X(0):.1f}" y1="{Y(0) + 26:.1f}" x2="{X(C.OUTER_W):.1f}" '
             f'y2="{Y(0) + 26:.1f}" class="dim"/>')
    e.append(f'<text x="{X(C.OUTER_W / 2):.1f}" y="{Y(0) + 20:.1f}" class="dtxt">'
             f'case 46</text>')
    e.append(f'<line x1="{X(C.PCB_X):.1f}" y1="{Y(0) + 48:.1f}" '
             f'x2="{X(C.PCB_X + C.PCB_W):.1f}" y2="{Y(0) + 48:.1f}" class="dim2"/>')
    e.append(f'<text x="{X(C.PCB_X + C.PCB_W / 2):.1f}" y="{Y(0) + 42:.1f}" '
             f'class="dtxt2">board 36</text>')
    e.append(f'<line x1="{X(0) - 24:.1f}" y1="{Y(C.OUTER_H):.1f}" '
             f'x2="{X(0) - 24:.1f}" y2="{Y(0):.1f}" class="dim"/>')
    e.append(f'<text x="{X(0) - 30:.1f}" y="{Y(C.OUTER_H / 2):.1f}" class="dtxt" '
             f'transform="rotate(-90 {X(0) - 30:.1f} {Y(C.OUTER_H / 2):.1f})">49</text>')
    e.append(f'<line x1="{X(0) - 48:.1f}" y1="{Y(C.PCB_Y + C.PCB_H):.1f}" '
             f'x2="{X(0) - 48:.1f}" y2="{Y(C.PCB_Y):.1f}" class="dim2"/>')
    e.append(f'<text x="{X(0) - 54:.1f}" y="{Y(C.PCB_Y + C.PCB_H / 2):.1f}" '
             f'class="dtxt2" transform="rotate(-90 {X(0) - 54:.1f} '
             f'{Y(C.PCB_Y + C.PCB_H / 2):.1f})">board 39</text>')
    # labels
    e.append(f'<text x="{X(C.LENS_X) + 58:.1f}" y="{Y(C.LENS_Z) - 30:.1f}" '
             f'class="lbl">lens aperture dia 12</text>')
    e.append(f'<text x="{X(C.LED_X) + 20:.1f}" y="{Y(C.LED_Z):.1f}" '
             f'class="lbl">LED window dia 3.5</text>')
    e.append(f'<text x="{X(C.OUTER_W) + 8:.1f}" y="{Y(22):.1f}" '
             f'class="lbl">cable notch (right)</text>')
    e.append(f'<text x="{X(C.PCB_X) + 6:.1f}" y="{Y(C.PCB_Y + 3):.1f}" '
             f'class="lbl2">PCB 36 x 39 (green), margin 5.0 each side</text>')
    return "".join(e)


def section_view(ox, oy):
    """Side section (depth): the stack drawn to the same scale.
    Horizontal axis = depth Y (front at left), vertical = height.
    Per-layer numbers sit above the layers, staggered in two rows;
    the layer names are in the table below the drawing."""
    layers = [  # (number label, depth mm, class)
        ("2.5", C.FRONT_WALL, "part"),
        ("4.0", C.FRONT_CLEAR, "clear"),
        ("1.6", C.PCB_T, "pcb"),
        ("2.5", C.BACK_CLEAR, "clear"),
        ("2.0", C.BACK_WALL, "part"),
    ]
    e = []
    x = ox
    h = C.OUTER_H * S
    for i, (label, d, cls) in enumerate(layers):
        w = d * S
        e.append(f'<rect x="{x:.1f}" y="{oy:.1f}" width="{w:.1f}" '
                 f'height="{h:.1f}" class="{cls}"/>')
        ly = oy - 44 if i % 2 == 0 else oy - 30
        e.append(f'<text x="{x + w / 2:.1f}" y="{ly:.1f}" '
                 f'class="dtxt2">{label}</text>')
        x += w
    total = C.OUTER_D * S
    e.append(f'<line x1="{ox:.1f}" y1="{oy - 58:.1f}" x2="{ox + total:.1f}" '
             f'y2="{oy - 58:.1f}" class="dim"/>')
    e.append(f'<text x="{ox + total / 2:.1f}" y="{oy - 64:.1f}" '
             f'class="dtxt">total depth 12.6</text>')
    e.append(f'<text x="{ox + total + 14:.1f}" y="{oy + 20:.1f}" class="lbl">'
             f'side section, front at left:</text>')
    e.append(f'<text x="{ox + total + 14:.1f}" y="{oy + 38:.1f}" class="lbl">'
             f'front wall / front clear / PCB (green) /</text>')
    e.append(f'<text x="{ox + total + 14:.1f}" y="{oy + 56:.1f}" class="lbl">'
             f'back clear / back plate</text>')
    return "".join(e)


def main():
    w_front = C.OUTER_W * S
    html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>ESP32-CAM formal case - true-scale dimensioned drawing</title>
<style>
 body {{ font-family: sans-serif; margin: 24px; color: #222; }}
 .part {{ fill: rgba(238,243,248,0.55); stroke: #24507a; stroke-width: 2; }}
 .clear {{ fill: #f7f7f7; stroke: #24507a; stroke-width: 1.5; }}
 .pcb {{ fill: #bfe3c0; stroke: #2e7d32; stroke-width: 2; }}
 .module {{ fill: #9db8d2; stroke: #24507a; stroke-width: 1.5; }}
 .barrel {{ fill: #333; }}
 .hole {{ fill: #fff; stroke: #24507a; stroke-width: 1.5; }}
 .dash {{ fill: none; stroke: #2e7d32; stroke-dasharray: 5 4; stroke-width: 1.2; }}
 .dim {{ stroke: #c0392b; stroke-width: 1.2; }}
 .dim2 {{ stroke: #2e7d32; stroke-width: 1.2; }}
 .dtxt {{ fill: #c0392b; font-size: 13px; text-anchor: middle; }}
 .dtxt2 {{ fill: #2e7d32; font-size: 13px; text-anchor: middle; }}
 .lbl {{ fill: #24507a; font-size: 12px; }}
 .lbl2 {{ fill: #2e7d32; font-size: 11.5px; }}
 .lbl2v {{ fill: #555; font-size: 10.5px; text-anchor: middle; }}
 table {{ border-collapse: collapse; margin-top: 12px; }}
 td, th {{ border: 1px solid #bbb; padding: 4px 10px; font-size: 13px; }}
</style></head><body>
<h2>ESP32-CAM formal case - true-scale drawing (design frozen 2026-12-04)</h2>
<p>Front view and side section at one identical scale. The green board
(36 x 39 mm, measured) is drawn inside the case outline (46 x 49 mm) at
its real position - 5.0 mm margin on every side - so the proportion is
exactly as built. This drawing is generated from the design constants
(cad/esp32cam_case_drawing.py); the earlier hand-made version showed
only the case and is superseded.</p>
<svg width="{int(w_front + 330)}" height="1010">
{front_view(90, 40)}
{section_view(90, 580)}
</svg>
<p>Scale bar: <svg width="{int(10 * S) + 2}" height="10">
<rect x="1" y="2" width="{int(10 * S)}" height="6" fill="#222"/></svg> = 10 mm</p>
<table>
<tr><th>Item</th><th>Value</th></tr>
<tr><td>Case outer</td><td>46 x 49 x 12.6 mm</td></tr>
<tr><td>Board (measured)</td><td>36 x 39 x 1.6 mm, margin 5.0 mm per side</td></tr>
<tr><td>Lens aperture</td><td>dia 12 mm at (20.6, 12.9) from the case corner</td></tr>
<tr><td>Depth stack</td><td>2.5 / 4.0 / 1.6 (board) / 2.5 / 2.0 = 12.6 mm</td></tr>
<tr><td>Material</td><td>PETG recommended for continuous use (heat - see
docs/esp32cam_case.md); PLA acceptable for intermittent use</td></tr>
</table>
</body></html>
"""
    with open(OUT, "w") as f:
        f.write(html)
    print("wrote", OUT, len(html), "bytes")


if __name__ == "__main__":
    main()

# -*- coding: utf-8 -*-
"""
Exploded-view figure for the ESP32-CAM case (docs/esp32cam_case.md).

Owner review (2026-12-06, two rounds): flat drawings - even at true
scale with the board overlapped - "distort understanding". The
figure therefore shows SHAPE AND ASSEMBLY instead: an exploded 3D
view rendered from the real generated geometry (front shell and
back cover STLs from cad/esp32cam_case.py) with the board between
them, separated along the assembly axis. Dimensions are carried by
the numeric table in the HTML and in docs/esp32cam_case.md, not by
the figure.

Outputs:
  docs/esp32cam_case_exploded.png  (the figure)
  docs/esp32cam_case_drawing.html  (figure + numeric table)

Run:  python cad/esp32cam_case.py        (regenerate the STLs)
      python cad/esp32cam_case_drawing.py
"""
import base64
import os
import struct
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import esp32cam_case as C  # noqa: E402  (constants only)

HERE = os.path.dirname(os.path.abspath(__file__))
STL_DIR = os.path.join(HERE, "out_esp32cam_case")
DOCS = os.path.join(HERE, "..", "docs")
PNG_OUT = os.path.join(DOCS, "esp32cam_case_exploded.png")
HTML_OUT = os.path.join(DOCS, "esp32cam_case_drawing.html")

GAP1 = 30.0   # shell -> board separation along Y (assembly axis)
GAP2 = 30.0   # board -> back cover separation along Y


def load_stl(path):
    """Binary STL -> (N,3,3) triangles in the DESIGN frame.
    The exported STLs are rotated into print orientation; rotate
    back (+90 deg about X for the cover, -90 for the shell) so both
    parts share the design frame (front face Y=0, up = +Z)."""
    with open(path, "rb") as f:
        data = f.read()
    n = struct.unpack("<I", data[80:84])[0]
    tris = np.zeros((n, 3, 3))
    off = 84
    for i in range(n):
        vals = struct.unpack("<12fH", data[off:off + 50])
        tris[i] = np.array(vals[3:12]).reshape(3, 3)
        off += 50
    return tris


def rot_x(tris, deg):
    t = np.radians(deg)
    R = np.array([[1, 0, 0],
                  [0, np.cos(t), -np.sin(t)],
                  [0, np.sin(t), np.cos(t)]])
    return tris @ R.T


def box(x0, y0, z0, dx, dy, dz):
    """Axis-aligned box as 12 triangles."""
    x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
         (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    faces = [(0, 1, 2), (0, 2, 3), (4, 6, 5), (4, 7, 6),
             (0, 4, 5), (0, 5, 1), (2, 6, 7), (2, 7, 3),
             (1, 5, 6), (1, 6, 2), (0, 3, 7), (0, 7, 4)]
    return np.array([[v[a], v[b], v[c]] for a, b, c in faces], dtype=float)


def board_tris():
    """The measured board as a simple solid: PCB + camera module +
    lens barrel on the front, microSD cage hint on the back.
    Schematic in bulk only - the case geometry is the real STL."""
    parts = [box(C.PCB_X, C.Y_BOARD_FRONT, C.PCB_Y,
                 C.PCB_W, C.PCB_T, C.PCB_H)]
    # camera module (front face of the board, y = board front - 4)
    parts.append(box(C.LENS_X - 4.25, C.Y_BOARD_FRONT - 4.0, C.LENS_Z - 4.25,
                     8.5, 4.0, 8.5))
    # lens barrel: short cylinder along Y at the lens center
    seg = 20
    r, y0, y1 = 4.75, C.Y_BOARD_FRONT - 6.5, C.Y_BOARD_FRONT - 4.0
    cyl = []
    for i in range(seg):
        a0 = 2 * np.pi * i / seg
        a1 = 2 * np.pi * (i + 1) / seg
        p = lambda a, y: (C.LENS_X + r * np.cos(a), y, C.LENS_Z + r * np.sin(a))  # noqa: E731
        cyl.append([p(a0, y0), p(a1, y0), p(a1, y1)])
        cyl.append([p(a0, y0), p(a1, y1), p(a0, y1)])
    parts.append(np.array(cyl))
    # microSD cage on the back (why the back has clearance)
    parts.append(box(C.PCB_X + 10.0, C.Y_BOARD_BACK, C.PCB_Y + C.PCB_H - 15.0,
                     13.0, 1.8, 14.0))
    return np.concatenate(parts)


def render():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    from mpl_toolkits.mplot3d.art3d import Poly3DCollection

    for name in ("Noto Sans CJK JP", "Noto Sans CJK SC", "DejaVu Sans"):
        if any(name in f.name for f in font_manager.fontManager.ttflist):
            plt.rcParams["font.family"] = name
            break

    shell = rot_x(load_stl(os.path.join(STL_DIR, "20_case_front.stl")), -90)
    cover = rot_x(load_stl(os.path.join(STL_DIR, "21_case_back.stl")), 90)
    # the STL exports are also translated (zmin -> 0); re-place both
    # parts in the design frame by their known extents:
    shell[:, :, 2] -= shell[:, :, 2].min()          # z: 0..49 already up
    shell[:, :, 1] -= shell[:, :, 1].min()          # y: 0..10.6
    cover[:, :, 2] -= cover[:, :, 2].min()
    cover[:, :, 1] -= cover[:, :, 1].min()
    cover[:, :, 1] += (C.OUTER_D - C.BACK_WALL - 2.3)  # pads reach y 8.3..
    board = board_tris()

    board_e = board.copy(); board_e[:, :, 1] += GAP1
    cover_e = cover.copy(); cover_e[:, :, 1] += GAP1 + GAP2

    fig = plt.figure(figsize=(11, 7.5))
    ax = fig.add_subplot(111, projection="3d")

    def shade(tris, base):
        n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        ln[ln == 0] = 1
        n = n / ln
        light = np.array([0.4, -0.6, 0.75])
        light = light / np.linalg.norm(light)
        f = 0.55 + 0.45 * np.abs(n @ light)
        cols = np.array(base)[None, :] * f[:, None]
        return Poly3DCollection(tris, facecolors=cols,
                                edgecolors="none", linewidths=0)

    ax.add_collection3d(shade(shell, (0.62, 0.72, 0.86)))
    ax.add_collection3d(shade(board_e, (0.45, 0.75, 0.45)))
    ax.add_collection3d(shade(cover_e, (0.80, 0.83, 0.90)))

    # assembly axis arrows on the right side, spanning the gaps
    for y_from, y_to in ((C.SHELL_D + 2, C.Y_BOARD_FRONT + GAP1 - 2),
                         (C.Y_BOARD_BACK + GAP1 + 2,
                          C.OUTER_D + GAP1 + GAP2 - 2.3 - 2)):
        ax.quiver(C.OUTER_W + 7, y_from, C.OUTER_H / 2, 0, y_to - y_from, 0,
                  color="#c0392b", arrow_length_ratio=0.18, linewidth=1.8)

    ax.text(2, -6, 58, "① 前面シェル", fontsize=13, color="#24507a")
    ax.text(2, C.Y_BOARD_FRONT + GAP1 - 4, 58, "② 基板（ESP32-CAM）",
            fontsize=13, color="#2e7d32")
    ax.text(2, C.OUTER_D + GAP1 + GAP2 - 8, 58, "③ 裏蓋（ねじ止め）",
            fontsize=13, color="#24507a")
    fig.text(0.5, 0.015, "組み立て順： ①に②を落とし込み、③をねじ止め（矢印は組み立て方向）",
             ha="center", fontsize=11.5, color="#c0392b")

    ax.set_xlim(0, C.OUTER_W)
    ax.set_ylim(-8, C.OUTER_D + GAP1 + GAP2 + 4)
    ax.set_zlim(0, C.OUTER_H)
    ax.set_box_aspect((C.OUTER_W, C.OUTER_D + GAP1 + GAP2 + 12, C.OUTER_H))
    ax.view_init(elev=18, azim=-38)
    ax.set_axis_off()
    fig.tight_layout()
    fig.savefig(PNG_OUT, dpi=150, bbox_inches="tight")
    print("wrote", PNG_OUT, os.path.getsize(PNG_OUT), "bytes")


def html():
    with open(PNG_OUT, "rb") as f:
        b64 = base64.b64encode(f.read()).decode()
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>ESP32-CAM formal case - exploded view and dimensions</title>
<style>
 body {{ font-family: sans-serif; margin: 24px; color: #222; }}
 table {{ border-collapse: collapse; margin-top: 12px; }}
 td, th {{ border: 1px solid #bbb; padding: 4px 10px; font-size: 13px; }}
 img {{ max-width: 100%; }}
</style></head><body>
<h2>ESP32-CAM formal case - exploded view (design frozen 2026-12-04)</h2>
<p>The case in assembly order, rendered from the generated geometry:
front shell, the measured board, and the screw-on back cover,
separated along the assembly axis. The figure shows shape and
assembly only; all dimensions are in the table below (flat drawings
were retired after the owner's review - they distorted the
proportion).</p>
<img src="data:image/png;base64,{b64}" alt="exploded view of the case">
<table>
<tr><th>Item</th><th>Value</th></tr>
<tr><td>Case outer</td><td>46 x 49 x 12.6 mm</td></tr>
<tr><td>Board (measured)</td><td>36 x 39 x 1.6 mm, 5.0 mm margin per side</td></tr>
<tr><td>Lens aperture</td><td>dia 12 mm, at (20.6, 12.9) mm from the case corner</td></tr>
<tr><td>LED window</td><td>dia 3.5 mm (approximate position)</td></tr>
<tr><td>Depth stack</td><td>front wall 2.5 / front clear 4.0 / board 1.6 /
back clear 2.5 / back plate 2.0 = 12.6 mm</td></tr>
<tr><td>Cable exit</td><td>right-side notch, open at the back rim</td></tr>
<tr><td>Back cover</td><td>4x M2 x 6 screws; corner clamping pads</td></tr>
<tr><td>Material</td><td>PETG recommended for continuous use (heat - see
docs/esp32cam_case.md Materials); PLA acceptable for intermittent use</td></tr>
</table>
</body></html>
"""
    with open(HTML_OUT, "w") as f:
        f.write(page)
    print("wrote", HTML_OUT, len(page), "bytes")


if __name__ == "__main__":
    render()
    html()

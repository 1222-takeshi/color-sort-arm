# -*- coding: utf-8 -*-
"""
Formal ESP32-CAM case generator (CadQuery). Design frozen 2026-12-04
(decisions in docs/esp32cam_case.md).

Two printable parts that drop into the pan-tilt holder v3 pocket
(cad/pan_tilt.py): a front shell (lens aperture, LED window, side
cable notch, top and bottom vents, PCB corner ledges) and a screw-on
back cover (vents, PCB corner clamping pads, optional direct-mount
bosses). Removing the back cover gives access to the microSD slot on
the board's back side.

Frame: X = width as seen looking at the front of the case, Z = up,
Y = depth from the FRONT face (Y = 0) to the back (Y = OUTER_D).
The board measurements come from the owner's ruler photos of the
stock unit (2026-11-28, see docs/esp32cam_case.md): the board in
hand is 36 x 39 mm, NOT the 27 x 40.5 mm AI-Thinker nominal, so the
case follows the measured board. Units are mm. STL exports are
rotated into print orientation (front shell: front face down; back
cover: outer face down); STEP exports keep the design frame.
"""
import os

import cadquery as cq

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out_esp32cam_case")
os.makedirs(OUT, exist_ok=True)

# ---------------- Parameters (board measured 2026-11-28) -------------
PCB_W = 36.0        # board width  [measured from photos, +/-1.5 mm]
PCB_H = 39.0        # board height [measured from photos, +/-1.5 mm]
PCB_T = 1.6         # board thickness [assumed]
OUTER_W = 46.0      # case outer width  (matches the holder v3 pocket)
OUTER_H = 49.0      # case outer height (matches the holder v3 pocket)
BACK_WALL = 2.0     # back cover plate thickness
BACK_CLEAR = 2.5    # room behind the board (microSD slot side)
FRONT_CLEAR = 4.0   # room in front of the board (camera FPC socket)
FRONT_WALL = 2.5    # front wall thickness
OUTER_D = BACK_WALL + BACK_CLEAR + PCB_T + FRONT_CLEAR + FRONT_WALL  # 12.6
SHELL_D = OUTER_D - BACK_WALL   # front shell depth: 10.6

PCB_X = (OUTER_W - PCB_W) / 2.0   # board left edge, case coords: 5.0
PCB_Y = (OUTER_H - PCB_H) / 2.0   # board bottom edge, case coords: 5.0
LENS_X = PCB_X + 15.6   # lens center from the case left edge [measured]
LENS_Z = PCB_Y + 7.9    # lens center from the case bottom edge [measured]
LENS_APERTURE = 12.0    # the ~9.5 mm lens barrel protrudes through it
LED_X = PCB_X + 5.0     # onboard white LED [approximate, from photos]
LED_Z = PCB_Y + PCB_H - 3.5
LED_WIN = 3.5
CLEAR = 0.8             # board pocket clearance per side (photo tol.)
SCREW_INSET = 2.25      # corner screw axis from the outer faces
ENABLE_BOSSES = False   # optional direct-mount bosses on the back
BUILD_MAX = 140.0       # Adventurer 3 working limit (150 max, margin)

# Y planes (front face = 0): front wall inside 2.5, board front 6.5,
# board back 8.1, shell back rim / cover inside 10.6, case back 12.6.
Y_BOARD_FRONT = FRONT_WALL + FRONT_CLEAR            # 6.5
Y_BOARD_BACK = Y_BOARD_FRONT + PCB_T                # 8.1
Y_SHELL_BACK = SHELL_D                              # 10.6


def box(x, y, z, cx=0.0, cy=0.0, cz=0.0):
    return cq.Workplane("XY").box(x, y, z).translate((cx, cy, cz))


def cyl_y(r, y0, y1, x, z):
    """Cylinder along Y from y0 to y1 at (x, z)."""
    c = cq.Workplane("XY").circle(r).extrude(y1 - y0)
    c = c.rotate((0, 0, 0), (1, 0, 0), -90)
    return c.translate((x, y0, z))


def corner_xz(size):
    """(x, z) lower-left corners of the 4 board-corner features."""
    x0 = PCB_X - CLEAR
    z0 = PCB_Y - CLEAR
    return [(x0, z0), (x0 + PCB_W + 2 * CLEAR - size, z0),
            (x0, z0 + PCB_H + 2 * CLEAR - size),
            (x0 + PCB_W + 2 * CLEAR - size, z0 + PCB_H + 2 * CLEAR - size)]


# ---------------- Front shell -----------------------------------------
def case_front():
    cx, cz = OUTER_W / 2.0, OUTER_H / 2.0
    p = box(OUTER_W, SHELL_D, OUTER_H, cx, SHELL_D / 2.0, cz)
    # Board pocket: open at the back, floor is the front wall inside.
    pw, ph = PCB_W + 2 * CLEAR, PCB_H + 2 * CLEAR
    p = p.cut(box(pw, SHELL_D, ph, PCB_X + PCB_W / 2.0,
                  FRONT_WALL + SHELL_D / 2.0, PCB_Y + PCB_H / 2.0))
    # Corner ledges: hold the board's front face at its 4 corners
    # (corner areas are component-free on typical boards; verify at
    # the test fit).
    for lx, lz in corner_xz(3.0):
        p = p.union(box(3.0, Y_BOARD_FRONT - FRONT_WALL, 3.0,
                        lx + 1.5, (FRONT_WALL + Y_BOARD_FRONT) / 2.0,
                        lz + 1.5))
    # Lens aperture and LED window through the front wall.
    p = p.cut(cyl_y(LENS_APERTURE / 2.0, -1.0, FRONT_WALL + 1.0,
                    LENS_X, LENS_Z))
    p = p.cut(cyl_y(LED_WIN / 2.0, -1.0, FRONT_WALL + 1.0, LED_X, LED_Z))
    # Cable notch through the right wall, open at the back rim so a
    # wired board drops in without threading connectors through a
    # hole; the closed back cover retains the cable.
    p = p.cut(box(6.5, SHELL_D - FRONT_WALL + 1.0, 4.0,
                  43.75, (FRONT_WALL + SHELL_D + 1.0) / 2.0,
                  OUTER_H * 0.45))
    # Vent slots through the top wall (exhaust) and the bottom wall
    # (intake), clear of the corner posts.
    for vx in (13.0, 23.0, 33.0):
        p = p.cut(box(7.5, 3.0, 6.0, vx,
                      (FRONT_WALL + Y_SHELL_BACK) / 2.0, OUTER_H - 2.25))
        p = p.cut(box(7.5, 3.0, 6.0, vx,
                      (FRONT_WALL + Y_SHELL_BACK) / 2.0, 2.25))
    # Corner screw pilots (M2 self-tap) from the back rim.
    for sx in (SCREW_INSET, OUTER_W - SCREW_INSET):
        for sz in (SCREW_INSET, OUTER_H - SCREW_INSET):
            p = p.cut(cyl_y(0.85, Y_SHELL_BACK - 6.0, Y_SHELL_BACK + 1.0,
                            sx, sz))
    return p


# ---------------- Back cover -------------------------------------------
def case_back():
    cx, cz = OUTER_W / 2.0, OUTER_H / 2.0
    p = box(OUTER_W, BACK_WALL, OUTER_H, cx, Y_SHELL_BACK + BACK_WALL / 2.0,
            cz)
    # Corner clamping pads on the inner face, opposite the front
    # ledges: tips stop 0.2 mm behind the board's back face. Pads sit
    # at the board corners so they never press on back-side
    # components (the microSD cage sits mid-board).
    for lx, lz in corner_xz(3.0):
        p = p.union(box(3.0, Y_SHELL_BACK - (Y_BOARD_BACK + 0.2), 3.0,
                        lx + 1.5, (Y_BOARD_BACK + 0.2 + Y_SHELL_BACK) / 2.0,
                        lz + 1.5))
    # Optional direct-mount bosses on the back face: dia 10 x 5 mm
    # with a dia 4.2 blind hole for an M3 heat-set insert. Off by
    # default - with bosses the case no longer seats in the holder
    # pocket at the designed depth.
    if ENABLE_BOSSES:
        for bx in (cx - 12.0, cx + 12.0):
            boss = cq.Workplane("XY").circle(5.0).extrude(5.0)
            boss = boss.rotate((0, 0, 0), (1, 0, 0), -90)
            p = p.union(boss.translate((bx, OUTER_D, 8.0)))
            p = p.cut(cyl_y(2.1, OUTER_D + 0.5, OUTER_D + 5.5, bx, 8.0))
    # Back vents: 4 horizontal slots through the plate.
    for vz in (19.0, 25.0, 31.0, 38.0):
        p = p.cut(box(24.0, BACK_WALL + 2.0, 2.0, cx,
                      Y_SHELL_BACK + BACK_WALL / 2.0, vz))
    # Corner screw clearance holes (M2).
    for sx in (SCREW_INSET, OUTER_W - SCREW_INSET):
        for sz in (SCREW_INSET, OUTER_H - SCREW_INSET):
            p = p.cut(cyl_y(1.1, Y_SHELL_BACK - 1.0, OUTER_D + 1.0, sx, sz))
    return p


PARTS = {
    "20_case_front": case_front,
    "21_case_back": case_back,
}

if __name__ == "__main__":
    for name, fn in PARTS.items():
        part = fn()
        shape = part.val()
        bb = shape.BoundingBox()
        dx, dy, dz = bb.xlen, bb.ylen, bb.zlen
        warn = ""
        if max(dx, dy, dz) > BUILD_MAX:
            warn = "  <-- WARNING: exceeds Adventurer 3 working limit"
        cq.exporters.export(part, os.path.join(OUT, name + ".step"))
        # STL in print orientation: front shell front-face down,
        # back cover outer-face down (rotate about X, then lift so
        # the lowest point sits at Z = 0).
        if name == "20_case_front":
            print_shape = shape.rotate((0, 0, 0), (1, 0, 0), 90)
        else:
            print_shape = shape.rotate((0, 0, 0), (1, 0, 0), -90)
        pb = print_shape.BoundingBox()
        print_shape = print_shape.translate((0, 0, -pb.zmin))
        cq.exporters.export(cq.Workplane("XY").newObject([print_shape]),
                            os.path.join(OUT, name + ".stl"))
        pb = print_shape.BoundingBox()
        print(f"{name}: design {dx:.1f} x {dy:.1f} x {dz:.1f} mm, "
              f"print bbox {pb.xlen:.1f} x {pb.ylen:.1f} x "
              f"{pb.zlen:.1f} mm{warn}")
    print("done ->", OUT)

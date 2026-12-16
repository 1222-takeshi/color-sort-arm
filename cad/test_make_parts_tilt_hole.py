"""Host test: the tilt-axis hole in make_parts.cam_tilt_arm must cut the arm.

CadQuery is not required. A minimal axis-aligned stand-in for
cadquery.Workplane tracks bounding boxes (exact for boxes, cylinders on an
axis and 90-degree rotations about X), so the test checks where the cutter
really lands relative to the arm body.
"""
import os
import sys
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


class FakeWP:
    def __init__(self, lo=None, hi=None, circle=None, cutters=()):
        self.lo, self.hi, self.r = lo, hi, circle
        self.cutters = cutters

    def box(self, x, y, z):
        return FakeWP([-x / 2, -y / 2, -z / 2], [x / 2, y / 2, z / 2])

    def circle(self, r):
        return FakeWP([-r, -r, 0], [r, r, 0], circle=r)

    def extrude(self, h):
        return FakeWP(list(self.lo[:2]) + [0], list(self.hi[:2]) + [h], self.r)

    def translate(self, v):
        return FakeWP([a + b for a, b in zip(self.lo, v)],
                      [a + b for a, b in zip(self.hi, v)], self.r)

    def rotate(self, _p0, axis, deg):
        assert tuple(axis) == (1, 0, 0) and abs(deg) == 90
        s = 1 if deg > 0 else -1          # right-handed about +X
        def rot(p):                       # (x, y, z) -> (x, -s*z, s*y)
            return [p[0], -s * p[2], s * p[1]]
        a, b = rot(self.lo), rot(self.hi)
        return FakeWP([min(u, v) for u, v in zip(a, b)],
                      [max(u, v) for u, v in zip(a, b)], self.r)

    def union(self, other):
        return self

    def cut(self, other):
        return FakeWP(self.lo, self.hi, self.r, self.cutters + (other,))


class Workplane:
    def __new__(cls, _plane):
        return FakeWP()


class FakeCQ:
    Workplane = Workplane
    exporters = None


class TiltHoleTest(unittest.TestCase):
    def test_tilt_axis_hole_cuts_through_arm(self):
        with mock.patch.dict(sys.modules, {"cadquery": FakeCQ}), \
                mock.patch("os.makedirs"):
            sys.path.insert(0, HERE)
            try:
                sys.modules.pop("make_parts", None)
                import make_parts
                arm = make_parts.cam_tilt_arm()
            finally:
                sys.path.remove(HERE)
                sys.modules.pop("make_parts", None)
        tilt = [cutter for cutter in arm.cutters if cutter.r == 2.2]
        self.assertEqual(len(tilt), 1)
        cutter = tilt[0]
        # Through the full arm thickness along Y (arm spans y = -7..7)...
        self.assertLessEqual(cutter.lo[1], arm.lo[1])
        self.assertGreaterEqual(cutter.hi[1], arm.hi[1])
        # ...at the documented upper tilt-axis height, on the arm's X axis.
        self.assertAlmostEqual((cutter.lo[2] + cutter.hi[2]) / 2, 50.0, places=6)
        self.assertAlmostEqual((cutter.lo[0] + cutter.hi[0]) / 2, 0.0, places=6)


if __name__ == "__main__":
    unittest.main()

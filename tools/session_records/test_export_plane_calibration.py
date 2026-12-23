from decimal import Decimal
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

from export_plane_calibration import export_plane_calibration
from grade_calibration_first_motion import grade
from test_grade_calibration_first_motion import passing_record


CLI = [sys.executable, str(Path(__file__).with_name("export_plane_calibration.py"))]
ROOT = Path(__file__).resolve().parents[2]
CXX = shutil.which("c++")


class PlaneExporterTest(unittest.TestCase):
    def setUp(self):
        self.record = passing_record()
        self.markers = self.record["camera_calibration"]["markers"]
        for marker, (u, v) in zip(self.markers, [(0, 0), (128, 0), (0, 128), (128, 128)]):
            # Projective mapping with binary-exact measurements at these points.
            w = 1 - u / 256
            marker.update(pixel_u=u, pixel_v=v, world_x_mm=(u / 8 + 0.125) / w,
                          world_y_mm=(v / 4 - 7) / w, residual_mm=0)
        # Blank rows may occur anywhere, and IDs need not be in order.
        self.markers.insert(1, self.markers.pop())

    def test_format(self):
        expected = (
            "# color-sort-arm plane calibration\n"
            "profile_version 1\n"
            "homography\n0.125 0 0.125 0 0.25 -7 -0.00390625 -0 1\n"
            "pixel_points 4\n0 0\n128 0\n0 128\n128 128\n"
            "world_points 4\n0.125 -7\n32.25 -14\n0.125 25\n32.25 50\n"
        )
        self.assertEqual(export_plane_calibration(self.record), expected)

    def test_coordinates_round_trip_in_record_order(self):
        measured = Decimal("0.12500000000000003")
        self.markers[0].update(id=99, world_x_mm=measured)
        rows = export_plane_calibration(self.record).splitlines()
        world_rows = rows[rows.index("world_points 4") + 1:]
        self.assertEqual(float(world_rows[0].split()[0]), float(measured))
        self.assertEqual(world_rows[1:], ["32.25 -14", "0.125 25", "32.25 50"])

    def test_more_than_four_complete_markers(self):
        self.markers[1].update(self.markers[0], id=self.markers[1]["id"])
        self.assertEqual(grade(self.record)[1], "PASS")
        with self.assertRaisesRegex(ValueError, "5 complete markers.*ambiguous"):
            export_plane_calibration(self.record)

    def test_non_pass(self):
        self.markers[1]["pixel_u"] = 1
        with self.assertRaisesRegex(ValueError, "INCOMPLETE"):
            export_plane_calibration(self.record)
        self.record["first_motion"]["positions_stable"] = False
        with self.assertRaisesRegex(ValueError, "FAIL"):
            export_plane_calibration(self.record)

    def test_unusable_coordinates(self):
        self.markers[0]["world_x_mm"] = 10 ** 400
        with self.assertRaises((ValueError, OverflowError)):
            export_plane_calibration(self.record)
        self.markers[0]["world_x_mm"] = 0.125
        for marker in self.markers:
            if marker["pixel_v"] is not None:
                marker["pixel_v"] = 0
        self.assertEqual(grade(self.record)[1], "PASS")
        with self.assertRaisesRegex(ValueError, "Singular"):
            export_plane_calibration(self.record)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "record.json"
            output = root / "plane.txt"
            source.write_text(json.dumps(self.record), encoding="utf-8")
            expected = export_plane_calibration(self.record)

            def run(*arguments):
                return subprocess.run([*CLI, str(source), *map(str, arguments)],
                                      capture_output=True, text=True)

            result = run()
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected, ""))
            result = run("--output", output)
            self.assertEqual((result.returncode, result.stdout, output.read_text()),
                             (0, "", expected))
            output.write_text("keep", encoding="utf-8")
            self.assertEqual(run("--output", output).returncode, 2)
            self.assertEqual(output.read_text(), "keep")
            self.assertEqual(run("--output", output, "--force").returncode, 0)

            self.markers[1].update(self.markers[0], id=self.markers[1]["id"])
            for payload in (json.dumps(self.record), '{"a": 1, "a": 2}', '{"a": NaN}', '{'):
                with self.subTest(payload=payload[:40]):
                    source.write_text(payload, encoding="utf-8")
                    for arguments in ((), ("--output", output, "--force"),
                                      ("--output", root / "missing.txt")):
                        result = run(*arguments)
                        self.assertEqual((result.returncode, result.stdout), (2, ""))
                        self.assertTrue(result.stderr)
                    self.assertEqual(output.read_text(), expected)
                    self.assertEqual(sorted(p.name for p in root.iterdir()),
                                     ["plane.txt", "record.json"])

    @unittest.skipUnless(CXX, "C++ compiler unavailable")
    def test_cpp_loader_and_compute(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            exported = export_plane_calibration(self.record)
            plane = root / "plane.txt"
            plane.write_text(exported, encoding="utf-8")
            legacy = root / "plane_legacy.txt"
            legacy.write_text(
                "\n".join(line for line in exported.splitlines()
                          if not line.startswith("profile_version ")) + "\n",
                encoding="utf-8",
            )
            probe = root / "probe.cpp"
            probe.write_text("""
#include "core/calibration.h"
#include <cmath>

int main(int argc, char** argv) {
  if (argc != 3) return 1;
  const auto loaded = arm::PlaneCalibration::load(argv[1]);
  if (loaded.profile_version != 1 ||
      arm::formatProfileVersion(loaded.profile_version) != "1")
    return 4;
  const auto legacy = arm::PlaneCalibration::load(argv[2]);
  if (legacy.profile_version.has_value() ||
      arm::formatProfileVersion(legacy.profile_version) != "unversioned")
    return 5;
  if (legacy.homography != loaded.homography) return 6;
  const auto computed = arm::PlaneCalibration::compute(
      loaded.pixel_points, loaded.world_points);
  if (loaded.homography != computed.homography) return 2;
  const auto [x, y] = loaded.pixelToWorld(64.0, 32.0);
  if (std::abs(x - 65.0 / 6.0) > 1e-12 || std::abs(y - 4.0 / 3.0) > 1e-12)
    return 3;
  const auto [u, v] = loaded.worldToPixel(x, y);
  return std::abs(u - 64.0) > 1e-12 || std::abs(v - 32.0) > 1e-12;
}
""", encoding="utf-8")
            executable = root / "probe"
            subprocess.run([CXX, "-std=c++17", "-I", str(ROOT / "software"), str(probe),
                            str(ROOT / "software/core/calibration.cpp"), "-o", str(executable)],
                           check=True, capture_output=True, text=True)
            subprocess.run([str(executable), str(plane), str(legacy)], check=True)

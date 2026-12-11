# Vision-to-pick accuracy harness

Measure how accurately `color_sort` detects colored discs and converts their
pixel centroids to work-plane positions. The harness uses synthetic images and
the stub arm driver, so it can run without a camera or robot.

## Pre-registered clean-set criteria

The clean set contains 20 scenes with four objects each. A detection counts
when it matches the label and is within 10 mm (inclusive) of ground truth.
Match the nearest eligible detection to each ground-truth object without
reusing detections. Compute the detection rate over all 80 ground-truth objects
and the position-error statistics over matched pairs only. Use Euclidean
distance in mm and linear interpolation for p95.

All three criteria must hold for the clean set to pass.

- Detection rate ≥ 95%
- Median position error ≤ 2.0 mm
- p95 position error ≤ 5.0 mm

The degraded set uses the same layouts with Gaussian noise, blur, and a
brightness shift. Its metrics are report-only.

## Run from the repository root

Build with CMake and OpenCV development libraries. CMake must report
`OpenCV found: building vision module` for the binary to support `--image`.
The generator requires Python 3, NumPy, and Pillow. The runner uses the Python
standard library.

```sh
cmake -S software -B build
cmake --build build --target color_sort
python3 -m venv /tmp/vision-harness-venv
/tmp/vision-harness-venv/bin/python -m pip install numpy Pillow
/tmp/vision-harness-venv/bin/python tools/vision_harness/gen_scenes.py /tmp/vision-scenes
python3 tools/vision_harness/run_harness.py build/color_sort /tmp/vision-scenes
```

Each scene directory contains `scene.png`, `calibration.txt`, and
`ground_truth.json`. The runner prints a summary and writes `report.json` and
`summary.txt` into the scenes directory. Exit status is 0 for a clean pass, 1
for a clean fail, or 2 for a run error.

## Run through CTest (opt-in)

`ENABLE_VISION_HARNESS` defaults to `OFF`. When `ON`, CMake registers
`vision_harness`, which generates scenes in `vision_harness_scenes/` inside
the build directory (recreated on every run, nothing is written to the
repository), then runs the unchanged generator and runner against the built
`color_sort`. The test fails unless the clean criteria pass.

Configuration fails with a clear error if OpenCV development libraries,
Python 3.8+, or the Python modules NumPy and Pillow are missing. Nothing is
installed or downloaded. To use a virtual environment, pass its interpreter
with `-DPython3_EXECUTABLE=...`.

```sh
cmake -S software -B /tmp/color-sort-vision-build -DENABLE_VISION_HARNESS=ON
cmake --build /tmp/color-sort-vision-build
(cd /tmp/color-sort-vision-build && ctest -L '^vision_harness$' --output-on-failure)
```

The test has the `vision_harness` label, a 900 second timeout, and a resource
lock so it never runs in parallel with itself. macOS verification is still
needed.

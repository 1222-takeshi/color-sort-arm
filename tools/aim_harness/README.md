# Pan-tilt geometric grading harness

Grade the host aiming module over the inclusive work-plane grid x = 80 to
280 mm and y = -100 to 100 mm, both in 20 mm steps. Use a fixed mount at
(x, y) = (100, 0) mm with forward azimuth +15° from +X toward +Y, at heights
150, 200, and 250 mm above the z = 0 plane. This gives 363 cases.

Classify each grid point independently of the returned angles using the
firmware limits (pan ±85°, tilt -75° to +35°, inclusive). In mount-local
coordinates the pan sector lies in front of the mount, with lateral offset
bounded by forward offset times tan(85°). At these positive camera heights
the tilt sector requires the height to be at most the horizontal range times
tan(75°).

For a reported pan p and tilt e, take the world azimuth a as the forward
azimuth plus p. The right-handed, Z-up convention gives the optical-axis
unit ray (cos(e) cos(a), cos(e) sin(a), sin(e)). Intersect the ray from the
mount with z = 0 at a positive ray parameter. Measure Euclidean distance
between the intersection and the target in millimetres.

The harness passes only if both criteria hold:

- Every in-range target is flagged reachable, produces angles within the
  inclusive axis limits, and has forward-modelled aim error at most 0.5 mm.
- 100% of out-of-range targets are flagged unreachable.

From the repository root, build the aiming driver and run the standard-library
grader with Python 3.8 or newer.

```sh
cmake -S software -B build
cmake --build build --target aim_demo
python3 tools/aim_harness/grade.py build/aim_demo
```

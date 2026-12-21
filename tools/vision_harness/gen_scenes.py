#!/usr/bin/env python3
"""Generate paired clean and degraded work-plane scenes."""

import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageFilter

WIDTH, HEIGHT = 640, 480
WORLD_CORNERS = ((80, -100), (280, -100), (280, 100), (80, 100))
PIXEL_CORNERS = ((40, 440), (600, 434), (592, 46), (46, 40))
# RGB values near the center of the detector's OpenCV hue bands.
COLORS = {
    "red": (220, 35, 35),
    "green": (35, 220, 35),
    "blue": (35, 65, 220),
    "yellow": (220, 200, 35),
}


def pixel_to_world():
    """Solve the four pixel-to-world correspondences with h22 fixed to 1."""
    rows = []
    targets = []
    for (u, v), (x, y) in zip(PIXEL_CORNERS, WORLD_CORNERS):
        rows.extend([
            [u, v, 1, 0, 0, 0, -u * x, -v * x],
            [0, 0, 0, u, v, 1, -u * y, -v * y],
        ])
        targets.extend([x, y])
    return np.append(np.linalg.solve(rows, targets), 1).reshape(3, 3)


def calibration_text(homography):
    lines = ["# color-sort-arm plane calibration", "homography"]
    lines.append(" ".join(format(value, ".17g") for value in homography.flat))
    for name, corners in (("pixel_points", PIXEL_CORNERS), ("world_points", WORLD_CORNERS)):
        lines.append(f"{name} {len(corners)}")
        lines.extend(f"{x} {y}" for x, y in corners)
    return "\n".join(lines) + "\n"


def render(world_x, world_y, rng):
    pixels = np.full((HEIGHT, WIDTH, 3), 145, dtype=np.uint8)
    truth = []
    for label, rgb in COLORS.items():
        # Keep the full disc inside the workspace and clear of the other discs.
        while True:
            x, y = map(float, rng.uniform((93, -87), (267, 87)))
            if all((x - obj["x_mm"]) ** 2 + (y - obj["y_mm"]) ** 2 >= 26**2
                   for obj in truth):
                break
        radius = rng.uniform(9, 11)
        brightness = rng.uniform(0.92, 1.08)
        inside = (world_x - x) ** 2 + (world_y - y) ** 2 <= radius**2
        pixels[inside] = np.rint(np.array(rgb) * brightness).astype(np.uint8)
        truth.append({"label": label, "x_mm": x, "y_mm": y})
    return Image.fromarray(pixels), truth


def degrade(image, rng):
    blurred = np.asarray(image.filter(ImageFilter.GaussianBlur(radius=2)))
    noisy = blurred * 0.65 + rng.normal(0, 12, blurred.shape)
    return Image.fromarray(np.clip(np.rint(noisy), 0, 255).astype(np.uint8))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="Directory for clean and degraded scenes")
    parser.add_argument("--seed", type=int, default=50,
                        help="Layout seed; noise uses seed + 1 (default: 50)")
    args = parser.parse_args()
    if args.seed < 0:
        parser.error("--seed must be non-negative")

    homography = pixel_to_world()
    calibration = calibration_text(homography)
    u, v = np.meshgrid(np.arange(WIDTH), np.arange(HEIGHT))
    # Inverse-map pixel centers to sample circular discs on the work plane.
    x, y, w = homography @ np.stack((u.ravel(), v.ravel(), np.ones(u.size)))
    world_x = (x / w).reshape(u.shape)
    world_y = (y / w).reshape(v.shape)
    try:
        write_scenes(args.output, world_x, world_y, calibration, args.seed)
    except OSError as error:
        print(f"gen_scenes.py: error: {error}", file=sys.stderr)
        return 2


def write_scenes(output, world_x, world_y, calibration, seed=50):
    layout_rng = np.random.default_rng(seed)
    noise_rng = np.random.default_rng(seed + 1)
    for number in range(1, 21):
        clean, truth = render(world_x, world_y, layout_rng)
        ground_truth = json.dumps(truth, indent=2) + "\n"
        for name, image in (("clean", clean), ("degraded", degrade(clean, noise_rng))):
            scene = output / name / f"scene_{number:02d}"
            scene.mkdir(parents=True, exist_ok=True)
            image.save(scene / "scene.png")
            (scene / "calibration.txt").write_text(calibration, encoding="utf-8")
            (scene / "ground_truth.json").write_text(ground_truth, encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())

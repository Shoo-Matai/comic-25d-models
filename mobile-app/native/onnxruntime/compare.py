"""Сверяет карты глубины двух сборок ONNX Runtime на телефоне или эмуляторе с arm64.

compare.py <run_model> <старая .so> <старая модель> <новая .so> <новая модель> <страницы…>

run_model собирается из run_model.c (README.md). Нужны adb, numpy и Pillow; номер устройства —
ANDROID_SERIAL. Страницы уходят только на это устройство и после сверки оттуда удаляются.
"""

import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

REMOTE = "/data/local/tmp/ort-compare"
PATCH = 14
MAX_PIXELS = 518 * 1036
SIDES = (518, 392)
MEAN = np.array([0.485, 0.456, 0.406], np.float32)
DEVIATION = np.array([0.229, 0.224, 0.225], np.float32)


def adb(*args):
    return subprocess.run(
        [os.environ.get("ADB", "adb"), *map(str, args)],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip


def prepare(page, side):
    """Вход модели того же размера, что в DepthEstimator.kt."""
    image = Image.open(page).convert("RGB")
    scale = min(side / min(image.size), math.sqrt(MAX_PIXELS / (image.width * image.height)))
    width, height = (max(1, round(length * scale / PATCH)) * PATCH for length in image.size)
    pixels = np.asarray(image.resize((width, height), Image.BICUBIC), np.float32) / 255
    return ((pixels - MEAN) / DEVIATION).transpose(2, 0, 1).astype(np.float32), width, height


def gray(depth):
    return (depth - depth.min()) / max(float(np.ptp(depth)), 1e-9) * 255


def main(runner, *rest):
    builds, pages = {"old": rest[:2], "new": rest[2:4]}, rest[4:]
    adb("shell", f"rm -rf {REMOTE}; mkdir -p {REMOTE}/old {REMOTE}/new")
    worst = 0.0
    try:
        adb("push", runner, f"{REMOTE}/run_model")
        for name, (library, model) in builds.items():
            adb("push", library, f"{REMOTE}/{name}/libonnxruntime.so")
            # Расширение важно: по нему библиотека узнаёт формат модели.
            adb("push", model, f"{REMOTE}/{name}/model{Path(model).suffix}")
        adb("shell", f"chmod 755 {REMOTE}/run_model")
        with tempfile.TemporaryDirectory() as folder:
            source, result = Path(folder, "in.f32"), Path(folder, "out.f32")
            for number, page in enumerate(pages, 1):
                for side in SIDES:
                    pixels, width, height = prepare(page, side)
                    pixels.tofile(source)
                    adb("push", source, f"{REMOTE}/in.f32")
                    maps = {}
                    for name, (_, model) in builds.items():
                        speed = adb(
                            "shell",
                            f"cd {REMOTE} && ./run_model {name}/libonnxruntime.so"
                            f" {name}/model{Path(model).suffix} 4 {width} {height} in.f32 out.f32",
                        ).strip()
                        print(f"{number} {width}x{height} {name}: {speed}")
                        adb("pull", f"{REMOTE}/out.f32", result)
                        maps[name] = gray(np.fromfile(result, np.float32))
                    difference = float(np.abs(maps["old"] - maps["new"]).max())
                    worst = max(worst, difference)
                    print(f"{number} {width}x{height} наибольшее отличие: {difference:.4f} из 255")
    finally:
        adb("shell", f"rm -rf {REMOTE}")
    print(f"Наибольшее отличие по всем страницам: {worst:.4f} из 255")
    return worst < 1


if len(sys.argv) < 7:
    sys.exit(__doc__)
sys.exit(0 if main(*sys.argv[1:]) else 1)

"""Phase 1 check: load the AURA-V detector, export to OpenVINO, and benchmark CPU speed."""
import time
from pathlib import Path

import numpy as np
from ultralytics import YOLO
from ultralytics.utils import ASSETS

ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = ROOT / "models" / "aura_v_y11s_800_e100_best.pt"
IMAGE = str(ASSETS / "bus.jpg")


def bench(model, imgsz, runs=20):
    model.predict(IMAGE, imgsz=imgsz, verbose=False)  # warm-up
    t = time.perf_counter()
    for _ in range(runs):
        model.predict(IMAGE, imgsz=imgsz, verbose=False)
    ms = (time.perf_counter() - t) / runs * 1000
    return ms, 1000 / ms


def main():
    model = YOLO(str(WEIGHTS))
    print("classes:", model.names)

    results = {}
    for imgsz in (640, 800):
        results[f"pytorch@{imgsz}"] = bench(model, imgsz)

    ov_dir = WEIGHTS.with_name(WEIGHTS.stem + "_openvino_model")
    if not ov_dir.exists():
        model.export(format="openvino", imgsz=640, half=False)
    ov = YOLO(str(ov_dir), task="detect")
    results["openvino@640"] = bench(ov, 640)

    print("\nbackend        ms/frame   FPS")
    for k, (ms, fps) in results.items():
        print(f"{k:<14} {ms:8.1f} {fps:6.1f}")

    pose = YOLO("yolo11n-pose.pt")  # downloads once into the working dir
    print("\npose model ok, keypoints:", pose.model.kpt_shape if hasattr(pose.model, "kpt_shape") else "n/a")
    print("pose@640:", "%.1f ms" % bench(pose, 640, runs=10)[0])


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
import cv2
import time

MAX_INDEX = 20
WIDTH = 640
HEIGHT = 480

working = []

print("Scanning cameras...")

for i in range(MAX_INDEX):
    cap = cv2.VideoCapture(i, cv2.CAP_V4L2)
    time.sleep(0.2)

    if not cap.isOpened():
        print(f"[--] index {i}: not opened")
        cap.release()
        continue

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)

    ret, frame = cap.read()

    if ret and frame is not None:
        h, w = frame.shape[:2]
        print(f"[OK] index {i}: {w}x{h}")
        working.append(i)
    else:
        print(f"[??] index {i}: opened but no frame")

    cap.release()

print("\nWorking cameras:", working)

if not working:
    print("No camera found.")
    raise SystemExit(1)

print("\nOpening preview windows...")
print("Press q to quit.")

caps = {}

for i in working:
    cap = cv2.VideoCapture(i, cv2.CAP_V4L2)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, WIDTH)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, HEIGHT)
    caps[i] = cap

while True:
    for i, cap in caps.items():
        ret, frame = cap.read()
        if not ret or frame is None:
            continue

        cv2.putText(
            frame,
            f"Camera index: {i}",
            (20, 40),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.0,
            (0, 255, 0),
            2,
        )

        cv2.imshow(f"Camera index {i}", frame)

    key = cv2.waitKey(1) & 0xFF
    if key == ord("q"):
        break

for cap in caps.values():
    cap.release()

cv2.destroyAllWindows()
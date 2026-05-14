#!/usr/bin/env python3

import argparse
import sys
from pathlib import Path

import cv2


def parse_args():
    parser = argparse.ArgumentParser(
        description="Save synchronized stereo image pairs for calibration."
    )

    parser.add_argument("--left", type=int, default=0, help="Left camera index")
    parser.add_argument("--right", type=int, default=2, help="Right camera index")
    parser.add_argument("--width", type=int, default=640, help="Capture width")
    parser.add_argument("--height", type=int, default=480, help="Capture height")
    parser.add_argument("--fps", type=float, default=30.0, help="Capture FPS")
    parser.add_argument(
        "--output",
        type=str,
        default="calib_images",
        help="Output directory for calibration image pairs",
    )

    return parser.parse_args()


def open_camera(index: int, width: int, height: int, fps: float, name: str) -> cv2.VideoCapture:
    cap = cv2.VideoCapture(index)

    if not cap.isOpened():
        raise RuntimeError(f"Failed to open {name} camera at index {index}")

    cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
    cap.set(cv2.CAP_PROP_FPS, fps)
    cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

    ok, frame = cap.read()
    if not ok or frame is None:
        cap.release()
        raise RuntimeError(f"{name} camera opened but failed to read initial frame")

    actual_width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    actual_fps = cap.get(cv2.CAP_PROP_FPS)

    print(
        f"[{name}] opened index={index}, "
        f"actual_width={actual_width}, actual_height={actual_height}, "
        f"actual_fps={actual_fps:.2f}"
    )

    return cap


def draw_overlay(left_view, right_view, saved_count: int):
    cv2.putText(
        left_view,
        "LEFT",
        (10, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 0),
        2,
        cv2.LINE_AA,
    )

    cv2.putText(
        right_view,
        "RIGHT",
        (10, 30),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.8,
        (0, 255, 0),
        2,
        cv2.LINE_AA,
    )

    cv2.putText(
        left_view,
        f"Saved pairs: {saved_count}",
        (10, 65),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 255, 255),
        2,
        cv2.LINE_AA,
    )

    cv2.putText(
        right_view,
        "s = save, q = quit",
        (10, 65),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.7,
        (0, 255, 255),
        2,
        cv2.LINE_AA,
    )


def main() -> int:
    args = parse_args()

    if args.left == args.right:
        print(
            "WARNING: --left and --right are the same index. "
            "This is usually not intended for stereo capture.",
            file=sys.stderr,
        )

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    left_cap = None
    right_cap = None
    saved_count = 0

    try:
        left_cap = open_camera(args.left, args.width, args.height, args.fps, "left")
        right_cap = open_camera(args.right, args.width, args.height, args.fps, "right")

        print("Press 's' to save a stereo pair.")
        print("Press 'q' to quit.")
        print(f"Output directory: {output_dir.resolve()}")

        while True:
            left_ok, left_frame = left_cap.read()
            right_ok, right_frame = right_cap.read()

            if not left_ok or left_frame is None:
                print("ERROR: Failed to capture frame from left camera", file=sys.stderr)
                break

            if not right_ok or right_frame is None:
                print("ERROR: Failed to capture frame from right camera", file=sys.stderr)
                break

            left_view = left_frame.copy()
            right_view = right_frame.copy()

            draw_overlay(left_view, right_view, saved_count)

            if left_view.shape[0] == right_view.shape[0]:
                combined = cv2.hconcat([left_view, right_view])
                cv2.imshow("Stereo live: left | right", combined)
            else:
                cv2.imshow("Left", left_view)
                cv2.imshow("Right", right_view)

            key = cv2.waitKey(1) & 0xFF

            if key == ord("s"):
                left_path = output_dir / f"left_{saved_count:03d}.png"
                right_path = output_dir / f"right_{saved_count:03d}.png"

                left_saved = cv2.imwrite(str(left_path), left_frame)
                right_saved = cv2.imwrite(str(right_path), right_frame)

                if left_saved and right_saved:
                    print(f"Saved pair {saved_count:03d}: {left_path}, {right_path}")
                    saved_count += 1
                else:
                    print(
                        f"ERROR: Failed to save pair {saved_count:03d}",
                        file=sys.stderr,
                    )

            elif key == ord("q"):
                print("Quit requested")
                break

    except RuntimeError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    finally:
        if left_cap is not None:
            left_cap.release()

        if right_cap is not None:
            right_cap.release()

        cv2.destroyAllWindows()

    print(f"Total saved pairs: {saved_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
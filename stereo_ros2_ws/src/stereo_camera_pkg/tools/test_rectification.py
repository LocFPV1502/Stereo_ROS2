#!/usr/bin/env python3

import argparse
import os
import sys

import cv2
import numpy as np
import yaml


def log(msg):
    print(f"[test_rectification] {msg}")


def fail(msg):
    print(f"[test_rectification][ERROR] {msg}", file=sys.stderr)
    sys.exit(1)


def load_matrix(data, key, dtype=np.float64):
    if key not in data:
        fail(f"Calibration YAML is missing key: {key}")

    mat = np.array(data[key], dtype=dtype)
    return mat


def draw_horizontal_lines(image, step=40):
    output = image.copy()
    height = output.shape[0]

    for y in range(0, height, step):
        cv2.line(
            output,
            (0, y),
            (output.shape[1] - 1, y),
            color=(0, 255, 0),
            thickness=1,
            lineType=cv2.LINE_AA,
        )

    return output


def main():
    parser = argparse.ArgumentParser(
        description="Test stereo rectification using saved calibration YAML."
    )

    parser.add_argument("--calib", default="config/stereo_calibration.yaml")
    parser.add_argument("--image-dir", default="calib_images")
    parser.add_argument("--pair-index", type=int, default=0)
    parser.add_argument("--output", default="rectified_debug.png")
    parser.add_argument("--show", action="store_true")

    args = parser.parse_args()

    if not os.path.isfile(args.calib):
        fail(f"Calibration file does not exist: {args.calib}")

    if not os.path.isdir(args.image_dir):
        fail(f"Image directory does not exist: {args.image_dir}")

    left_path = os.path.join(args.image_dir, f"left_{args.pair_index:03d}.png")
    right_path = os.path.join(args.image_dir, f"right_{args.pair_index:03d}.png")

    log(f"Using pair index: {args.pair_index}")
    log(f"Left image path : {left_path}")
    log(f"Right image path: {right_path}")

    if not os.path.isfile(left_path):
        fail(f"Left image does not exist: {left_path}")

    if not os.path.isfile(right_path):
        fail(f"Right image does not exist: {right_path}")

    with open(args.calib, "r", encoding="utf-8") as f:
        calib = yaml.safe_load(f)

    if calib is None:
        fail(f"Calibration YAML is empty or invalid: {args.calib}")

    left_camera_matrix = load_matrix(calib, "left_camera_matrix")
    right_camera_matrix = load_matrix(calib, "right_camera_matrix")
    left_distortion = load_matrix(calib, "left_distortion")
    right_distortion = load_matrix(calib, "right_distortion")
    R1 = load_matrix(calib, "R1")
    R2 = load_matrix(calib, "R2")
    P1 = load_matrix(calib, "P1")
    P2 = load_matrix(calib, "P2")

    left_img = cv2.imread(left_path)
    right_img = cv2.imread(right_path)

    if left_img is None:
        fail(f"Could not read left image: {left_path}")

    if right_img is None:
        fail(f"Could not read right image: {right_path}")

    if left_img.shape[:2] != right_img.shape[:2]:
        fail(
            f"Left/right image size mismatch: "
            f"{left_img.shape[:2]} vs {right_img.shape[:2]}"
        )

    image_height, image_width = left_img.shape[:2]
    image_size = (image_width, image_height)

    yaml_width = calib.get("image_width")
    yaml_height = calib.get("image_height")

    if yaml_width is not None and yaml_height is not None:
        if int(yaml_width) != image_width or int(yaml_height) != image_height:
            log(
                "WARNING: Current image size does not match calibration YAML size. "
                f"Current={image_width}x{image_height}, "
                f"YAML={yaml_width}x{yaml_height}"
            )

    log(f"Loaded calibration: {args.calib}")
    log(f"Image size: width={image_width}, height={image_height}")

    left_map_x, left_map_y = cv2.initUndistortRectifyMap(
        left_camera_matrix,
        left_distortion,
        R1,
        P1,
        image_size,
        cv2.CV_32FC1,
    )

    right_map_x, right_map_y = cv2.initUndistortRectifyMap(
        right_camera_matrix,
        right_distortion,
        R2,
        P2,
        image_size,
        cv2.CV_32FC1,
    )

    left_rectified = cv2.remap(
        left_img,
        left_map_x,
        left_map_y,
        interpolation=cv2.INTER_LINEAR,
    )

    right_rectified = cv2.remap(
        right_img,
        right_map_x,
        right_map_y,
        interpolation=cv2.INTER_LINEAR,
    )

    combined = cv2.hconcat([left_rectified, right_rectified])
    debug_image = draw_horizontal_lines(combined, step=40)

    output_dir = os.path.dirname(args.output)
    if output_dir:
        os.makedirs(output_dir, exist_ok=True)

    success = cv2.imwrite(args.output, debug_image)
    if not success:
        fail(f"Could not write output image: {args.output}")

    log(f"Saved rectified debug image: {args.output}")
    log(
        "Check the debug image: corresponding points in the left and right images "
        "should lie near the same horizontal green line."
    )

    if args.show:
        cv2.imshow("Rectified stereo debug: left | right", debug_image)
        log("Press any key in the image window to close.")
        cv2.waitKey(0)
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()


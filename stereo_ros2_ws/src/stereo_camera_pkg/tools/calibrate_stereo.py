#!/usr/bin/env python3

import argparse
import glob
import os
import re
import sys

import cv2
import numpy as np
import yaml


def log(msg):
    print(f"[calibrate_stereo] {msg}")


def fail(msg):
    print(f"[calibrate_stereo][ERROR] {msg}", file=sys.stderr)
    sys.exit(1)


def warn(msg):
    print(f"[calibrate_stereo][WARNING] {msg}")


def matrix_to_list(mat):
    return np.asarray(mat).tolist()


def parse_index(path, side):
    name = os.path.basename(path)
    pattern = rf"^{side}_(\d+)\.png$"
    match = re.match(pattern, name)
    if not match:
        return None
    return int(match.group(1))


def find_stereo_pairs(image_dir):
    left_paths = glob.glob(os.path.join(image_dir, "left_*.png"))
    right_paths = glob.glob(os.path.join(image_dir, "right_*.png"))

    left_by_index = {}
    right_by_index = {}

    for path in left_paths:
        idx = parse_index(path, "left")
        if idx is not None:
            left_by_index[idx] = path

    for path in right_paths:
        idx = parse_index(path, "right")
        if idx is not None:
            right_by_index[idx] = path

    common_indices = sorted(set(left_by_index.keys()) & set(right_by_index.keys()))

    pairs = []
    for idx in common_indices:
        pairs.append((idx, left_by_index[idx], right_by_index[idx]))

    return pairs, left_by_index, right_by_index


def create_object_points(pattern_cols, pattern_rows, square_size):
    objp = np.zeros((pattern_rows * pattern_cols, 3), np.float32)

    grid = np.mgrid[0:pattern_cols, 0:pattern_rows].T.reshape(-1, 2)
    objp[:, :2] = grid * square_size

    return objp


def save_yaml(
    output_path,
    image_size,
    pattern_cols,
    pattern_rows,
    square_size,
    valid_pairs,
    left_camera_matrix,
    right_camera_matrix,
    left_distortion,
    right_distortion,
    R,
    T,
    E,
    F,
    R1,
    R2,
    P1,
    P2,
    Q,
    baseline,
    left_rms,
    right_rms,
    stereo_rms,
):
    os.makedirs(os.path.dirname(output_path), exist_ok=True)

    image_width, image_height = image_size

    data = {
        "image_width": int(image_width),
        "image_height": int(image_height),
        "pattern_cols": int(pattern_cols),
        "pattern_rows": int(pattern_rows),
        "square_size": float(square_size),
        "valid_pairs": int(valid_pairs),

        "left_camera_matrix": matrix_to_list(left_camera_matrix),
        "right_camera_matrix": matrix_to_list(right_camera_matrix),
        "left_distortion": matrix_to_list(left_distortion),
        "right_distortion": matrix_to_list(right_distortion),

        "R": matrix_to_list(R),
        "T": matrix_to_list(T),
        "E": matrix_to_list(E),
        "F": matrix_to_list(F),

        "R1": matrix_to_list(R1),
        "R2": matrix_to_list(R2),
        "P1": matrix_to_list(P1),
        "P2": matrix_to_list(P2),
        "Q": matrix_to_list(Q),

        "baseline": float(baseline),
        "left_rms": float(left_rms),
        "right_rms": float(right_rms),
        "stereo_rms": float(stereo_rms),
    }

    with open(output_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(data, f, sort_keys=False)


def main():
    parser = argparse.ArgumentParser(
        description="Offline stereo camera calibration from chessboard image pairs."
    )

    parser.add_argument("--image-dir", default="calib_images")
    parser.add_argument("--pattern-cols", type=int, default=9)
    parser.add_argument("--pattern-rows", type=int, default=6)
    parser.add_argument("--square-size", type=float, default=0.025)
    parser.add_argument("--output", default="config/stereo_calibration.yaml")
    parser.add_argument("--show", action="store_true")

    args = parser.parse_args()

    if args.pattern_cols <= 0 or args.pattern_rows <= 0:
        fail("--pattern-cols and --pattern-rows must be positive integers.")

    if args.square_size <= 0:
        fail("--square-size must be a positive value in meters.")

    if not os.path.isdir(args.image_dir):
        fail(f"Image directory does not exist: {args.image_dir}")

    pairs, left_by_index, right_by_index = find_stereo_pairs(args.image_dir)

    log(f"Image directory: {args.image_dir}")
    log(f"Found left images: {len(left_by_index)}")
    log(f"Found right images: {len(right_by_index)}")
    log(f"Total matched stereo pairs: {len(pairs)}")

    if len(pairs) == 0:
        fail("No matched stereo image pairs found. Expected files like left_000.png and right_000.png.")

    pattern_size = (args.pattern_cols, args.pattern_rows)
    objp = create_object_points(args.pattern_cols, args.pattern_rows, args.square_size)

    object_points = []
    left_image_points = []
    right_image_points = []

    image_size = None

    criteria_subpix = (
        cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER,
        30,
        0.001,
    )

    chessboard_flags = (
        cv2.CALIB_CB_ADAPTIVE_THRESH
        + cv2.CALIB_CB_NORMALIZE_IMAGE
    )

    for idx, left_path, right_path in pairs:
        left_img = cv2.imread(left_path)
        right_img = cv2.imread(right_path)

        if left_img is None:
            log(f"Pair {idx:03d}: SKIP - cannot read left image: {left_path}")
            continue

        if right_img is None:
            log(f"Pair {idx:03d}: SKIP - cannot read right image: {right_path}")
            continue

        if left_img.shape[:2] != right_img.shape[:2]:
            log(
                f"Pair {idx:03d}: SKIP - left/right size mismatch: "
                f"{left_img.shape[:2]} vs {right_img.shape[:2]}"
            )
            continue

        current_size = (left_img.shape[1], left_img.shape[0])

        if image_size is None:
            image_size = current_size
            log(f"Calibration image size: width={image_size[0]}, height={image_size[1]}")
        elif current_size != image_size:
            log(
                f"Pair {idx:03d}: SKIP - image size {current_size} does not match first size {image_size}"
            )
            continue

        left_gray = cv2.cvtColor(left_img, cv2.COLOR_BGR2GRAY)
        right_gray = cv2.cvtColor(right_img, cv2.COLOR_BGR2GRAY)

        left_found, left_corners = cv2.findChessboardCorners(
            left_gray,
            pattern_size,
            chessboard_flags,
        )

        right_found, right_corners = cv2.findChessboardCorners(
            right_gray,
            pattern_size,
            chessboard_flags,
        )

        if not left_found or not right_found:
            reason = []
            if not left_found:
                reason.append("left not detected")
            if not right_found:
                reason.append("right not detected")

            log(f"Pair {idx:03d}: SKIP - {', '.join(reason)}")
            continue

        left_corners_refined = cv2.cornerSubPix(
            left_gray,
            left_corners,
            winSize=(11, 11),
            zeroZone=(-1, -1),
            criteria=criteria_subpix,
        )

        right_corners_refined = cv2.cornerSubPix(
            right_gray,
            right_corners,
            winSize=(11, 11),
            zeroZone=(-1, -1),
            criteria=criteria_subpix,
        )

        object_points.append(objp.copy())
        left_image_points.append(left_corners_refined)
        right_image_points.append(right_corners_refined)

        log(f"Pair {idx:03d}: OK - chessboard detected in both images")

        if args.show:
            left_vis = left_img.copy()
            right_vis = right_img.copy()

            cv2.drawChessboardCorners(
                left_vis,
                pattern_size,
                left_corners_refined,
                left_found,
            )

            cv2.drawChessboardCorners(
                right_vis,
                pattern_size,
                right_corners_refined,
                right_found,
            )

            combined = cv2.hconcat([left_vis, right_vis])
            cv2.imshow("Detected chessboard corners: left | right", combined)

            key = cv2.waitKey(300)
            if key == 27 or key == ord("q"):
                log("User requested to stop preview.")
                break

    if args.show:
        cv2.destroyAllWindows()

    valid_pairs = len(object_points)
    log(f"Valid stereo pairs used for calibration: {valid_pairs}")

    if valid_pairs < 3:
        fail(
            "Not enough valid stereo pairs for calibration. "
            "Need at least 3, but 20-30 good pairs are recommended."
        )

    if valid_pairs < 10:
        warn(
            "Valid pairs fewer than 10. Calibration may be unstable. "
            "For better results, capture 20-30 good chessboard pairs."
        )

    log("Calibrating left camera...")
    left_rms, left_camera_matrix, left_distortion, left_rvecs, left_tvecs = cv2.calibrateCamera(
        object_points,
        left_image_points,
        image_size,
        None,
        None,
    )

    log("Calibrating right camera...")
    right_rms, right_camera_matrix, right_distortion, right_rvecs, right_tvecs = cv2.calibrateCamera(
        object_points,
        right_image_points,
        image_size,
        None,
        None,
    )

    log("Running stereoCalibrate with fixed intrinsics...")

    stereo_criteria = (
        cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER,
        100,
        1e-5,
    )

    stereo_flags = cv2.CALIB_FIX_INTRINSIC

    (
        stereo_rms,
        left_camera_matrix,
        left_distortion,
        right_camera_matrix,
        right_distortion,
        R,
        T,
        E,
        F,
    ) = cv2.stereoCalibrate(
        object_points,
        left_image_points,
        right_image_points,
        left_camera_matrix,
        left_distortion,
        right_camera_matrix,
        right_distortion,
        image_size,
        criteria=stereo_criteria,
        flags=stereo_flags,
    )

    log("Running stereoRectify...")

    R1, R2, P1, P2, Q, roi1, roi2 = cv2.stereoRectify(
        left_camera_matrix,
        left_distortion,
        right_camera_matrix,
        right_distortion,
        image_size,
        R,
        T,
        alpha=0,
    )

    baseline = float(np.linalg.norm(T))

    log("Calibration result:")
    log(f"  RMS error left camera : {left_rms:.6f}")
    log(f"  RMS error right camera: {right_rms:.6f}")
    log(f"  Stereo RMS error      : {stereo_rms:.6f}")
    log(f"  Baseline from T       : {baseline:.6f} m")

    expected_baseline = 0.12
    if abs(baseline - expected_baseline) > 0.04:
        warn(
            f"Computed baseline is not close to expected ~0.12 m. "
            f"Got {baseline:.6f} m. Check square-size, image pairing, and camera setup."
        )

    save_yaml(
        args.output,
        image_size,
        args.pattern_cols,
        args.pattern_rows,
        args.square_size,
        valid_pairs,
        left_camera_matrix,
        right_camera_matrix,
        left_distortion,
        right_distortion,
        R,
        T,
        E,
        F,
        R1,
        R2,
        P1,
        P2,
        Q,
        baseline,
        left_rms,
        right_rms,
        stereo_rms,
    )

    log(f"Saved calibration YAML: {args.output}")
    log("Done.")


if __name__ == "__main__":
    main()


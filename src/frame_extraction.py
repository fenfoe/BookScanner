"""
Step 2: Split the video into frames where the page is fully open.

Strategy: page turns cause a burst of motion; a fully-open, held page
produces a run of near-identical low-motion frames. We track frame-to-frame
motion and whenever motion drops below `motion_threshold` for at least
`stable_frames_required` consecutive frames, we treat that as a "page held
open" segment. Within that segment we keep the sharpest frame (highest
Laplacian variance = least blurry, e.g. from hand movement or camera shake)
as the representative image for that page.

Tune `motion_threshold` and `stable_frames_required` to your footage:
- Too many false pages detected -> raise motion_threshold or stable_frames_required.
- Pages being missed -> lower them, or record with longer pauses per page.
"""

import argparse
import json
import os

import cv2
import numpy as np


def _sharpness(gray_frame):
    return cv2.Laplacian(gray_frame, cv2.CV_64F).var()


def extract_page_frames(video_path, output_dir="frames", motion_threshold=2.5,
                         stable_frames_required=8, resize_width=480,
                         max_segment_frames=300):
    os.makedirs(output_dir, exist_ok=True)
    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        raise IOError(f"Cannot open video: {video_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0

    prev_small = None
    stable_count = 0
    in_stable_segment = False
    segment_frames = []  # (frame_index, frame_bgr, sharpness)
    saved_pages = []
    frame_index = 0
    page_number = 0

    def flush_segment():
        nonlocal page_number
        if not segment_frames:
            return
        best_idx, best_frame, best_sharp = max(segment_frames, key=lambda x: x[2])
        page_number += 1
        fname = os.path.join(output_dir, f"page_{page_number:04d}.png")
        cv2.imwrite(fname, best_frame)
        saved_pages.append({
            "page_index": page_number,
            "frame_file": os.path.abspath(fname),
            "frame_number": best_idx,
            "timestamp_sec": round(best_idx / fps, 2),
            "sharpness": round(float(best_sharp), 2),
        })

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        scale = resize_width / gray.shape[1]
        small = cv2.resize(gray, (resize_width, int(gray.shape[0] * scale)))
        small = cv2.GaussianBlur(small, (5, 5), 0)

        if prev_small is not None:
            motion = float(np.mean(cv2.absdiff(small, prev_small)))
        else:
            motion = 999.0  # force "moving" on the very first frame

        if motion < motion_threshold:
            stable_count += 1
        else:
            # Motion resumed -> a page turn started. Close out any
            # segment we were building.
            flush_segment()
            segment_frames = []
            in_stable_segment = False
            stable_count = 0

        if stable_count >= stable_frames_required:
            in_stable_segment = True
            if len(segment_frames) < max_segment_frames:
                segment_frames.append((frame_index, frame.copy(), _sharpness(gray)))

        prev_small = small
        frame_index += 1

    # Flush a trailing segment (book left open at the end of the video).
    flush_segment()

    cap.release()

    manifest_path = os.path.join(output_dir, "frames_manifest.json")
    with open(manifest_path, "w") as f:
        json.dump(saved_pages, f, indent=2)

    print(f"Extracted {len(saved_pages)} page frames -> {output_dir}")
    print(f"Manifest written to {manifest_path}")
    return saved_pages


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video")
    parser.add_argument("--output-dir", default="frames")
    parser.add_argument("--motion-threshold", type=float, default=2.5)
    parser.add_argument("--stable-frames", type=int, default=8)
    args = parser.parse_args()
    extract_page_frames(args.video, args.output_dir, args.motion_threshold, args.stable_frames)

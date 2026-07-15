"""
Step 1: Record a video of the pages being turned.

Captures from a webcam (or any OpenCV-compatible camera/capture card) and
writes an .mp4 file. Run it, turn the pages of the book steadily (pause for
~1 second on each fully-open page so the next stage can detect a "stable"
frame), and press 'q' to stop.
"""

import argparse
import cv2


def record_video(output_path="book_pages.mp4", camera_index=0, fps=30,
                  resolution=(1920, 1080)):
    cap = cv2.VideoCapture(camera_index)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, resolution[0])
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, resolution[1])
    cap.set(cv2.CAP_PROP_FPS, fps)

    if not cap.isOpened():
        raise IOError(f"Could not open camera index {camera_index}")

    # Some drivers ignore the requested resolution; read back the real one
    # so the video file's dimensions match what's actually being captured.
    actual_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    actual_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    writer = cv2.VideoWriter(output_path, fourcc, fps, (actual_w, actual_h))

    print("Recording... hold each page steady for ~1s, press 'q' to stop.")
    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                print("Camera read failed, stopping.")
                break
            writer.write(frame)
            cv2.imshow("Recording (press q to stop)", frame)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break
    finally:
        cap.release()
        writer.release()
        cv2.destroyAllWindows()

    print(f"Saved video to {output_path}")
    return output_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default="book_pages.mp4")
    parser.add_argument("--camera", type=int, default=0, help="camera device index")
    parser.add_argument("--fps", type=int, default=30)
    parser.add_argument("--width", type=int, default=1920)
    parser.add_argument("--height", type=int, default=1080)
    args = parser.parse_args()
    record_video(args.output, args.camera, args.fps, (args.width, args.height))

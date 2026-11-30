#!/usr/bin/env python3
"""Live camera preview in the browser (MJPEG), for checking framing and focus.

    python tools/camera_preview.py              # /dev/video0, port 8081
    python tools/camera_preview.py --camera 1 --port 8082

Open http://<Pi IP>:8081 (or through an SSH tunnel: ssh -N -L 8081:localhost:8081 <user>@<pi>).
Only one program can use a USB camera at a time: stop the vision node (Node 2) first,
or it will fail to open the camera.
"""

import argparse
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import cv2

PAGE = b"""<!doctype html><meta charset="utf-8"><title>camera preview</title>
<style>body{margin:0;background:#111;color:#ddd;font:14px sans-serif;display:grid;place-items:center;min-height:100vh}
img{max-width:100vw;max-height:92vh}</style>
<img src="/stream.mjpg"><p id="i">camera preview</p>"""


class Camera(threading.Thread):
    def __init__(self, index, width, height):
        super().__init__(daemon=True)
        self.cap = cv2.VideoCapture(index)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        if not self.cap.isOpened():
            raise SystemExit(f"cannot open camera {index} (is another program using it?)")
        self.jpeg = None
        self.cond = threading.Condition()

    def run(self):
        frames, t0 = 0, time.time()
        fps = 0.0
        while True:
            ok, frame = self.cap.read()
            if not ok:
                time.sleep(0.1)
                continue
            frames += 1
            if time.time() - t0 >= 1:
                fps, frames, t0 = frames / (time.time() - t0), 0, time.time()
            h, w = frame.shape[:2]
            cv2.putText(frame, f"{w}x{h}  {fps:.0f} fps", (10, 28),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0), 2)
            ok, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                with self.cond:
                    self.jpeg = buf.tobytes()
                    self.cond.notify_all()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--camera", type=int, default=0, help="/dev/videoN number")
    ap.add_argument("--port", type=int, default=8081)
    ap.add_argument("--width", type=int, default=1280)
    ap.add_argument("--height", type=int, default=720)
    args = ap.parse_args()

    cam = Camera(args.camera, args.width, args.height)
    cam.start()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/":
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(PAGE)
                return
            if self.path != "/stream.mjpg":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            try:
                while True:
                    with cam.cond:
                        cam.cond.wait(timeout=2)
                        jpg = cam.jpeg
                    if jpg is None:
                        continue
                    self.wfile.write(b"--frame\r\nContent-Type: image/jpeg\r\n"
                                     + f"Content-Length: {len(jpg)}\r\n\r\n".encode() + jpg + b"\r\n")
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print(f"camera {args.camera} preview on http://0.0.0.0:{args.port}  (Ctrl+C to stop)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()

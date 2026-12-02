"""Node 4 합성 규칙과 HTTP 입구 테스트."""

from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from node4.composer import (  # noqa: E402
    ComposeError,
    ShotInput,
    _font,
    compose_shots,
    face_center_crop,
    layout_for_face_count,
    layout_spec,
)
from node4.mqtt_node import CAPTURE_DONE, COMPOSE_REQUEST, handle_message  # noqa: E402
from node4.server import create_app  # noqa: E402
from node4.service import Node4Service, image_bytes  # noqa: E402
from node4.storage import Store  # noqa: E402


def solid(color, size=(240, 160)):
    return Image.new("RGB", size, color)


def four_shots(scores=(10, 20, 99, 30), face_count=2):
    colors = [(200, 30, 30), (30, 180, 30), (30, 30, 210), (220, 200, 20)]
    order = [(1, "front"), (1, "side"), (2, "front"), (2, "side")]
    shots = []
    for (shot, angle), color, score in zip(order, colors, scores):
        shots.append(ShotInput(
            image=solid(color),
            shot=shot,
            angle=angle,
            filename=f"S_{shot}_{angle}.jpg",
            smile_score=score,
            face_count=face_count if angle == "front" else None,
        ))
    return shots


class SchemaTests(unittest.TestCase):
    def test_rds_schema_has_the_same_columns(self):
        sqlite_sql = (ROOT / "node4" / "schema.sql").read_text(encoding="utf-8")
        rds_sql = (ROOT / "node4" / "schema_rds.sql").read_text(encoding="utf-8")
        for table, columns in {
            "shots": [
                "session_id", "shot", "angle", "node", "filename", "file_path",
                "face_count", "smile_score", "gaze_ok", "faces_json", "updated_at",
            ],
            "sessions": [
                "session_id", "layout", "frame_color", "face_count", "best_shot",
                "shot_scores", "file_path", "download_url", "s3_url", "storage",
                "status", "error", "created_at",
            ],
            "links": ["token", "session_id", "expires_at"],
        }.items():
            for sql in (sqlite_sql, rds_sql):
                body = sql.split(f"CREATE TABLE IF NOT EXISTS {table}", 1)[1]
                body = body.split("ENGINE=", 1)[0]
                for column in columns:
                    self.assertIn(column, body, f"{table}.{column}")


class ComposerTests(unittest.TestCase):
    def test_layout_follows_face_count(self):
        self.assertEqual(layout_for_face_count(0), "vertical")
        self.assertEqual(layout_for_face_count(2), "vertical")
        self.assertEqual(layout_for_face_count(3), "wide")
        self.assertEqual(layout_for_face_count(6), "wide")

    def test_missing_shot_names_the_gap(self):
        with self.assertRaises(ComposeError) as caught:
            compose_shots(four_shots()[:3], frame_color="white")
        self.assertEqual(str(caught.exception), "missing shot 2 side")

    def test_best_smile_is_first_slot_and_layout_changes(self):
        vertical = compose_shots(four_shots(face_count=2), frame_color="pink")
        self.assertEqual(vertical.layout, "vertical")
        self.assertEqual(vertical.best_shot, "S_2_front.jpg")
        self.assertGreater(vertical.image.height, vertical.image.width)
        slot = layout_spec("vertical")["slots"][0]
        pixel = vertical.image.getpixel((slot[0] + slot[2] // 2, slot[1] + slot[3] // 2))
        self.assertGreater(pixel[2], 180)
        self.assertLess(pixel[0], 80)

        wide = compose_shots(four_shots(face_count=3), frame_color="blue")
        self.assertEqual(wide.layout, "wide")
        self.assertGreater(wide.image.width, wide.image.height)

    def test_frame_color_paints_the_border(self):
        black = compose_shots(four_shots(), frame_color="black").image
        pink = compose_shots(four_shots(), frame_color="pink").image
        self.assertEqual(black.getpixel((0, 0)), (20, 20, 22))
        self.assertEqual(pink.getpixel((0, 0)), (255, 226, 234))
        self.assertNotEqual(black.getpixel((0, 0)), pink.getpixel((0, 0)))

    def test_footer_uses_the_bundled_korean_font(self):
        font = _font(32, bold=True)
        self.assertIn("NanumGothic", Path(font.path).name)

    def test_offcenter_face_moves_to_the_middle(self):
        image = Image.new("RGB", (300, 200), (0, 0, 255))
        ImageDraw.Draw(image).rectangle([240, 70, 279, 109], fill=(255, 0, 0))
        cropped = face_center_crop(image, [{"x": 240, "y": 70, "w": 40, "h": 40}], 100, 100)
        red, _green, blue = cropped.getpixel((50, 50))
        self.assertGreater(red, 200)
        self.assertLess(blue, 80)


class PipelineTests(unittest.TestCase):
    def test_http_compose_download_and_missing_photo(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = Node4Service(Store(tmp), public_base="http://127.0.0.1:8080")
            client = create_app(service).test_client()
            session = "S20261111-150000"
            order = [(1, "front", 40), (1, "side", 50), (2, "front", 96), (2, "side", 20)]
            for shot, angle, score in order:
                response = client.post("/api/photos", data={
                    "session_id": session,
                    "shot": str(shot),
                    "angle": angle,
                    "node": "node2" if angle == "front" else "node3",
                    "smile_score": str(score),
                    "face_count": "2" if angle == "front" else "",
                    "file": (io.BytesIO(image_bytes(solid((10, 20, score)))), "a.jpg"),
                }, content_type="multipart/form-data")
                self.assertEqual(response.status_code, 200, response.data)

            composed = client.post("/api/compose", json={"session_id": session, "frame_color": "white"})
            body = composed.get_json()
            self.assertEqual(body["status"], "OK")
            self.assertEqual(body["layout"], "vertical")
            self.assertEqual(body["best_shot"], f"{session}_2_front.jpg")
            self.assertEqual(body["storage"], "local")
            self.assertTrue(body["url"].startswith("http://127.0.0.1:8080/d/"))
            self.assertNotIn(session, body["url"])           # 링크에 세션 ID(촬영 시각)가 없다
            token = body["url"].rsplit("/", 1)[1]
            self.assertGreaterEqual(len(token), 16)

            page = client.get(f"/d/{token}")
            self.assertEqual(page.status_code, 200)
            self.assertIn("촬영 결과".encode(), page.data)
            self.assertEqual(page.headers["Cache-Control"], "no-store")
            self.assertEqual(page.headers["Referrer-Policy"], "no-referrer")
            self.assertEqual(client.get(f"/d/{token}/photo.jpg").status_code, 200)
            # 세션 ID로 여는 옛 주소, 틀린 토큰은 모두 막힌다
            for path in (f"/download/{session}", f"/results/{session}.jpg", f"/qr/{session}.png",
                         "/d/" + "A" * 22, "/d/" + "A" * 22 + "/photo.jpg", "/d/../etc"):
                self.assertEqual(client.get(path).status_code, 404, path)

            stored = service.store.get_session(session)
            self.assertEqual(stored["storage"], "local")
            self.assertEqual(stored["frame_color"], "white")
            self.assertEqual(len(stored["shot_scores"]), 4)

            short = "S20261111-150001"
            client.post("/api/photos", data={
                "session_id": short,
                "shot": "1",
                "angle": "front",
                "smile_score": "10",
                "face_count": "3",
                "file": (io.BytesIO(image_bytes(solid((1, 2, 3)))), "a.jpg"),
            }, content_type="multipart/form-data")
            failed = client.post("/api/compose", json={"session_id": short, "frame_color": "black"})
            self.assertEqual(failed.get_json()["status"], "ERROR")
            self.assertIn("missing shot 1 side", failed.get_json()["error"])

            bad = client.post("/api/compose", json={"session_id": session, "frame_color": "gold"})
            self.assertEqual(bad.status_code, 400)

    def test_link_expires_and_tokens_differ(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = Node4Service(Store(tmp), public_base="http://booth:5000")
            client = create_app(service).test_client()
            urls = []
            for session in ("S20261202-170000", "S20261202-170001"):
                for shot, angle in [(1, "front"), (1, "side"), (2, "front"), (2, "side")]:
                    service.add_photo(session_id=session, shot=shot, angle=angle,
                                      data=image_bytes(solid((90, 90, 90))), face_count=1)
                urls.append(service.compose(session)["url"])
            self.assertNotEqual(urls[0], urls[1])
            token = urls[0].rsplit("/", 1)[1]
            self.assertEqual(client.get(f"/d/{token}").status_code, 200)
            link = service.store.get_link(token)
            service.store.save_link(token, link["session_id"], 1)      # 1970년 = 만료
            self.assertEqual(client.get(f"/d/{token}").status_code, 404)
            self.assertEqual(client.get(f"/d/{token}/photo.jpg").status_code, 404)

    def test_cloud_upload_puts_cloud_url_in_qr(self):
        import node4.service as svc
        with tempfile.TemporaryDirectory() as tmp:
            service = Node4Service(Store(tmp), public_base="http://booth:5000")
            session = "S20261202-170002"
            for shot, angle in [(1, "front"), (1, "side"), (2, "front"), (2, "side")]:
                service.add_photo(session_id=session, shot=shot, angle=angle,
                                  data=image_bytes(solid((90, 90, 90))), face_count=1)
            keys = []
            original = svc.upload_result
            svc.upload_result = lambda path, key: (keys.append(key) or f"https://cloud/{key}", "gcs")
            try:
                body = service.compose(session)
            finally:
                svc.upload_result = original
            self.assertEqual(body["storage"], "gcs")
            self.assertEqual(body["url"], f"https://cloud/{keys[0]}")
            self.assertTrue(keys[0].startswith(f"results/{session}-"))   # 클라우드 파일 이름에도 토큰

    def test_capture_done_metadata_reaches_compose(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = Node4Service(Store(tmp))
            session = "S20261111-160000"
            order = [(1, "front"), (1, "side"), (2, "front"), (2, "side")]
            for shot, angle in order:
                service.add_photo(
                    session_id=session,
                    shot=shot,
                    angle=angle,
                    data=image_bytes(solid((80, 80, 80))),
                    face_count=3 if angle == "front" else None,
                )
            handle_message(service, CAPTURE_DONE, {
                "session_id": session,
                "shot": 2,
                "angle": "front",
                "node": "node2",
                "file": f"{session}_2_front.jpg",
                "face_count": 3,
                "smile_score": 95,
                "gaze_ok": True,
                "faces": [],
            })
            result = handle_message(service, COMPOSE_REQUEST, {
                "session_id": session,
                "frame_color": "blue",
            })
            self.assertEqual(result["status"], "OK")
            self.assertEqual(result["layout"], "wide")
            self.assertEqual(result["best_shot"], f"{session}_2_front.jpg")
            self.assertIsNone(result["error"])
            raw = json.dumps(result)
            self.assertNotIn("__", raw)

    def test_cloud_url_replaces_the_local_qr_target(self):
        with tempfile.TemporaryDirectory() as tmp:
            service = Node4Service(Store(tmp), public_base="http://127.0.0.1:8080")
            session = "S20261111-170000"
            for shot, angle in [(1, "front"), (1, "side"), (2, "front"), (2, "side")]:
                service.add_photo(
                    session_id=session,
                    shot=shot,
                    angle=angle,
                    data=image_bytes(solid((80, 80, 80))),
                    smile_score=10,
                    face_count=2,
                )
            remote = "https://storage.googleapis.com/yeop-2026-photobooth/results/x.jpg"
            with patch("node4.service.upload_result", return_value=(remote, "gcs")):
                result = service.compose(session, frame_color="white")
            self.assertEqual(result["url"], remote)
            stored = service.store.get_session(session)
            self.assertEqual(stored["storage"], "gcs")
            self.assertEqual(stored["s3_url"], remote)


if __name__ == "__main__":
    unittest.main()

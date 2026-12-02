"""카메라 노드가 보내 줄 사진 형식과 합성·다운로드 HTTP."""

from __future__ import annotations

import json
import time
from html import escape

from flask import Flask, jsonify, request, send_file

from node4.service import Node4Service


def create_app(service: Node4Service) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024

    @app.get("/health")
    def health():
        return jsonify({"node": "node4", "ok": True})

    @app.post("/api/photos")
    def upload_photo():
        """Node 2·3이 사진 파일을 보낸다.

        multipart 필드: file, session_id, shot, angle, node,
        face_count, smile_score, gaze_ok, faces(JSON 배열), filename
        """
        try:
            uploaded = request.files.get("file")
            if uploaded is None:
                raise ValueError("file 필드가 없습니다.")
            data = uploaded.read()
            if not data:
                raise ValueError("빈 파일입니다.")
            faces = _faces(request.form.get("faces"))
            saved = service.add_photo(
                session_id=request.form.get("session_id", ""),
                shot=int(request.form.get("shot", "0")),
                angle=request.form.get("angle", ""),
                data=data,
                node=request.form.get("node") or None,
                filename=request.form.get("filename") or None,
                face_count=_optional_int(request.form.get("face_count")),
                smile_score=_optional_float(request.form.get("smile_score")),
                gaze_ok=_optional_bool(request.form.get("gaze_ok")),
                faces=faces,
            )
        except (ValueError, json.JSONDecodeError) as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        return jsonify({
            "ok": True,
            "session_id": saved["session_id"],
            "shot": saved["shot"],
            "angle": saved["angle"],
            "file": saved["filename"],
        })

    @app.post("/api/compose")
    def compose():
        """합성 요청. MQTT booth/compose/request와 같은 역할의 PC용 입구."""
        body = request.get_json(silent=True) or {}
        try:
            payload = service.compose(
                session_id=str(body.get("session_id", "")),
                frame_color=str(body.get("frame_color") or "white"),
            )
        except ValueError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400
        return jsonify(payload)

    # 결과는 QR 토큰으로만 연다. 세션 ID(촬영 시각)로 여는 주소는 두지 않는다.
    @app.get("/d/<token>")
    def download_page(token: str):
        session = service.session_for_token(token)
        if session is None:
            return _page("링크를 열 수 없습니다", "<p>주소가 틀렸거나 기간(24시간)이 지났습니다.</p>"), 404
        layout = "세로 4컷" if session.get("layout") == "vertical" else "2×2 와이드"
        hours = max(1, round((session["expires_at"] - time.time()) / 3600))
        body = f"""
        <p class="meta">{layout} · {escape(str(session.get("frame_color")))}</p>
        <img class="photo" src="/d/{token}/photo.jpg" alt="네컷 결과">
        <a class="btn" href="/d/{token}/photo.jpg" download="photobooth.jpg">이미지 저장</a>
        <p class="note">부스 파이에 임시 저장된 사진입니다. 약 {hours}시간 뒤 링크가 사라지니 지금 저장해 주세요.</p>
        """
        return _page("촬영 결과", body)

    @app.get("/d/<token>/photo.jpg")
    def result_file(token: str):
        session = service.session_for_token(token)
        path = service.result_path(session["session_id"]) if session else None
        if path is None:
            return jsonify({"ok": False, "error": "결과 이미지가 없습니다."}), 404
        return send_file(path, mimetype="image/jpeg")

    @app.after_request
    def private_headers(response):
        # 사진 링크가 캐시·검색·다른 사이트 Referer로 새지 않게
        if request.path.startswith("/d/"):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
            response.headers["X-Robots-Tag"] = "noindex, nofollow"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    return app


def _page(title: str, body: str) -> str:
    return f"""<!doctype html>
<html lang="ko">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>
    body {{ margin: 0; background: #f4f1ee; color: #1d1d1f;
           font-family: "Malgun Gothic", sans-serif; }}
    main {{ max-width: 460px; margin: 28px auto 48px; padding: 0 16px; }}
    h1 {{ font-size: 28px; margin: 0 0 8px; }}
    .meta {{ color: #666; margin: 0 0 16px; }}
    .photo {{ width: 100%; border-radius: 16px; background: white; }}
    .btn {{ display: block; margin-top: 16px; background: #161616; color: white;
           text-align: center; text-decoration: none; padding: 14px 16px;
           border-radius: 12px; }}
    .note {{ color: #666; font-size: 14px; margin-top: 14px; }}
  </style>
</head>
<body>
  <main>
    <h1>{title}</h1>
    {body}
  </main>
</body>
</html>"""


def _faces(raw: str | None):
    if not raw:
        return None
    parsed = json.loads(raw)
    if not isinstance(parsed, list):
        raise ValueError("faces는 JSON 배열이어야 합니다.")
    return parsed


def _optional_int(value: str | None):
    if value is None or value == "":
        return None
    return int(value)


def _optional_float(value: str | None):
    if value is None or value == "":
        return None
    return float(value)


def _optional_bool(value: str | None):
    if value is None or value == "":
        return None
    return value.lower() in {"1", "true", "yes"}

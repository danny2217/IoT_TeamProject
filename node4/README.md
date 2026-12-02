# Node 4 — 네컷 합성 · 저장 · QR

유현종 담당(RPi 4) 코드다. 라즈베리파이와 카메라 없이 PC에서 제안서 6.5와 MQTT 규약 v1을 검증한다.

## 오늘 PC에서 확인한 것

- `face_count` 2 이하면 세로 4컷, 3 이상이면 2×2 와이드
- 프레임 색 `white` `pink` `blue` `black`
- `smile_score`가 가장 높은 컷을 첫 칸에 두고 Best Smile 뱃지
- 얼굴 좌표가 칸 중앙에 오도록 크롭. 좌표가 없으면 OpenCV Haar, 그것도 없으면 가운데 크롭
- 사진이 하나라도 없으면 합성하지 않고 `missing shot 2 side` 형식의 오류
- 세션 DB(SQLite), 결과 JPEG, 다운로드 페이지, QR
- `GCS_BUCKET`이 있으면 Google Cloud Storage에 올리고, 없거나 실패하면 로컬 파일을 쓴다. `AWS_S3_BUCKET`은 GCS를 안 쓸 때만 본다

브로커는 규약대로 Node 1이다. AWS는 결과 저장과 다운로드용이다.

## 실행

프로젝트 폴더에서:

```powershell
pip install -r requirements.txt
python -m unittest discover -s tests
python -m node4 demo
python -m node4 serve
```

`demo` 결과는 `samples/output/`에 생긴다.

- `vertical_face2_pink.jpg` — 2명, 세로, 분홍 프레임
- `wide_face3_blue.jpg` — 3명, 2×2, 파란 프레임
- `slide12_samples.png` — 발표 12번 슬라이드에 넣을 한 장

서버를 띄운 뒤 합성만 따로 호출할 때:

```powershell
python -m node4 serve --mqtt
```

`--mqtt`는 `BOOTH_BROKER`(기본 `pb-node1.local`)에 연결한다. 브로커가 없으면 HTTP만 계속된다.

## 성환님 사진 업로드

`POST /api/photos` multipart.

| 필드 | 값 |
| --- | --- |
| file | JPEG |
| session_id | `S20261111-142501` |
| shot | `1` 또는 `2` |
| angle | `front`(Node 2) 또는 `side`(Node 3) |
| node | `node2` / `node3` |
| face_count | 정면만 |
| smile_score | 0~100, 없으면 Node 4가 추정 |
| gaze_ok | true/false |
| faces | `[{"x":412,"y":180,"w":160,"h":160}]` |
| filename | 생략하면 `{session}_{shot}_{angle}.jpg` |

파일 전송이 끝난 뒤 기존처럼 `booth/capture/done`을 보낸다. Node 1이 `booth/compose/request`로 `frame_color`를 보내면 Node 4가 `booth/compose/result`로 다운로드 URL을 돌려준다.

로컬에서 MQTT 없이 합성을 시키려면 `POST /api/compose`

```json
{"session_id": "S20261111-142501", "frame_color": "pink"}
```

결과 페이지는 `GET /d/{token}`, 이미지는 `GET /d/{token}/photo.jpg`. token은 합성할 때마다 새로 만드는 무작위 값(24자)이고 `BOOTH_LINK_TTL_H`시간(기본 24) 뒤 만료된다. 세션 ID(촬영 시각)로 여는 주소는 없다. GCS에 올라가면 QR은 `results/{session_id}-{token}.jpg` 공개 주소, 실패하면 위 파이 주소이고 응답에 `storage: "local"`이 붙어 키오스크·LCD가 '부스 와이파이에서만 열림'을 안내한다.

## 클라우드 저장 (GCS)

프로젝트 루트 `.env`를 `python -m node4`가 읽는다. 예시:

```
GCS_BUCKET=yeop-2026-photobooth
GOOGLE_APPLICATION_CREDENTIALS=secrets/photobooth-uploader.json
```

업로드가 되면 QR과 MQTT `url`은 `https://storage.googleapis.com/yeop-2026-photobooth/results/{세션}.jpg`가 된다. 같은 핫스팟이 아니어도 열린다. 버킷 목록은 공개하지 않고, 주소를 아는 사람만 그 파일을 볼 수 있다. 업로드가 실패하면 예전처럼 파이 주소 QR을 쓴다.

키 파일은 git에 올리지 않는다. `.gitignore`의 `secrets*`와 `.env`가 막는다. 이 폴더는 OneDrive 안에 있으니 키 파일이 클라우드로 동기화될 수 있다.

AWS를 쓸 때만 `AWS_S3_BUCKET`과 `AWS_REGION`을 넣고 `boto3`를 설치한다. `GCS_BUCKET`이 있으면 AWS는 호출하지 않는다.

스키마는 `node4/schema.sql`. 로컬은 SQLite(`data/booth.db` 또는 demo의 `booth_data`)이고, RDS로 옮길 때는 같은 컬럼의 `node4/schema_rds.sql`을 쓴다. 결과 객체 키는 `results/{session_id}.jpg`다. `s3_url` 컬럼에는 GCS 주소도 넣는다.

얼굴 좌표가 없고 OpenCV 5라 Haar Cascade가 없으면 `node4/models/face_detection_yunet_2023mar.onnx`를 쓴다. 모델은 [OpenCV Zoo YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet)에서 받았다.

## 실기에서 이어서 할 일

1. Node 4(RPi 3B)에서 `python -m node4 serve --host 0.0.0.0 --mqtt`를 실행한다. `common/booth_mqtt.py`는 막심님 브랜치의 파일을 그대로 둔다.
2. 성환님 Node 2는 `POST /api/photos`로 보낸다. 예시 주소가 5000번이면 `python -m node4 serve --host 0.0.0.0 --port 5000 --mqtt`로 맞춘 뒤, 실제 사진 4장으로 한 세션을 돌린다.
3. 파이로 이 저장소를 복사한 뒤 `secrets/photobooth-uploader.json`도 같이 두고, `.env`의 `GOOGLE_APPLICATION_CREDENTIALS`가 그 파일을 가리키게 한다. `pip install google-cloud-storage` 후 합성 한 장이 `https://storage.googleapis.com/yeop-2026-photobooth/results/` 아래에서 열리면 된다.

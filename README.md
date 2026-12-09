# 다각도 스마트 포토부스 (IoT 프로젝트 · 01분반 · 2조)

손 제스처로 조작하는 IoT 네컷 포토부스입니다. 정면·측면 두 카메라가 같은 순간에 찍은 사진을 라즈베리 파이 4대가 나누어 처리하고, 노드끼리는 MQTT로 협력합니다. 완성된 네컷은 키오스크의 QR로 휴대폰에 받을 수 있습니다.

- 저장소: https://github.com/danny2217/IoT_TeamProject (공개)
- 기본 브랜치: `main` (최종 데모 코드)
- 설치·실행 방법은 함께 제출한 **사용 설명서**를, 설계와 실험 결과는 **최종 보고서**를 봅니다.

## 1. 팀원과 커미터 정보

커밋 기록에 남은 이름과 GitHub 계정을 팀원별로 정리했습니다. 한 사람이 여러 컴퓨터에서 커밋해 이름이 둘 이상인 경우가 있습니다.

| 팀원 | 학번 | GitHub 계정 | 커밋에 표시되는 이름 | 담당 |
|---|---|---|---|---|
| 아르히뽀브막심 | 20221680 | [maxark02](https://github.com/maxark02) | maxark02 | Node 1: 세션 상태 머신, 아두이노 시리얼, 키오스크 화면, MQTT 브로커·통신 규약 |
| 장성환 | 20241962 | [danny2217](https://github.com/danny2217) | dann2217, Jang SeongHwan | Node 2·3: 비전(제스처·얼굴·미소·시선), 동시 촬영, HC-SR04·하드웨어 회로, Pi 배포 스크립트 |
| 유현종 | 20241601 | [chanchen44](https://github.com/chanchen44) | Ryu | Node 4: 네컷 합성, GCP(GCS) 업로드, QR 다운로드 링크 |

## 2. 시스템 구성

| 노드 | 호스트 이름 | 장비 | 역할 |
|---|---|---|---|
| Node 1 (제어) | `pb-node1` | Raspberry Pi 400(키보드 일체형) + Arduino Uno(USB) + 모니터 | MQTT 브로커, 세션 상태 관리, 키오스크 웹 UI(포트 8000), 아두이노 LCD·LED·부저·버튼 |
| Node 2 (정면) | `raspi` | Raspberry Pi 400(키보드 일체형) + USB 웹캠(C922) + HC-SR04 | 제스처·인원수·시선·미소 인식, 정면 촬영, 미리보기(포트 8080), 근접 감지 |
| Node 3 (측면) | `raspi2` | Raspberry Pi 3B + 카메라 모듈 + 5인치 LCD | 측면 동시 촬영, LCD 상태 표시 |
| Node 4 (합성) | `raspberrypi` | Raspberry Pi 400(키보드 일체형) | 네컷 합성, 결과 페이지·QR(포트 5000), GCS 업로드와 로컬 대체 저장 |

라즈베리 파이 4대는 같은 와이파이(휴대폰 핫스팟)에 접속하고, 아두이노는 Node 1에 USB로 연결합니다. 제어 메시지는 Node 1의 MQTT 브로커를 거치고, 사진 파일만 HTTP(`POST /api/photos`)로 Node 4에 올라갑니다. 토픽과 메시지 형식은 [`docs/MQTT_PROTOCOL.md`](docs/MQTT_PROTOCOL.md)에 있습니다.

## 3. 저장소 구조

```
IoT_TeamProject/
├── node1_main/                 Node 1 (막심)
│   ├── session_machine.py      세션 상태 머신 (MQTT·시리얼과 분리된 순수 로직)
│   ├── session_manager.py      MQTT·아두이노 시리얼 → 상태 머신 실행, 노드 끊김 감지·재시도
│   ├── kiosk.py, kiosk.html    키오스크 웹 화면 (SSE 실시간 갱신, QR, 처음 화면 버튼)
│   ├── mqtt_monitor.py         전체 토픽 모니터
│   └── serial_test.py          아두이노 시리얼 점검
├── vision/                     Node 2·3 (장성환)
│   ├── node2.py                정면 카메라: 제스처·인원수·시선·미소, 미리보기 웹(webview.py)
│   ├── node3.py                측면 카메라: 동시 촬영, LCD 표시
│   ├── camera.py               USB 웹캠·Pi 카메라 공통 처리
│   ├── hands.py, gestures.py, leader.py      손 인식, 제스처 판정, 대표자 손
│   ├── faces.py, facemesh.py, smile.py, gaze.py, occlusion.py   얼굴·미소·시선·가림 판정
│   ├── clockcheck.py, synctest.py            노드 간 시계 차·촬영 시차 측정
│   └── README.md
├── node3_sensor/proximity.py   HC-SR04 근접 센서 → WAKE_UP/LEAVE (Node 2 raspi에서 실행)
├── node4/                      Node 4 (유현종)
│   ├── server.py, service.py   사진 업로드 API, 결과 페이지, QR 토큰 링크
│   ├── composer.py, faces.py   세로 4컷·2×2 합성, Best Smile 배치
│   ├── storage.py              GCS 업로드 / 로컬 대체 저장
│   ├── mqtt_node.py            compose/request → compose/result
│   ├── schema.sql, schema_rds.sql   세션 DB (SQLite / MySQL)
│   ├── demo.py, samples.py     장비 없이 합성 결과를 만드는 데모
│   ├── fonts/, models/         나눔고딕, YuNet 얼굴 검출 모델
│   └── README.md
├── arduino/
│   ├── booth_hw/booth_hw.ino   부스 스케치: 16×2 I2C LCD, LED 3색, 부저, 시작 버튼
│   └── parts_test/parts_test.ino   부품 점검 스케치
├── common/booth_mqtt.py        모든 노드가 쓰는 MQTT 연결·토픽 상수·메시지 형식
├── deploy/                     Pi별 시작 스크립트
│   ├── node1/node1_up.sh       Node 1: 세션 관리 + 키오스크 (raspi/kiosk6.py를 홈 폴더에 두고 사용)
│   ├── raspi/booth_up_4pi.sh   Node 2: 정면 카메라 + 근접 센서 (최종 데모 4대 구성)
│   ├── raspi/kiosk6.py         IPv4·IPv6 양쪽에서 열리는 키오스크 서버
│   ├── raspi/booth_up.sh, run_node2.sh   이전 2대 데모용 (raspi가 Node 1·2·4 겸용)
│   ├── raspi2/start-node3.sh   Node 3: 측면 카메라 + LCD
│   └── raspberrypi/start-node4.sh   Node 4: 합성 + GCS
├── mosquitto/photobooth.conf   Node 1 MQTT 브로커 설정
├── docs/
│   ├── MQTT_PROTOCOL.md        노드 간 통신 규약 (v1.3)
│   ├── wiring.html             아두이노·HC-SR04 배선표
│   └── WEEK14_RU.md            14주차 Node 1 작업 기록
├── tools/                      fake_nodes.py(가상 노드), start_broker.sh, setup_chrony.sh, camera_preview.py
├── tests/                      단위 테스트 (세션 상태 머신, Node 4, 비전 모듈)
├── samples/output/             주차별 발표·보고 자료와 합성 결과 예시
├── test_cam.py, test_mediapipe.py, test_mqtt.py   초기 장비 점검 스크립트
├── requirements.txt            공통 Python 패키지
└── .env.example                Node 4 GCS 설정 예시 (실제 .env·키는 올리지 않음)
```

## 4. 빠른 실행

모든 Pi를 같은 핫스팟에 연결한 뒤 각 Pi에서 시작 스크립트를 실행합니다. 스크립트의 사용자 폴더(`H=`)와 코드 경로는 자기 환경에 맞게 바꿉니다.

```bash
bash deploy/node1/node1_up.sh           # Node 1 (pb-node1)
bash deploy/raspi/booth_up_4pi.sh       # Node 2 (raspi)
bash deploy/raspi2/start-node3.sh       # Node 3 (raspi2)
bash deploy/raspberrypi/start-node4.sh  # Node 4 (raspberrypi)
```

| 화면 | 주소 |
|---|---|
| 키오스크 | http://pb-node1.local:8000 |
| 정면 카메라 미리보기 | http://raspi.local:8080 |
| Node 4 상태 | http://raspberrypi.local:5000/health |

장비 없이 상태 머신만 검사하려면 다음을 실행합니다.

```bash
python -m unittest tests.test_session_machine
```

## 5. 협업 방식

- 각자 기능 브랜치에서 작업한 뒤 `main`에 합쳤습니다. 예: `feature/node4-compose`(유현종, PR #1·#3·#4), `vision_part`(장성환, PR #2), `feature/mqtt-arduino-sensor`(막심).
- 14~15주차 데모 준비 수정은 작은 브랜치로 나눠 합쳤습니다: `vision_final`(시선 셔터·부팅 안정화), `arduino-no-matrix`·`arduino-i2c-timeout`·`arduino-lcd-autoaddr`(아두이노), `raspi-arduino-proximity`(근접 센서), `qr-link-security`(QR 토큰 링크).
- 노드 사이 약속은 `docs/MQTT_PROTOCOL.md`로 먼저 정하고, 통신 코드는 `common/booth_mqtt.py` 하나를 함께 썼습니다.
- 주차별 진행은 커밋 메시지 앞머리(week10~week14)로 구분했습니다.
- GCS 서비스 계정 키와 `.env`는 `.gitignore`로 저장소에서 제외했습니다.

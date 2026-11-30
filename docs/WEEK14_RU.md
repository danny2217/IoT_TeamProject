# Неделя 14 — Node 1: потеря узлов, повторы, общий часовой эталон

План недели в предложении (8장, 14주차, 아르히뽀브막심): **시선 경고 화면·LED 피드백, 셔터 게이팅(타임아웃 포함), 노드 끊김 감지·재시도**. Плюс из «다음 단계» 13-й недели: **Node 1 기준 시계** и **main 합치기**.

| Пункт плана | Статус |
| --- | --- |
| 시선 경고 화면·LED 피드백 | сделано раньше (нед. 11–12): экран «렌즈를 보세요», `GAZE:WARN` → мигает красный LED |
| 셔터 게이팅(타임아웃 포함) | сделано раньше: съёмка ждёт взгляда в объектив до 5 с, потом снимает всё равно |
| 노드 끊김 감지·재시도 | **сделано на этой неделе** (ниже) |
| Node 1 기준 시계 | **скрипт готов**, нужно запустить на 4 платах |
| main 합치기 | инструкция ниже, делается на GitHub |

## Что добавилось

| Файл | Что изменилось |
| --- | --- |
| `node1_main/session_machine.py` | Node 1 следит за `booth/status/node2..4`. Если нужный узел `offline`: сессия не начинается (ERROR `node3 offline`), а во время съёмки или сборки — ERROR сразу, без 10–30 с ожидания. Кадр без фото переснимается 1 раз, сборка (Node 4) запрашивается повторно 1 раз через 2 с |
| `node1_main/session_manager.py` | подписка на `booth/status/+`, лог `<- node3 OFFLINE`; флаги `--no-node-check`, `--compose-node`; защита от второго запуска (с 13-й недели) |
| `node1_main/kiosk.html` | понятные тексты ошибок: «측면 카메라(Node 3) 연결이 끊겼어요» и т.д. |
| `tools/fake_nodes.py` | новые проверки: `--fail-compose 1`, `--lose node3`; фейковые узлы сообщают статус online и при выходе возвращают прежний статус настоящих узлов |
| `tools/setup_chrony.sh` | Node 1 — эталон времени для всех плат (`server` / `client` / `check`) |
| `tools/start_broker.sh` | брокер + проверка + монитор одной командой (раньше был только вставкой в терминал) |
| `tools/camera_preview.py` | картинка с камеры в браузере |
| `node3_sensor/proximity.py` | статус под именем `sensor3`, чтобы остановка датчика не «выключала» камеру node3 |
| `docs/MQTT_PROTOCOL.md` | v1.3: правила offline, повторы, ошибка `nodeX offline` |
| `docs/wiring.html` | схема подключения Arduino и HC-SR04 |
| `tests/test_session_machine.py` | +12 тестов, всего 30 |

Проверено на брокере с симулятором (11/30):

```
--drop node3       13:31:59 capture shot 1 → 13:32:09 LCD:Once more! → capture shot 1 → 13:32:20 ERROR no photo node3
--fail-compose 1   13:32:57 compose ERROR → LCD:Almost there → 13:32:59 compose → 13:33:00 DONE
--lose node3       13:33:25 node3 OFFLINE → сразу ERROR node3 offline
node3 offline до старта → PALM → ERROR node3 offline, сессия не начинается
```

## Залить в GitHub

Распакуйте `week14-node-check.zip` на рабочий стол:

```bash
cd ~/IoT_TeamProject
git checkout feature/mqtt-arduino-sensor && git pull
rsync -av --exclude='.DS_Store' --exclude='README.md' ~/Desktop/week14-node-check/ ./
python3 -m unittest discover -s tests -p "test_session_*.py"   # Ran 30 tests ... OK
git add .
git commit -m "week14: node offline check, re-shoot and compose retry, chrony reference clock"
git push
```

На RPi 400: `git pull` в той же ветке.

## Проверка на Pi (без других узлов)

```bash
python node1_main/session_manager.py --host localhost               # окно 1
python tools/fake_nodes.py --host localhost --wake --auto --once --drop node3      # переснимет 1 раз, потом ошибка
python tools/fake_nodes.py --host localhost --wake --auto --once --fail-compose 1  # сборка со 2-й попытки, QR
python tools/fake_nodes.py --host localhost --wake --auto --once --lose node3      # мгновенная ошибка
```

Между запусками ждите ~20 с (экран QR/ошибки держится). `fake_nodes` не запускайте, когда работают настоящие Node 2–4.

Если на демо узел не отправляет статус как надо и сессии блокируются — запуск без проверки: `--no-node-check`.

## Node 1 — эталон времени (замечание профессора №2)

```bash
# RPi 400 (Node 1)
bash tools/setup_chrony.sh server          # покажет адрес Node 1
# Node 2, 3, 4 (каждая плата)
bash tools/setup_chrony.sh client 172.20.10.9      # адрес Node 1 из вывода выше
# проверка на любой плате
bash tools/setup_chrony.sh check           # строка ^* = синхронизировано, System time = отклонение
sudo chronyc clients                       # на Node 1: список плат, которые берут время у неё
```

Повторить замер 성환 уже относительно Node 1 (на той плате, где лежит его код `vision`):

```bash
python -m vision.clockcheck ping --count 40
python -m vision.synctest --count 20
```

Цель из плана теста: расхождение часов ≤ 10 мс, разница кадров в среднем ≤ 20 мс. Прошлый результат (эталон — Node 2): +8 мс и 13,6 мс.

Важно: хотспот должен раздавать IPv4 (на iPhone «호환성 최대화» включено). В сети только с IPv6 платы не найдут друг друга по `172.20.10.x`.

## main 합치기

1. GitHub → репозиторий → **Pull requests → New pull request**: base `main` ← compare `feature/mqtt-arduino-sensor`.
2. Если GitHub пишет «Can't automatically merge» — конфликт; чаще всего в `README.md` или `requirements.txt`. Решить в веб-редакторе (оставить обе части), **Mark as resolved**.
3. Попросить 성환 и 현종 посмотреть, **Merge**. Затем то же для их веток.
4. На всех платах: `git checkout main && git pull`.

## Сообщение команде (KO)

> 14주차 Node 1 작업 올렸습니다 (`feature/mqtt-arduino-sensor`).
> 1) Node 1이 `booth/status/node2~4`를 봅니다. 마지막 상태가 offline인 노드가 있으면 세션을 시작하지 않고 "Node 3 연결 끊김" 오류를 띄웁니다. 각 노드는 지금처럼 `common.booth_mqtt.connect()`로 접속하면 online/offline이 자동으로 나갑니다.
> 2) 사진이 안 오면 **같은 shot 번호로 촬영 명령이 한 번 더** 옵니다. 카메라 노드는 같은 파일 이름으로 덮어쓰면 됩니다. Node 4 합성이 ERROR/30초 무응답이면 2초 뒤 **compose/request가 한 번 더** 옵니다.
> 3) HC-SR04 프로그램은 이제 `sensor3` 이름으로 접속합니다 (node3 카메라와 client id가 겹치지 않게).
> 4) Node 1 기준 시계: Node 1에서 `bash tools/setup_chrony.sh server`, 나머지에서 `bash tools/setup_chrony.sh client <N1 IP>`. 그다음 성환님 clockcheck·synctest로 다시 측정 부탁드려요.

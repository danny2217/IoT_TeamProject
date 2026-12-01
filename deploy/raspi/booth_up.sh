#!/bin/bash
# 2대 데모(raspi = Node 1·2·4 겸용) 부팅 스크립트. crontab: @reboot ~/booth_up.sh > ~/booth-logs/boot.log 2>&1
# node1_main/·node3_sensor/ 는 main 그대로, kiosk6.py·run_node2.sh는 홈(~)에 둔다.
# 아두이노(LED·부저·버튼·LCD)는 raspi USB에, 근접 센서 HC-SR04는 raspi GPIO(2·6·16·18번 핀)에 연결한다.
# raspi2는 5인치 화면이 GPIO를 덮어서 근접 센서를 못 꽂음 → Node 3은 카메라만.
# raspi: MQTT(1883)가 뜰 때까지 기다린 뒤 포토부스 프로그램을 켠다. 이미 켜진 건 건너뜀.
# 진행 화면(8000)·Node 4(5000)는 IPv4+IPv6 둘 다 받게 켠다 (맥북 접속용).
for i in $(seq 1 60); do ss -ltn | grep -q ":1883 " && break; sleep 2; done
cd /home/danny2217/IoT_TeamProject || exit 1
mkdir -p /home/danny2217/booth-logs
PY=/home/danny2217/IoT_TeamProject/.venv312/bin/python
L=/home/danny2217/booth-logs
start() { setsid nohup "$@" < /dev/null >> "$LOG" 2>&1 & }
pkill -f "m node4 serve --host 0.0.0.0"
pkill -f "^$PY /home/danny2217/IoT_TeamProject/node1_main/kiosk.py"
sleep 1
pgrep -f "m node4 serve --host ::" > /dev/null || { LOG=$L/node4.log;   start $PY -u -m node4 serve --host :: --port 5000 --mqtt --broker 127.0.0.1 --public-base http://raspi.local:5000; }
pgrep -f "session_manager.py"      > /dev/null || { LOG=$L/session.log; start $PY -u node1_main/session_manager.py --host 127.0.0.1; }
pgrep -f "kiosk6.py"               > /dev/null || { LOG=$L/kiosk.log;   start $PY -u /home/danny2217/kiosk6.py --host 127.0.0.1 --port 8000; }
pgrep -f "run_node2.sh"            > /dev/null || { LOG=$L/node2.log;   start /home/danny2217/run_node2.sh; }
# 근접 센서: 죽으면(센서 미연결·GPIO 오류) 10초 뒤 다시 켠다. 아두이노는 session_manager가 꽂힐 때까지 기다림.
pgrep -f "node3_sensor/proximity.py" > /dev/null || { LOG=$L/proximity.log; start bash -c "while true; do $PY -u node3_sensor/proximity.py --host 127.0.0.1; echo '[proximity] 종료 → 10초 뒤 다시 켬'; sleep 10; done"; }

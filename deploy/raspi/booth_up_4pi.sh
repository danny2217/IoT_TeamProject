#!/bin/bash
# raspi = Node 2 (Pi 4대 구성): 정면 카메라 + 근접 센서 + (현종 님 Pi 오기 전까지) 임시 Node 4.
# 세션 관리·진행 화면·브로커는 Node 1(pb-node1.local)이 맡는다. 2대 구성으로 돌아가려면 ~/booth_up.sh.
B=pb-node1.local
H=/home/danny2217
cd $H/IoT_TeamProject || exit 1
mkdir -p $H/booth-logs
PY=$H/IoT_TeamProject/.venv312/bin/python
L=$H/booth-logs
start() { setsid nohup "$@" < /dev/null >> "$LOG" 2>&1 & }
# 2대 구성 때 켜진 것 끄기
pkill -f "node1_main/session_manager.py"
pkill -f "kiosk6.py"
pkill -f "run_node2"
pkill -f "m vision.node2"
pkill -f "m node4 serve"
pkill -f "node3_sensor/proximity.py"
sleep 2
LOG=$L/node4.log;     start $PY -u -m node4 serve --host :: --port 5000 --mqtt --broker $B --public-base http://raspi.local:5000
LOG=$L/node2.log;     start bash -c "while true; do for i in \$(seq 1 30); do [ -e /dev/video0 ] && break; sleep 1; done; $PY -u -m vision.node2 --host $B --camera 0 --node4 http://127.0.0.1:5000 --web 8080; echo '[run_node2] 종료 → 5초 뒤 다시 켬'; sleep 5; done"
LOG=$L/proximity.log; start bash -c "while true; do $PY -u node3_sensor/proximity.py --host $B; echo '[proximity] 종료 → 10초 뒤 다시 켬'; sleep 10; done"

#!/bin/bash
# Node 1 (Pi 4대 구성): 세션 관리(아두이노 사용) + 진행 화면. 이미 켜진 건 다시 켬.
H=/home/mrxlebka
mkdir -p $H/booth-logs
for i in $(seq 1 60); do ss -ltn | grep -q ":1883 " && break; sleep 2; done
cd $H/booth_final || exit 1
pkill -f "node1_main/session_manager.py"
pkill -f "kiosk6.py"
sleep 1
setsid nohup $H/pb-venv/bin/python -u node1_main/session_manager.py --host 127.0.0.1 >> $H/booth-logs/session.log 2>&1 < /dev/null &
setsid nohup $H/pb-venv/bin/python -u $H/kiosk6.py --host 127.0.0.1 --port 8000 >> $H/booth-logs/kiosk.log 2>&1 < /dev/null &

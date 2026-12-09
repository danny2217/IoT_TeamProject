#!/bin/bash
# raspberrypi (현종 님 Pi) = Node 4: 합성 + GCS 업로드 + QR 링크. crontab @reboot 로 실행.
# GCS 키는 ~/IoT_TeamProject/.env 와 secrets/ (git에 올리지 않음).
H=/home/ryu
B=pb-node1.local
cd $H/IoT_TeamProject || exit 1
mkdir -p $H/booth-logs
pkill -f "m node4 serv[e]"
pkill -f "node4 loo[p]"
sleep 2
for i in $(seq 1 30); do getent hosts $B > /dev/null && break; sleep 2; done
setsid nohup bash -c "while true; do $H/IoT_TeamProject/.venv/bin/python -u -m node4 serve --host :: --port 5000 --mqtt --broker $B --public-base http://raspberrypi.local:5000; echo '[node4 loop] 종료 → 5초 뒤 다시 켬'; sleep 5; done" >> $H/booth-logs/node4.log 2>&1 < /dev/null &

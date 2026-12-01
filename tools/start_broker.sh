#!/usr/bin/env bash
# Step 2 of the integration test (Node 1): broker + monitor in one command.
#   bash tools/start_broker.sh
# 1) installs mosquitto/photobooth.conf and restarts the broker
# 2) checks that port 1883 is open for the other nodes (not only localhost)
# 3) local publish/subscribe round trip
# 4) prints this Pi's IP (= N1) and the laptop check command
# 5) starts the MQTT monitor (keep this window open)
set -u
cd "$(dirname "$0")/.." || exit 1

ok()   { printf '\033[32m[OK]\033[0m %s\n' "$1"; }
fail() { printf '\033[31m[FAIL]\033[0m %s\n' "$1"; exit 1; }

command -v mosquitto >/dev/null || fail "mosquitto not installed: sudo apt install -y mosquitto mosquitto-clients"
command -v mosquitto_pub >/dev/null || fail "mosquitto-clients not installed: sudo apt install -y mosquitto-clients"

sudo cp mosquitto/photobooth.conf /etc/mosquitto/conf.d/photobooth.conf || fail "could not copy config"
sudo systemctl enable mosquitto >/dev/null 2>&1
sudo systemctl restart mosquitto || fail "restart failed: sudo journalctl -u mosquitto -n 20"
sleep 1
systemctl is-active --quiet mosquitto || fail "broker not running: sudo journalctl -u mosquitto -n 20"
ok "broker running"

if ss -ltn 2>/dev/null | grep -qE '(0\.0\.0\.0|\*|\[::\]):1883'; then
  ok "port 1883 open for other nodes"
else
  fail "broker listens on localhost only: check /etc/mosquitto/conf.d/photobooth.conf"
fi

MSG="selftest-$$"
RECV=$(timeout 3 mosquitto_sub -h localhost -t booth/selftest -C 1 2>/dev/null & sleep 0.5; \
       mosquitto_pub -h localhost -t booth/selftest -m "$MSG"; wait)
[ "$RECV" = "$MSG" ] && ok "publish/subscribe works" || fail "local publish/subscribe failed"

IP=$(hostname -I | awk '{print $1}')
echo
echo "  N1 = ${IP:-?}   <- write this in the table (step 1)"
echo "  laptop check:  nc -vz ${IP:-<N1>} 1883"
echo "  Node 2 (Seonghwan): sudo systemctl stop mosquitto"
echo

if [ -f "$HOME/pb-venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "$HOME/pb-venv/bin/activate"
fi
ok "starting monitor (keep this window open, Ctrl+C to stop)"
exec python3 node1_main/mqtt_monitor.py --host localhost

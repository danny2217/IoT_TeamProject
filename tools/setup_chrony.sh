#!/usr/bin/env bash
# Make Node 1 (RPi 400) the reference clock of the booth and point Nodes 2-4 at it.
#
#   On Node 1:            bash tools/setup_chrony.sh server
#   On Node 2, 3, 4:      bash tools/setup_chrony.sh client <Node 1 address>
#                         (IP such as 172.20.10.9, or pb-node1.local)
#   Check on any node:    bash tools/setup_chrony.sh check
#
# Why: on the hotspot every Pi synced to internet NTP on its own and the clocks
# drifted apart by up to 180 ms (jitter 258 ms). With one reference clock in the
# booth all nodes follow the same time, even with no internet at all.
set -u
MODE=${1:-}
CONF=/etc/chrony/conf.d/photobooth.conf

ok()   { printf '\033[32m[OK]\033[0m %s\n' "$1"; }
fail() { printf '\033[31m[FAIL]\033[0m %s\n' "$1"; exit 1; }

install_chrony() {
  if ! command -v chronyd >/dev/null; then
    sudo apt-get install -y chrony || fail "apt install chrony failed (internet needed once)"
  fi
  # chrony replaces systemd-timesyncd; both at once fight over the clock
  sudo systemctl disable --now systemd-timesyncd >/dev/null 2>&1 || true
  sudo mkdir -p /etc/chrony/conf.d
  grep -q '^confdir /etc/chrony/conf.d' /etc/chrony/chrony.conf \
    || echo 'confdir /etc/chrony/conf.d' | sudo tee -a /etc/chrony/chrony.conf >/dev/null
}

case "$MODE" in
  server)
    install_chrony
    sudo tee "$CONF" >/dev/null <<'EOF'
# Photo booth: Node 1 is the reference clock for Nodes 2-4.
# Internet NTP (pool lines in chrony.conf) is still used when available;
# without internet Node 1 serves its own clock (stratum 8) so the booth stays in sync.
local stratum 8
allow all
EOF
    sudo systemctl restart chrony || fail "chrony restart failed: journalctl -u chrony -n 20"
    sleep 2
    ok "Node 1 now serves time on UDP 123"
    echo "  Node 1 address for the clients:"
    hostname -I | tr ' ' '\n' | grep -v '^$' | sed 's/^/    /'
    echo "    $(hostname).local"
    echo "  Later, see who syncs to Node 1:  sudo chronyc clients"
    ;;
  client)
    SERVER=${2:-}
    [ -n "$SERVER" ] || fail "usage: bash tools/setup_chrony.sh client <Node 1 IP or pb-node1.local>"
    install_chrony
    # Only Node 1: internet pools would pull each node to a slightly different time.
    sudo sed -i.bak -E 's/^(pool|server) /# booth: \1 /' /etc/chrony/chrony.conf
    sudo tee "$CONF" >/dev/null <<EOF
# Photo booth: follow Node 1 only.
server $SERVER iburst minpoll 0 maxpoll 4 prefer
# step the clock at once if it is more than 0.1 s off (e.g. after boot)
makestep 0.1 -1
EOF
    sudo systemctl restart chrony || fail "chrony restart failed: journalctl -u chrony -n 20"
    echo "waiting for the first sync (up to 20 s)..."
    for _ in $(seq 1 20); do
      chronyc -n sources 2>/dev/null | grep -q '^\^\*' && break
      sleep 1
    done
    if chronyc -n sources | grep -q '^\^\*'; then
      ok "synced to Node 1 ($SERVER)"
    else
      fail "not synced yet. Is Node 1 set up (server mode) and reachable? chronyc sources -v"
    fi
    chronyc tracking | grep -E 'Reference|System time|Last offset'
    ;;
  check)
    chronyc -n sources
    echo
    chronyc tracking | grep -E 'Reference|Stratum|System time|Last offset|RMS offset'
    ;;
  *)
    sed -n 2,8p "$0"
    exit 1
    ;;
esac

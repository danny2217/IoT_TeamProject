"""Unit tests for node1_main/session_machine.py (no broker, no Arduino needed).

Run from the repository root:
    python -m unittest discover -s tests -v
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "node1_main"))

from session_machine import (CAPTURE, COMPOSE, COUNTDOWN, DONE, ERROR, IDLE,  # noqa: E402
                             SELECT, SLEEP, Config, SessionMachine)


class FakeClock:
    def __init__(self, start=1_763_870_000.0):
        self.now = start

    def __call__(self):
        return self.now


class Harness:
    """Machine + fake clock + collected outputs."""

    def __init__(self, **cfg):
        self.clock = FakeClock()
        self.m = SessionMachine(Config(**cfg), clock=self.clock)
        self.out = []
        self.collect()

    def collect(self):
        new = self.m.drain()
        self.out.extend(new)
        return new

    def run(self, seconds, step=0.05):
        end = self.clock.now + seconds
        while self.clock.now < end:
            self.clock.now += step
            self.m.tick()
        return self.collect()

    def send(self, **event):
        self.m.handle(event)
        return self.collect()

    def arduino(self):
        return [d for k, d in self.out if k == "arduino"]

    def states(self):
        return [d["state"] for k, d in self.out if k == "state"]

    def of(self, kind):
        return [d for k, d in self.out if k == kind]

    def cameras_report(self):
        sid, shot = self.m.session_id, self.m.shot
        for node in self.m.cfg.expected_cameras:
            self.send(type="capture_done", session_id=sid, shot=shot, node=node, face_count=2)


class HappyPath(unittest.TestCase):
    def test_full_session(self):
        h = Harness()
        self.assertEqual(h.m.state, SLEEP)

        h.send(type="proximity", event="WAKE_UP")
        self.assertEqual(h.m.state, IDLE)
        self.assertIsNone(h.m.session_id)

        h.send(type="gesture", gesture="PALM")
        self.assertEqual(h.m.state, IDLE)
        self.assertTrue(h.m.session_id.startswith("S"))

        for shot in (1, 2):
            h.send(type="gesture", gesture="V_SIGN") if shot == 1 else None
            if shot == 2:
                h.run(1.6)                       # pause between shots
            self.assertEqual(h.m.state, COUNTDOWN)
            self.assertEqual(h.m.shot, shot)
            h.run(3.1)                           # 3, 2, 1
            self.assertEqual(h.m.state, CAPTURE)
            capture = h.of("capture")[-1]
            self.assertEqual(capture["shot"], shot)
            h.run(0.6)                           # reach capture_at
            self.assertIn("SHUTTER", h.arduino())
            h.cameras_report()
            h.run(0.1)

        self.assertEqual(h.m.state, SELECT)
        h.send(type="gesture", gesture="FINGERS", value=2)
        h.send(type="gesture", gesture="THUMBS_UP")
        self.assertEqual(h.m.state, COMPOSE)
        self.assertEqual(h.of("compose")[-1]["frame_color"], "pink")

        h.send(type="compose_result", session_id=h.m.session_id, status="OK", url="http://x/1")
        self.assertEqual(h.m.state, DONE)
        self.assertEqual(h.of("state")[-1]["url"], "http://x/1")
        self.assertEqual(h.of("state")[-1]["storage"], "local")      # 표시 없으면 로컬로 안내

        h.run(20.1)
        self.assertEqual(h.m.state, IDLE)
        self.assertIsNone(h.m.session_id)

        counts = [c for c in h.arduino() if c.startswith("COUNT:")]
        self.assertEqual(counts, ["COUNT:3", "COUNT:2", "COUNT:1"] * 2)
        self.assertEqual(h.arduino().count("SHUTTER"), 2)
        self.assertIn("DONE", h.arduino())

    def test_capture_waits_for_capture_at(self):
        h = Harness()
        h.send(type="button")                    # SLEEP -> IDLE + session
        h.send(type="button")                    # button replaces V sign
        h.run(3.05)
        self.assertEqual(h.m.state, CAPTURE)
        self.assertNotIn("SHUTTER", h.arduino())
        capture_at_s = h.of("capture")[-1]["capture_at"] / 1000
        self.assertAlmostEqual(capture_at_s - h.clock.now, 0.5, delta=0.06)


class ButtonOnly(unittest.TestCase):
    def test_button_replaces_every_gesture(self):
        h = Harness(shots=1, expected_cameras=("node2",))
        h.send(type="button")
        self.assertEqual((h.m.state, bool(h.m.session_id)), (IDLE, True))
        h.send(type="button")
        self.assertEqual(h.m.state, COUNTDOWN)
        h.run(3.7)
        h.cameras_report()
        h.run(0.1)
        self.assertEqual(h.m.state, SELECT)
        h.send(type="button")
        self.assertEqual(h.m.state, COMPOSE)
        self.assertEqual(h.of("compose")[-1]["frame_color"], "white")


class Gaze(unittest.TestCase):
    def _to_end_of_countdown(self, h):
        h.send(type="button")
        h.send(type="button")
        h.send(type="gaze", gaze_ok=False)
        h.run(3.1)

    def test_warn_then_ok(self):
        h = Harness()
        self._to_end_of_countdown(h)
        self.assertEqual(h.m.state, COUNTDOWN)
        self.assertEqual(h.arduino()[-1], "GAZE:WARN")
        h.run(1.0)
        self.assertEqual(h.m.state, COUNTDOWN)       # still waiting
        h.send(type="gaze", gaze_ok=True)
        h.run(0.1)
        self.assertEqual(h.m.state, CAPTURE)
        self.assertIn("GAZE:OK", h.arduino())

    def test_never_looks_shoots_after_timeout(self):
        h = Harness()
        self._to_end_of_countdown(h)
        h.run(4.6)                               # warned at ~3.0 s, waits up to 5 s
        self.assertEqual(h.m.state, COUNTDOWN)
        h.run(0.6)
        self.assertEqual(h.m.state, CAPTURE)

    def test_no_gaze_data_does_not_block(self):
        h = Harness()
        h.send(type="button")
        h.send(type="button")
        h.run(3.1)
        self.assertEqual(h.m.state, CAPTURE)
        self.assertNotIn("GAZE:WARN", h.arduino())


class Failures(unittest.TestCase):
    def test_missing_camera_is_an_error(self):
        h = Harness(capture_retries=0)
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        h.send(type="capture_done", session_id=h.m.session_id, shot=1, node="node2")
        h.run(10.1)
        self.assertEqual(h.m.state, ERROR)
        self.assertEqual(h.of("state")[-1]["error"], "no photo node3")
        self.assertTrue(h.arduino()[-1].startswith("ERROR:"))
        self.assertLessEqual(len(h.arduino()[-1]) - len("ERROR:"), 16)
        h.run(5.1)
        self.assertEqual(h.m.state, IDLE)

    def test_stale_capture_done_is_ignored(self):
        h = Harness(expected_cameras=("node2",))
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        h.send(type="capture_done", session_id="S-old", shot=1, node="node2")
        h.send(type="capture_done", session_id=h.m.session_id, shot=2, node="node2")
        h.run(0.1)
        self.assertEqual(h.m.state, CAPTURE)

    def test_compose_error_and_timeout(self):
        h = Harness(shots=1, expected_cameras=("node2",), compose_retries=0)
        for _ in range(2):
            h.send(type="button")
        h.run(3.7)
        h.cameras_report()
        h.run(0.1)
        h.send(type="button")
        h.send(type="compose_result", session_id=h.m.session_id, status="ERROR", error="disk full")
        self.assertEqual((h.m.state, h.m.error), (ERROR, "disk full"))

        h2 = Harness(shots=1, expected_cameras=("node2",), compose_retries=0)
        for _ in range(2):
            h2.send(type="button")
        h2.run(3.7)
        h2.cameras_report()
        h2.run(0.1)
        h2.send(type="button")
        h2.run(30.1)
        self.assertEqual((h2.m.state, h2.m.error), (ERROR, "compose timeout"))


class SleepAndWake(unittest.TestCase):
    def test_leave_sleeps_only_without_session(self):
        h = Harness()
        h.send(type="proximity", event="WAKE_UP")
        h.send(type="proximity", event="LEAVE")
        self.assertEqual(h.m.state, SLEEP)

        h.send(type="proximity", event="WAKE_UP")
        h.send(type="gesture", gesture="PALM")
        h.send(type="proximity", event="LEAVE")      # stepped back for the photo
        self.assertEqual(h.m.state, IDLE)
        self.assertIsNotNone(h.m.session_id)

    def test_idle_timeout(self):
        h = Harness()
        h.send(type="proximity", event="WAKE_UP")
        h.run(59.9)
        self.assertEqual(h.m.state, IDLE)
        h.run(0.2)
        self.assertEqual(h.m.state, SLEEP)
        self.assertEqual(h.arduino()[-1], "STATE:SLEEP")

    def test_wake_up_ignored_when_busy(self):
        h = Harness()
        h.send(type="button")
        h.send(type="button")
        h.send(type="proximity", event="WAKE_UP")
        self.assertEqual(h.m.state, COUNTDOWN)

    def test_palm_while_asleep_starts_session(self):
        h = Harness()
        h.send(type="gesture", gesture="PALM")
        self.assertEqual(h.states()[-2:], [IDLE, IDLE])
        self.assertIsNotNone(h.m.session_id)


class Layout(unittest.TestCase):
    def test_layout_follows_face_count(self):
        h = Harness()
        h.send(type="button")
        h.send(type="faces", face_count=2)
        self.assertEqual(h.of("state")[-1]["layout"], "vertical")
        h.send(type="faces", face_count=3)
        self.assertEqual(h.of("state")[-1]["layout"], "wide")
        h.send(type="faces", face_count=0)              # nobody detected: keep last
        self.assertEqual(h.m.layout, "wide")

    def test_frame_choice_updates_state(self):
        h = Harness(shots=1, expected_cameras=("node2",))
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        h.cameras_report()
        h.run(0.1)
        h.send(type="gesture", gesture="FINGERS", value=3)
        self.assertEqual(h.of("state")[-1]["frame_color"], "blue")
        self.assertEqual(h.arduino()[-1], "LCD:Frame: blue|Thumbs up = OK")
        h.run(20.1)                                     # no thumbs-up: auto confirm
        self.assertEqual(h.of("compose")[-1]["frame_color"], "blue")


class KioskFields(unittest.TestCase):
    def test_countdown_numbers_reach_the_kiosk(self):
        h = Harness()
        h.send(type="button")
        h.send(type="button")
        h.run(3.1)
        counts = [d["count"] for k, d in h.out if k == "state" and d["state"] == COUNTDOWN]
        self.assertEqual(counts, [3, 2, 1])

    def test_gaze_warning_reaches_the_kiosk(self):
        h = Harness()
        h.send(type="button")
        h.send(type="button")
        h.send(type="gaze", gaze_ok=False)
        h.run(3.1)
        last = h.of("state")[-1]
        self.assertEqual((last["state"], last["count"], last.get("gaze_warn")),
                         (COUNTDOWN, 0, True))


class ArduinoText(unittest.TestCase):
    def test_lcd_lines_fit_16_chars(self):
        h = Harness(shots=2, expected_cameras=("node2",))
        h.send(type="button")
        h.send(type="button")
        for _ in range(2):
            h.run(3.7)
            h.cameras_report()
            h.run(1.7)
        for value in (1, 2, 3, 4):
            h.send(type="gesture", gesture="FINGERS", value=value)
        for cmd in h.arduino():
            if cmd.startswith("LCD:"):
                for line in cmd[4:].split("|"):
                    self.assertLessEqual(len(line), 16, cmd)
                    self.assertTrue(line.isascii(), cmd)


class LocalStorageNotice(unittest.TestCase):
    """클라우드 업로드가 안 되면 키오스크·LCD에 '부스 와이파이에서만' 안내."""

    def _finish(self, **result):
        h = Harness(shots=1, expected_cameras=("node2",))
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        h.cameras_report()
        h.run(0.1)
        h.send(type="button")
        h.send(type="compose_result", session_id=h.m.session_id, status="OK", **result)
        self.assertEqual(h.m.state, DONE)
        return h

    def test_local_result_warns_on_lcd_and_kiosk(self):
        h = self._finish(url="http://booth/d/tok", storage="local")
        self.assertEqual(h.of("state")[-1]["storage"], "local")
        self.assertIn("LCD:Scan the QR!|Booth Wi-Fi only", h.arduino())

    def test_cloud_result_has_no_warning(self):
        h = self._finish(url="https://cloud/x.jpg", storage="cloud")
        self.assertEqual(h.of("state")[-1]["storage"], "cloud")
        self.assertFalse(any("Wi-Fi" in c for c in h.arduino()))


class NodeLossAndRetry(unittest.TestCase):
    """Week 14: node offline detection, re-shoot and compose retry."""

    def _to_compose(self, h):
        for _ in range(2):
            h.send(type="button")
        h.run(3.7)
        h.cameras_report()
        h.run(0.1)
        h.send(type="button")
        self.assertEqual(h.m.state, COMPOSE)

    def test_offline_camera_blocks_start(self):
        h = Harness()
        h.send(type="node_status", node="node3", online=False)
        h.send(type="proximity", event="WAKE_UP")
        h.send(type="gesture", gesture="PALM")
        self.assertEqual((h.m.state, h.m.error), (ERROR, "node3 offline"))
        self.assertIsNone(h.m.session_id)
        h.run(5.1)
        self.assertEqual(h.m.state, IDLE)
        h.send(type="node_status", node="node3", online=True)
        h.send(type="gesture", gesture="PALM")
        self.assertEqual(h.m.state, IDLE)
        self.assertIsNotNone(h.m.session_id)

    def test_offline_compose_node_blocks_start_from_sleep(self):
        h = Harness()
        h.send(type="node_status", node="node4", online=False)
        h.send(type="button")
        self.assertEqual((h.m.state, h.m.error), (ERROR, "node4 offline"))

    def test_unknown_or_other_nodes_do_not_block(self):
        h = Harness()
        h.send(type="node_status", node="kiosk", online=False)
        h.send(type="button")
        self.assertEqual(h.m.state, IDLE)
        self.assertIsNotNone(h.m.session_id)

    def test_check_can_be_switched_off(self):
        h = Harness(check_nodes=False)
        h.send(type="node_status", node="node2", online=False)
        h.send(type="button")
        self.assertEqual(h.m.state, IDLE)
        self.assertIsNotNone(h.m.session_id)

    def test_camera_lost_mid_session_fails_at_once(self):
        h = Harness()
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        self.assertEqual(h.m.state, CAPTURE)
        h.send(type="node_status", node="node2", online=False)
        self.assertEqual((h.m.state, h.m.error), (ERROR, "node2 offline"))

    def test_compose_node_lost_only_matters_in_compose(self):
        h = Harness()
        h.send(type="button")
        h.send(type="button")
        h.run(1.0)
        h.send(type="node_status", node="node4", online=False)
        self.assertEqual(h.m.state, COUNTDOWN)       # cameras still fine: keep shooting

    def test_missing_photo_is_shot_again_once(self):
        h = Harness(shots=1)
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        sid = h.m.session_id
        h.send(type="capture_done", session_id=sid, shot=1, node="node2")
        h.run(10.1)                                  # node3 silent -> retry
        self.assertEqual(h.m.state, CAPTURE)
        self.assertEqual(len(h.of("capture")), 2)
        self.assertEqual(h.of("capture")[-1]["shot"], 1)
        h.send(type="capture_done", session_id=sid, shot=1, node="node2")
        h.send(type="capture_done", session_id=sid, shot=1, node="node3")
        h.run(0.1)
        self.assertEqual(h.m.state, SELECT)

    def test_second_miss_is_an_error(self):
        h = Harness(shots=1)
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        h.run(10.6)                                  # first try times out -> retry
        h.run(10.6)                                  # retry times out too
        self.assertEqual((h.m.state, h.m.error), (ERROR, "no photo node2,node3"))

    def test_retry_budget_is_per_shot(self):
        h = Harness(shots=2)
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        sid = h.m.session_id
        h.run(10.6)                                  # shot 1 retried
        h.cameras_report()
        h.run(1.6 + 3.2)                             # shot 2 countdown
        self.assertEqual((h.m.state, h.m.shot), (CAPTURE, 2))
        h.run(10.6)                                  # shot 2 gets its own retry
        self.assertEqual(h.m.state, CAPTURE)
        self.assertEqual(len([c for c in h.of("capture") if c["session_id"] == sid]), 4)

    def test_compose_error_is_retried_then_ok(self):
        h = Harness(shots=1, expected_cameras=("node2",))
        self._to_compose(h)
        sid = h.m.session_id
        h.send(type="compose_result", session_id=sid, status="ERROR", error="missing shot 1 front")
        self.assertEqual(h.m.state, COMPOSE)
        h.run(2.1)
        self.assertEqual(len(h.of("compose")), 2)
        h.send(type="compose_result", session_id=sid, status="OK", url="http://x/r/1")
        self.assertEqual((h.m.state, h.m.url), (DONE, "http://x/r/1"))

    def test_compose_fails_after_retry(self):
        h = Harness(shots=1, expected_cameras=("node2",))
        self._to_compose(h)
        h.run(30.1)                                  # timeout -> retry after 2 s
        h.run(2.1)
        self.assertEqual(len(h.of("compose")), 2)
        h.run(30.1)
        self.assertEqual((h.m.state, h.m.error), (ERROR, "compose timeout"))

    def test_compose_node_offline_fails_compose_at_once(self):
        h = Harness(shots=1, expected_cameras=("node2",))
        self._to_compose(h)
        h.send(type="node_status", node="node4", online=False)
        self.assertEqual((h.m.state, h.m.error), (ERROR, "node4 offline"))


if __name__ == "__main__":
    unittest.main()


class KioskHomeButton(unittest.TestCase):
    """키오스크 '처음 화면' 버튼: 어느 단계에서든 세션을 버리고 SLEEP으로."""

    def test_home_during_compose_goes_to_sleep_and_ignores_late_result(self):
        h = Harness(shots=1, expected_cameras=("node2",))
        h.send(type="button")
        h.send(type="button")
        h.run(3.7)
        h.cameras_report()
        h.run(0.1)
        h.send(type="button")
        self.assertEqual(h.m.state, COMPOSE)
        old = h.m.session_id
        h.send(type="home")
        self.assertEqual(h.m.state, SLEEP)
        self.assertIsNone(h.m.session_id)
        self.assertEqual(h.arduino()[-1], "STATE:SLEEP")
        h.send(type="compose_result", session_id=old, status="OK", url="http://x/1")
        self.assertEqual(h.m.state, SLEEP)

    def test_home_then_palm_starts_again(self):
        h = Harness()
        h.send(type="proximity", event="WAKE_UP")
        h.send(type="gesture", gesture="PALM")
        h.send(type="gesture", gesture="V_SIGN")
        self.assertEqual(h.m.state, COUNTDOWN)
        h.send(type="home")
        self.assertEqual(h.m.state, SLEEP)
        h.run(5)
        self.assertEqual(h.m.state, SLEEP)        # old countdown timers are gone
        h.send(type="gesture", gesture="PALM")
        self.assertEqual(h.m.state, IDLE)
        self.assertTrue(h.m.session_id)

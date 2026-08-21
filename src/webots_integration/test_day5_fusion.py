#!/usr/bin/env python3
"""
test_day5_fusion.py — Week24 Day5 test suite.

Runs WITHOUT an Arduino, WITHOUT Webots and WITHOUT an MQTT broker:
  * verifier : HMAC roundtrip / wrong secret / tamper / seq regression
               / replay window / bad fields / payload canonical form
  * health   : OK -> STALE -> OFFLINE transitions + recovery
  * mapper   : mm -> arena coords, clamping, hide ranges
  * cross    : AGREE / DISAGREE / SKIP (out of frontal sector)
  * fusion   : world model fields / rejected frames never fuse /
               arduino-offline hides obstacle / LiDAR fallback to the
               ultrasonic estimate / world topic published
  * bridge   : serial line parsing (valid / garbage / missing fields)

Usage:  python test_day5_fusion.py [-v]
"""

import hashlib
import hmac
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import security
from fusion_engine import (
    SensorVerifier, SourceHealth, ObstacleMapper, CrossValidator,
    FusionEngine, sign_sensor_frame, sensor_payload_str,
    TOPIC_SENSOR_US, TOPIC_WEBOTS_STATE, TOPIC_FUSION_WORLD,
    SENSOR_SOURCE,
)
from ai_decision_engine import LoopbackTransport
from arduino_sensor_bridge import parse_line

T0 = 1787000000.0        # fixed test clock (bridge wall clock domain)


class FakeClock:
    """Mutable test clock: the engine reads it on every verify/publish,
    tests advance it explicitly (callback threads share the same now)."""

    def __init__(self, start=T0):
        self.now = start

    def __call__(self):
        return self.now


def mkframe(seq, dist_mm, ts_ms=1000, bridge_ts=None, secret=None,
            src=SENSOR_SOURCE, sig=None):
    """Build a signed ultrasonic frame exactly like firmware + bridge."""
    secret = secret if secret is not None else security.COMMAND_SECRET
    s = sig if sig is not None else sign_sensor_frame(
        src, seq, ts_ms, dist_mm, secret=secret)
    return {"src": src, "seq": seq, "ts_ms": ts_ms,
            "dist_mm": dist_mm, "sig": s,
            "bridge_ts": bridge_ts if bridge_ts is not None else T0}


def webots_state(x, z, yaw=0.0, speed=0.5, min_dist=4.0, ts=None):
    """Build a dt/webots/state payload (Day3/Day4 format)."""
    return {"source": "webots",
            "timestamp": ts if ts is not None else T0,
            "pose": {"x": x, "y": 0.0, "z": z, "yaw": yaw},
            "speed": speed,
            "lidar": {"min_dist": min_dist}}


# ---------------------------------------------------------------------------
# SensorVerifier
# ---------------------------------------------------------------------------

class TestSensorVerifier(unittest.TestCase):

    def test_roundtrip(self):
        v = SensorVerifier()
        ok, reason = v.verify(mkframe(seq=1, dist_mm=1234), now=T0 + 0.1)
        self.assertTrue(ok, reason)
        ok, reason = v.verify(mkframe(seq=2, dist_mm=1300), now=T0 + 0.2)
        self.assertTrue(ok, reason)

    def test_wrong_secret(self):
        v = SensorVerifier()
        frame = mkframe(seq=1, dist_mm=1000, secret="another-secret")
        ok, reason = v.verify(frame, now=T0 + 0.1)
        self.assertFalse(ok)
        self.assertEqual(reason, "SENSOR_BAD_HMAC")

    def test_tampered_dist(self):
        v = SensorVerifier()
        frame = mkframe(seq=1, dist_mm=1000)
        frame["dist_mm"] = 900                # edited after signing
        ok, reason = v.verify(frame, now=T0 + 0.1)
        self.assertFalse(ok)
        self.assertEqual(reason, "SENSOR_BAD_HMAC")

    def test_seq_regression(self):
        v = SensorVerifier()
        self.assertTrue(v.verify(mkframe(seq=10, dist_mm=800),
                                 now=T0 + 0.1)[0])
        # replay of the SAME frame (or an older one) must be rejected
        ok, reason = v.verify(mkframe(seq=10, dist_mm=800), now=T0 + 0.2)
        self.assertFalse(ok)
        self.assertEqual(reason, "SENSOR_SEQ_REGRESSION")

    def test_replay_window(self):
        v = SensorVerifier()
        frame = mkframe(seq=1, dist_mm=800, bridge_ts=T0 - 60)
        ok, reason = v.verify(frame, now=T0)
        self.assertFalse(ok)
        self.assertEqual(reason, "SENSOR_REPLAY_WINDOW")

    def test_bad_fields(self):
        v = SensorVerifier()
        ok, reason = v.verify({"src": SENSOR_SOURCE, "seq": 1}, now=T0)
        self.assertFalse(ok)
        self.assertEqual(reason, "SENSOR_BAD_FIELDS")

    def test_payload_canonical_form(self):
        """The signed string must byte-match the firmware's snprintf
        format — changing one side without the other breaks all
        signatures silently."""
        self.assertEqual(
            sensor_payload_str(SENSOR_SOURCE, 42, 123456, 834),
            "arduino:hcsr04|42|123456|834")


# ---------------------------------------------------------------------------
# SourceHealth
# ---------------------------------------------------------------------------

class TestSourceHealth(unittest.TestCase):

    def test_transitions(self):
        h = SourceHealth(stale_after_s=2.0, offline_after_s=5.0)
        self.assertEqual(h.state(T0), "OFFLINE")      # never seen
        h.observe(T0)
        self.assertEqual(h.state(T0 + 1.0), "OK")
        self.assertEqual(h.state(T0 + 2.5), "STALE")
        self.assertEqual(h.state(T0 + 6.0), "OFFLINE")

    def test_recovers_on_new_frame(self):
        h = SourceHealth(stale_after_s=2.0, offline_after_s=5.0)
        h.observe(T0)
        self.assertEqual(h.state(T0 + 4.0), "STALE")
        h.observe(T0 + 4.0)                          # fresh frame arrived
        self.assertEqual(h.state(T0 + 4.5), "OK")


# ---------------------------------------------------------------------------
# ObstacleMapper
# ---------------------------------------------------------------------------

class TestObstacleMapper(unittest.TestCase):

    def setUp(self):
        self.m = ObstacleMapper()

    def test_basic_mapping(self):
        ob = self.m.map(1000)
        self.assertEqual(ob["x"], 1.0)
        self.assertEqual(ob["z"], 0.0)
        self.assertEqual(ob["dist_mm"], 1000)

    def test_clamps_to_arena(self):
        # 3500 mm -> x=3.5 -> clamped to 3.5 - 0.25 = 3.25
        ob = self.m.map(3500)
        self.assertEqual(ob["x"], 3.25)

    def test_hidden_ranges(self):
        self.assertIsNone(self.m.map(80))     # too close: echo unreliable
        self.assertIsNone(self.m.map(5000))   # no-echo sentinel


# ---------------------------------------------------------------------------
# CrossValidator
# ---------------------------------------------------------------------------

class TestCrossValidator(unittest.TestCase):

    def setUp(self):
        self.cv = CrossValidator()
        self.robot = {"x": 0.0, "z": 0.0, "yaw": 0.0, "speed": 0.0}

    def test_agree(self):
        obstacle = {"x": 2.0, "z": 0.0, "dist_mm": 2000}
        res = self.cv.check(self.robot, obstacle, lidar_min_dist=2.05)
        self.assertEqual(res["state"], "AGREE")
        self.assertEqual(res["expected_m"], 2.0)

    def test_disagree(self):
        obstacle = {"x": 2.0, "z": 0.0, "dist_mm": 2000}
        res = self.cv.check(self.robot, obstacle, lidar_min_dist=0.5)
        self.assertEqual(res["state"], "DISAGREE")
        self.assertEqual(res["expected_m"], 2.0)
        self.assertEqual(res["measured_m"], 0.5)

    def test_skip_when_behind(self):
        # robot faces +x (yaw=0); obstacle behind at -x is outside the
        # frontal sector -> no comparison possible
        obstacle = {"x": -2.0, "z": 0.0, "dist_mm": 2000}
        res = self.cv.check(self.robot, obstacle, lidar_min_dist=0.5)
        self.assertEqual(res["state"], "SKIP")


# ---------------------------------------------------------------------------
# FusionEngine end-to-end (LoopbackTransport)
# ---------------------------------------------------------------------------

class TestFusionEndToEnd(unittest.TestCase):

    def _engine(self):
        self.clock = FakeClock(T0)
        t = LoopbackTransport()
        return t, FusionEngine(t, clock=self.clock)

    def _feed_dual(self, eng, seq, dist_mm, min_dist=4.0,
                   rx=0.0, rz=0.0, ts=T0):
        self.clock.now = ts               # callback-time clock = frame time
        eng.transport.inject(TOPIC_SENSOR_US,
                             mkframe(seq, dist_mm, bridge_ts=ts))
        eng.transport.inject(TOPIC_WEBOTS_STATE,
                             webots_state(rx, rz, min_dist=min_dist, ts=ts))

    def test_world_model_fields(self):
        t, eng = self._engine()
        self._feed_dual(eng, seq=1, dist_mm=1500, min_dist=1.55)
        world = eng.world_model(now=T0 + 0.5)
        self.assertEqual(world["sources"]["webots"], "OK")
        self.assertEqual(world["sources"]["arduino"], "OK")
        self.assertEqual(world["robot"]["x"], 0.0)
        self.assertEqual(world["obstacle"]["x"], 1.5)
        self.assertEqual(world["cross"]["state"], "AGREE")
        self.assertEqual(world["lidar"]["min_dist"], 1.55)
        self.assertEqual(world["lidar"]["merged_min_dist"], 1.55)
        self.assertEqual(world["lidar"]["src"], "webots")

    def test_rejected_frame_not_fused(self):
        t, eng = self._engine()
        bad = mkframe(seq=1, dist_mm=1500, secret="evil-key")
        t.inject(TOPIC_SENSOR_US, bad)
        world = eng.world_model(now=T0 + 0.5)
        self.assertIsNone(world["obstacle"])
        self.assertEqual(eng.stats["us_rejected"], 1)
        self.assertEqual(eng.stats["us_accepted"], 0)

    def test_arduino_offline_hides_obstacle(self):
        t, eng = self._engine()
        self._feed_dual(eng, seq=1, dist_mm=1500)
        world = eng.world_model(now=T0 + 6.0)   # > OFFLINE_AFTER_S
        self.assertEqual(world["sources"]["arduino"], "OFFLINE")
        self.assertIsNone(world["obstacle"])
        # robot data from Webots is kept (last known pose)
        self.assertIsNotNone(world["robot"])

    def test_lidar_fallback_to_ultrasonic(self):
        t, eng = self._engine()
        self._feed_dual(eng, seq=1, dist_mm=1500, min_dist=1.55)
        # 4 s later: webots STALE (2-5 s), arduino STALE but present
        world = eng.world_model(now=T0 + 4.0)
        self.assertEqual(world["sources"]["webots"], "STALE")
        self.assertEqual(world["lidar"]["src"], "fusion-fallback")
        self.assertEqual(world["lidar"]["merged_min_dist"], 1.5)
        self.assertIsNotNone(world["obstacle"])

    def test_publishes_world_topic(self):
        t, eng = self._engine()
        t.inject(TOPIC_WEBOTS_STATE, webots_state(0.0, 0.0))
        topics = [topic for topic, _ in t.published]
        self.assertIn(TOPIC_FUSION_WORLD, topics)
        model = [p for topic, p in t.published
                 if topic == TOPIC_FUSION_WORLD][0]
        self.assertIn("sources", model)
        self.assertIn("lidar", model)


# ---------------------------------------------------------------------------
# Bridge line parsing
# ---------------------------------------------------------------------------

class TestBridgeParse(unittest.TestCase):

    def test_parse_valid(self):
        frame = mkframe(seq=7, dist_mm=834, bridge_ts=None)
        line = json.dumps({k: frame[k] for k in
                           ("src", "seq", "ts_ms", "dist_mm", "sig")})
        parsed = parse_line(line)
        self.assertEqual(parsed["seq"], 7)
        self.assertEqual(parsed["dist_mm"], 834)
        self.assertEqual(parsed["src"], SENSOR_SOURCE)

    def test_parse_garbage(self):
        self.assertIsNone(parse_line("AT+RST\r\n"))     # modem noise
        self.assertIsNone(parse_line(""))
        self.assertIsNone(parse_line("{not json"))
        self.assertIsNone(parse_line('{"seq": 1}'))     # missing fields


if __name__ == "__main__":
    unittest.main(verbosity=2)

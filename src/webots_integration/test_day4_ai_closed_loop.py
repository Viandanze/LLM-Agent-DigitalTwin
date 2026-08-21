#!/usr/bin/env python3
"""
test_day4_ai_closed_loop.py — Week24 Day4 test suite.

Runs WITHOUT Webots and WITHOUT an MQTT broker:
  * security  : sign / verify / tamper / expiry / jti-binding / identity
  * L1        : LiDAR instant detector (drift-no, jump-yes, hard-min-yes)
  * L2        : statistical autoencoder confirm / veto
  * audit     : hash chain integrity + tamper detection
  * engine e2e: full decision loop over LoopbackTransport
                normal stream -> obstacle -> signed E-STOP -> veto ->
                auto-recovery (goal re-issued)
  * congestion: forecast congestion -> reroute goto issued

Usage:  python test_day4_ai_closed_loop.py [-v]
"""

import json
import math
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import security
from security import sign_command, verify_command
from lidar_anomaly import LidarInstantDetector, StatisticalAutoencoder, \
    TwoStageLidarGuard
from congestion_predictor import LinearForecast, CongestionPredictor, \
    ReroutePlanner
from audit_service import AuditService
from ai_decision_engine import AIDecisionEngine, LoopbackTransport

QUIET = lambda *a, **k: None


def mkcmd(cid="cmd-test-1", ctype="goto", **kw):
    cmd = {"command_id": cid, "type": ctype, "timestamp": time.time(),
           "issued_by": "webui:admin"}
    cmd.update(kw)
    return cmd


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------

class TestSecurity(unittest.TestCase):

    def test_roundtrip(self):
        cmd = mkcmd(target={"x": 1.0, "z": 2.0})
        signed = sign_command(cmd, "webui:admin")
        ok, reason, ident = verify_command(signed)
        self.assertTrue(ok, reason)
        self.assertEqual(ident, "webui:admin")

    def test_missing_auth(self):
        ok, reason, _ = verify_command(mkcmd())
        self.assertFalse(ok)
        self.assertEqual(reason, "AUTH_MISSING")

    def test_tampered_payload(self):
        signed = sign_command(mkcmd(), "webui:admin")
        signed["target"] = {"x": 3.5, "z": 3.5}     # modify after signing
        ok, reason, _ = verify_command(signed)
        self.assertFalse(ok)
        self.assertEqual(reason, "AUTH_BAD_HMAC")

    def test_expired_jwt(self):
        cmd = mkcmd()
        signed = sign_command(cmd, "webui:admin")
        # rewind exp inside the token: decode, patch, re-sign token only
        h, p, _ = signed["auth"]["jwt"].split(".")
        claims = json.loads(security._b64url_decode(p))
        claims["exp"] = time.time() - 100
        fake_jwt = security.jwt_encode(claims)
        signed["auth"]["jwt"] = fake_jwt
        ok, reason, _ = verify_command(signed)
        self.assertFalse(ok)
        self.assertEqual(reason, "AUTH_EXPIRED")

    def test_jti_binding(self):
        """A valid token for command A must not authorize command B."""
        cmd_a = mkcmd(cid="cmd-A")
        signed_b = sign_command(mkcmd(cid="cmd-B"), "webui:admin")
        # attacker takes signed_b's auth but swaps the body for cmd-A's
        stolen = dict(cmd_a)
        stolen["auth"] = signed_b["auth"]
        ok, reason, _ = verify_command(stolen)
        self.assertFalse(ok)
        self.assertIn(reason, ("AUTH_JTI_MISMATCH", "AUTH_BAD_HMAC"))

    def test_unknown_identity(self):
        cmd = mkcmd()
        # bypass whitelist check at signing to forge an unknown identity
        now = time.time()
        claims = {"sub": "attacker:evil", "jti": cmd["command_id"],
                  "iat": now, "exp": now + 15}
        body = {k: v for k, v in cmd.items()}
        sig = __import__("hmac").new(
            security.COMMAND_SECRET.encode(),
            security._canonical_json(body).encode(),
            __import__("hashlib").sha256).hexdigest()
        cmd["auth"] = {"jwt": security.jwt_encode(claims), "sig": sig}
        ok, reason, ident = verify_command(cmd)
        self.assertFalse(ok)
        self.assertEqual(reason, "AUTH_UNKNOWN_IDENTITY")

    def test_estop_requires_auth_too(self):
        unsigned_estop = mkcmd(cid="cmd-estop-1", ctype="estop",
                               priority="emergency")
        ok, reason, _ = verify_command(unsigned_estop)
        self.assertFalse(ok)      # safety channel is authenticated as well


# ---------------------------------------------------------------------------
# L1 instant detector
# ---------------------------------------------------------------------------

class TestL1Detector(unittest.TestCase):

    def test_smooth_approach_no_trigger(self):
        d = LidarInstantDetector()
        for dist in [5.0 - 0.05 * i for i in range(60)]:  # slow drift
            r = d.update(dist)
        self.assertFalse(r["trigger"], "slow drift must not trigger")

    def test_sudden_jump_triggers(self):
        d = LidarInstantDetector()
        for dist in [5.0 + 0.01 * math.sin(i / 5) for i in range(60)]:
            d.update(dist)
        r = d.update(1.2)          # obstacle appears out of nowhere
        self.assertTrue(r["trigger"])

    def test_hard_min_triggers(self):
        d = LidarInstantDetector()
        for i in range(3):
            d.update(5.0)
        r = d.update(0.2)
        self.assertTrue(r["trigger"])
        self.assertIn("HARD_MIN", r["reason"])

    def test_positive_jump_ignored(self):
        """Obstacle LEAVING must not trigger (only negative jumps)."""
        d = LidarInstantDetector()
        for i in range(60):
            d.update(1.0)
        r = d.update(5.0)          # clearance suddenly opens up
        self.assertFalse(r["trigger"])


# ---------------------------------------------------------------------------
# L2 statistical autoencoder
# ---------------------------------------------------------------------------

class TestL2Autoencoder(unittest.TestCase):

    def feed_series(self, ae, values):
        errs = [ae.observe(v) for v in values]
        return errs

    def test_calibrates_and_confirms(self):
        ae = StatisticalAutoencoder(window=16, fit_frames=40)
        # healthy stream: gentle noise around 4 m
        healthy = [4.0 + 0.05 * math.sin(i / 3) for i in range(80)]
        self.feed_series(ae, healthy)
        self.assertTrue(ae.calibrated)
        thr = ae.threshold
        # anomaly: distance collapses to 0.3 m
        err = ae.observe(0.3)
        self.assertGreater(err, thr, "collapse must exceed threshold")

    def test_normal_after_calibration_not_anomalous(self):
        ae = StatisticalAutoencoder(window=16, fit_frames=40)
        self.feed_series(ae, [4.0 + 0.05 * math.sin(i / 3)
                              for i in range(80)])
        err = ae.observe(4.05)
        self.assertFalse(ae.is_anomalous(err))


# ---------------------------------------------------------------------------
# Audit chain
# ---------------------------------------------------------------------------

class TestAuditChain(unittest.TestCase):

    def test_chain_and_tamper_detection(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "audit.jsonl")
            audit = AuditService(path)
            for i in range(10):
                audit.append("TEST_EVT", {"i": i})
            v = audit.verify_chain()
            self.assertTrue(v["valid"], v)
            self.assertEqual(v["records"], 10)
            # tamper with record 5 on disk
            with open(path, "r", encoding="utf-8") as f:
                lines = f.readlines()
            rec = json.loads(lines[5])
            rec["payload"]["i"] = 999
            lines[5] = json.dumps(rec, sort_keys=True,
                                  separators=(",", ":")) + "\n"
            with open(path, "w", encoding="utf-8") as f:
                f.writelines(lines)
            v = audit.verify_chain()
            self.assertFalse(v["valid"])
            self.assertIn(v["reason"], ("BROKEN_LINK", "HASH_MISMATCH"))

    def test_restart_resumes_chain(self):
        with tempfile.TemporaryDirectory() as td:
            path = os.path.join(td, "audit.jsonl")
            a1 = AuditService(path)
            for i in range(5):
                a1.append("EVT", {"i": i})
            a2 = AuditService(path)          # simulate crash-restart
            rec = a2.append("EVT", {"i": 5})
            self.assertEqual(rec["seq"], 6)
            self.assertTrue(a2.verify_chain()["valid"])


# ---------------------------------------------------------------------------
# Engine end-to-end (LoopbackTransport)
# ---------------------------------------------------------------------------

class TestEngineEndToEnd(unittest.TestCase):

    def build_engine(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        audit = AuditService(os.path.join(self.tmpdir.name, "a.jsonl"))
        transport = LoopbackTransport()
        engine = AIDecisionEngine(transport=transport, audit=audit,
                                  log=QUIET)
        engine.heartbeat_ms = 10_000       # keep the test output clean
        return engine, transport, audit

    def state(self, min_d, x=0.0, z=0.0, yaw=0.0, speed=0.0, goal=None):
        s = {"pose": {"x": x, "z": z, "yaw": yaw}, "speed": speed,
             "lidar": {"min_dist": min_d}, "goal": goal}
        return s

    def controls(self, transport):
        return [p for t, p in transport.published
                if t == "dt/webots/control"]

    def test_obstacle_estop_then_veto_recovery(self):
        engine, transport, audit = self.build_engine()
        engine.start()
        # 1) healthy stream + an active (human) goal echoed by receiver
        for i in range(80):
            engine._on_state(None, None,
                             self.state(4.0 + 0.05 * math.sin(i / 3),
                                        speed=0.5,
                                        goal={"x": 2.0, "z": 1.0,
                                              "max_speed": 0.5}))
        self.assertEqual(engine.mode, engine.NORMAL)
        # 2) obstacle appears -> L1 -> signed emergency estop
        engine._on_state(None, None, self.state(0.4, speed=0.5))
        estops = [c for c in self.controls(transport)
                  if c["type"] == "estop"]
        self.assertTrue(estops, "L1 must issue an estop")
        ok, reason, _ = verify_command(estops[-1])
        self.assertTrue(ok, f"AI estop must pass auth: {reason}")
        self.assertEqual(engine.mode, engine.ARMED)
        # 3) L2 vetoes (values return to healthy) -> recovery goto
        for i in range(30):
            engine._on_state(None, None,
                             self.state(4.0 + 0.05 * math.sin(i / 3),
                                        speed=0.0))
        gotos = [c for c in self.controls(transport) if c["type"] == "goto"]
        self.assertTrue(gotos, "veto must trigger task recovery")
        self.assertEqual(gotos[-1]["target"]["x"], 2.0)
        self.assertEqual(engine.mode, engine.RECOVERING)
        # 4) audit chain valid, contains L1 + VETO events
        events = [r["type"] for r in audit.tail(50)]
        self.assertIn("ANOMALY_L1", events)
        self.assertIn("ANOMALY_L2_VETO", events)
        self.assertTrue(audit.verify_chain()["valid"])
        engine.stop()
        self.tmpdir.cleanup()

    def test_confirmed_anomaly_halts_until_clear(self):
        engine, transport, audit = self.build_engine()
        engine.start()
        engine.clear_hold = 0.05            # fast test
        for i in range(80):
            engine._on_state(None, None,
                             self.state(4.0 + 0.05 * math.sin(i / 3),
                                        speed=0.5,
                                        goal={"x": 1.0, "z": 1.0,
                                              "max_speed": 0.6}))
        # persistent obstacle: L1 -> ARMED, then L2 CONFIRM -> HALTED
        for i in range(40):
            engine._on_state(None, None, self.state(0.3, speed=0.5))
        self.assertEqual(engine.mode, engine.HALTED)
        events = [r["type"] for r in audit.tail(50)]
        self.assertIn("ANOMALY_L2_CONFIRM", events)
        # clearance held -> auto recovery at reduced speed
        for i in range(10):
            engine._on_state(None, None, self.state(2.0, speed=0.0))
            time.sleep(0.02)
        self.assertEqual(engine.mode, engine.RECOVERING)
        gotos = [c for c in self.controls(transport) if c["type"] == "goto"]
        self.assertLess(gotos[-1]["max_speed"], 0.6,
                        "recovery speed must be reduced")
        engine.stop()
        self.tmpdir.cleanup()

    def test_signed_commands_pass_receiver_verification(self):
        """Simulates the receiver-side check on every engine command."""
        engine, transport, audit = self.build_engine()
        engine.start()
        for i in range(80):
            engine._on_state(None, None, self.state(4.0, speed=0.5))
        engine._on_state(None, None, self.state(0.4, speed=0.5))
        for c in self.controls(transport):
            ok, reason, _ = verify_command(c)
            self.assertTrue(ok, f"{c['type']} failed auth: {reason}")
        engine.stop()
        self.tmpdir.cleanup()


# ---------------------------------------------------------------------------
# Congestion / reroute
# ---------------------------------------------------------------------------

class TestCongestionReroute(unittest.TestCase):

    def test_forecast_detects_collapse(self):
        f = LinearForecast(window=30)
        for d in [3.0 - 0.04 * i for i in range(30)]:   # closing at 0.04/frame
            f.feed(d)
        preds = f.forecast(24)
        self.assertLess(min(preds), 0.9, "trend must predict congestion")

    def test_planner_avoids_blocked_sector(self):
        planner = ReroutePlanner([{"x": -2.0, "z": 0.0},
                                  {"x": 2.0, "z": 0.0},
                                  {"x": 0.0, "z": 2.0}])
        pose = {"x": 0.0, "z": 0.0, "yaw": 0.0}   # facing +x
        plan = planner.plan(pose, {"x": 3.0, "z": 0.0}, blocked_heading=0.0)
        self.assertTrue(plan["reroute"])
        # must NOT pick a waypoint that is itself straight ahead (+x)
        wp = plan["waypoint"]
        self.assertFalse(wp["x"] > 0 and abs(wp["z"]) < 0.5)

    def test_goal_outside_blocked_sector_no_reroute(self):
        planner = ReroutePlanner([{"x": 0.0, "z": 2.0}])
        pose = {"x": 0.0, "z": 0.0, "yaw": 0.0}
        plan = planner.plan(pose, {"x": 0.0, "z": 3.0}, blocked_heading=0.0)
        self.assertFalse(plan["reroute"])


if __name__ == "__main__":
    unittest.main(verbosity=2)


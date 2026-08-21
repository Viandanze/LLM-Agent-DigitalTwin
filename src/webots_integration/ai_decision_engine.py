"""
ai_decision_engine.py — Autonomous decision loop for the Webots digital
twin (Week24 Day4).

Subscribes   : dt/webots/state   (20 Hz robot pose / speed / LiDAR)
Publishes    : dt/webots/control (signed commands, QoS 1)
              dt/webots/heartbeat (300 ms, signed)
Subscribes   : dt/webots/ack     (command lifecycle feedback)

Decision state machine (engine side)
------------------------------------
    NORMAL ──L1 trigger──► ARMED ──L2 confirm──► HALTED
       ▲                    │                        │
       │                    └──L2 veto──► NORMAL     │ LiDAR clear >5 s
       │                                             ▼
       └────────────── goal reached ────────── RECOVERING
                          (half speed re-issue of the active goal)

* ARMED      : L1 fired, E-STOP already sent ("brake first"), waiting
               for the L2 autoencoder verdict (confirm vs veto).
* HALTED     : confirmed real anomaly. No auto-recovery until the
               frontal clearance is healthy again for CLEAR_HOLD seconds.
* RECOVERING : re-issued the active goal at half speed. A second L1
               trigger while RECOVERING goes straight to HALTED
               (anti-oscillation: two strikes and you stay down).

Human and AI share the SAME safety channel: every AI command is signed
with JWT+HMAC exactly like the web panel's, and the receiver treats
them identically (Day3 design rule).

Task recovery across owners: the receiver v2 echoes its active goto
target inside `dt/webots/state` (`goal` field), so the engine can
resume HUMAN-issued tasks too, not only its own reroutes.

Transport is abstracted (MQTTTransport / LoopbackTransport) so the
whole engine is unit-testable without a broker or Webots.
"""

import json
import threading
import time

from security import sign_command
from lidar_anomaly import TwoStageLidarGuard
from congestion_predictor import CongestionPredictor, ReroutePlanner
from audit_service import (AuditService, EVT_CMD_ISSUED, EVT_CMD_ACK,
                           EVT_ANOMALY_L1, EVT_ANOMALY_CONFIRM,
                           EVT_ANOMALY_VETO, EVT_REROUTE,
                           EVT_CONGESTION_CLEAR, EVT_ENGINE_START,
                           EVT_ENGINE_STOP)

IDENTITY = "ai:decision-engine"

# Default reroute waypoints (match Day3 ARENA bounds x:[-3.5,3.5] z:[-2.5,2.5])
DEFAULT_WAYPOINTS = [
    {"x": -2.0, "z": 1.5}, {"x": 2.0, "z": 1.5},
    {"x": -2.0, "z": -1.5}, {"x": 2.0, "z": -1.5},
    {"x": 0.0, "z": 2.0}, {"x": 0.0, "z": -2.0},
]


# ---------------------------------------------------------------------------
# Transports
# ---------------------------------------------------------------------------

class LoopbackTransport:
    """In-memory transport for tests. `delivered` collects every publish;
    `inject` feeds a message to the engine as if it came from the broker."""

    def __init__(self):
        self.published = []            # (topic, payload_dict)
        self._subs = {}                # topic -> callback
        self._lock = threading.Lock()

    def subscribe(self, topic, callback):
        self._subs[topic] = callback

    def publish(self, topic, payload, qos=0):
        with self._lock:
            self.published.append((topic, payload))
        # echo ack topics back to subscribers (engine subscribes to acks)
        if topic.endswith("/ack"):
            cb = self._subs.get(topic)
            if cb:
                cb(None, None, payload)

    def inject(self, topic, payload):
        cb = self._subs.get(topic)
        if cb:
            cb(None, None, payload)

    def start(self):
        pass

    def stop(self):
        pass


class MQTTTransport:
    """paho-mqtt transport (production)."""

    def __init__(self, broker_host, broker_port=1883):
        import paho.mqtt.client as mqtt
        self._client = mqtt.Client()
        self._client.on_message = self._on_message
        self._client.connect(broker_host, broker_port)
        self._subs = {}

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload)
        except (ValueError, TypeError):
            return
        cb = self._subs.get(msg.topic)
        if cb:
            cb(client, userdata, payload)

    def subscribe(self, topic, callback):
        self._subs[topic] = callback
        self._client.subscribe(topic)

    def publish(self, topic, payload, qos=0):
        self._client.publish(topic, json.dumps(payload), qos=qos)

    def start(self):
        self._client.loop_start()

    def stop(self):
        self._client.loop_stop()
        self._client.disconnect()


# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------

class AIDecisionEngine:

    NORMAL, ARMED, HALTED, RECOVERING = "NORMAL", "ARMED", "HALTED", "RECOVERING"

    def __init__(self, transport=None, audit=None,
                 broker_host="192.168.1.50",
                 waypoints=None,
                 clear_dist=1.5, clear_hold=5.0,
                 recover_speed_factor=0.5,
                 congestion_check_period=1.0,
                 heartbeat_ms=300,
                 log=print):
        self.transport = transport or MQTTTransport(broker_host)
        self.audit = audit or AuditService()
        self.guard = TwoStageLidarGuard()
        self.congestion = CongestionPredictor()
        self.planner = ReroutePlanner(waypoints or DEFAULT_WAYPOINTS)
        self.clear_dist = clear_dist
        self.clear_hold = clear_hold
        self.recover_speed_factor = recover_speed_factor
        self.congestion_check_period = congestion_check_period
        self.heartbeat_ms = heartbeat_ms
        self.log = log

        # runtime state
        self.mode = self.NORMAL
        self._cmd_seq = 0
        self._lock = threading.Lock()
        self._active_goal = None          # {"x","z","max_speed","origin"}
        self._clear_since = None          # timestamp when clearance became healthy
        self._last_congestion_check = 0.0
        self._last_pose = None
        self._last_min_d = None
        self._rerouted_from = None        # original goal before reroute
        self._hb_thread = None
        self._running = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def start(self):
        self.transport.subscribe("dt/webots/state", self._on_state)
        self.transport.subscribe("dt/webots/ack", self._on_ack)
        self.transport.start()
        self._running = True
        self._hb_thread = threading.Thread(target=self._heartbeat_loop,
                                           daemon=True)
        self._hb_thread.start()
        self.audit.append(EVT_ENGINE_START, {"mode": self.mode,
                                             "identity": IDENTITY})
        self.log(f"[engine] started, identity={IDENTITY}")

    def stop(self):
        self._running = False
        self.transport.stop()
        self.audit.append(EVT_ENGINE_STOP, {"mode": self.mode})
        self.log("[engine] stopped")

    # ------------------------------------------------------------------
    # Command issuance (single choke point: sign + publish + audit)
    # ------------------------------------------------------------------

    def _issue(self, cmd_type, priority="normal", reason=None,
               audit_event=True, **fields):
        self._cmd_seq += 1
        cmd = {
            "command_id": f"cmd-ai-{int(time.time()*1000)}-{self._cmd_seq}",
            "type": cmd_type,
            "priority": priority,
            "timestamp": time.time(),
            "issued_by": IDENTITY,
            **fields,
        }
        if reason is not None:
            cmd["reason"] = reason
        signed = sign_command(cmd, IDENTITY)
        self.transport.publish("dt/webots/control", signed, qos=1)
        if audit_event:      # heartbeats are high-frequency low-value: skip
            self.audit.append(EVT_CMD_ISSUED, {
                "command_id": signed["command_id"], "type": cmd_type,
                "priority": priority, "reason": reason, "fields": fields,
                "mode": self.mode,
            })
        self.log(f"[engine] ISSUE {cmd_type} prio={priority} "
                 f"reason={reason}")
        return signed

    # ------------------------------------------------------------------
    # Inbound: robot state @20 Hz
    # ------------------------------------------------------------------

    def _on_state(self, client, userdata, state):
        try:
            pose = state.get("pose") or {}
            lidar = state.get("lidar") or {}
            min_d = lidar.get("min_dist")
            speed = state.get("speed", 0.0) or 0.0
            goal = state.get("goal")          # echoed by receiver v2
            if goal:
                self._active_goal = dict(goal, origin="receiver_echo")
        except AttributeError:
            return

        self._last_pose = pose
        self._last_min_d = min_d
        if min_d is None:
            return

        verdict, detail = self.guard.feed(min_d)

        with self._lock:
            if verdict == "TRIGGER":
                self._handle_l1(detail)
            elif verdict == "CONFIRM":
                self._handle_confirm(detail)
            elif verdict == "VETO":
                self._handle_veto(detail)

            # clearance bookkeeping (for HALTED auto-recovery)
            if self.mode == self.HALTED:
                if min_d > self.clear_dist:
                    if self._clear_since is None:
                        self._clear_since = time.time()
                    elif time.time() - self._clear_since >= self.clear_hold:
                        self._begin_recovery(f"clear {self.clear_hold:.0f}s "
                                             f"(min_d={min_d:.2f})")
                else:
                    self._clear_since = None

        # L3 congestion (throttled, runs outside the state lock)
        self._maybe_congestion(pose, speed, min_d)

    # ------------------------------------------------------------------
    # Verdict handlers
    # ------------------------------------------------------------------

    def _handle_l1(self, detail):
        """L1 fired: e-stop NOW, then wait for the L2 verdict."""
        was_recovering = self.mode == self.RECOVERING
        self._issue("estop", priority="emergency",
                    reason={"source": "lidar_guard", "level": "L1",
                            "detail": detail})
        self.audit.append(EVT_ANOMALY_L1, {"detail": detail,
                                            "mode": self.mode})
        if was_recovering or self.mode == self.ARMED:
            # second strike / re-trigger while armed -> no more chances
            self.mode = self.HALTED
            self._clear_since = None
        else:
            self.mode = self.ARMED

    def _handle_confirm(self, detail):
        """L2 confirmed a real anomaly. Stay halted, wait for clearance."""
        self._issue("estop", priority="emergency",
                    reason={"source": "lidar_guard", "level": "L2_CONFIRM",
                            "detail": detail})
        self.audit.append(EVT_ANOMALY_CONFIRM, {"detail": detail})
        self.mode = self.HALTED
        self._clear_since = None

    def _handle_veto(self, detail):
        """L2 says false positive. Resume the active task immediately."""
        self.audit.append(EVT_ANOMALY_VETO, {"detail": detail})
        self._recover(reason={"source": "lidar_guard", "level": "L2_VETO",
                              "detail": detail},
                      speed_factor=1.0)

    def _begin_recovery(self, why):
        self._recover(reason={"source": "auto_recover", "detail": why},
                      speed_factor=self.recover_speed_factor)

    def _recover(self, reason, speed_factor):
        """Re-issue the active goal (ours or the receiver-echoed one)."""
        if not self._active_goal:
            self.mode = self.NORMAL
            self.log("[engine] recover: no active goal, back to NORMAL")
            return
        goal = self._active_goal
        max_speed = max(0.1, float(goal.get("max_speed", 0.5))
                        * speed_factor)
        self._issue("goto", priority="normal", reason=reason,
                    target={"x": goal["x"], "z": goal["z"]},
                    max_speed=round(max_speed, 2))
        self.mode = self.RECOVERING

    # ------------------------------------------------------------------
    # L3: congestion prediction + reroute
    # ------------------------------------------------------------------

    def _maybe_congestion(self, pose, speed, min_d):
        now = time.time()
        if now - self._last_congestion_check < self.congestion_check_period:
            return
        self._last_congestion_check = now
        self.congestion.feed(min_d, speed)
        check = self.congestion.check()
        if not check["congested"]:
            if getattr(self, "_was_congested", False):
                self._was_congested = False
                self.audit.append(EVT_CONGESTION_CLEAR, {})
            return
        self._was_congested = True
        goal = self._active_goal
        if not goal or not pose or self.mode != self.NORMAL:
            return          # only reroute a healthy, moving, tasked robot
        blocked = pose.get("yaw", 0.0)   # frontal sector = current heading
        plan = self.planner.plan(pose, {"x": goal["x"], "z": goal["z"]},
                                 blocked_heading=blocked)
        if not plan["reroute"]:
            return
        wp = plan["waypoint"]
        self._issue("goto", priority="high",
                    reason={"source": "congestion_predictor",
                            "detail": check["reason"]},
                    target=wp, max_speed=0.5)
        # remember the ORIGINAL goal; when the waypoint is reached, the
        # receiver echoes the waypoint as goal -> engine re-issues original
        self._rerouted_from = dict(goal)
        self._active_goal = {"x": wp["x"], "z": wp["z"],
                             "max_speed": 0.5, "origin": "reroute_waypoint"}
        self.audit.append(EVT_REROUTE, {"plan": plan, "check": check,
                                        "original_goal": self._rerouted_from})

    # ------------------------------------------------------------------
    # Inbound: command acks (lifecycle observability)
    # ------------------------------------------------------------------

    def _on_ack(self, client, userdata, ack):
        self.audit.append(EVT_CMD_ACK, {
            "command_id": ack.get("command_id"),
            "state": ack.get("state"),
            "reason": ack.get("reason", ""),
        })
        # waypoint reached during a reroute -> resume the original goal
        if (ack.get("state") == "DONE" and self._rerouted_from
                and ack.get("reason", "").startswith("arrived")):
            goal = self._rerouted_from
            self._rerouted_from = None
            self._issue("goto", priority="normal",
                        reason={"source": "reroute_complete"},
                        target={"x": goal["x"], "z": goal["z"]},
                        max_speed=goal.get("max_speed", 0.5))
            self._active_goal = dict(goal, origin="reroute_resumed")

    # ------------------------------------------------------------------
    # Heartbeat (feeds the receiver's watchdog while AI is online)
    # ------------------------------------------------------------------

    def _heartbeat_loop(self):
        while self._running:
            self._issue("heartbeat", reason=None, audit_event=False)
            time.sleep(self.heartbeat_ms / 1000.0)

    # ------------------------------------------------------------------

    def status(self) -> dict:
        return {
            "mode": self.mode,
            "identity": IDENTITY,
            "active_goal": self._active_goal,
            "last_pose": self._last_pose,
            "last_min_dist": self._last_min_d,
            "l2_calibrated": self.guard.l2.calibrated,
            "audit_tail": self.audit.tail(3),
        }


# ---------------------------------------------------------------------------
# CLI entry
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="Week24 Day4 AI decision engine")
    ap.add_argument("--broker", default="192.168.1.50")
    ap.add_argument("--audit-log", default="logs/audit/audit.jsonl")
    ap.add_argument("--status-every", type=float, default=5.0)
    args = ap.parse_args()

    engine = AIDecisionEngine(
        transport=MQTTTransport(args.broker),
        audit=AuditService(args.audit_log),
    )
    engine.start()
    try:
        while True:
            time.sleep(args.status_every)
            s = engine.status()
            print(json.dumps({
                "mode": s["mode"], "goal": s["active_goal"],
                "min_dist": s["last_min_dist"],
                "l2_calibrated": s["l2_calibrated"],
            }, ensure_ascii=False))
    except KeyboardInterrupt:
        engine.stop()


#!/usr/bin/env python3
"""
webots_receiver_controller_v2.py â€?Day3 receiver + Day4 authentication.

DEPLOY COPY for the local single-machine runtime (webots_runtime/):
only difference vs src/webots_integration is the broker host, which
here defaults to 192.168.1.50 (override with DT_BROKER_HOST env).

Changes vs Day3 (webots_receiver_controller.py):
 1. AUTH FIRST: every inbound command (including E-STOP) must carry a
    valid JWT+HMAC `auth` block (see security.py). Unauthenticated
    commands are rejected with an AUTH_* ack. Rationale: an attacker
    who can inject E-STOPs can DoS the whole fleet, so the safety
    channel is authenticated exactly like the normal channel.
 2. The 20 Hz state publication now echoes the active goto target in
    a `goal` field, so the Day4 AI decision engine can resume tasks
    (human- or AI-issued) after an emergency stop.
 3. Receiver-side auth failures are logged locally and reported
    through the ack stream (`REJECTED` + `AUTH_*` reason) â€?the audit
    chain on the engine side picks them up from there.

Everything else â€?command state machine, LRU dedup, replay window,
watchdog, estop fast-path via threading.Event â€?is Day3 behaviour,
untouched on purpose: the safety core stays stable while Day4 adds
an authentication shell around it.
"""

from controller import Supervisor
import paho.mqtt.client as mqtt
import json, math, time, threading, queue, logging, os
from collections import OrderedDict

from security import verify_command

logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s [%(levelname)s] %(message)s')
log = logging.getLogger("receiver_v2")

# ---------------- configuration ----------------
BROKER_HOST   = os.environ.get("DT_BROKER_HOST", "192.168.1.50")
TOPIC_CONTROL = "dt/webots/control"
TOPIC_ACK     = "dt/webots/ack"
TOPIC_STATE   = "dt/webots/state"

ARENA        = {"x": (-3.5, 3.5), "z": (-2.5, 2.5)}
MAX_SPEED    = 1.2
CMD_TTL      = 10.0
WATCHDOG_MS  = 600
ARRIVE_EPS   = 0.15
K_W          = 4.0
TURN_IN_PLACE = 0.6
STATE_HZ     = 10
WHEEL_RADIUS = 0.045          # differential drive geometry
WHEEL_TRACK  = 0.34           # distance between wheel contact patches


class CommandValidator:
    """Day3 validator: schema -> replay window -> dedup -> expiry -> bounds."""

    def __init__(self):
        self.seen = OrderedDict()

    def validate(self, cmd, now):
        required = ("command_id", "type", "timestamp")
        for k in required:
            if k not in cmd:
                return False, f"MISSING_FIELD:{k}"
        if cmd["type"] not in ("goto", "set_velocity", "estop", "heartbeat"):
            return False, "BAD_TYPE"
        if abs(now - cmd["timestamp"]) > CMD_TTL:
            return False, "REPLAY_WINDOW"
        cid = cmd["command_id"]
        if cid in self.seen:
            return False, "DUPLICATE"
        self.seen[cid] = now
        if len(self.seen) > 128:
            self.seen.popitem(last=False)
        if "expires_at" in cmd and now > cmd["expires_at"]:
            return False, "EXPIRED"
        if cmd["type"] == "goto":
            t = cmd.get("target", {})
            tx, tz = t.get("x"), t.get("z")
            if tx is None or tz is None:
                return False, "MISSING_TARGET"
            if not (ARENA["x"][0] <= tx <= ARENA["x"][1]
                    and ARENA["z"][0] <= tz <= ARENA["z"][1]):
                return False, "OUT_OF_BOUNDS"
        return True, "OK"


class WebotsReceiverControllerV2(Supervisor):

    def __init__(self):
        super().__init__()
        self.timestep = int(self.getBasicTimeStep())

        self.robot_node = self.getFromDef("DELIVERY_ROBOT")
        self.t_field = self.robot_node.getField("translation")
        self.r_field = self.robot_node.getField("rotation")

        # LiDAR device: lookup + enable ONCE, cache the handle
        # (adjust the name list to your robot's actual device DEF names)
        self.lidar = None
        for name in ("lidar", "front_lidar", "hokuyo"):
            try:
                dev = self.getDevice(name)
                if dev is not None:
                    dev.enable(self.timestep)
                    self.lidar = dev
                    log.info("LiDAR device '%s' enabled", name)
                    break
            except Exception:
                continue

        # Differential drive motors: velocity mode, zero initial speed
        self.left_motor = None
        self.right_motor = None
        for mname in ("left_wheel_motor", "right_wheel_motor"):
            try:
                m = self.getDevice(mname)
                if m is not None:
                    m.setPosition(float('inf'))
                    m.setVelocity(0.0)
                    if "left" in mname:
                        self.left_motor = m
                    else:
                        self.right_motor = m
            except Exception:
                continue
        log.info("drive motors: left=%s right=%s",
                 self.left_motor is not None,
                 self.right_motor is not None)

        self.cmd_queue = queue.Queue()
        self.estop_event = threading.Event()
        self.estop_cmd = None
        self.validator = CommandValidator()
        self.current_cmd = None
        self.last_msg_time = time.time()
        self.watchdog_fired = False
        self.last_state_pub = 0.0
        self.auth_failures = 0          # Day4 metric

        self.mqtt = mqtt.Client()
        self.mqtt.on_message = self._on_message
        self.mqtt.connect(BROKER_HOST, 1883)
        self.mqtt.loop_start()
        self.mqtt.subscribe(TOPIC_CONTROL)
        log.info("receiver v2 up (authenticated control channel, broker=%s)",
                 BROKER_HOST)

    # ================= MQTT callback (network thread) =================

    def _on_message(self, client, userdata, msg):
        if msg.topic != TOPIC_CONTROL:
            return
        try:
            cmd = json.loads(msg.payload)
        except (ValueError, TypeError):
            return

        # ---- Day4: authenticate EVERYTHING before any fast path ----
        ok, reason, identity = verify_command(cmd)
        if not ok:
            self.auth_failures += 1
            log.warning("AUTH_FAIL %s (claimed=%s) failures=%d",
                        reason, identity, self.auth_failures)
            if isinstance(cmd, dict) and "command_id" in cmd:
                self._ack(cmd["command_id"], "REJECTED", reason)
            return

        self.last_msg_time = time.time()
        # estop fast path: signed, verified, then straight to the Event
        if cmd.get("type") == "estop" or cmd.get("priority") == "emergency":
            self.estop_cmd = cmd
            self.estop_event.set()
            return
        self.cmd_queue.put(cmd)

    # ================= ack =================

    def _ack(self, cmd_id, state, reason=""):
        pose = self._pose()
        self.mqtt.publish(TOPIC_ACK, json.dumps({
            "command_id": cmd_id, "state": state, "reason": reason,
            "pose": {"x": round(pose["x"], 3), "z": round(pose["z"], 3),
                     "yaw": round(pose["yaw"], 3)},
            "timestamp": time.time(),
        }), qos=0)

    # ================= pose =================

    def _pose(self):
        x, _, z = self.t_field.getSFVec3f()
        _, ay, _, ang = self.r_field.getSFRotation()
        yaw = ang if ay >= 0 else -ang
        return {"x": x, "z": z, "yaw": yaw}

    # ================= main loop =================

    def run(self):
        while self.step(self.timestep) != -1:
            if self.estop_event.is_set():
                self._handle_estop()
            self._drain_commands()
            self._execute_current()
            self._watchdog()
            self._maybe_publish_state()

    def _handle_estop(self):
        self._set_drive(0.0, 0.0)
        if self.current_cmd:
            self._ack(self.current_cmd["command_id"], "PREEMPTED", "estop")
        self.current_cmd = None
        while not self.cmd_queue.empty():
            try:
                stale = self.cmd_queue.get_nowait()
                self._ack(stale["command_id"], "REJECTED", "estop_flushed")
            except queue.Empty:
                break
        if self.estop_cmd:
            self._ack(self.estop_cmd["command_id"], "DONE", "estopped")
        self.estop_cmd = None
        self.estop_event.clear()

    def _drain_commands(self):
        while True:
            try:
                cmd = self.cmd_queue.get_nowait()
            except queue.Empty:
                return
            now = time.time()
            if cmd["type"] == "heartbeat":
                continue
            ok, reason = self.validator.validate(cmd, now)
            if not ok:
                self._ack(cmd["command_id"], "REJECTED", reason)
                continue
            if self.current_cmd is not None:
                old_p = self.current_cmd.get("priority", "normal")
                new_p = cmd.get("priority", "normal")
                if new_p == "high" and old_p == "normal":
                    self._ack(self.current_cmd["command_id"], "PREEMPTED",
                              "superseded_by_high")
                else:
                    self._ack(cmd["command_id"], "REJECTED", "BUSY")
                    continue
            self.current_cmd = cmd
            self._ack(cmd["command_id"], "EXECUTING")

    def _set_drive(self, v, w):
        """Differential-drive wheel speeds from body (v, w).

        v: forward speed along the body heading [m/s]
        w: yaw rate [rad/s] (positive = yaw increases)
        Wheel axis is +z (NUE): positive wheel omega drives the body
        backwards (-x), hence the sign flip on the wheel velocities.
        """
        if self.left_motor is None or self.right_motor is None:
            return
        vl = -(v - w * WHEEL_TRACK / 2.0) / WHEEL_RADIUS
        vr = -(v + w * WHEEL_TRACK / 2.0) / WHEEL_RADIUS
        self.left_motor.setVelocity(vl)
        self.right_motor.setVelocity(vr)

    def _execute_current(self):
        cmd = self.current_cmd
        if cmd is None:
            return
        pose = self._pose()
        if cmd["type"] == "set_velocity":
            v = min(cmd.get("speed", 0.0), MAX_SPEED)
            self._set_drive(v, 0.0)
            self._ack(cmd["command_id"], "DONE")
            self.current_cmd = None
            return
        if cmd["type"] == "goto":
            t = cmd["target"]
            speed = min(cmd.get("max_speed", 0.5), MAX_SPEED)
            dx, dz = t["x"] - pose["x"], t["z"] - pose["z"]
            dist = math.hypot(dx, dz)
            if dist < ARRIVE_EPS:
                self._set_drive(0.0, 0.0)
                self._ack(cmd["command_id"], "DONE", f"arrived,d={dist:.2f}m")
                self.current_cmd = None
                return
            tx, tz = dx / dist, dz / dist
            yaw = pose["yaw"]
            fx, fz = math.cos(yaw), -math.sin(yaw)
            cross = fx * tz - fz * tx
            dot = fx * tx + fz * tz
            w = -K_W * cross
            v = speed if dot > math.cos(TURN_IN_PLACE) else 0.0
            self._set_drive(v, w)

    def _watchdog(self):
        if time.time() - self.last_msg_time > WATCHDOG_MS / 1000.0:
            if self.current_cmd is not None and not self.watchdog_fired:
                self._set_drive(0.0, 0.0)
                self._ack(self.current_cmd["command_id"], "FAILED",
                          "WATCHDOG_TIMEOUT")
                self.current_cmd = None
                self.watchdog_fired = True
        else:
            self.watchdog_fired = False

    def _maybe_publish_state(self):
        now = time.time()
        if now - self.last_state_pub < 1.0 / STATE_HZ:
            return
        self.last_state_pub = now
        p = self._pose()
        # Day4: echo the active goto target so the AI engine can resume
        # interrupted tasks (cross-owner task recovery)
        goal = None
        if self.current_cmd and self.current_cmd["type"] == "goto":
            t = self.current_cmd["target"]
            goal = {"x": t["x"], "z": t["z"],
                    "max_speed": self.current_cmd.get("max_speed", 0.5)}
        self.mqtt.publish(TOPIC_STATE, json.dumps({
            "source": "webots", "timestamp": now,
            "pose": {"x": p["x"], "y": 0.0, "z": p["z"], "yaw": p["yaw"]},
            "speed": self._current_speed(),
            "lidar": self._lidar_summary(),
            "goal": goal,
            "cmd": (self.current_cmd["command_id"]
                    if self.current_cmd else None),
            "mode": ("executing" if self.current_cmd
                     else "estop" if self.watchdog_fired else "idle"),
            "auth_failures": self.auth_failures,
        }), qos=0)

    # ---------- sensor helpers (wire to your robot's devices) ----------

    def _current_speed(self):
        """Ground speed magnitude from the velocity field (m/s)."""
        try:
            v = self.robot_node.getVelocity()
            return round(math.hypot(v[0], v[2]), 3)
        except Exception:
            return 0.0

    def _lidar_summary(self):
        """Min frontal distance from the robot's LiDAR device (m).

        Returns {"min_dist": m | None}. None means 'no LiDAR available'
        â€?the AI engine treats None as 'no data' and skips detection.
        """
        if self.lidar is None:
            return {"min_dist": None}
        try:
            ranges = self.lidar.getRangeImage()
            valid = [r for r in ranges if math.isfinite(r)]
            return {"min_dist": round(min(valid), 3) if valid else None}
        except Exception:
            return {"min_dist": None}

if __name__ == "__main__":
    WebotsReceiverControllerV2().run()

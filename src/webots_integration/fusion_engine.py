"""
fusion_engine.py — Multi-source fusion: physical Arduino ultrasonic +
virtual Webots LiDAR (Week24 Day5).

The third leg of the Week24 integration story:
    Day3 : human  -> robot  (bidirectional control channel)
    Day4 : AI     -> robot  (autonomous decision loop)
    Day5 : world  -> twin   (a physical sensor feeds the virtual world)

Subscribes : dt/webots/state      (robot pose + LiDAR, ~10 Hz)
             dt/sensor/ultrasonic (signed HC-SR04 frames, ~5 Hz)
Publishes  : dt/fusion/world      (unified world model, <=20 Hz)

World model (published on dt/fusion/world)
-------------------------------------------
    {
      "ts": <float bridge wall clock>,
      "robot":   {"x", "z", "yaw", "speed"},        # from Webots
      "lidar":   {"min_dist", "merged_min_dist",
                  "src", "age_s"},                   # raw + fused
      "obstacle":{"x", "z", "dist_mm", "age_s"},    # from Arduino
      "sources": {"webots": "OK|STALE|OFFLINE",
                  "arduino": "OK|STALE|OFFLINE"},
      "cross":   {"state": "AGREE|DISAGREE|SKIP",
                  "expected_m", "measured_m"}
    }

Design decisions (interview material)
-------------------------------------
1. INTEGER signature payload. HMAC bytes must match exactly on both
   ends; AVR's printf has no %f and float formatting differs across
   platforms — so the signed payload is "src|seq|ts_ms|dist_mm" with
   integers only, and the JSON carries the very same integers.
   Never sign floats.
2. Timestamp responsibility split. The UNO has no RTC: ts_ms is a
   device-uptime reference only. The replay window is checked against
   the BRIDGE's wall clock (bridge_ts), and replay proper is stopped
   by strict seq monotonicity (a replayed frame has a smaller seq).
3. Physical -> virtual injection. The ultrasonic reading is mapped to
   a movable obstacle inside Webots (webots_obstacle_injector.py): a
   real hand in front of the sensor becomes an obstacle the virtual
   LiDAR must see. The cross-check below then verifies it actually did.
4. Cross-validation. When the obstacle lies in the robot's frontal
   sector, the expected LiDAR distance is computable from the obstacle
   position and the robot pose. A persistent expected-vs-measured gap
   means the virtual sensor drifted or the twin desynced -> DISAGREE.
5. Degraded mode. lidar.merged_min_dist falls back to the ultrasonic
   estimate when Webots is STALE/OFFLINE (src="fusion-fallback"), so
   consumers built on Day4 semantics keep a frontal distance even
   with the simulation down. The safety chain degrades; it does not
   break.
"""

import hashlib
import hmac
import math
import time

from security import COMMAND_SECRET
from ai_decision_engine import MQTTTransport   # production transport

# ---------------------------------------------------------------------------
# Topics / identity
# ---------------------------------------------------------------------------

TOPIC_WEBOTS_STATE = "dt/webots/state"
TOPIC_SENSOR_US    = "dt/sensor/ultrasonic"
TOPIC_FUSION_WORLD = "dt/fusion/world"

SENSOR_SOURCE = "arduino:hcsr04"

# ---------------------------------------------------------------------------
# Tunables
# ---------------------------------------------------------------------------

STALE_AFTER_S   = 2.0     # no frame for 2 s -> source STALE
OFFLINE_AFTER_S = 5.0     # no frame for 5 s -> source OFFLINE

SENSOR_WINDOW_S = 10.0    # replay window on the bridge wall clock
SENSOR_MAX_MM   = 5000    # sanity ceiling for accepted frames

# obstacle mapping (must match webots_obstacle_injector / Day3 ARENA)
ARENA = {"x": (-3.5, 3.5), "z": (-2.5, 2.5)}
US_MIN_MM  = 100          # closer than this: echo unreliable -> hide
US_MAX_MM  = 3500         # farther than this: out of arena reach -> hide
MAP_Z      = 0.0          # the obstacle slides along z=0, x = distance
MAP_MARGIN = 0.25         # keep the box away from the arena walls

# cross validation
CROSS_SECTOR_COS = 0.5    # |cos(angle)| > 0.5 -> frontal +/-60 deg sector
CROSS_TOL_M      = 0.40   # |expected - measured| tolerance

WORLD_MIN_INTERVAL_S = 0.05   # cap world publishes at 20 Hz


def sensor_payload_str(src: str, seq: int, ts_ms: int, dist_mm: int) -> str:
    """Canonical integer-only string signed on BOTH ends (decision #1).

    Must byte-match the firmware's snprintf in arduino_ultrasonic_v3.ino.
    """
    return f"{src}|{seq}|{ts_ms}|{dist_mm}"


def sign_sensor_frame(src, seq, ts_ms, dist_mm, secret=COMMAND_SECRET) -> str:
    """Helper that reproduces the firmware's HMAC-SHA256 hex signature
    (used by tests and by deployment sanity checks)."""
    payload = sensor_payload_str(src, seq, ts_ms, dist_mm)
    return hmac.new(secret.encode(), payload.encode(),
                    hashlib.sha256).hexdigest()


# ---------------------------------------------------------------------------
# Sensor verification (the sensor leg of the security model)
# ---------------------------------------------------------------------------

class SensorVerifier:
    """HMAC-SHA256 + strict seq monotonicity + bridge-time replay window.

    Checks are ordered cheap-first: fields -> window -> seq -> HMAC.
    `_max_seq` only advances after a frame passes EVERYTHING, so junk
    frames cannot poison the monotonicity state.
    """

    def __init__(self, secret=COMMAND_SECRET, window_s=SENSOR_WINDOW_S):
        self._secret = secret.encode() if isinstance(secret, str) else secret
        self._window = window_s
        self._max_seq = None

    def verify(self, msg, now=None):
        """Verify one ultrasonic frame (parsed JSON + bridge_ts).
        Returns (ok, reason)."""
        now = time.time() if now is None else now
        try:
            src = msg["src"]
            seq = int(msg["seq"])
            ts_ms = int(msg["ts_ms"])
            dist_mm = int(msg["dist_mm"])
            sig = str(msg["sig"]).lower()
            bridge_ts = float(msg["bridge_ts"])
        except (KeyError, TypeError, ValueError):
            return False, "SENSOR_BAD_FIELDS"
        if src != SENSOR_SOURCE:
            return False, "SENSOR_BAD_SRC"
        if abs(now - bridge_ts) > self._window:
            return False, "SENSOR_REPLAY_WINDOW"
        if self._max_seq is not None and seq <= self._max_seq:
            return False, "SENSOR_SEQ_REGRESSION"
        payload = sensor_payload_str(src, seq, ts_ms, dist_mm)
        expected = hmac.new(self._secret, payload.encode(),
                            hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, sig):
            return False, "SENSOR_BAD_HMAC"
        if dist_mm < 0 or dist_mm > SENSOR_MAX_MM:
            return False, "SENSOR_RANGE"
        self._max_seq = seq
        return True, "OK"


# ---------------------------------------------------------------------------
# Source liveness
# ---------------------------------------------------------------------------

class SourceHealth:
    """Per-source liveness: OK -> STALE -> OFFLINE by message age."""

    def __init__(self, stale_after_s=STALE_AFTER_S,
                 offline_after_s=OFFLINE_AFTER_S):
        self.stale_after = stale_after_s
        self.offline_after = offline_after_s
        self.last_ts = None

    def observe(self, ts):
        self.last_ts = ts

    def state(self, now):
        if self.last_ts is None:
            return "OFFLINE"
        age = now - self.last_ts
        if age >= self.offline_after:
            return "OFFLINE"
        if age >= self.stale_after:
            return "STALE"
        return "OK"


# ---------------------------------------------------------------------------
# Physical -> virtual mapping
# ---------------------------------------------------------------------------

class ObstacleMapper:
    """Ultrasonic millimetres -> obstacle coordinates inside the arena.

    The sensor looks along +x from outside the arena edge, so reading d
    (metres) places the obstacle at x=d, z=MAP_Z, clamped to the arena
    minus a margin. Readings outside [min_mm, max_mm] hide the obstacle
    (the injector parks the box outside the arena in that case)."""

    def __init__(self, arena=ARENA, z=MAP_Z, margin=MAP_MARGIN,
                 min_mm=US_MIN_MM, max_mm=US_MAX_MM):
        self.arena = arena
        self.z = z
        self.margin = margin
        self.min_mm = min_mm
        self.max_mm = max_mm

    def map(self, dist_mm):
        """Returns {"x","z","dist_mm"} or None (hidden)."""
        if dist_mm < self.min_mm or dist_mm > self.max_mm:
            return None
        x = dist_mm / 1000.0
        lo = self.arena["x"][0] + self.margin
        hi = self.arena["x"][1] - self.margin
        x = max(lo, min(hi, x))
        return {"x": round(x, 3), "z": self.z, "dist_mm": dist_mm}


# ---------------------------------------------------------------------------
# Cross validation (physical ground truth vs virtual LiDAR)
# ---------------------------------------------------------------------------

class CrossValidator:
    """Decision #4: verify the virtual LiDAR actually sees the obstacle
    the physical sensor injected.

    When the obstacle is inside the robot's frontal +/-60 deg sector,
    the expected frontal distance is |robot -> obstacle|; a gap larger
    than CROSS_TOL_M against the measured LiDAR min_dist flags
    DISAGREE (virtual sensor drift / twin desync)."""

    def __init__(self, tol_m=CROSS_TOL_M, sector_cos=CROSS_SECTOR_COS):
        self.tol = tol_m
        self.sector_cos = sector_cos

    def check(self, robot, obstacle, lidar_min_dist):
        if obstacle is None or robot is None or lidar_min_dist is None:
            return {"state": "SKIP", "expected_m": None,
                    "measured_m": lidar_min_dist}
        dx = obstacle["x"] - robot["x"]
        dz = obstacle["z"] - robot["z"]
        dist = math.hypot(dx, dz)
        if dist < 1e-6:
            return {"state": "SKIP", "expected_m": None,
                    "measured_m": lidar_min_dist}
        # Webots yaw convention: forward = (cos yaw, -sin yaw) (Day3)
        fx, fz = math.cos(robot["yaw"]), -math.sin(robot["yaw"])
        cos_a = (fx * dx + fz * dz) / dist
        if cos_a < self.sector_cos:
            return {"state": "SKIP", "expected_m": None,
                    "measured_m": lidar_min_dist}
        exp = round(dist, 3)
        if abs(dist - lidar_min_dist) > self.tol:
            return {"state": "DISAGREE", "expected_m": exp,
                    "measured_m": lidar_min_dist}
        return {"state": "AGREE", "expected_m": exp,
                "measured_m": lidar_min_dist}


# ---------------------------------------------------------------------------
# The engine
# ---------------------------------------------------------------------------

class FusionEngine:
    """Consumes both sources and produces the unified world model.

    Transport-agnostic (same MQTT/Loopback contract as the Day4
    decision engine) and clock-injectable for tests: every time-based
    decision can be evaluated at an explicit `now`."""

    def __init__(self, transport, verifier=None, mapper=None,
                 cross=None, health=None, clock=None):
        self.clock = clock or time.time   # injectable for tests
        self.transport = transport
        self.verifier = verifier or SensorVerifier()
        self.mapper = mapper or ObstacleMapper()
        self.cross = cross or CrossValidator()
        hkw = health or {}
        self.webots_health = SourceHealth(**hkw)
        self.arduino_health = SourceHealth(**hkw)
        self._robot = None          # last robot state (from Webots)
        self._state_ts = None       # wall clock of that state frame
        self._lidar_min = None      # raw LiDAR min_dist
        self._obstacle = None       # mapped obstacle (from Arduino)
        self._obstacle_ts = None    # bridge_ts of that frame
        self._last_pub = 0.0
        self.stats = {"us_accepted": 0, "us_rejected": 0,
                      "world_published": 0}
        transport.subscribe(TOPIC_WEBOTS_STATE, self._on_webots_state)
        transport.subscribe(TOPIC_SENSOR_US, self._on_ultrasonic)

    # ---------------- callbacks (transport thread) ----------------

    def _on_webots_state(self, client, userdata, msg):
        try:
            pose = msg["pose"]
            robot = {"x": float(pose["x"]), "z": float(pose["z"]),
                     "yaw": float(pose.get("yaw", 0.0)),
                     "speed": float(msg.get("speed", 0.0))}
            lidar = msg.get("lidar") or {}
            min_dist = lidar.get("min_dist")
        except (KeyError, TypeError, ValueError):
            return
        self._robot = robot
        self._lidar_min = None if min_dist is None else float(min_dist)
        self._state_ts = float(msg.get("timestamp", time.time()))
        self.webots_health.observe(self._state_ts)
        self.publish_world(force=False)

    def _on_ultrasonic(self, client, userdata, msg):
        ok, _reason = self.verifier.verify(msg, now=self.clock())
        if not ok:
            self.stats["us_rejected"] += 1
            return
        self.stats["us_accepted"] += 1
        self._obstacle = self.mapper.map(int(msg["dist_mm"]))
        self._obstacle_ts = float(msg["bridge_ts"])
        self.arduino_health.observe(self._obstacle_ts)
        self.publish_world(force=False)

    # ---------------- world model ----------------

    def world_model(self, now=None):
        now = time.time() if now is None else now
        w_state = self.webots_health.state(now)
        a_state = self.arduino_health.state(now)

        robot = dict(self._robot) if self._robot else None

        obstacle = None
        if self._obstacle is not None and a_state != "OFFLINE":
            obstacle = dict(self._obstacle)
            obstacle["age_s"] = (round(now - self._obstacle_ts, 3)
                                 if self._obstacle_ts is not None else None)

        cross = self.cross.check(self._robot, self._obstacle,
                                 self._lidar_min)

        # merged LiDAR: raw when Webots is OK, ultrasonic fallback
        # otherwise (decision #5)
        if w_state == "OK" and self._lidar_min is not None:
            merged, src = self._lidar_min, "webots"
        elif obstacle is not None and cross["expected_m"] is not None:
            merged, src = cross["expected_m"], "fusion-fallback"
        else:
            merged, src = None, "none"

        lidar = {
            "min_dist": self._lidar_min,
            "merged_min_dist": merged,
            "src": src,
            "age_s": (round(now - self._state_ts, 3)
                      if self._state_ts is not None else None),
        }
        return {
            "ts": round(now, 3),
            "robot": robot,
            "lidar": lidar,
            "obstacle": obstacle,
            "sources": {"webots": w_state, "arduino": a_state},
            "cross": cross,
        }

    def publish_world(self, force=True, now=None):
        """Publish the world model (throttled to WORLD_MIN_INTERVAL_S
        unless force=True). Returns the published model."""
        now = self.clock() if now is None else now
        if not force and now - self._last_pub < WORLD_MIN_INTERVAL_S:
            return None
        self._last_pub = now
        model = self.world_model(now=now)
        self.transport.publish(TOPIC_FUSION_WORLD, model, qos=0)
        self.stats["world_published"] += 1
        return model


# ---------------------------------------------------------------------------
# CLI (runs on the Raspberry Pi next to the broker)
# ---------------------------------------------------------------------------

def main():
    import argparse
    ap = argparse.ArgumentParser(
        description="Multi-source fusion engine (Week24 Day5)")
    ap.add_argument("--broker", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=1883)
    ap.add_argument("--pump", type=float, default=2.0,
                    help="fallback publish interval (s); source state "
                         "changes surface even without new frames")
    args = ap.parse_args()

    transport = MQTTTransport(args.broker, args.port)
    engine = FusionEngine(transport)
    transport.start()
    print(f"[fusion] sub {TOPIC_WEBOTS_STATE} + {TOPIC_SENSOR_US}, "
          f"pub {TOPIC_FUSION_WORLD} — Ctrl+C to stop")
    try:
        while True:
            time.sleep(args.pump)
            model = engine.publish_world(force=True)
            st = model["sources"]
            print(f"[fusion] webots={st['webots']} arduino={st['arduino']} "
                  f"us_ok={engine.stats['us_accepted']} "
                  f"us_rej={engine.stats['us_rejected']} "
                  f"cross={model['cross']['state']}")
    except KeyboardInterrupt:
        pass
    finally:
        transport.stop()


if __name__ == "__main__":
    main()

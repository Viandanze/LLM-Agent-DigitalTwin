# webots_integration — Week24: Webots × Digital Twin (Day3-Day5)

Day3 built the bidirectional control channel, Day4 put the AI in the
driver's seat, Day5 feeds the twin from the physical world.

## Week24 Day4: AI Decision Loop

Autonomous decision layer on top of the Day3 bidirectional control
channel. The AI engine watches the robot state stream, detects danger
(two-stage LiDAR guard), predicts congestion (ARIMA/linear forecast),
and issues signed commands through the SAME safety channel a human
operator uses.

```
                    ┌────────────────────────────────────┐
                    │  AI Decision Engine                │
                    │  ai_decision_engine.py             │
                    │  NORMAL→ARMED→HALTED→RECOVERING    │
                    └───┬─────────────────────▲──────────┘
        dt/webots/state│                     │dt/webots/ack
      (pose/speed/lidar/goal)                │
                        ▼                     │
                ┌──────────────────┐          │
                │   MQTT Broker    │──────────┘
                └───┬──────────────┘
        dt/webots/control │ (JWT+HMAC signed, QoS 1)
                           ▼
                ┌──────────────────────────────┐
                │ webots_receiver_controller_v2│
                │ verify → validate → execute  │
                └──────────────────────────────┘
        every decision → audit_service.py (hash-chained JSONL)
```

### Day4 Modules

| File | Role |
|---|---|
| `security.py` | JWT(HS256) + HMAC-SHA256 command auth. Stdlib only. |
| `lidar_anomaly.py` | L1 instant detector (EWMA jump + hard-min, <1ms) and L2 autoencoder confirmation (torch LSTM-AE with numpy fallback). |
| `congestion_predictor.py` | Distance forecast (statsmodels ARIMA with linear fallback) + waypoint reroute planner. |
| `audit_service.py` | Append-only hash-chained JSONL audit log, crash-resumable, tamper-evident. |
| `ai_decision_engine.py` | The decision loop. MQTT or loopback transport. |
| `webots_receiver_controller_v2.py` | Day3 receiver + auth-first ingress + goal echo in state. |
| `test_day4_ai_closed_loop.py` | 21 tests. Runs with NO broker and NO Webots. |

### Day4 Quick start (no hardware, no broker)

```bash
cd src/webots_integration
python test_day4_ai_closed_loop.py -v     # full suite
```

The end-to-end tests drive the real engine over an in-memory
transport: healthy stream → obstacle → signed E-STOP → L2 verdict →
recovery. They assert the audit chain and that every issued command
passes `verify_command`.

### Deployment topology

```
Raspberry Pi 5   : mosquitto broker (192.168.1.50) + AI engine
Laptop           : Webots (receiver v2 as Supervisor controller)
```

```bash
# 0) shared secret on BOTH machines (default is dev-only!)
export DT_COMMAND_SECRET="$(openssl rand -hex 32)"

# 1) laptop — Webots: use webots_receiver_controller_v2.py as the
#    Supervisor controller (replace Day3's receiver)
#    (adjust the LiDAR device name list in __init__ to your robot)

# 2) Raspberry Pi — start the engine
python src/webots_integration/ai_decision_engine.py --broker 192.168.1.50

# 3) watch the audit chain grow
tail -f logs/audit/audit.jsonl | python -m json.tool

# 4) verify the chain after an experiment session
python -c "from audit_service import AuditService; \
print(AuditService('logs/audit/audit.jsonl').verify_chain())"
```

### MQTT topics

| Topic | Direction | QoS | Payload highlights |
|---|---|---|---|
| `dt/webots/state` | robot→engine | 0 | pose, speed, `lidar.min_dist`, **`goal` (v2 echo)** |
| `dt/webots/control` | engine/web→robot | 1 | command + `auth{jwt,sig}` (v2 REQUIRED) |
| `dt/webots/ack` | robot→engine | 1 | command lifecycle (Day3 state machine) |

### Day4 Security model

* Every command — **including E-STOP** — must carry `auth.jwt` +
  `auth.sig`. Unauthenticated safety commands are REJECTED (a
  forgeable E-STOP channel is a fleet-wide DoS primitive).
* JWT `jti` is bound to `command_id`: a token authorizes exactly one
  command. Tokens expire in 15 s.
* HMAC covers the canonical JSON body: any post-signing field edit
  breaks the signature.
* Identity whitelist: `ai:decision-engine`, `webui:admin`, `cli:bruce`.
* Set `DT_COMMAND_SECRET` via environment on both sides; rotate by
  changing it everywhere and restarting.

### Engine state machine

```
NORMAL ──L1 trigger──► ARMED ──L2 confirm──► HALTED
  ▲                     │                        │ clearance > 1.5 m for 5 s
  │                     └──L2 veto──► recovery   ▼
  └────────── goal reached ◄────────────── RECOVERING (half speed)
```

* `ARMED`: E-STOP already sent. L2 verdict window = one autoencoder
  window of post-event frames.
* `HALTED`: real danger. Auto-recovery only after sustained clearance.
* `RECOVERING`: half-speed re-issue of the active goal (works for
  human-issued goals too — the receiver v2 echoes them).
* A second L1 trigger while ARMED/RECOVERING skips the verdict and
  goes straight to HALTED (anti-oscillation: two strikes, stay down).

### Day4 Design decisions (interview material)

1. **AI and human share one safety channel** — the engine's E-STOP is
   a normal signed command, no back door. Same wire, same validator,
   same state machine.
2. **Two-stage detection**: fast reactive layer (EWMA jump, <1ms)
   brakes first; slow confirm layer (autoencoder over a full window)
   sorts truth from glitch afterwards. False positives cost a few
   seconds; collisions cost hardware.
3. **Shape + level redundancy in L2**: an autoencoder alone cannot
   see a level shift (a steady 0.3 m wall is perfectly 'predictable'),
   so the verdict uses both reconstruction error and absolute distance.
4. **Hash-chained audit**: every decision is a JSONL record whose hash
   covers the previous record's hash — editing history breaks the
   tail. Incident forensics: 'WHO told the robot to stop' is now a
   queryable fact.

---

## Week24 Day5: Multi-source fusion (Arduino × Webots)

Day5 closes the physical loop: a real HC-SR04 in front of your hand
feeds the virtual world.

```
    UNO + HC-SR04 (5 Hz, HMAC-signed integer frames)
        -> arduino_sensor_bridge.py   (serial -> MQTT, verified HERE)
        -> fusion_engine.py           (unify + cross-check + publish)
        -> dt/fusion/world
        -> webots_obstacle_injector.py (lerps a physics box in Webots)
        -> virtual LiDAR sees it -> Day4 engine reacts (E-STOP etc.)
```

Your hand in front of the sensor becomes an obstacle the virtual
robot must brake for. That is the demo.

### Day5 Modules

| File | Role |
|---|---|
| `fusion_engine.py` | Fusion core: verifier / source health / obstacle mapper / cross-validator / world model publisher. |
| `arduino_ultrasonic_v3.ino` | UNO firmware: 3-ping median HC-SR04, integer-only HMAC-SHA256 telemetry (embedded SHA-256, no external crypto lib). |
| `arduino_sensor_bridge.py` | Serial -> MQTT bridge on the Pi; stamps `bridge_ts`, verifies before publish. |
| `webots_obstacle_injector.py` | Webots Supervisor: creates and lerps a physics box to the fused obstacle position. |
| `test_day5_fusion.py` | 21+ tests: no Arduino, no broker, no Webots. |

### Day5 Security model (sensor leg)

* Frames are HMAC-SHA256 signed over the INTEGER payload
  `src|seq|ts_ms|dist_mm` — never floats: AVR printf has no `%f` and
  float formatting differs across platforms, which would silently
  break signatures.
* The UNO has no RTC: the replay window is checked against the
  bridge's wall clock (`bridge_ts`), and replay proper is stopped by
  strict seq monotonicity.
* Verification happens in the bridge — an unverified frame never
  reaches the broker.
* Same shared secret as the command channel (`DT_COMMAND_SECRET`);
  rotate everywhere at once (firmware #define + env on the Pi).

Firmware-side sanity check after flashing (golden vector recipe):

```bash
python -c "from fusion_engine import sign_sensor_frame as s; \
print(s('arduino:hcsr04', 42, 123456, 834))"
# paste the same src|seq|ts_ms|dist_mm into the firmware or a test
# frame and compare the hex digests — they must match exactly.
```

### Day5 Quick start (no hardware, no broker)

```bash
cd src/webots_integration
python test_day5_fusion.py -v        # 22 tests
```

### Run the fusion demo (full stack)

```
Raspberry Pi 5 : broker + bridge + fusion engine
Laptop         : Webots (receiver v2 + obstacle injector) + Arduino IDE
Arduino UNO    : arduino_ultrasonic_v3.ino (TRIG=3, ECHO=4)
```

```bash
# 0) secret must match in THREE places:
#    firmware #define, Pi env (DT_COMMAND_SECRET), Web panel env
export DT_COMMAND_SECRET="$(openssl rand -hex 32)"

# 1) flash the UNO from the Arduino IDE (needs the NewPing library),
#    wave a hand in front of the HC-SR04

# 2) Pi — bridge and fusion engine
python arduino_sensor_bridge.py --port /dev/ttyUSB0 --broker 192.168.1.50
python fusion_engine.py --broker 192.168.1.50

# 3) laptop — Webots: receiver v2 as the robot's Supervisor controller,
#    webots_obstacle_injector.py as a SECOND Supervisor (add a Robot
#    node with supervisor TRUE, or merge both loops into one file)

# 4) watch the world model
mosquitto_sub -t dt/fusion/world -v

# 5) the demo: hand closer than ~1 m to the sensor ->
#    box slides into the arena -> LiDAR spike -> Day4 E-STOP.
#    Check logs/audit/audit.jsonl afterwards for the decision trail.
```

### Fusion world model (dt/fusion/world)

| Field | Meaning |
|---|---|
| `robot` | Last Webots pose/speed (may be stale — check `sources`). |
| `lidar.min_dist` | Raw virtual LiDAR reading. |
| `lidar.merged_min_dist` | Raw when Webots is OK; falls back to the ultrasonic estimate when the simulation is STALE/OFFLINE (`src` tells which). |
| `obstacle` | Physical obstacle position inside the arena (hidden when Arduino is OFFLINE or out of range). |
| `sources` | Per-source liveness: `OK` / `STALE` / `OFFLINE`. |
| `cross` | Physical-vs-virtual cross-check: `AGREE` / `DISAGREE` / `SKIP` (obstacle outside the frontal sector). |

### Day5 Design decisions (interview material)

1. **Integer-only signatures** — the signed payload is
   `src|seq|ts_ms|dist_mm`; floats are never signed because AVR has
   no `%f` and formatting differs everywhere.
2. **Timestamp responsibility split** — the UNO cannot attest "when",
   so the bridge owns the wall clock; replay is stopped by seq
   monotonicity, not by trusting the device clock.
3. **Physical -> virtual injection with lerp** — the box glides
   (~0.15/step) instead of teleporting; a teleporting box would be a
   LiDAR glitch, not an obstacle. Fast hand waves still trip the L1
   jump detector between samples.
4. **Cross-validation** — the obstacle position and robot pose give
   an EXPECTED LiDAR distance; a persistent gap vs the measured one
   flags `DISAGREE` (virtual sensor drift / twin desync) instead of
   failing silently.
5. **Degraded safety chain** — `merged_min_dist` falls back to the
   ultrasonic estimate when Webots is down: the frontal-distance
   consumer (Day4 semantics) degrades instead of going blind.

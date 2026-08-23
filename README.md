# LLM-Agent-DigitalTwin

Industrial digital twin platform: natural-language device control via an LLM agent, Webots physics-simulation fusion, real-time 3D visualization, and a verified hardware closed loop.

![Architecture](assets/architecture.png)

Web dashboard: live sensor telemetry, MQTT log, device control status, and the interactive 3D twin (rotate / pan / zoom, ~120 FPS render loop):

![Dashboard](assets/dashboard.png)

**Status: feature-complete.** Field-verified end to end on real hardware — Arduino sensor suite → MQTT bus → Python control engine → Webots differential-drive robot.

## Highlights

- **Natural-language control loop** — "set fan speed to 1200" → intent extraction (multi-intent + disambiguation + validation) → ReAct planning → function calling → MQTT command → device executes
- **Webots × Digital Twin fusion** — physical ultrasonic sensor cross-checked against simulated LiDAR; disagreement frames flagged, reconciled, and confirmed (SKIP → DISAGREE → AGREE lifecycle)
- **Signed command channel** — every command, *including E-STOP*, requires JWT (HS256) + HMAC-SHA256 signature; one token authorizes exactly one command (jti binding, 15 s expiry); all decisions recorded in a hash-chained, tamper-evident audit log
- **Two-stage anomaly detection** — L1 EWMA instant guard (<1 ms) plus L2 LSTM-AE confirmation, on the robot LiDAR stream
- **Congestion prediction** — ARIMA distance forecast with waypoint reroute planner
- **RAG before control** — ChromaDB-indexed equipment manuals and safety procedures retrieved by the agent before it issues commands
- **Agent-side safety layer** — operation guard, parameter validator, hallucination guard, self-correction, and retry policy around every LLM call
- **Two 3D frontends** — Vue 3 dashboard (ThreeScene, live alerts, trend charts, device panel, voice input) and a standalone Three.js viewer with LOD, frustum culling, and a Web Worker MQTT processor
- **PID closed-loop control** — Arduino UNO R3 with DHT11/BMP280/potentiometer sensors and DC (L298N) / SG90 servo / stepper (A4988) actuators; serial frames carry CRC-8 at 115200 8N1

## Field-Verified Results (real robot, Raspberry Pi 5 + Webots + Arduino)

| Experiment | Result |
|---|---|
| Differential-drive closed-loop navigation (goto goal) | **0.14 m** target error |
| Watchdog: command silence → automatic E-STOP | **600 ms** trigger |
| Ultrasonic × LiDAR cross-validation | **80 frames**, full SKIP → DISAGREE → AGREE lifecycle, **zero** signature rejections |

## Testing

219 test functions across unit / integration / e2e / security suites. The Webots integration suites (43 tests) run with **no broker and no Webots** — pure in-memory transport:

```bash
cd src/webots_integration
python test_day4_ai_closed_loop.py -v   # 21 tests: engine, security, audit chain
python test_day5_fusion.py -v           # 22 tests: sensor fusion lifecycle
```

## Project Structure

```
LLM-Agent-DigitalTwin/
├── src/
│   ├── backend/               # FastAPI service
│   │   └── llm/               # ReAct engine, intent pipeline, security layer, tools
│   ├── rag/                   # ChromaDB vector store, chunker, embeddings, router
│   ├── webots_integration/    # Webots × DT: fusion engine, AI decision engine,
│   │                          #   JWT+HMAC security, ARIMA predictor, audit service
│   ├── frontend/
│   │   ├── digital_twin_dashboard/   # Vue 3 + Three.js dashboard
│   │   ├── simple_viewer.html        # standalone Three.js viewer (713 lines)
│   │   └── js/                       # scene manager, LOD, perf optimizer, worker
│   ├── Arduino/               # firmware + ultrasonic bridge
│   ├── actuator_integration/  # PID controller, serial manager
│   ├── motor_control/         # DC PWM / servo / stepper drivers
│   ├── serial_communication/  # serial bridge, sensor pipeline
│   ├── cloud_sync/            # MQTT client, threejs sync extension
│   ├── mqtt_simulator/        # no-hardware demo simulator
│   ├── simulator/             # device simulators (AC, lighting, sensors)
│   ├── alerts/                # anomaly rules, SSE push
│   ├── knowledge/             # device manuals & safety procedures (RAG corpus)
│   └── tests/                 # unit / integration / e2e suites
├── config/                    # mosquitto, mqtt topics
├── docker/                    # backend / frontend / simulator / nginx images
└── docker-compose.yml         # one-command deployment
```

## Quick Start

### No hardware, no broker

```bash
# MQTT simulator (public broker, nothing to install locally)
pip install paho-mqtt
python src/mqtt_simulator/mqtt_simulator.py

# Open the standalone 3D viewer (built-in data simulation)
open src/frontend/simple_viewer.html
```

### Webots integration tests

```bash
cd src/webots_integration
python test_day4_ai_closed_loop.py -v
```

### With real hardware

```bash
# 1) flash src/Arduino firmware, wire sensors & actuators
# 2) serial bridge + MQTT client
python src/serial_communication/arduino_bridge.py
python src/cloud_sync/mqtt_client.py
# 3) open the 3D viewer
open src/frontend/simple_viewer.html
```

Deployment topology for the Webots field tests: Raspberry Pi 5 (mosquitto broker + AI decision engine) + laptop (Webots supervisor). See `src/webots_integration/README.md` for the full security model and setup.

### Docker

```bash
docker compose up -d
```

## MQTT Topics

```
# Agent -> device commands
factory/{device_type}/{device_id}/command
factory/room_{n}/(ac|light)/control

# Device state & telemetry
factory/+/device/+/state

# Anomaly alerts
factory/alert/{severity}/{device_type}/{device_id}

# Sensor pipeline (signed frames)
dt/sensor/data
dt/sensor/ultrasonic

# Signed Webots motion commands (JWT + HMAC)
dt/webots/control
```

## License

MIT

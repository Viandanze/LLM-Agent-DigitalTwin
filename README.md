# LLM-Agent-DigitalTwin

Industrial equipment digital twin system with real-time sensor data acquisition, MQTT communication, 3D visualization, PID closed-loop control, and LLM Agent integration.

## Tech Stack

- **Frontend:** Three.js + JavaScript (713-line interactive 3D viewer)
- **Backend:** Python 3.8+ (FastAPI/Flask)
- **Protocol:** MQTT (Eclipse Mosquitto)
- **LLM:** Function Calling + ReAct multi-step reasoning
- **RAG:** ChromaDB for equipment manual retrieval
- **Hardware:** Arduino UNO R3 + sensor suite (designed for Raspberry Pi 5 deployment)
- **Storage:** SQLite

## Key Features

1. **Real-time Sensor Pipeline**: Arduino → Serial → MQTT → SQLite, temperature/pressure/position at configurable sampling rate
2. **3D Visualization**: Three.js viewer with real-time WebSocket sync — device state changes reflect in 3D scene instantly
3. **PID Closed-loop Control**: Actuator integration with motor driver and servo control, auto-tuning PID parameters
4. **LLM Agent (In Progress)**: Natural language interface for device control — "set fan speed to 1200" → Agent parses intent → MQTT command → device executes
5. **RAG-assisted Decisions**: Equipment technical manuals indexed in ChromaDB, Agent retrieves relevant docs before making control decisions
6. **Anomaly Detection**: Threshold-based alerting with Agent-generated diagnostic suggestions

## Project Structure

```
LLM-Agent-DigitalTwin/
├── src/
│   ├── Arduino/                    # Arduino firmware (UNO R3 + HC-SR04)
│   ├── sensor_collection/          # Sensor data collection
│   ├── serial_communication/      # Serial communication
│   ├── cloud_sync/                 # MQTT client & sync
│   ├── actuator_integration/       # PID controller
│   ├── motor_control/              # Motor drivers
│   ├── closed_loop_test/           # Closed-loop testing
│   ├── system_integration/         # System integration
│   ├── mqtt_simulator/             # MQTT simulator (no hardware needed)
│   ├── backend/                    # FastAPI services
│   ├── rag/                        # ChromaDB RAG services
│   ├── alerts/                     # Anomaly detection & alerting
│   ├── webots_integration/         # Webots x DigitalTwin integration
│   ├── simulator/                  # Device simulator
│   └── frontend/
│       └── simple_viewer.html      # Three.js 3D visualization
├── config/
├── docker/
├── knowledge/
└── README.md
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

# Signed Webots motion commands (HMAC)
dt/webots/control
```

## Quick Start

### MQTT Simulator (No Hardware)

```bash
# Run simulator (uses public broker mqtt.eclipseprojects.io, no local broker needed)
pip install paho-mqtt
python src/mqtt_simulator/mqtt_simulator.py

# Open 3D viewer (standalone demo with built-in data simulation)
open src/frontend/simple_viewer.html
```

### With Real Hardware

```bash
# Flash Arduino firmware
# Connect sensors and actuators
# Start serial bridge
python src/serial_comm/serial_bridge.py

# Start MQTT client
python src/cloud_sync/mqtt_client.py

# Open 3D viewer
open src/frontend/simple_viewer.html
```

## License

MIT

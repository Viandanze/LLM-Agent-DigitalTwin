#!/bin/bash
# 设备模拟器启动脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
SIMULATOR_DIR="$PROJECT_ROOT/src/simulator"

echo "=== Industrial IoT Device Simulator ==="
echo "Project root: $PROJECT_ROOT"

# 检查MQTT Broker是否运行
echo ""
echo "Checking MQTT Broker..."
if timeout 2 bash -c "echo > /dev/tcp/localhost/1883" 2>/dev/null; then
    echo "MQTT Broker: ✓ Running on localhost:1883"
else
    echo "WARNING: MQTT Broker not detected on localhost:1883"
    echo "Start it with: bash scripts/start_mqtt.sh"
    read -p "Continue anyway? (y/n) " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
fi

# 检查Python依赖
echo ""
echo "Checking Python dependencies..."
cd "$PROJECT_ROOT/src"
if ! pip show paho-mqtt > /dev/null 2>&1; then
    echo "Installing dependencies..."
    pip install -r requirements.txt
fi

# 启动设备模拟器
echo ""
echo "Starting device simulator..."
echo ""

python "$SIMULATOR_DIR/main.py" "$@"

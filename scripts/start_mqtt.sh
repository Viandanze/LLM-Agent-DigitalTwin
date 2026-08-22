#!/bin/bash
# MQTT Broker Docker启动脚本

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"
MQTT_DIR="$PROJECT_ROOT/mqtt"

echo "=== MQTT Broker Setup ==="
echo "Project root: $PROJECT_ROOT"

# 创建必要目录
mkdir -p "$MQTT_DIR/config" "$MQTT_DIR/data" "$MQTT_DIR/log"

# 创建默认配置（如果不存在）
if [ ! -f "$MQTT_DIR/config/mosquitto.conf" ]; then
    cat > "$MQTT_DIR/config/mosquitto.conf" << 'EOF'
listener 1883
allow_anonymous true
persistence true
persistence_location /mosquitto/data/
log_dest file /mosquitto/log/mosquitto.log
log_type error
log_type warning
EOF
    echo "Created default mosquitto.conf"
fi

# 停止已存在的容器
if docker ps -a --format '{{.Names}}' | grep -q "^mqtt-broker$"; then
    echo "Stopping existing mqtt-broker..."
    docker stop mqtt-broker || true
    docker rm mqtt-broker || true
fi

# 启动新容器
echo "Starting MQTT Broker..."
docker run -d \
    --name mqtt-broker \
    -p 1883:1883 \
    -p 9001:9001 \
    -v "$MQTT_DIR/config:/mosquitto/config" \
    -v "$MQTT_DIR/data:/mosquitto/data" \
    -v "$MQTT_DIR/log:/mosquitto/log" \
    --restart unless-stopped \
    eclipse-mosquitto:latest \
    mosquitto -c /mosquitto/config/mosquitto.conf

# 等待启动
sleep 2

# 检查状态
if docker ps | grep -q mqtt-broker; then
    echo ""
    echo "=== MQTT Broker Started Successfully ==="
    echo "Connection: localhost:1883"
    echo "WebSocket: localhost:9001 (optional)"
    echo ""
    echo "Test commands:"
    echo "  mosquitto_sub -h localhost -t 'factory/#' -v"
    echo "  mosquitto_pub -h localhost -t 'factory/cmd/ac_01/set' -m '{\"command\":\"turn_on\"}'"
else
    echo "ERROR: Failed to start MQTT Broker"
    docker logs mqtt-broker
    exit 1
fi

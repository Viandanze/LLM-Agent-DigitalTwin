#!/bin/bash
# 测试脚本 - 验证MQTT连接和设备控制

BROKER="${1:-localhost}"
PORT="${2:-1883}"

echo "=== MQTT Device Test ==="
echo "Broker: $BROKER:$PORT"
echo ""

# 颜色定义
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

test_command() {
    local topic=$1
    local payload=$2
    local description=$3
    
    echo -e "${YELLOW}Test: $description${NC}"
    mosquitto_pub -h "$BROKER" -p "$PORT" -t "$topic" -m "$payload"
    sleep 1
}

echo "1. Turn on AC_01..."
test_command "factory/cmd/ac_01/set" '{"command":"turn_on"}' "Turn on AC"

echo ""
echo "2. Set AC_01 temperature to 24°C..."
test_command "factory/cmd/ac_01/set" '{"command":"set_params","params":{"target_temp":24,"mode":"cool"}}' "Set AC temp"

echo ""
echo "3. Turn off all lights..."
test_command "factory/cmd/all/lighting/set" '{"command":"turn_off"}' "Turn off lights"

echo ""
echo "4. Set scene to work mode..."
test_command "factory/cmd/light_01/set" '{"command":"set_params","params":{"scene":"work"}}' "Set scene"

echo ""
echo -e "${GREEN}All test commands sent!${NC}"
echo ""
echo "Subscribe to see results:"
echo "  mosquitto_sub -h $BROKER -t 'factory/#' -v"

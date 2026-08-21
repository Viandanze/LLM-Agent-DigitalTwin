#!/bin/bash
# ============================================
# LLM Agent 数字孪生 - 快速启动脚本
# 一键启动所有服务进行联调
# ============================================

set -e  # 遇到错误立即退出

echo "============================================"
echo "🏭 LLM Agent 数字孪生 - 快速启动"
echo "============================================"

# 颜色定义
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

# 项目根目录
PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT/src"

echo -e "${YELLOW}项目目录: $PROJECT_ROOT${NC}"

# ============================================
# 1. 检查并启动 MQTT Broker
# ============================================
echo ""
echo -e "${YELLOW}[1/4] 检查 MQTT Broker...${NC}"

if docker ps | grep -q mosquitto; then
    echo -e "${GREEN}✓${NC} MQTT Broker 已运行 (Docker)"
else
    echo "启动 MQTT Broker..."
    docker run -d \
        --name mosquitto \
        -p 1883:1883 -p 9001:9001 \
        eclipse-mosquitto:2.0.18 \
        mosquitto -c /mosquitto-no-auth.conf
    
    if [ $? -eq 0 ]; then
        echo -e "${GREEN}✓${NC} MQTT Broker 启动成功"
    else
        echo -e "${RED}✗${NC} MQTT Broker 启动失败"
        exit 1
    fi
fi

# ============================================
# 2. 启动后端服务
# ============================================
echo ""
echo -e "${YELLOW}[2/4] 启动后端服务...${NC}"

# 检查依赖
if [ ! -d "venv" ]; then
    echo "创建 Python 虚拟环境..."
    python3 -m venv venv
fi

source venv/bin/activate

# 安装依赖
pip install --quiet paho-mqtt fastapi uvicorn websockets aiohttp

# 后台启动后端
echo "启动 FastAPI 后端 (后台)..."
nohup uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000 > ../logs/backend.log 2>&1 &
BACKEND_PID=$!
echo $BACKEND_PID > ../logs/backend.pid

sleep 3

# 检查后端是否启动成功
if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    echo -e "${GREEN}✓${NC} 后端服务启动成功 (PID: $BACKEND_PID)"
    echo "   健康检查: http://localhost:8000/health"
    echo "   API 文档: http://localhost:8000/docs"
else
    echo -e "${YELLOW}⚠${NC} 后端可能尚未完全启动，请检查日志"
fi

# ============================================
# 3. 启动设备模拟器
# ============================================
echo ""
echo -e "${YELLOW}[3/4] 启动设备模拟器...${NC}"

# 后台启动设备模拟器
echo "启动设备模拟器 (后台)..."
nohup python -m simulator.main --all > ../logs/simulator.log 2>&1 &
SIMULATOR_PID=$!
echo $SIMULATOR_PID > ../logs/simulator.pid

sleep 2

if ps -p $SIMULATOR_PID > /dev/null 2>&1; then
    echo -e "${GREEN}✓${NC} 设备模拟器启动成功 (PID: $SIMULATOR_PID)"
else
    echo -e "${YELLOW}⚠${NC} 设备模拟器可能启动失败，请检查日志"
fi

# ============================================
# 4. 启动前端
# ============================================
echo ""
echo -e "${YELLOW}[4/4] 前端服务${NC}"

echo -e "${GREEN}✓${NC} 前端文件位置: frontend/index.html"
echo "   可直接用浏览器打开"
echo "   或使用静态服务器: python -m http.server 8080"

# ============================================
# 完成
# ============================================
echo ""
echo "============================================"
echo -e "${GREEN}🎉 启动完成！${NC}"
echo "============================================"
echo ""
echo "服务状态:"
echo "  • MQTT Broker: localhost:1883"
echo "  • 后端 API:    localhost:8000"
echo "  • WebSocket:   ws://localhost:8000/api/ws/digital-twin"
echo "  • 前端:        frontend/index.html"
echo ""
echo "日志文件:"
echo "  • 后端:   ../logs/backend.log"
echo "  • 模拟器: ../logs/simulator.log"
echo ""
echo "快捷命令:"
echo "  • 查看后端日志:   tail -f ../logs/backend.log"
echo "  • 查看模拟器日志: tail -f ../logs/simulator.log"
echo "  • 运行联调测试:   python integration/test_full_flow.py"
echo "  • 停止所有服务:   ./scripts/stop_all.sh"
echo ""
echo "浏览器访问:"
echo "  • API 文档: http://localhost:8000/docs"
echo "  • 打开 frontend/index.html"
echo ""

# 保存进程信息
echo "$BACKEND_PID" > ../logs/backend.pid
echo "$SIMULATOR_PID" > ../logs/simulator.pid

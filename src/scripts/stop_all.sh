#!/bin/bash
# ============================================
# LLM Agent 数字孪生 - 停止所有服务
# ============================================

echo "============================================"
echo "🛑 停止所有服务"
echo "============================================"

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$PROJECT_ROOT/src"

# 停止后端进程
if [ -f "../logs/backend.pid" ]; then
    BACKEND_PID=$(cat ../logs/backend.pid)
    if ps -p $BACKEND_PID > /dev/null 2>&1; then
        kill $BACKEND_PID 2>/dev/null
        echo "✓ 后端进程已停止 (PID: $BACKEND_PID)"
    fi
    rm -f ../logs/backend.pid
fi

# 停止模拟器进程
if [ -f "../logs/simulator.pid" ]; then
    SIMULATOR_PID=$(cat ../logs/simulator.pid)
    if ps -p $SIMULATOR_PID > /dev/null 2>&1; then
        kill $SIMULATOR_PID 2>/dev/null
        echo "✓ 模拟器进程已停止 (PID: $SIMULATOR_PID)"
    fi
    rm -f ../logs/simulator.pid
fi

# 停止 MQTT Broker (Docker)
if docker ps | grep -q mosquitto; then
    docker stop mosquitto 2>/dev/null
    docker rm mosquitto 2>/dev/null
    echo "✓ MQTT Broker 已停止"
fi

# 清理 Python 进程
pkill -f "uvicorn backend" 2>/dev/null && echo "✓ uvicorn 已清理"
pkill -f "simulator.main" 2>/dev/null && echo "✓ simulator 已清理"

echo ""
echo "✅ 所有服务已停止"

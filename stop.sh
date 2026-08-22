#!/bin/bash
# stop.sh - 停止所有服务

DOCKER_COMPOSE="docker compose"
if ! docker compose version &> /dev/null; then
    DOCKER_COMPOSE="docker-compose"
fi

echo "🛑 停止所有服务..."

if [ -f docker-compose.prod.yml ]; then
    $DOCKER_COMPOSE -f docker-compose.prod.yml down
elif [ -f docker-compose.yml ]; then
    $DOCKER_COMPOSE -f docker-compose.yml down
else
    echo "未找到docker-compose配置文件"
    exit 1
fi

echo "✅ 服务已停止"

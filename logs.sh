#!/bin/bash
# logs.sh - 查看日志
# Usage: ./logs.sh [service_name]

SERVICE=${1:-""}

DOCKER_COMPOSE="docker compose"
if ! docker compose version &> /dev/null; then
    DOCKER_COMPOSE="docker-compose"
fi

COMPOSE_FILE="docker-compose.prod.yml"
if [ ! -f docker-compose.prod.yml ]; then
    COMPOSE_FILE="docker-compose.yml"
fi

if [ -z "$SERVICE" ]; then
    echo "📋 查看所有服务日志 (Ctrl+C 退出)"
    $DOCKER_COMPOSE -f $COMPOSE_FILE logs -f
else
    echo "📋 查看 $SERVICE 日志"
    $DOCKER_COMPOSE -f $COMPOSE_FILE logs -f $SERVICE
fi

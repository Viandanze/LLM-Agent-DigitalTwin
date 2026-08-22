#!/bin/bash
# restart.sh - 重启服务

DOCKER_COMPOSE="docker compose"
if ! docker compose version &> /dev/null; then
    DOCKER_COMPOSE="docker-compose"
fi

if [ -f docker-compose.prod.yml ]; then
    echo "🔄 重启生产环境服务..."
    $DOCKER_COMPOSE -f docker-compose.prod.yml restart
elif [ -f docker-compose.yml ]; then
    echo "🔄 重启开发环境服务..."
    $DOCKER_COMPOSE -f docker-compose.yml restart
fi

echo "✅ 服务已重启"

#!/bin/bash
# deploy.sh - 一键部署脚本
# Usage: ./deploy.sh [dev|prod]

set -e

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

ENV=${1:-prod}

echo -e "${BLUE}╔══════════════════════════════════════════════════╗${NC}"
echo -e "${BLUE}║   LLM-Agent数字孪生系统 - 部署脚本              ║${NC}"
echo -e "${BLUE}╚══════════════════════════════════════════════════╝${NC}"
echo ""

# Check Docker
if ! command -v docker &> /dev/null; then
    echo -e "${RED}❌ Docker未安装${NC}"
    echo "请先安装 Docker: https://docs.docker.com/get-docker/"
    exit 1
fi

if ! command -v docker-compose &> /dev/null && ! docker compose version &> /dev/null; then
    echo -e "${RED}❌ Docker Compose未安装${NC}"
    echo "请先安装 Docker Compose"
    exit 1
fi

# Docker compose command
DOCKER_COMPOSE="docker compose"
if ! docker compose version &> /dev/null; then
    DOCKER_COMPOSE="docker-compose"
fi

echo -e "${GREEN}✓ Docker环境检查通过${NC}"

# Create directories
echo -e "${YELLOW}📁 创建必要目录...${NC}"
mkdir -p logs/mosquitto logs/backend logs/simulator
mkdir -p data/chroma data/uploads
echo "done"

# Copy .env if not exists
if [ ! -f .env ]; then
    echo -e "${YELLOW}⚠️  .env文件不存在，复制模板...${NC}"
    cp .env.example .env
    echo -e "${RED}⚠️  请先编辑.env文件填入API密钥！${NC}"
    echo "执行: nano .env"
    exit 1
fi

# Choose compose file
if [ "$ENV" = "dev" ]; then
    COMPOSE_FILE="docker-compose.yml"
    echo -e "${YELLOW}🔧 开发环境模式${NC}"
else
    COMPOSE_FILE="docker-compose.prod.yml"
    echo -e "${YELLOW}🚀 生产环境模式${NC}"
fi

# Build images
echo -e "${YELLOW}🔨 构建Docker镜像...${NC}"
$DOCKER_COMPOSE -f $COMPOSE_FILE build --no-cache backend simulator frontend

# Start services
echo -e "${YELLOW}🚀 启动服务...${NC}"
$DOCKER_COMPOSE -f $COMPOSE_FILE up -d

# Wait for services
echo -e "${YELLOW}⏳ 等待服务就绪...${NC}"
sleep 15

# Check status
echo ""
echo -e "${YELLOW}📊 服务状态:${NC}"
$DOCKER_COMPOSE -f $COMPOSE_FILE ps

# Health check
echo ""
echo -e "${YELLOW}🏥 健康检查...${NC}"
for i in {1..10}; do
    if curl -sf http://localhost/health > /dev/null 2>&1; then
        echo -e "${GREEN}✅ 后端服务健康${NC}"
        HEALTH_OK=1
        break
    fi
    echo -e "${YELLOW}⏳ 等待后端启动... ($i/10)${NC}"
    sleep 3
done

if [ "$HEALTH_OK" != "1" ]; then
    echo -e "${RED}⚠️  后端服务可能未正常启动${NC}"
    echo "查看日志: $DOCKER_COMPOSE -f $COMPOSE_FILE logs backend"
fi

# Result
echo ""
echo -e "${GREEN}╔══════════════════════════════════════════════════╗${NC}"
echo -e "${GREEN}║            🎉 部署完成！                         ║${NC}"
echo -e "${GREEN}╚══════════════════════════════════════════════════╝${NC}"
echo ""
echo -e "  🌐 前端地址:   ${BLUE}http://localhost${NC}"
echo -e "  📚 API文档:   ${BLUE}http://localhost/api/docs${NC}"
echo -e "  💬 WebSocket: ${BLUE}ws://localhost/api/ws/digital-twin${NC}"
echo -e "  📊 健康检查:   ${BLUE}http://localhost/health${NC}"
echo ""
echo -e "常用命令:"
echo -e "  查看日志:    ${YELLOW}$DOCKER_COMPOSE -f $COMPOSE_FILE logs -f${NC}"
echo -e "  停止服务:    ${YELLOW}$DOCKER_COMPOSE -f $COMPOSE_FILE down${NC}"
echo -e "  重启服务:    ${YELLOW}$DOCKER_COMPOSE -f $COMPOSE_FILE restart${NC}"
echo -e "  重新部署:    ${YELLOW}./deploy.sh $ENV${NC}"
echo ""

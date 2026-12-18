#!/usr/bin/env bash
# 一键部署：Ubuntu 22.04/24.04 全新机器，root 执行。
#   curl -fsSL https://raw.githubusercontent.com/xw265498-netizen/voice-ops-console/main/deploy/install.sh | bash -s -- sk-你的百炼key
set -euo pipefail

ROOT=${ROOT:-/opt/voiceops}
REPO=https://github.com/xw265498-netizen/voice-ops-console
DASH_KEY=${1:-}

say() { printf '\033[1;36m== %s\033[0m\n' "$*"; }
die() { printf '\033[1;31mxx %s\033[0m\n' "$*" >&2; exit 1; }

[ "$(id -u)" = "0" ] || die "请用 root 执行（sudo -i 后重跑）"

say "1/7 安装基础依赖"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq curl ca-certificates git openssl tar gzip >/dev/null

if ! command -v docker >/dev/null 2>&1; then
  say "2/7 安装 Docker"
  curl -fsSL https://get.docker.com | sh >/dev/null
  systemctl enable --now docker
else
  say "2/7 Docker 已存在，跳过"
fi
docker compose version >/dev/null 2>&1 || die "docker compose 插件缺失"

say "3/7 准备目录"
mkdir -p "$ROOT" "$ROOT/data"/{caddy,postgres,redis,n8n,files}
cd "$ROOT"

say "4/7 拉取部署文件"
if [ -f "$ROOT/deploy/docker-compose.yml" ]; then
  echo "已存在，跳过下载"
else
  curl -fsSL "$REPO/archive/refs/heads/main.tar.gz" | tar xz -C "$ROOT" --strip-components=1
fi

say "5/7 生成 .env（密钥随机，不复用）"
if [ ! -f "$ROOT/.env" ]; then
  IP=$(curl -s -m5 https://api.ipify.org || hostname -I | awk '{print $1}')
  cat > "$ROOT/.env" <<EOF
DATA_DIR=$ROOT/data
SITE_ADDR=:80
PUBLIC_URL=http://$IP
PG_USER=voiceops
PG_DB=voiceops
PG_PASSWORD=$(openssl rand -hex 16)
N8N_KEY=$(openssl rand -hex 32)
LLM_KEY=sk-$(openssl rand -hex 20)
DASHSCOPE_KEY=$DASH_KEY
LLM_MODEL=qwen-plus
EOF
  chmod 600 "$ROOT/.env"
else
  echo ".env 已存在，保留原有密钥"
  [ -n "$DASH_KEY" ] && sed -i "s|^DASHSCOPE_KEY=.*|DASHSCOPE_KEY=$DASH_KEY|" "$ROOT/.env"
fi

say "6/7 启动容器"
cd "$ROOT"
docker compose -f "$ROOT/deploy/docker-compose.yml" --env-file "$ROOT/.env" up -d --build

say "7/7 初始化知识库表 + 健康检查"
for i in $(seq 1 40); do
  docker compose -f "$ROOT/deploy/docker-compose.yml" exec -T postgres pg_isready -U voiceops -d voiceops >/dev/null 2>&1 && break
  sleep 2
done
docker compose -f "$ROOT/deploy/docker-compose.yml" exec -T postgres psql -U voiceops -d voiceops -c \
  "CREATE EXTENSION IF NOT EXISTS vector;
   CREATE TABLE IF NOT EXISTS kb_docs (
     id bigserial PRIMARY KEY,
     source text NOT NULL,
     chunk text NOT NULL,
     meta jsonb DEFAULT '{}'::jsonb,
     embedding vector(1024),
     created_at timestamptz DEFAULT now()
   );
   CREATE INDEX IF NOT EXISTS kb_docs_embedding_idx ON kb_docs USING hnsw (embedding vector_cosine_ops);" >/dev/null

OK=0
for i in $(seq 1 30); do
  if curl -fsS -m3 http://127.0.0.1/api/health >/dev/null 2>&1; then OK=1; break; fi
  sleep 3
done

. "$ROOT/.env"
echo
echo "==================== 部署完成 ===================="
echo "操作台    $PUBLIC_URL/"
echo "n8n       $PUBLIC_URL/n8n/    （首次打开会让你建管理员账号）"
echo "模型网关  $PUBLIC_URL/llm/v1  （Bearer: $LLM_KEY）"
echo "数据目录  $ROOT/data"
echo "配置文件  $ROOT/.env  （改完 docker compose up -d 生效）"
if [ "$OK" = "1" ]; then
  echo "健康检查  通过"
else
  echo "健康检查  未通过，看日志：docker compose -f $ROOT/deploy/docker-compose.yml logs --tail=80"
fi
echo "=================================================="

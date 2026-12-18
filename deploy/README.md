# 部署包说明（新机器一条命令）

## 开机器时这么选

| 项 | 选什么 | 为什么 |
|---|---|---|
| 地域 | 香港 | 你在吉隆坡，延迟 40–60ms；不用备案；GitHub/DashScope 全通 |
| 系统 | Ubuntu 24.04 LTS | 22.04 也行；不要 CentOS 7（已停止维护） |
| 配置 | 8 核 16 G / 200 G SSD | 4C8G 能跑，只能 1–2 路浏览器 |
| 实例类型 | 通用型 / 计算型 | 不要突发性能型，CPU 积分耗尽会卡死浏览器 |
| 系统盘 | 100 G 起，另挂数据盘 | 截图/知识库/文件很吃盘 |
| 登录方式 | 设置 root 密码 或 选密钥对 | 有密码最省事 |

买的时候把 root 密码设好，别的不用管。

## 开好之后，两条命令

```bash
ssh root@你的新IP
curl -fsSL https://raw.githubusercontent.com/xw265498-netizen/voice-ops-console/main/deploy/install.sh | bash -s -- sk-你的百炼key
```

跑完会打印三个地址：操作台、n8n、模型网关。全程约 5–10 分钟，主要耗在拉镜像。

## 装出来是什么

| 服务 | 地址 | 说明 |
|---|---|---|
| 语音操作台 | `http://IP/` | 说话/打字 → 操作浏览器 |
| n8n | `http://IP/n8n/` | 首次打开建管理员账号 |
| 模型网关 | `http://IP/llm/v1` | OpenAI 兼容，Bearer 是 .env 里的 LLM_KEY |
| 浏览器池 | 内网 3000 | 无头 Chromium，3 路并发 |
| Postgres | 内网 5432 | 已装 pgvector，建好 kb_docs 表 |

## 常用操作

```bash
cd /opt/voiceops
docker compose -f deploy/docker-compose.yml ps
docker compose -f deploy/docker-compose.yml logs -f n8n
docker compose -f deploy/docker-compose.yml --profile scale up -d   # n8n 队列模式
docker compose -f deploy/docker-compose.yml --profile full up -d    # 加 Qdrant
```

## 有域名之后

`SITE_ADDR=:80` 改成 `SITE_ADDR=ops.你的域名.com`，`PUBLIC_URL=https://ops.你的域名.com`，
A 记录指到服务器，`docker compose up -d`，Caddy 自动申 HTTPS。

## 排错顺序

1. `docker compose ps` 看哪个没起来
2. `logs --tail=100 服务名` 看报错
3. 操作台打不开但 n8n 能开 → 看 voice-ops 和 browser
4. 报 out of memory → browser 的 CONCURRENT 从 3 降到 1

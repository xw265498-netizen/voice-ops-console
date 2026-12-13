# 语音操作台（voice-ops-console）

说话就能让一台电脑干活：浏览器走 CDP 结构化数据（不看屏幕、不截图、不 OCR），
任务结束闪信 + 电话回拨，电话打进来可以边聊边干。

## 目录

- `docs/index.html` —— 控制台单页（可直接打开，带演示模式；右上角「设置」填后端地址）
- `capacitor.config.json` + `package.json` —— 安卓壳，GitHub Actions 自动编译 APK
- `.github/workflows/android.yml` —— 推 main 即出 APK（Actions → Artifacts 下载）

## 用起来

1. 网页：打开 `docs/index.html`（或部署后的地址），点「设置」填后端，例如 `http://你的服务器:8070`
2. 安卓：Actions 里下载 `voice-ops-apk`，安装；首次打开同样在「设置」里填后端
3. 后端（本机或云电脑）：

```bash
chromium --headless=new --remote-debugging-port=9222 --no-sandbox --disable-dev-shm-usage
cd 10_源码 && python3 -m uvicorn server:app --host 0.0.0.0 --port 8070
```

## 能干什么

- `打开 example.com` / `搜索 n8n 教程` / `点击 登录` / `输入 关键词 到 搜索框`
- `读一下这页` —— 返回标题、正文摘要、可点元素
- `打电话告诉我 干完了` —— 走 Twilio / 阿里云语音
- 任务钩子：`POST /notify/task {"name":"构建","status":"done","call":true}`

## 自检门禁

```bash
python3 00_基准与总控/基准检查.py --rounds 3
```

十项全绿才算可交付（目录结构、零密钥、服务健康、读写、闪信、电话链路、20 路并发、断线自愈）。

"""CI 版语音操作台后端：全程读结构化数据，不截图、不 OCR。"""
import asyncio, json, os
import httpx, websockets
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

CDP = os.environ.get("CDP_ENDPOINT", "http://127.0.0.1:9222")
CFG = {
    "base": os.environ.get("LLM_BASE", "https://dashscope.aliyuncs.com/compatible-mode/v1"),
    "model": os.environ.get("LLM_MODEL", "qwen-plus"),
    "key": os.environ.get("LLM_KEY", ""),
}
TASKS, OUTBOX = [], []

app = FastAPI(title="voice-ops-ci")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class CDP:
    def __init__(self):
        self.ws = None
        self.n = 0

    async def _connect(self):
        async with httpx.AsyncClient(timeout=12) as c:
            tabs = (await c.get(CDP + "/json/list")).json()
            page = next((t for t in tabs if t.get("type") == "page"), None)
            if not page:
                page = (await c.put(CDP + "/json/new?about:blank")).json()
        self.ws = await websockets.connect(page["webSocketDebuggerUrl"], open_timeout=8, max_size=40_000_000)

    async def send(self, method, params=None):
        if self.ws is None or self.ws.state.name != "OPEN":
            await self._connect()
        self.n += 1
        mid = self.n
        await self.ws.send(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await asyncio.wait_for(self.ws.recv(), 25))
            if msg.get("id") == mid:
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.send("Runtime.evaluate", {"expression": expr, "returnByValue": True, "awaitPromise": True})
        return (r.get("result") or {}).get("value")


drv = CDP()

SNAP = r"""(() => {
  const vis = el => { const r = el.getBoundingClientRect(); return r.width > 2 && r.height > 2; };
  const nodes = [...document.querySelectorAll('a,button,input,textarea,select,[role=button]')]
    .filter(vis).slice(0, 60)
    .map(el => ({ tag: el.tagName.toLowerCase(),
      name: (el.innerText || el.value || el.getAttribute('aria-label') || el.getAttribute('placeholder') || '').trim().slice(0, 60),
      type: el.type || '', disabled: !!el.disabled }));
  return { title: document.title, url: location.href,
    text: (document.body ? document.body.innerText : '').replace(/\s+/g, ' ').slice(0, 3000), nodes };
})()"""


async def snapshot():
    return await drv.js(SNAP) or {"title": "", "url": "", "text": "", "nodes": []}


async def do_navigate(url):
    if not url.startswith("http"):
        url = "https://" + url
    await drv.send("Page.navigate", {"url": url})
    await asyncio.sleep(1.5)
    return (await snapshot())["title"] or url


CLICK = r"""((t) => { const q = t.toLowerCase();
  const els = [...document.querySelectorAll('a,button,[role=button],input[type=submit]')];
  let hit = els.find(e => ((e.innerText||e.value||'').trim().toLowerCase()) === q)
        || els.find(e => ((e.innerText||e.value||'').trim().toLowerCase()).includes(q));
  if (!hit) return '没找到：' + t;
  hit.scrollIntoView({block:'center'}); hit.click(); return '已点：' + ((hit.innerText||hit.value||t).trim());
})"""

TYPE = r"""(([sel, val]) => { const e = document.querySelector(sel); if (!e) return '没找到输入框';
  const s = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
  s.call(e, val); e.dispatchEvent(new Event('input', {bubbles:true}));
  e.dispatchEvent(new Event('change', {bubbles:true}));
  if (e.form) { try { e.form.requestSubmit(); } catch(err) {} }
  return '已输入'; })"""


async def llm_plan(text, page):
    if not CFG["key"]:
        return None
    tools = [
        {"type": "function", "function": {"name": "navigate", "description": "打开网址", "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}},
        {"type": "function", "function": {"name": "click", "description": "按可见文字点击", "parameters": {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}}},
        {"type": "function", "function": {"name": "type_text", "description": "在输入框填内容", "parameters": {"type": "object", "properties": {"selector": {"type": "string"}, "value": {"type": "string"}}, "required": ["selector", "value"]}}},
        {"type": "function", "function": {"name": "read_page", "description": "读当前页面", "parameters": {"type": "object", "properties": {}}}},
    ]
    msg = [{"role": "system", "content": "你是电脑操作员，只输出一次工具调用。当前页：%s %s" % (page.get("title"), page.get("url"))},
           {"role": "user", "content": text}]
    async with httpx.AsyncClient(timeout=40) as c:
        r = await c.post(CFG["base"].rstrip("/") + "/chat/completions",
                         headers={"authorization": "Bearer " + CFG["key"]},
                         json={"model": CFG["model"], "messages": msg, "tools": tools, "tool_choice": "auto"})
    if r.status_code >= 400:
        raise RuntimeError("LLM %s: %s" % (r.status_code, r.text[:200]))
    ch = r.json()["choices"][0]["message"]
    tc = (ch.get("tool_calls") or [None])[0]
    if not tc:
        return ("reply", ch.get("content") or "")
    return (tc["function"]["name"], json.loads(tc["function"]["arguments"] or "{}"))


@app.get("/api/health")
async def health():
    try:
        p = await snapshot()
        return {"ok": True, "page": p.get("title") or "空白", "url": p.get("url"), "cdp": CDP}
    except Exception as e:
        return {"ok": True, "page": "", "cdp": CDP, "warn": str(e)[:120]}


@app.get("/api/config")
async def get_cfg():
    k = CFG["key"]
    return {**CFG, "key": (k[:6] + "…" + k[-4:]) if len(k) > 12 else ("已设置" if k else "未设置")}


@app.post("/api/config")
async def set_cfg(body: dict):
    for k in ("base", "model"):
        if body.get(k):
            CFG[k] = body[k].strip()
    if body.get("key"):
        CFG["key"] = body["key"].strip()
    out = {"config": await get_cfg()}
    if body.get("test"):
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                r = await c.post(CFG["base"].rstrip("/") + "/chat/completions",
                                 headers={"authorization": "Bearer " + CFG["key"]},
                                 json={"model": CFG["model"], "messages": [{"role": "user", "content": "回答一个字：通"}], "max_tokens": 8})
            if r.status_code < 400:
                out["probe"] = {"ok": True, "reply": (r.json().get("choices") or [{}])[0].get("message", {}).get("content", "")[:20]}
            else:
                out["probe"] = {"ok": False, "error": r.text[:200]}
        except Exception as e:
            out["probe"] = {"ok": False, "error": str(e)[:200]}
    return out


@app.get("/api/page")
async def page():
    try:
        return await snapshot()
    except Exception as e:
        return {"title": "", "url": "", "nodes": [], "error": str(e)[:120]}


@app.get("/api/tasks")
async def tasks():
    return {"tasks": TASKS[-20:]}


@app.get("/api/outbox")
async def outbox():
    return {"items": OUTBOX[-20:]}


@app.post("/api/say")
async def say(body: dict):
    text = (body.get("text") or "").strip()
    if not text:
        return {"say": "没听清"}
    try:
        p = await snapshot()
    except Exception as e:
        return {"say": "浏览器没连上：" + str(e)[:120]}
    try:
        plan = await llm_plan(text, p)
    except Exception as e:
        plan = ("reply", "模型报错：" + str(e)[:120])
    if plan and plan[0] == "reply":
        return {"say": plan[1]}
    if not plan:
        return {"say": "还没填模型密钥。点右上角设置，填阿里云百炼的 sk- 密钥。"}
    name, args = plan
    try:
        if name == "navigate":
            return {"say": "已打开 " + await do_navigate(args.get("url", "")), "tool": name, "args": args}
        if name == "click":
            return {"say": await drv.js(CLICK + "(%s)" % json.dumps(args.get("text", ""))), "tool": name, "args": args}
        if name == "type_text":
            return {"say": await drv.js(TYPE + "(%s)" % json.dumps([args.get("selector", "input"), args.get("value", "")])), "tool": name, "args": args}
        q = await snapshot()
        return {"say": "%s · %s\n%s" % (q["title"], q["url"], q["text"][:300]), "tool": name}
    except Exception as e:
        return {"say": "执行出错：" + str(e)[:160]}

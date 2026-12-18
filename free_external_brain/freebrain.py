#!/usr/bin/env python3
"""freebrain — 公网「免费智力」征集与调度器。

读取同目录 providers.json 注册表，按 OpenAI 兼容协议调用一批公网免费
大模型入口（免key + 免费key 两类），把低风险小任务外包给公网算力：不烧本机内存、
不占付费 key 池。自动在多个入口间轮换以绕开单站限速（如 Pollinations 的 1次/45s）。

⚠ 隐私红线：这些都是公共第三方服务，请求会离开你的本机/内网。
   严禁发送：客户 PII / 生产业务数据 / 内部代码 / 凭据。
   只做「无所谓的公开信息」类推理；敏感内容请改用你组织内部的模型池/代理。

免费key：在 ~/.state/freebrain/keys.env（可用 FREEBRAIN_HOME 覆盖目录）里按 providers.json 的 key_env 写
   SILICONFLOW_API_KEY=sk-xxx
   GROQ_API_KEY=gsk_xxx
（免费注册即得，不花钱；一key覆盖多家免费模型，如 OpenRouter 的 :free 系列。）

用法:
  python freebrain.py --list                         # 看注册表/哪些已就绪
  python freebrain.py "用一句中文解释复利"            # 自动选可用入口
  python freebrain.py "…" --provider siliconflow      # 指定入口
  python freebrain.py "…" --provider openrouter-free --model deepseek/deepseek-r1:free
  echo "…" | python freebrain.py - --json
"""
import argparse, json, os, sys, time, urllib.request, urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
FB = os.environ.get("FREEBRAIN_HOME") or os.path.join(os.path.expanduser("~"), ".state", "freebrain")
PROV_FILE = os.path.join(HERE, "providers.json")
KEYS_FILE = os.path.join(FB, "keys.env")
COOL_FILE = os.path.join(FB, "cooldown.json")


def _load_providers():
    with open(PROV_FILE, encoding="utf-8") as f:
        return json.load(f)["providers"]


def _load_keys():
    keys = {}
    if os.path.isfile(KEYS_FILE):
        for line in open(KEYS_FILE, encoding="utf-8"):
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            keys[k.strip()] = v.strip()
    return keys


def _key_for(p, keys):
    env = p.get("key_env")
    if not env:
        return None
    return keys.get(env) or os.environ.get(env)


def _load_cool():
    try:
        return json.load(open(COOL_FILE, encoding="utf-8"))
    except Exception:
        return {}


def _save_cool(c):
    try:
        os.makedirs(FB, exist_ok=True)
        json.dump(c, open(COOL_FILE, "w", encoding="utf-8"))
    except Exception:
        pass


def _url(p):
    base = p["base_url"].rstrip("/")
    return base + p.get("chat_path", "/chat/completions")


def _call(p, prompt, system, model, timeout):
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    body = json.dumps({"model": model or p.get("model"), "messages": msgs}).encode()
    hdr = {"Content-Type": "application/json", "User-Agent": "freebrain/2.0"}
    key = p.get("_key")
    if key:
        hdr["Authorization"] = "Bearer " + key
        if p["name"].startswith("openrouter"):
            hdr["HTTP-Referer"] = "https://github.com/lasy8888/free-external-brain"
            hdr["X-Title"] = "freebrain"
    req = urllib.request.Request(_url(p), data=body, headers=hdr)
    t0 = time.time()
    r = urllib.request.urlopen(req, timeout=timeout)
    d = json.loads(r.read().decode("utf-8", "ignore"))
    content = d["choices"][0]["message"]["content"]
    return content, {"provider": p["name"], "model": d.get("model", model),
                     "elapsed_s": round(time.time() - t0, 1)}


def _rate_limited(err):
    s = str(err)
    return ("HTTP 429" in s) or ("HTTP 402" in s) or ("FREE_LIMIT" in s) \
        or ("rate" in s.lower() and "limit" in s.lower())


def main():
    ap = argparse.ArgumentParser(description="Router for free public LLMs. NEVER send sensitive/PII/prod data.")
    ap.add_argument("prompt", nargs="?", help="提示词；'-' 从 stdin 读")
    ap.add_argument("--list", action="store_true", help="列出注册表与就绪状态")
    ap.add_argument("--provider", help="指定入口名")
    ap.add_argument("--model", help="覆盖模型名")
    ap.add_argument("--system")
    ap.add_argument("--timeout", type=int, default=60)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    provs = _load_providers()
    keys = _load_keys()
    for p in provs:
        p["_key"] = _key_for(p, keys)

    if args.list:
        cool = _load_cool()
        now = time.time()
        print(f"{'NAME':18s} {'KIND':8s} {'READY':6s} {'COOLDOWN':9s} MODEL / NOTE")
        for p in provs:
            ready = "yes" if (p["kind"] == "nokey" or p["_key"]) else "needkey"
            cd = cool.get(p["name"], 0) - now
            cds = f"{int(cd)}s" if cd > 0 else "-"
            print(f"{p['name']:18s} {p['kind']:8s} {ready:6s} {cds:9s} {p.get('model','')} | {p.get('notes','')[:50]}")
        return

    prompt = args.prompt
    if prompt == "-" or prompt is None:
        prompt = sys.stdin.read()
    if not prompt or not prompt.strip():
        sys.stderr.write("error: empty prompt\n"); sys.exit(2)

    # 目标顺序: 指定入口 > nokey > freekey(有key)，跳过冷却中的
    cool = _load_cool(); now = time.time()
    if args.provider:
        targets = [p for p in provs if p["name"] == args.provider]
        if not targets:
            sys.stderr.write(f"unknown provider {args.provider}\n"); sys.exit(2)
    else:
        targets = sorted(
            [p for p in provs if (p["kind"] == "nokey" or p["_key"])],
            key=lambda p: (p["kind"] != "nokey",))  # nokey 优先
    targets = [p for p in targets if cool.get(p["name"], 0) <= now]
    if not targets:
        sys.stderr.write("no ready provider (all cooling or need key). Run --list, add keys to "
                         f"{KEYS_FILE}\n"); sys.exit(3)

    last_err = None
    for p in targets:
        try:
            content, meta = _call(p, prompt, args.system, args.model, args.timeout)
            if args.json:
                print(json.dumps({"ok": True, "content": content, "meta": meta}, ensure_ascii=False, indent=2))
            else:
                print(content)
            return
        except urllib.error.HTTPError as e:
            last_err = f"{p['name']}: HTTP {e.code} {e.read()[:140].decode('utf-8','ignore')}"
            if _rate_limited(last_err):
                cool[p["name"]] = now + p.get("cooldown_s", 60); _save_cool(cool)
        except Exception as e:
            last_err = f"{p['name']}: {type(e).__name__} {str(e)[:140]}"
            cool[p["name"]] = now + 30; _save_cool(cool)

    if args.json:
        print(json.dumps({"ok": False, "error": last_err}, ensure_ascii=False, indent=2))
    else:
        print(f"[freebrain error] {last_err}")
    sys.exit(1)


if __name__ == "__main__":
    main()

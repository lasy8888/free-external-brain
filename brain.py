#!/usr/bin/env python3
"""brain — 附加「免费公网外脑」：帮本地主 Claude 分担「费token但不需要高智商」的脏活。

设计目标:
  - 大材料(长日志/大JSON/长文)由本脚本**自己读、分块、发给公网免费脑、只回要点** →
    主 Claude 的上下文**从不吞原始大材料** = 真正省 token。
  - 背靠 freebrain 的免key/免费key 公网入口，自动轮换绕限速；不占付费 key 池。
  - 并行：多块/多调用可并发(需有免费key;免key的pollinations是1次/45s扛不了批量)。

路由红线:
  - 公开/非敏感材料 → 本外脑(发往公网第三方服务)。
  - 客户PII / 生产数据 / 内部代码 / 凭据 → 加 --sensitive，本脚本拒绝外发；
    请改用你组织内部的模型池/代理（如内部网关或私有部署模型）。

复用 freebrain 引擎: 同目录下 freebrain.py + providers.json(+ .state/freebrain/keys.env)。

用法:
  python brain.py ask "用一句话解释X"                       # 纯问答
  python brain.py ask "这份日志的根因是什么" --ctx-file big.log --max 600
  python brain.py digest big.log --question "有哪些报错" --max 500
  python brain.py extract --file big.json --schema '{"type":"object","properties":{"id":{"type":"string"}}}' "抽出所有 id"
  echo "..." | python brain.py digest - --question "要点"
通用选项: --provider NAME  --model M  --max N  --chunk 6000  --parallel N  --json  --sensitive
"""
import argparse, json, os, sys, time
import concurrent.futures as cf

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import freebrain as fb  # reuse provider registry + rotation engine


def _ready(provs, keys, sensitive):
    out = []
    for p in provs:
        p = dict(p); p["_key"] = fb._key_for(p, keys)
        if p["kind"] == "nokey" or p["_key"]:
            out.append(p)
    out.sort(key=lambda p: (p["kind"] != "nokey",))
    return out


def _ask_rotating(prompt, system, model, timeout, provs, cool, wait_s=0):
    """Try providers in order, update cooldown on rate-limit. Returns (ok, content, prov_name).
    wait_s>0: 本调用最多花 wait_s 秒穿越冷却(可多次睡→重试)，让单入口(如 pollinations 45s)
    也能无人值守跑多块 digest，不必人工补重试。wait_s=0 时冷却即放弃(与旧行为一致)。"""
    deadline = time.time() + wait_s if wait_s > 0 else 0.0
    failmsg = "all providers unavailable/cooling (need a free key for volume; see .state/freebrain/keys.env)"
    while True:
        now = time.time()
        for p in provs:
            if cool.get(p["name"], 0) > now:
                continue
            try:
                content, meta = fb._call(p, prompt, system, model, timeout)
                return True, content, p["name"]
            except Exception as e:
                s = f"{p['name']}: {type(e).__name__} {str(e)[:120]}"
                cool[p["name"]] = now + (p.get("cooldown_s", 60) if fb._rate_limited(s) else 20)
                fb._save_cool(cool)
        if deadline:
            now = time.time()
            if now >= deadline:
                return False, failmsg, None
            nxt = min([v for v in cool.values() if v > now], default=now + 3)
            # +3s 越过限速边界(服务端按整窗 45s 计，卡点重试易仍 402)
            delay = min(deadline - now, max(3.0, nxt - now + 3.0))
            time.sleep(delay)
            continue
        return False, failmsg, None


def _read(path):
    if path in (None, "-"):
        return sys.stdin.read()
    return open(path, encoding="utf-8", errors="ignore").read()


def _chunks(text, size):
    text = text.strip()
    if len(text) <= size:
        return [text]
    return [text[i:i + size] for i in range(0, len(text), size)]


def cmd_ask(a, provs, cool):
    prompt = a.prompt or ""
    if a.ctx_file:
        ctx = _read(a.ctx_file)
        # 若上下文不大(<chunk)直接并入；否则提示改用 digest，避免超长
        if len(ctx) > a.chunk * 3:
            sys.stderr.write("[brain] ctx-file 太大，建议用 digest。仍按前 %d 字符处理。\n" % (a.chunk * 3))
            ctx = ctx[:a.chunk * 3]
        prompt = f"材料如下:\n{ctx}\n\n问题:{prompt}"
    ok, content, pn = _ask_rotating(prompt, a.system, a.model, a.timeout, provs, cool, wait_s=a.wait_rate)
    return ok, content, {"provider": pn, "mode": "ask"}


def cmd_digest(a, provs, cool):
    q = a.question or "用要点形式总结，突出关键事实、数字、异常"
    text = _read(a.file if a.file != "-" else "-")
    chunks = _chunks(text, a.chunk)
    meta = {"chunks": len(chunks), "mode": "digest"}
    if len(chunks) == 1:
        ok, content, pn = _ask_rotating(f"按此要求处理材料：{q}\n\n材料:\n{chunks[0]}",
                                        a.system, a.model, a.timeout, provs, cool, wait_s=a.wait_rate)
        meta["provider"] = pn
        return ok, content, meta
    # map: 每块摘要(可并行)
    def _map(ch):
        ok, c, pn = _ask_rotating(f"提炼这部分的要点(勿编造)：\n{ch}", None, a.model, a.timeout, provs, cool, wait_s=a.wait_rate)
        return (ok, c)
    summaries = []
    if a.parallel > 1:
        with cf.ThreadPoolExecutor(max_workers=a.parallel) as ex:
            for ok, c in ex.map(_map, chunks):
                if ok: summaries.append(c)
    else:
        for ch in chunks:
            ok, c = _map(ch)
            if ok: summaries.append(c)
    if not summaries:
        return False, "map 阶段所有块失败(公网入口限速/不可用)", meta
    joined = "\n---\n".join(summaries)
    ok, content, pn = _ask_rotating(f"这是若干分段的要点，请合并成一份连贯摘要，按问题作答：{q}\n\n{joined}",
                                    a.system, a.model, a.timeout, provs, cool, wait_s=a.wait_rate)
    meta["provider"] = pn; meta["mapped"] = len(summaries)
    return ok, content, meta


def cmd_extract(a, provs, cool):
    text = _read(a.file if a.file else a.text)
    if len(text) > a.chunk * 3:
        text = text[:a.chunk * 3]
    prompt = (f"只输出合法 JSON，严格遵守 schema，不要解释、不要 markdown 代码块。\n"
              f"schema: {a.schema}\n要求: {a.prompt}\n\n材料:\n{text}")
    ok, content, pn = _ask_rotating(prompt, "你是严格的JSON抽取器，只输出JSON。", a.model, a.timeout, provs, cool, wait_s=a.wait_rate)
    return ok, content, {"provider": pn, "mode": "extract"}


def main():
    ap = argparse.ArgumentParser(description="Free public external brain for the main Claude. NEVER send sensitive data.")
    ap.add_argument("cmd", nargs="?", default="ask", choices=["ask", "digest", "extract", "list"])
    ap.add_argument("prompt", nargs="?", help="ask 的问题 / extract 的要求")
    ap.add_argument("--file", help="digest 的输入文件 / extract 的材料文件('-')")
    ap.add_argument("--ctx-file", help="ask 的附带材料文件")
    ap.add_argument("--question", help="digest 的问题/摘要要求")
    ap.add_argument("--schema", help="extract 的 JSON schema")
    ap.add_argument("--text", help="extract 的内联材料")
    ap.add_argument("--provider", help="指定入口(默认自动轮换)")
    ap.add_argument("--model"); ap.add_argument("--system")
    ap.add_argument("--max", type=int, default=800)
    ap.add_argument("--chunk", type=int, default=6000, help="分块字符数")
    ap.add_argument("--parallel", type=int, default=1, help="digest map 并发数(需免费key)")
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--wait-rate", type=int, default=0,
                    help="每次调用最多花N秒穿越限速冷却(可多次睡→重试);单入口pollinations无人值守跑digest建议N≥120")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--sensitive", action="store_true", help="敏感数据：拒绝外发")
    a = ap.parse_args()

    if a.sensitive:
        sys.stderr.write("REFUSED: 敏感/生产数据禁止外发到公网外脑。"
                         "请改用你组织内部的模型池/代理。\n")
        sys.exit(4)

    provs = _ready(fb._load_providers(), fb._load_keys(), a.sensitive)
    if a.provider:
        provs = [p for p in provs if p["name"] == a.provider] or provs
    cool = fb._load_cool()

    if a.cmd == "list":
        for p in provs:
            print(f"{p['name']:18s} {p['kind']:8s} ready")
        return

    if a.cmd == "ask":
        ok, content, meta = cmd_ask(a, provs, cool)
    elif a.cmd == "digest":
        if not a.file:
            sys.stderr.write("digest 需要 --file（或 '-' 读 stdin）\n"); sys.exit(2)
        ok, content, meta = cmd_digest(a, provs, cool)
    else:  # extract
        if not a.schema or not (a.file or a.text):
            sys.stderr.write("extract 需要 --schema 和 --file/--text\n"); sys.exit(2)
        ok, content, meta = cmd_extract(a, provs, cool)

    if a.json:
        print(json.dumps({"ok": ok, "content": content, "meta": meta}, ensure_ascii=False, indent=2))
    else:
        print(content if ok else f"[brain error] {content}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()

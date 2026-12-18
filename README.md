# free-external-brain

A tiny, stdlib-only "external brain" for local AI coding agents: offload the token-expensive but low-IQ chores (summarize / digest / extract / classify / draft) on **public, non-sensitive material** to free public LLM endpoints, and keep your main model's context clean.

**English** | [中文](#中文)

## Why

- **Save tokens, truly.** `digest` reads the big file itself, chunks it, map-reduces it on public free endpoints, and returns only the bullet points. The raw material never enters your main agent's context.
- **No paid key required.** Works out of the box with a free no-key endpoint (pollinations), and rotates across ~12 OpenAI-compatible providers to dodge per-site rate limits.
- **Privacy guardrail baked in.** These are public third-party services. Never send customer PII / production data / credentials / internal code. Pass `--sensitive` and the tool refuses (exit 4), telling you to use your own internal model pool.

## Install

```bash
pip install free-external-brain     # installs the `freebrain` and `brain` commands
```

Python 3 standard library only — no dependencies. Or skip the install and run the scripts
in place from a clone (`python freebrain.py ...`, `python brain.py ...`).

## Quick start

```bash
freebrain --list                                     # list providers & readiness
freebrain "explain compound interest in one sentence"
brain ask "what is the root cause of this log" --ctx-file big.log
brain digest big.log --question "any errors?"
brain extract --file rows.json --schema '{"type":"object","properties":{"id":{"type":"string"}}}' "extract all ids"
brain list
```

## Free keys (unlock batch / parallel)

Without a key, only pollinations is available (1 req / 45s per IP, payload >~120KB -> 413). For real throughput,
grab a free key from SiliconFlow / OpenRouter / Groq / Gemini / etc. and put it in
`~/.state/freebrain/keys.env` (override the directory with `FREEBRAIN_HOME`), named exactly after `key_env` in `providers.json`, e.g.:

```
OPENROUTER_API_KEY=sk-...
SILICONFLOW_API_KEY=sk-...
```

One free key usually unlocks many `:free` models (see `providers.json`).

## Commands

| Command | What it does |
|---|---|
| `brain.py ask "question" [--ctx-file F]` | One-shot Q&A, optionally with an attached file |
| `brain.py digest --file F --question "..."` | Read a big file, chunk it, map-reduce summarize, return only key points |
| `brain.py extract --file F --schema '{...}' "instruction"` | Strict JSON extraction according to a JSON schema |
| `brain.py list` | List ready providers |
| `freebrain.py --list` | List providers, readiness & cooldown |
| `freebrain.py "prompt" [--provider NAME] [--model M]` | Call with automatic rotation / cooldown handling |

Common options: `--provider --model --system --chunk 6000 --parallel N --max N --timeout --json --sensitive`.

## Privacy red line (hard-coded)

These endpoints are **public third-party services** — requests leave your machine.
**Never** send customer PII, production data, internal code, or credentials.
`--sensitive` makes the tool refuse to send (exit 4) and point you to your own internal model pool / proxy.

## Use as a Claude Code skill

Copy this folder into `~/.claude/skills/external-brain/` and the included `SKILL.md` makes it discoverable
by Claude Code as a skill (the `SKILL.md` documents the exact paths and usage).

## Files

| File | Role |
|---|---|
| `free_external_brain/brain.py` | Facade: ask / digest / extract / list, `--sensitive` refusal |
| `free_external_brain/freebrain.py` | Engine: registry loader, OpenAI-compatible calls, rotation & cooldown |
| `free_external_brain/providers.json` | Registry of ~12 free public OpenAI-compatible providers |
| `freebrain.py` / `brain.py` | Repo-root launchers (run the scripts in place without installing) |
| `SKILL.md` | Claude Code skill manifest / usage doc |
| `~/.state/freebrain/keys.env` | Free API keys (create yourself, gitignored) |
| `~/.state/freebrain/cooldown.json` | Runtime cooldown cache (auto-generated) |

## License

MIT — see [LICENSE](LICENSE).

---

## 中文

给本地 AI 编码代理用的「免费公网外脑」：把**费 token 但不需要高智商**的脏活（摘要 / 长材料消化 / 结构化抽取 / 分类 / 起草）外包给**公网免费大模型入口**，只在**公开且非敏感**的材料上用。

- **真省 token**：`digest` 自己读大文件、分块、在公网免费入口上做 map-reduce，只回要点；原始大材料不进主模型的上下文。
- **免付费 key**：开箱即用 pollinations 免 key 入口；~12 家 OpenAI 兼容免费入口自动轮换绕限速。
- **隐私红线写死在码里**：这些是公共第三方服务。严禁发送客户 PII / 生产数据 / 凭据 / 内部代码；加 `--sensitive` 直接拒绝外发（exit 4），提示改用你组织内部的模型池/代理。

```bash
python freebrain.py --list
python brain.py ask "用一句话解释复利"
python brain.py digest big.log --question "有哪些报错"
python brain.py extract --file rows.json --schema '{"type":"object","properties":{"id":{"type":"string"}}}' "抽出所有 id"
```

只依赖 Python 3 标准库。`pip install free-external-brain` 得到 `freebrain` / `brain` 两个命令；也可以克隆后在仓库里直接 `python freebrain.py ...`。要批量/并发，去 SiliconFlow / OpenRouter 等拿免费 key，写进 `~/.state/freebrain/keys.env`（目录可用 `FREEBRAIN_HOME` 改，变量名对应 `providers.json` 的 `key_env`）。

MIT License.

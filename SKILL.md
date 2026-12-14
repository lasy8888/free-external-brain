---
name: external-brain
description: 公网「免费外脑」——把费token但不需要高智商的活（摘要/抽取/分类/起草）外包给本机/内网以外的免费大模型入口，助本地主 Claude 省token、并行提效。走 brain.py（复用 freebrain 的多家免费入口轮换）。当任务涉及：把**非敏感公开材料**做摘要/长材料消化(digest)、按 JSON schema 结构化抽取(extract)、或一次性问答(ask)，且想省本机算力时使用。⚠仅限公开/非敏感材料；客户PII/生产数据/内部代码/凭据一律禁止外发，改用你组织内部的模型池/代理。
version: v1.0
---

# external-brain（公网免费外脑）

给本地主 Claude 分担「费 token 但不需要高智商」的脏活，把算力外包到**本机/内网以外**的
免费大模型入口（多家轮换），省本地 token、可并行。它只做公开/非敏感材料；
敏感/生产数据一律不该走公网，请改用你组织内部的模型池/代理。

工具路径（装在 skill 目录下时）：
```
python ~/.claude/skills/external-brain/brain.py <子命令> ...
```

## 三个子命令

| 子命令 | 干什么 | 什么时候用 |
|---|---|---|
| `ask "问题" [--ctx-file F]` | 纯问答；`--ctx-file` 附带一份材料 | 一次性判断/解释/起草，材料不大（<~3×chunk） |
| `digest --file F --question "…"` | **自己读大文件→分块→map-reduce 摘要，只回要点** | 长日志/大JSON/长文，**原始材料不进主上下文＝真省 token**（核心价值） |
| `extract --file F --schema '{...}' "要求"` | 按 JSON schema 严格抽取，只输出 JSON | 让结果机器可判：字段抽取、批量打标 |

`list` 看哪些入口就绪/冷却。通用选项：`--provider --model --chunk 6000 --parallel N --max N --timeout --json --sensitive`。

## 用法

```bash
B="python ~/.claude/skills/external-brain/brain.py"
$B ask "用一句话解释复利"
$B digest --file big.log --question "有哪些报错，根因是什么"          # 大日志→只要要点
$B extract --file rows.json --schema '{"type":"object","properties":{"id":{"type":"string"}}}' "抽出所有 id"
$B list
```

## 隐私红线（写死在码里）

这些是**公共第三方**，请求会离开你的本机/内网。**严禁**发送客户 PII / 生产业务数据 / 内部代码 / 凭据。
加 `--sensitive` 本技能一律拒发（exit 4）并提示改用你组织内部的模型池/代理。只做「无所谓的公开信息」类推理。

## 免费 key（解锁批量/并发）

无 key 时只有 pollinations 免key入口：**1 次/45 秒/IP**（多块 digest、`--parallel` 跑不动）、**payload>~120KB 回 413**。
要真能批量，去 SiliconFlow / OpenRouter（注册即送、OpenAI 兼容）拿免费 key，写进
`~/.claude/skills/external-brain/.state/freebrain/keys.env`（按 `providers.json` 的 `key_env` 命名，如
`OPENROUTER_API_KEY=sk-...`）。一个 key 可解锁多家 `:free` 模型（注册表见同目录 `providers.json`）。

## 文件

| 文件 | 作用 |
|---|---|
| `brain.py` | 外脑门面（ask/digest/extract/list，`--sensitive` 拒发） |
| `freebrain.py` | 引擎：读注册表、OpenAI 兼容调用、轮换/冷却绕限速 |
| `providers.json` | 多家公网免费入口注册表 |
| `.state/freebrain/keys.env` | 免费 key（按 key_env 命名，自行创建；已 gitignore） |
| `.state/freebrain/cooldown.json` | 运行时冷却缓存（自动生成；已 gitignore） |

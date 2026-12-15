# qatlas-discovery

QuantumAtlas 的检索与匹配客户端。Python 3.11+，运行时只依赖标准库。两个命令共享同一个协议，分别保留检索与只读匹配的语义。源码不包含数据库连接或外部学术源 SDK。

## 通过 qatlas-cli 使用

```bash
qatlas search "quantum phase estimation" --limit 5
qatlas search https://arxiv.org/abs/1706.03762v7 --json
qatlas search 1706.03762 --no-match
qatlas match 1706.03762 --strict --ids
qatlas match --title "Attention Is All You Need" --author Vaswani --year 2017
qatlas match --file references.txt --strict --jsonl
printf '%s\n' 1706.03762 2302.02454 | qatlas match --file - --ids
```

- `search` 对 DOI、arXiv 和 OpenAlex 编号先查本站。唯一命中且有标题时直接使用已有题录。未命中或可选匹配服务暂时不可用时，继续检索。权限、配额和歧义错误会明确返回。需要外部摘要可加 `--no-match`。主题词、指定来源、调研、AI 总结沿用各自的检索流程，`qa_…` 直接读题录。
- `match` 仅调用 `/api/papers/match`，不访问外部文献库、不新增题录。用 `--doi`、`--arxiv`、`--openalex`、`--qatlas-id`、`--url` 或 `--title` 指定类型。标题按完整词集匹配，可以指定第一作者姓氏、年份。
- 批量输入是 UTF-8 纯文本，每行一个编号、链接或标题。忽略空行，保留顺序和重复项。按 50 项、64 KiB 双重限制分批。`--jsonl` 逐条输出，`--json` 返回完整的 results 数组，`--ids` 仅输出唯一 ID。
- 默认退出码 0 表示至少一项匹配（包括歧义），`--ids` 则要求有可输出的 ID。`--strict` 要求所有输入都唯一命中且未截断。退出码 1 表示匹配条件未满足，2 表示用法或输入错误，3 表示服务或响应错误。流式处理已输出的记录即使在后续批次失败时也会保留，调用方应检查退出码。

## 集成与测试

宿主传入 `connect(args, parser)` 返回满足 `qatlas_discovery.api.Client` 的对象，再调用
`search.main(argv, connect=connect, version=version)` 或 `match.main(...)`。宿主负责身份验证、服务地址、超时、版本协商和 HTTP，错误通过 `RequestError` 传递。服务端专用的 `--direct` 模式由宿主按需分派给已有插件。

```bash
uv sync --locked
uv run --no-sync ruff check .
uv run --no-sync pytest -q
uv build --no-build-isolation --python .venv/bin/python
```

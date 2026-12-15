# qatlas-discovery

[QuantumAtlas](https://github.com/IAI-USTC-Quantum/QuantumAtlas) · [CLI](https://github.com/IAI-USTC-Quantum/qatlas-cli) · [Search 检索](https://github.com/IAI-USTC-Quantum/qatlas-search) · [Match 匹配](https://github.com/IAI-USTC-Quantum/qatlas-match) · [Apache-2.0](LICENSE)

QuantumAtlas 的检索与匹配客户端。Python 3.11+，运行时只依赖标准库。两个命令共享同一个协议，分别保留检索与只读匹配的语义。源码不包含数据库连接或外部学术源 SDK。

## 源码安装

在 Python 3.11+ 虚拟环境中安装库，或在下方的开发环境中测试。

```bash
python -m pip install git+https://github.com/IAI-USTC-Quantum/qatlas-discovery.git
python -c "from qatlas_discovery import search, match"
```

## 通过 qatlas-cli 使用

命令由接入 Discovery 的 CLI 提供。单独安装库不会注册 `qatlas` 命令。
PyPI 的 `qatlas-cli 0.39.1` 仍使用旧版检索。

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
git clone https://github.com/IAI-USTC-Quantum/qatlas-discovery.git
cd qatlas-discovery
uv sync --locked
uv run --no-sync ruff check .
uv run --no-sync pytest -q
uv build --no-build-isolation --python .venv/bin/python
```

## 参与开发

欢迎通过 [Issues](https://github.com/IAI-USTC-Quantum/qatlas-discovery/issues) 提交可复现的问题，或用 Pull Request 贡献改进。
涉及行为变化时请附离线测试，使用合成样例或模拟响应。请先移除凭据、内部地址和用户数据。

源码按 [Apache License 2.0](LICENSE) 许可。外部数据源、论文全文及托管服务各自的访问条件仍然适用。

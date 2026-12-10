# 规则读取与按需展开

AgentWiki 将启动时的必读规则、按任务展开的模块，以及个人资料和服务分开读取。规则正文由用户维护，程序不自动概括、重排优先级或删减约束。

## 开始一项工作

```sh
agentwiki --instance PATH status
agentwiki --instance PATH context --scope project:example
```

`context` 返回全局与指定**精确 scope** 的完整目录及必读正文。它包含 active 的 rule、preference，以及明确设置了 `loading` 的 workflow。未设置读取方式的旧 rule/preference 始终必读；普通 workflow 仍作为 `search/read` 按需查询的参考，不会自动登记为启动模块。profile、service、草稿、归档和凭据不进入目录。

读完目录中的每个触发条件和所有已返回正文，再决定要展开的模块。涉及或者不能确定是否涉及的模块都先展开。例如工作转入发布阶段时，重新检查发布条件：

```sh
agentwiki --instance PATH context --scope project:example --topic publish --expect-snapshot SNAPSHOT
agentwiki --instance PATH context --scope project:example --include ID --include OTHER_ID --expect-snapshot SNAPSHOT
agentwiki --instance PATH context --scope project:example --all --expect-snapshot SNAPSHOT
```

`SNAPSHOT` 使用上一份目录的 `snapshot`。主题名和 ID 必须取自当前目录；主题按“任一匹配”展开。每次调用独立选择，需一次带上当前需要的全部主题/ID。`--all` 展开目录中的全部模块。CLI 不从任务描述猜测意图，Agent 必须检查所有 `when`；任务、阶段或 scope 改变时重新检查。

两次读取间适用条目的正文、来源、读取设置或成员发生变化，返回 `context_changed` 和退出码 3。此时重新取得目录并判断条件，不能沿用旧目录的选择。每份目录和正文来自同一次数据库读取。

## 设置读取方式

`create --file` 和 `update ID --file --expect REVISION` 接受两个可选字段：

| 字段 | 类型与含义 |
| --- | --- |
| `loading` | 仅 rule、preference、workflow 可用。`{"mode":"always"}` 表示必读；按需配置见下例。 |
| `source_summary` | 1–240 字符的简要来源，保留完整 `source`。不影响是否加载正文。 |

按需配置必须同时包含 `mode`、`when`、`summary`、`topics`。`when` 写触发条件；`summary` 写目录中必须知道的约束和用途，两者各为 1–1000 字符。`topics` 为 1–16 个主题名，使用小写英文字母、数字、点、下划线或连字符，以字母或数字开头，每个最长 64 字符。重复主题会去重。

在私人示例目录，将以下内容保存为 `module.json`：

```json
{
  "kind": "workflow",
  "title": "发布操作",
  "body": "发布前核对当前授权、变更说明与构建结果；发布后核对下载文件。",
  "scope": "global",
  "status": "active",
  "source": "示例用户于 2026-12-10 明确确认。",
  "source_summary": "示例用户明确确认",
  "loading": {
    "mode": "on_demand",
    "when": "准备推送发布分支、创建版本标签或发布安装包时。",
    "summary": "进入发布阶段前必须读取完整发布操作；规则本身不授予发布权限。",
    "topics": ["publish"]
  }
}
```

```sh
agentwiki --instance ./demo init --name "Synthetic example"
agentwiki --instance ./demo create --file module.json
agentwiki --instance ./demo context
agentwiki --instance ./demo context --topic publish
```

前三条命令先创建空的合成实例和一个模块，再取得目录；最后一条展开模块正文。新实例没有其他规则，因此初次 context 的 `records` 为空，但目录会列出发布模块及其触发条件。

修改读取方式使用已有修订号并发保护。`loading: null` 清除设置：rule/preference 恢复默认必读，workflow 退出启动目录；`source_summary: null` 清除简要来源。普通正文修改和现有看板编辑保留读取设置。设置及其变更进入修订历史和备份，不自动把旧规则改为按需。

**数据格式兼容性：**读取旧实例不迁移数据。第一次成功保存 `loading` 或 `source_summary`，数据库格式在同一写入事务内升为 2；失败会回滚。之后须使用 AgentWiki 0.2 或更高版本访问该数据库，0.1.x 会拒绝访问。`status.database_schema` 可核对当前格式。备份格式同步为 2，保留所有历史；新版也能恢复格式 1 的备份。启用新设置前保留完整私人备份并停止旧版进程，不要让不同版本同时操作同一实例。回退旧程序须恢复启用前的备份，不能手动降低格式号。

## 返回结构与来源追溯

成功的标准输出为 UTF-8 JSON，使用 LF 换行：`{"ok":true,"data":...}`。`context` 的 data 如下：

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `format` / `format_version` | 字符串 / 整数 | `agentwiki-context` / `1`，规则读取协议版本。 |
| `scope` | 字符串 | 当前精确范围；结果也含 global。 |
| `snapshot` | 字符串 | 适用条目完整内容的 SHA-256 指纹，用于展开时检查变化。 |
| `catalog` / `catalog_count` | 数组 / 整数 | 完整适用目录及数量，包含必读和按需条目。 |
| `records` / `record_count` | 数组 / 整数 | 本次全部必读及选中模块的正文及数量。 |
| `deferred` | 字符串数组 | 尚未展开的按需 ID，必须检查其触发条件。 |
| `selection` | 对象 | 本次去重后的 `topics`、`include` 数组及 `all` 布尔值。 |
| `complete` | 布尔值 | 成功时为 true：本次选择的响应完整，不代表 Agent 已经读完或有权执行。 |
| `omitted` | 整数 | 成功时恒为 0；不会因预算默默丢弃目录或正文。 |
| `notice` | 字符串 | 完整性和存储内容的适用边界。 |

每个 catalog 条目包含 `id`、整数 `revision`、`kind`、`title`、`scope`、`updated_at`、`loading`、`source_preview` 和 `source_shortened`。来源预览优先使用明确填写的 `source_summary`，否则为原来源的前 240 个 Unicode 字符；与完整来源不同即标记 `source_shortened=true`。

records 中每项为 `id`、`revision`、未经缩写的 `body`，按 ID 和修订与目录对应。每个目录 ID 必须恰好位于 records 或 deferred 之一。必须读完全部目录和返回正文，不能仅检查数量或 `complete` 后就开始工作。

完整来源、创建时间、标签及其他字段可按目录指定修订取回：

```sh
agentwiki --instance PATH read ID --revision REVISION
```

省略 `--revision` 返回当前条目。指定修订不存在时明确失败，不会退回最新版本。历史记录用于追溯，不自动成为当前规则。来源预览缩短不会改写数据库中的 source。

## 预算、输出文件与自动分段

默认没有预算和条目数上限。显式 `--budget N` 是**完整输出 JSON**（含目录、选中正文、元数据、缩进和末尾 LF）的 Unicode 字符数上限，不是 token 或 UTF-8 字节数。最小 100，无固定上限。

超限时 stdout 为空，stderr 返回 `ok=false`、错误码 `context_budget_exceeded`、`details.complete=false`、`scope`、`budget`、`required_characters` 和本次正文的 `record_count`，退出码 2。不会返回部分成功，也不会创建指定的输出文件。去掉预算即可重新读取同一选择。

Agent 工具截断输出时，由 Agent 自动保存同一选择到新的私人文件并分段读取：

```sh
agentwiki --instance PATH context --scope project:example --include ID --expect-snapshot SNAPSHOT --output PRIVATE_NEW_FILE
agentwiki context-page PRIVATE_NEW_FILE --sha256 FILE_HASH --offset 0 --length 4000
```

`--output` 只创建新文件，不覆盖已有路径；相对路径按当前工作目录解析，并自动建立父目录。使用公共仓库外的私人临时目录。文件为完整标准响应，POSIX 新文件权限为 0600。stdout 只返回写入回执，包括绝对 `output`、`scope`、`snapshot`、目录/正文数量、`characters`、UTF-8 `bytes`、文件 `sha256` 和说明。保存回执不是规则正文，不能据此宣称已经读取。

`context-page` 不需要实例或数据库连接。`--sha256` 必填，使用**文件回执**的 sha256，不能误用 snapshot 指纹；每页先检查完整文件的散列和结构。offset 是从 0 开始的 Unicode 字符偏移，length 默认 4000，允许 1–16000。长 JSON 字符串按字符切分，不受单行长度影响。

每页 data 包含 `scope`、`snapshot`、`sha256`、`offset`、`end_offset`（不含该位置）、`total_characters`、`next_offset`、`eof` 和 `text`。读完 text，再按 next_offset 连续读取，直到 eof 为 true、next_offset 为 null，且 end_offset 等于回执 characters。不能跳页。工具截断某页时，从同一 offset 缩小 length 重读。页偏移超过文件长度报错；文件改变返回 context_changed，需生成新快照并从头读取。

若重新选择时目录已变，重新读取目录并判断触发条件。若环境容量不足以读完，Agent 停止依赖规则的工作并报告具体阻塞，不能把剩余规则交给用户手动找齐或自行概括掉。

## 命令参数与错误

| 命令 | 参数 | 默认值 / 行为 |
| --- | --- | --- |
| `context` | `--scope TEXT` | global；1–500 字符，不允许空值或首尾空白，不做模糊或路径前缀匹配。 |
| `context` | `--topic TEXT` | 空；可重复，命中任一主题即展开。未知主题报错。 |
| `context` | `--include ID` | 空；可重复，ID 必须在本次适用目录内。 |
| `context` | `--all` | false；展开全部目录条目。 |
| `context` | `--expect-snapshot SHA256` | 无；不匹配时报错，不返回新旧混合内容。 |
| `context` | `--budget INTEGER` | 无；预算不足明确失败。 |
| `context` | `--output FILE` | 无；保存完整响应并返回回执。 |
| `context-page FILE` | `--sha256 SHA256` | 必填，校验保存的文件。 |
| `context-page FILE` | `--offset INTEGER` | 0；不得为负或超过文件长度。 |
| `context-page FILE` | `--length INTEGER` | 4000；1–16000。 |
| `read ID` | `--revision INTEGER` | 无；指定时须为正整数。 |

全局 `--instance PATH` 或 `AGENTWIKI_HOME` 选择实例，默认 `~/.agentwiki`；context-page 只读指定文件，不使用实例。

成功退出 0。请求、预算、文件或数据错误退出 2；修订冲突、context_changed 退出 3；中断退出 130。业务错误在 stderr 输出 `{"ok":false,"error":{"code":"...","message":"..."}}`，预算错误另含 error.details。命令参数解析错误由 argparse 输出帮助或错误文本。读取失败、无效 JSON、工具截断或非零退出均不能视为完整读取。

## Python 接口

```python
from agentwiki.core import Store

store = Store("/absolute/private/instance")
initial = store.context("project:example")
expanded = store.context(
    "project:example", topics=["publish"], expected_snapshot=initial["snapshot"]
)
```

`Store.context(scope="global", *, topics=(), include=(), all_modules=False, expected_snapshot=None, budget=None)` 返回上述 data 对象。topics/include 接受字符串列表或元组，all_modules 对应 --all。不会写实例。预算异常为 `ContextBudgetExceeded`（含 details），快照变化为 `ContextChanged`（继承 Conflict），其他业务错误为 WikiError。

`Store.get(id, *, revision=None)` 返回当前或指定修订的完整条目；不存在时抛 Missing。`agentwiki.context.save_context(path, data)` 保存完整响应并返回回执，不覆盖已有文件；`read_context_page(path, expected_sha256, *, offset=0, length=4000)` 返回上述页面对象，文件改变抛 ContextChanged，文件 I/O 和解析错误保持对应 Python 异常，由 CLI 转为结构化失败。

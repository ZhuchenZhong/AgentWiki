# 条目格式与修订

CLI、看板、迁移和备份共用 Python 核心校验。输入是一个 UTF-8 JSON 对象，不接受未知字段。

## 可编辑字段

| 字段 | 类型、默认值和限制 |
| --- | --- |
| `kind` | 必填字符串：profile、preference、rule、service、workflow。 |
| `title` | 必填非空字符串，最多 240 字符。 |
| `body` | 必填非空字符串，最多 200000 字符；保存 Markdown 源码。 |
| `source` | 必填非空字符串，最多 2000 字符；说明来源、日期和核实依据。 |
| `scope` | 字符串，默认 global，最多 500 字符；精确匹配，项目范围不包含子路径范围。 |
| `status` | 字符串，默认 draft；可选 draft、active、archived。 |
| `tags` | 字符串数组，默认空；最多 30 项，每项 1–80 字符，首尾空白去除并去重排序。 |
| `loading` | 可选对象，仅 rule/preference/workflow；always 或 on_demand 的完整设置见[读取方式](context.md#设置读取方式)。 |
| `source_summary` | 可选非空字符串，最多 240 字符，用于来源预览，不改变 source。 |

字符数按 Unicode 字符计算。title、body、scope、source 不能只有空白；长度校验包含首尾空白，保存时去除这四个字段的首尾空白，保留内部文本与换行。仅 loading 和 source_summary 接受 null，表示清除可选设置。其他字段不接受 null。已知密钥格式会触发输入拒绝；凭证使用独立引用，不写入正文或来源。

## 创建与更新

在私人临时目录保存 `record.json`：

```json
{
  "kind": "preference",
  "title": "示例回答风格",
  "body": "先给结论，再补充依据。",
  "source": "示例用户于 2026-12-10 确认",
  "scope": "global",
  "status": "active",
  "tags": ["沟通"]
}
```

```sh
agentwiki --instance ./demo init --name "Synthetic example"
agentwiki --instance ./demo create --file record.json --actor user
```

create 成功返回完整条目，其中 id 为程序生成的 UUID，revision 为 1，created_at 与 updated_at 为带时区的时间字符串。这些字段不可通过 create/update 写入。

读取当前条目后，将要修改的字段保存为 `changes.json`，例如 `{"body":"先给结论，解释保持简洁。"}`：

```sh
agentwiki --instance ./demo read ID
agentwiki --instance ./demo update ID --file changes.json --expect 1 --actor codex
agentwiki --instance ./demo read ID
agentwiki --instance ./demo history ID
agentwiki --instance ./demo read ID --revision 1
```

ID 使用 create 返回值，--expect 使用刚读到的修订。update 只接受非空的修改对象，未提供字段保留原值；校验通过后修订号加一，并在同一事务记录历史。修订冲突退出 3，不写入任何内容。重新读取并理解差异后再更新，不猜测版本号重试。归档是 `{"status":"archived"}` 更新，保留历史；CLI 不提供删除命令。

## 返回结构

`read`、`create`、`update` 的成功 data 为上述完整条目。`read --revision N` 返回指定历史条目；不存在时返回 not_found，不退回最新版本。

`search` 的 data 为 `{records: [...], count: INTEGER, limit: INTEGER}`，records 是完整条目。count 是本次返回数，等于 limit 时不能推断已经查完；需要按范围、类别和主题细分查询。启动规则读取使用不限条目数的 context。

`history` 的 data 为数组，按修订号从新到旧排列。每项包含 `entry_id`、`revision`、完整 `document`、`actor` 和 `at`；历史用于追溯，不自动作为当前规则。

`context` 的目录、正文、完整性与指纹协议见[返回结构与来源追溯](context.md#返回结构与来源追溯)。它只读取 active 的适用记录，个人资料、服务、draft、archived 和凭据不会进入目录。

JSON 数据库备份保留完整条目和修订链。新增读取字段会启用格式 2，完整兼容性说明见[升级指南](upgrading.md#兼容性与回退)。

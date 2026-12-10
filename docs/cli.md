# CLI 参考

适用于 AgentWiki 0.2。安装与激活独立环境后运行 `agentwiki`，或用该环境的解释器运行 `python -m agentwiki`，二者相同。

## 调用、路径与输出

```text
agentwiki [--instance PATH] COMMAND ...
agentwiki --version
agentwiki COMMAND --help
```

`--instance` 是全局参数，放在子命令之前。优先使用显式路径，其次环境变量 `AGENTWIKI_HOME`，最后为 `~/.agentwiki`。实例路径支持展开 ~ 并转换为绝对路径；其他文件参数相对当前工作目录解析。除非另有说明，不会自动初始化实例。所有命令支持 `-h/--help`，`--version` 只输出程序版本。

正常业务结果在 stdout 输出 UTF-8、LF 换行的 JSON，结构为 `{"ok":true,"data":...}`。业务失败在 stderr 输出 `{"ok":false,"error":{"code":"...","message":"..."}}`，stdout 不输出部分成功；预算失败另有 `error.details`。帮助、参数解析错误、前台服务消息和 secret run 的子进程输出不是这个 JSON 协议。

| 退出码 | 含义 |
| --- | --- |
| 0 | 命令成功；不代表 Agent 已读完规则或具备执行授权。 |
| 2 | 参数、预算、数据、文件、凭据或其他操作失败。 |
| 3 | 修订、实例初始化、注册等冲突，或 context_changed。 |
| 130 | CLI 捕获到键盘中断。前台服务处理 Ctrl+C 后正常停止。 |

secret run 透传子进程退出码，不包装 stdout/stderr。其他非零退出或无效/被工具截断的 JSON 均不得当作成功。

## 实例与条目

| 命令 | 参数与默认值 | 行为与返回 data |
| --- | --- | --- |
| `init [--name TEXT]` | name 默认 My Wiki。 | 只允许新目录或空目录，创建数据库与配置；返回 status。已有内容不覆盖。 |
| `status` | 无。 | 返回 schema、id、name、path、integrity、records、states、credential_refs、database_schema。schema 是实例目录配置格式，database_schema 是数据库格式。 |
| `search [QUERY]` | QUERY 默认空；`--kind` 可选条目类型；`--scope` 可选精确范围；`--status` 默认 active，可选 draft/active/archived/all；`--limit` 默认 100，1–1000。 | 多个关键词按 AND 匹配标题、正文和标签，不区分大小写；scope 同时包含 global。返回 records、count、limit。无 scope 时跨所有范围，结果上限不是总数。 |
| `read ID [--revision INTEGER]` | ID 必填；revision 可选正整数。 | 返回当前或指定历史修订的完整条目；不存在时 not_found。 |
| `history ID` | ID 必填。 | 返回完整修订数组，从新到旧。 |
| `create --file FILE [--actor TEXT]` | file 必填，`-` 从 stdin 读取；actor 默认 user，非空且最多 200 字符。 | 创建条目，revision=1，返回完整条目。 |
| `update ID --file FILE --expect INTEGER [--actor TEXT]` | ID/file/expect 必填；expect 为正整数；file/actor 同 create。 | 按预期修订更新，保留未提供字段，返回完整新条目。冲突不写入。 |

类型为 profile、preference、rule、service、workflow。输入 JSON、字段限制及可运行示例见[条目格式](records.md)。create/update 会检测常见密钥格式，但不能识别所有密码；不要用正文存凭据值。

## 规则读取

```text
context [--scope TEXT] [--topic TOPIC ...] [--include ID ...] [--all]
        [--expect-snapshot SHA256] [--budget INTEGER] [--output FILE]
context-page FILE --sha256 SHA256 [--offset INTEGER] [--length INTEGER]
```

`--topic`、`--include` 通过重复该选项指定多个值；其余各接受单值或为布尔开关。context 默认返回完整目录和必读正文，个人资料及服务按需另查。参数默认值、完整 JSON 协议、条件配置、快照变化、字符预算和自动分段读取见[规则读取与按需展开](context.md)。context-page 只读保存的快照文件，不需要实例。

## 看板

| 命令 | 参数与行为 |
| --- | --- |
| `workspace open [--no-browser]` | 启动或复用当前实例的后台服务，默认打开浏览器；返回 running、url、reused、browser_opened。服务日志位于实例的 .workspace.log。 |
| `workspace status` | 只检查由 workspace open 管理的服务；返回 running 和 url。 |
| `workspace stop` | 请求停止该服务；返回 running、stopped。原本未运行时 stopped=false。 |
| `serve [--port INTEGER] [--no-browser]` | 前台运行，默认打开浏览器。端口省略时尝试 47831，再选空闲端口；显式端口占用时报错，0 表示自动分配。 |

均只监听 127.0.0.1。serve 的端口范围为 0–65535。内部 `--managed` 只供 workspace 启动子进程使用，不用于用户脚本。使用前台模式前先停止原后台服务；workspace status/stop 不管理普通 serve 进程。

`start-dashboard.cmd` 和 `start-dashboard.sh` 调用前台 serve，脚本退出时服务随之停止。默认查找脚本旁 app 虚拟环境和 data 实例，可用 `AGENTWIKI_PYTHON`、`AGENTWIKI_HOME` 覆盖；附加参数转交 serve。安装布局与各平台示例见 [README](../README.md#注册并打开看板)。

## 客户端注册

```text
register plan CLIENT [--agent-home DIR] [--legacy-block FILE] [--replace-skill]
register apply CLIENT [--agent-home DIR] [--legacy-block FILE] [--replace-skill]
register status CLIENT [--agent-home DIR]
register rollback CLIENT ROLLBACK_ID [--agent-home DIR]
```

CLIENT 必须为 codex 或 copilot。--agent-home 优先于 `CODEX_HOME`/`COPILOT_HOME`，默认分别为 ~/.codex 和 ~/.copilot。

- plan 只返回目标路径、指令修改前后内容和拟生成 Skill 文件，不写客户端。需要访问已初始化实例。
- apply 重新计算并应用同一组参数，备份到客户端的 .agentwiki-backups；返回 rollback_id。它不读取先前 plan 的 JSON 文件。
- --legacy-block 指向旧指令区块的 UTF-8 文件，内容必须在原指令中精确出现一次；不用此参数时只更新 AgentWiki 标记管理的区块。
- --replace-skill 默认关闭；已有 Skill 时须显式允许备份后替换。管理区块外的指令和其他用户配置保留。
- status 返回管理区块、Skill 和实例绑定状态；不证明模型实际调用。无需数据库连接。
- rollback 恢复指定注册的指令与 Skill；之后文件变化或回滚状态不符时拒绝覆盖。它不回退程序或实例数据，也不需要数据库连接。

升级、备份和双客户端验收见[升级指南](upgrading.md)。不要把实例偏好只写在可重新生成的 Skill 中。

## 备份、导出与迁移

| 命令 | 参数与副作用 |
| --- | --- |
| `backup OUTPUT` | 写入同一事务读取的一致 JSON 快照，返回 backup 路径及 credential_values_included=false；拒绝覆盖已有文件，创建缺失父目录。 |
| `restore FILE` | 校验完整备份和修订链，只恢复到已初始化的空实例；成功返回 restored 数量和 credential_values_restored=false。校验或事务失败不部分写入。 |
| `export DIRECTORY` | 创建新目录，每个记录一个 Markdown 文件，包含元数据和正文；返回 exported、directory。目录已存在则失败；不包含完整历史。文件写入失败时可能留下部分导出，不能用它代替 backup。 |
| `migrate scan ROOT --output FILE` | ROOT 和 output 必填；生成私人审核 JSON，拒绝覆盖。返回 plan 路径、sources 数量及 notice；不需要实例。 |
| `migrate apply PLAN [--apply]` | PLAN 必填；默认仅验证和预览，--apply 才执行事务导入。导入条目为 draft；计划和源文件不一致时失败。 |

备份含私人资料。JSON 数据库备份只有凭证引用，完整私人备份还要保存实例中的文件和约定的外部资源。备份格式 1/2 与程序兼容性见[升级指南](upgrading.md#兼容性与回退)。扫描限制、审核格式、重跑和旧目录退役见[迁移指南](migration.md)。

## 凭证引用

先读取实例的存储约定，再选择 provider。普通知识用 `secret://ALIAS` 引用，所有命令均不把凭据值作为成功 JSON 返回。

| 命令 | 参数与行为 |
| --- | --- |
| `secret list` | 返回引用数组：alias、provider、locator、description，不解析值。 |
| `secret ref ALIAS --provider PROVIDER --locator TEXT [--description TEXT]` | ALIAS/provider/locator 必填；provider 为 env/file/native，description 默认空。只登记现有位置，返回引用。别名已存在退出 3。 |
| `secret set ALIAS [--description TEXT]` | description 默认空；必须在交互终端隐藏输入，保存到支持的系统密钥环并返回引用。不接受值参数或 stdin 管道，不退回明文。 |
| `secret check ALIAS` | 检查单个引用能否解析，成功返回 alias 和 available=true。native 返回 available=null 和通过原工具验证的提示。 |
| `secret run ALIAS --env NAME -- PROGRAM ...` | ALIAS、env 和子命令必填；复制当前环境并注入一个值，不经 shell 解释，透传子进程输出和退出码。native 不支持此操作。 |

ALIAS 为 1–80 字符，以英文字母或数字开头，其余可用字母、数字、点、下划线或连字符。locator 为非空文本，最多 2000 字符；description 最多 2000 字符。env 的 locator 和 --env 名称须符合 `[A-Za-z_][A-Za-z0-9_]*`。

file 的 locator 必须为绝对路径，文件只含一个 UTF-8 值，最多 100000 字节；读取时去除首尾空白。跨平台路径需在新机器登记当地位置。native 记录原工具的认证说明，由原工具验证和使用，不导出 Token。keyring 由 secret set 创建，只支持 Windows Credential Manager、macOS Keychain 或 Linux Secret Service。

子进程可能自行输出收到的值，只对明确授权的可信程序使用 secret run。可运行方式及完整备份要求见 [README 凭证说明](../README.md#凭证)。

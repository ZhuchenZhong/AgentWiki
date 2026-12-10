# AgentWiki

让 Codex 与 GitHub Copilot 共享个人资料、偏好、规则和工作流。

[文档](docs/README.md) · [下载](https://github.com/ZhuchenZhong/AgentWiki/releases/latest) · [反馈](https://github.com/ZhuchenZhong/AgentWiki/issues) · [版本记录](CHANGELOG)

<details>
<summary>目录</summary>

- [关于项目](#关于项目)
- [开始使用](#开始使用)
- [使用](#使用)
- [路线图](#路线图)
- [参与贡献](#参与贡献)
- [许可](#许可)
- [联系与反馈](#联系与反馈)
- [致谢](#致谢)

</details>

## 关于项目

AgentWiki 保存个人资料、偏好、规则、服务与工作流，让不同会话和 Agent 通过同一个 Skill 与 CLI 按需查询、回写。附带本机 Web 看板，用于整理内容、核对来源和查看修订历史。

安装后从空知识库开始，私人内容、客户端配置和凭证与软件代码分开存放。

![AgentWiki 看板：分类、条目阅读、来源与修订记录（虚构演示资料）](docs/assets/workspace.jpg)

### 主要功能

- 五类知识条目，带来源、范围、标签和确认状态；中文关键词查询、范围上下文和完整修订历史。
- 完整的全局与精确项目规则目录、必读正文和明确配置的按需模块；按主题或条目展开，保留完整约束及来源追溯。
- CLI 与 UI 共用存储逻辑；修改必须指定版本，防止并发覆盖。归档保留历史。
- 凭证引用与普通知识分开；支持系统密钥环、环境变量、独立文件和工具原生认证。
- Codex / Copilot 指引与总 Skill 的预览、安装、备份和回滚。
- 旧 Markdown Wiki 的提取、人工整理、预检和事务导入；导入后默认待确认。
- 分类、搜索、编辑、历史、深浅主题、窄屏布局、私人备份下载，以及看板服务的打开、复用与关闭。
- 正文、来源和历史版本支持 Markdown：标题、列表、引用、代码块、链接，以及 GFM 表格、任务列表、删除线和脚注。编辑、CLI 与备份保留原文；原始 HTML 显示为文字，图片作为链接展示，不自动请求外部图片。

采用 **总 Skill + 按需展开 + CLI**。Agent 开始项目工作前读取目录与必读规则，再根据当前任务展开专项内容。已有聊天需要重新读取更新后的入口。当前不使用 Hook、MCP、后台聊天采集或自动云同步；跨机器通过显式备份与恢复转移。

### 技术栈

Python 与 SQLite 提供数据校验、事务、修订历史和 CLI；React、TypeScript、Tabler 与 Vite 提供看板。发行包已包含静态资源，使用者不需要 Node.js。

看板面向单用户本机使用，只监听 `127.0.0.1`，使用会话 Cookie、Host/Origin 校验及 CSP。没有多用户登录或远程访问控制；请勿通过 Tunnel、反向代理或公网端口公开私人看板。

## 开始使用

### 环境要求

Windows、macOS 或 Linux，Python 3.11+。Codex 与 GitHub Copilot 是当前支持的客户端。

### 安装

从 [Releases](https://github.com/ZhuchenZhong/AgentWiki/releases) 下载 `.whl` 和 SHA256SUMS，核对文件散列后安装到独立虚拟环境。以下路径均可自行选择。

Windows PowerShell：

```powershell
python -m venv "$HOME/AgentWiki-app"
& "$HOME/AgentWiki-app/Scripts/python.exe" -m pip install ./agentwiki-0.2.0-py3-none-any.whl
& "$HOME/AgentWiki-app/Scripts/agentwiki.exe" --instance "$HOME/AgentWiki-data" init --name "我的 Wiki"
```

macOS / Linux：

```sh
python3 -m venv "$HOME/AgentWiki-app"
"$HOME/AgentWiki-app/bin/python" -m pip install ./agentwiki-0.2.0-py3-none-any.whl
"$HOME/AgentWiki-app/bin/agentwiki" --instance "$HOME/AgentWiki-data" init --name "My Wiki"
```

下面的示例假定已激活安装环境，并使用 `--instance PATH` 指定私人数据目录。也可设置 `AGENTWIKI_HOME`；未指定时默认 `~/.agentwiki`，需先 `init`。不要在公开源码目录中存放私人实例。

### 升级

已有实例无需重新初始化。先备份并停止旧程序，再升级安装包、预览并重新注册两个客户端。0.2 的读取协议和可选配置有兼容性变化，具体命令与回退方式见[从 0.1 升级到 0.2](docs/upgrading.md)。

## 使用

### 注册并打开看板

```sh
agentwiki --instance PATH register plan codex
agentwiki --instance PATH register plan copilot
# 核对预览后执行：
agentwiki --instance PATH register apply codex
agentwiki --instance PATH register apply copilot
agentwiki --instance PATH register status codex
```

注册默认使用 `$CODEX_HOME` / `~/.codex` 与 `$COPILOT_HOME` / `~/.copilot`，可通过 `--agent-home` 显式指定。只在客户端目录安装指引与 Skill，程序和数据仍位于各自目录。安装后新开会话验证发现、查询和回写。

生成的全局入口和 Skill 均明确要求：开始项目规划、编程、审查、测试或执行项目命令前，先读 Skill，运行 `status`，再通过 `context --scope PROJECT_SCOPE` 完整读取必读规则和适用目录（包含 global）。项目 scope 尚未确定时先读 `context --scope global`。Agent 检查目录中的所有触发条件，按需展开匹配或不确定的专项模块；任务转入发布等新阶段时重新判断。普通编程任务也适用。个人资料和服务按需查询，不预加载凭据。该要求由客户端遵循，已有聊天需要重新读取更新后的入口。完整流程见[规则读取与按需展开](docs/context.md)。

在 Codex 中输入 `$agentwiki open-dashboard`，在 Copilot 中输入 `/agentwiki open-dashboard`；关闭对应 `close-dashboard`，也支持自然语言请求。Skill 引导 Agent 调用下列 CLI，不修改客户端内置命令解析器：

```sh
agentwiki --instance PATH workspace open
agentwiki --instance PATH workspace status
agentwiki --instance PATH workspace stop
```

`open` 会复用本实例已运行的服务，并打开浏览器；终端命令立即返回。默认端口为 `127.0.0.1:47831`，占用或不可用时选择空闲端口并返回实际地址。没有系统开机启动项。只关闭标签页不会停止服务；点击页面的“关闭看板”可停止服务并尝试关闭标签页。浏览器不允许自行关闭时会显示关闭说明。`workspace open --no-browser` 只启动并返回地址。

希望看板随启动窗口关闭时停止，可从 [Releases](https://github.com/ZhuchenZhong/AgentWiki/releases) 下载 `start-dashboard.cmd` 或 `start-dashboard.sh`，并用 SHA256SUMS 核验；源码见 [Windows 启动脚本](scripts/start-dashboard.cmd) 和 [macOS / Linux 启动脚本](scripts/start-dashboard.sh)。把脚本放在自己的安装目录，默认布局为脚本旁的 `app/`（Python 虚拟环境）和 `data/`（已有私人实例）。Windows 双击 `start-dashboard.cmd`；macOS / Linux 执行 `sh ./start-dashboard.sh`。

脚本自动打开浏览器，并在当前窗口运行服务。按 `Ctrl+C`、关闭启动窗口或点击页面的“关闭看板”都会停止此次服务；不删除 Wiki 内容。停止服务不会强制关闭浏览器标签页。此模式直接运行前台 `serve`，不启动后台服务；`workspace status/stop` 管理的是 `workspace open` 创建的后台服务，切换模式前请先停止原后台服务。

其他目录布局可设置 `AGENTWIKI_PYTHON` 和 `AGENTWIKI_HOME`。例如使用上面的 PowerShell 安装路径：

```powershell
$env:AGENTWIKI_PYTHON = "$HOME/AgentWiki-app/Scripts/python.exe"
$env:AGENTWIKI_HOME = "$HOME/AgentWiki-data"
& ./start-dashboard.cmd
```

脚本允许转交 `serve` 参数，例如 `--no-browser` 不自动打开浏览器，`--port N` 严格使用指定端口，`--port 0` 自动分配。也可直接前台运行 `agentwiki --instance PATH serve`。

已有 Wiki 接入需要精确替换：`--legacy-block FILE` 指定原指引的完整区块，`--replace-skill` 允许备份后替换旧 Skill。不要先手动删除入口。安装返回 `rollback_id`，可执行 `agentwiki register rollback codex ROLLBACK_ID`。安装后若文件又被修改，回滚会拒绝覆盖。`register status` 只核验文件与实例路径，不证明模型已经调用。

看板页脚显示正在运行的后端版本，与该程序的 `agentwiki --version` 同源。升级程序后须停止并重启看板，再刷新页面。

升级程序后，重新执行 `register plan CLIENT --replace-skill`，核对后再 `apply`。这会重新生成受管理的 Skill，并备份旧版本；长期存储偏好应保存为实例中的规则，生成的指引会要求 Agent 在凭据操作前按需读取，而不把某一用户的偏好固定到所有安装中。不相关的客户端指引和配置保留。

接入语法参考 [Codex Skills](https://learn.chatgpt.com/docs/build-skills) 与 [Copilot Skills](https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-skills)。

### 查询与回写

```sh
agentwiki --instance PATH status
agentwiki --instance PATH context --scope project:example
agentwiki --instance PATH search "回答 风格" --kind preference
agentwiki --instance PATH read RECORD_ID
agentwiki --instance PATH history RECORD_ID
```

`context` 默认完整返回适用目录和必读正文，没有预算或条目数上限；旧 rule/preference 默认必读，workflow 可显式登记为按需模块。通过 `--topic`、`--include` 或 `--all` 展开，使用 `--expect-snapshot` 防止混用变更前后的规则。来源展示保留 ID、修订和短预览，完整来源可用 `read ID --revision N` 追溯。显式预算不足会失败，不再返回部分成功；工具截断时由 Agent 使用 `--output` 和 `context-page` 自动读完。参数、JSON 契约、设置示例和数据格式兼容性见[规则读取参考](docs/context.md)。

`search` 多关键词按 AND 匹配，默认只查已确认条目，上限 100，可通过 `--limit` 调到 1000；`--status all` 包含其他状态。

将虚构示例保存为**私人临时目录**中的 `record.json`：

```json
{
  "kind": "preference",
  "title": "回答风格",
  "body": "先说明结果，再补充必要依据。",
  "source": "示例用户于 2026-12-03 明确提出",
  "scope": "global",
  "status": "active",
  "tags": ["沟通"]
}
```

```sh
agentwiki --instance PATH create --file record.json --actor codex
agentwiki --instance PATH update RECORD_ID --file changes.json --expect 1 --actor copilot
```

`changes.json` 仅需包含修改字段，如 `{"body":"修正后的内容"}`。`--file -` 从 stdin 读取 JSON。并发修改返回 `revision_conflict`，须重新读取、协调后更新；不能猜测版本重试。归档使用 `{"status":"archived"}`。

| 字段 | 约定 |
| --- | --- |
| `kind` | `profile` / `preference` / `rule` / `service` / `workflow` |
| `title`, `body`, `source` | 必填非空文本；来源说明谁在何时陈述或核实 |
| `scope` | 默认 `global`；项目约定使用独立范围，如 `project:example` |
| `status` | 默认 `draft`；确认后 `active`，失效后 `archived` |
| `tags` | 字符串列表，默认空 |
| `loading` | 可选，始终读取或按需条件；未设置的旧规则仍必读，详见[读取设置](docs/context.md#设置读取方式) |
| `source_summary` | 可选，最多 240 字符的简要来源，完整 source 始终保留 |

CLI 通常输出 JSON：成功 `{ "ok": true, "data": ... }`；业务错误输出 stderr，退出码 2，版本或快照冲突为 3。帮助、参数解析与前台服务启动消息为文本；`secret run` 保留子进程输出与退出码。完整参数见 [CLI 参考](docs/cli.md)，字段、限制和返回结构见[条目格式](docs/records.md)。

### 凭证

先查询实例内已确认的凭据存储和备份规则，再选择 provider。没有明确约定时先确认存储位置，不因示例顺序默认使用密钥环；既有工具原生认证继续由该工具管理。

```sh
agentwiki --instance PATH secret ref my-service --provider file --locator ABSOLUTE_SECRET_FILE
agentwiki --instance PATH secret ref github --provider native --locator "gh auth status"
agentwiki --instance PATH secret ref api --provider env --locator MY_API_KEY
agentwiki --instance PATH secret list
agentwiki --instance PATH secret check api
agentwiki --instance PATH secret run api --env SERVICE_TOKEN -- python trusted_task.py
```

实例规则选择系统密钥环时，可用 `secret set ALIAS` 在交互终端隐藏输入，将值保存在 Windows Credential Manager、macOS Keychain 或 Linux Secret Service。无支持的后端会报错，不退回明文文件；要求文件存储的实例不使用此命令。知识正文通过 `secret://my-service` 引用。

`file` 引用要求绝对路径，文件仅含一个 UTF-8 凭证值，位置遵循实例规则，例如私人实例的 `credentials/` 目录。JSON 配置中的值需按所选 provider 单独迁移。`native` 只记录原工具认证入口，验证通过原工具完成，不导出 Token。已有别名不会被静默覆盖；轮换时建立新别名、更新服务引用，再按对应 provider 和授权范围退役旧值。

密钥值不出现在知识检索、UI 或 JSON 备份中。`secret run` 将值注入指定子进程；该进程仍可能自行输出，因此只运行已授权、可信的程序。已知密钥格式检测只是防误填，不能识别任意密码。个人资料数据库未加密，应使用系统账户权限和磁盘保护。

### 迁移、备份与跨机器转移

旧 Wiki 的提取、整理、替换与退役步骤见 [migration.md](docs/migration.md)。所有实际迁移均需显式执行，发布新代码不会替换现有绑定。

```sh
agentwiki --instance PATH backup private-backup.json
agentwiki --instance NEW_EMPTY_PATH init
agentwiki --instance NEW_EMPTY_PATH restore private-backup.json
agentwiki --instance PATH export private-markdown-directory
```

JSON 备份保存记录、历史、凭证引用和导入记录；只允许恢复到空实例，校验失败不部分写入。Markdown 导出便于阅读，不含完整修订链。备份默认拒绝覆盖同名文件。

**备份含私人信息，请选择私人保存和传输位置。** CLI 的 JSON 数据库备份不包含凭据文件内容。完整私人备份还应按实例规则保存凭据文件、附件、脚本和必要的外部资源，并采用一致的数据库快照；密钥环和工具原生认证按各自恢复或重新认证流程处理，不为备份额外导出 Token。换机器后重新绑定凭证并注册客户端，文件路径和系统密钥环不会自动跨平台迁移。不要让 Git、网盘或多台机器同时写运行中的 SQLite 文件。

## 路线图

- 已实现：Codex/Copilot 共用实例、规则完整读取与按需展开、CLI 回写、Markdown 看板、修订历史、迁移与备份。
- 后续方向：跨机器同步与冲突合并。目前通过备份/恢复转移，没有实时同步。
- 其他需求通过 [Issues](https://github.com/ZhuchenZhong/AgentWiki/issues) 讨论后确定范围。

## 参与贡献

从 `develop` 创建 `feature/*` 分支，使用 Conventional Commits，并将变更记录写入无扩展名 [CHANGELOG](CHANGELOG)。PR 以 `develop` 为目标，说明行为变化、兼容性和实际验证范围。测试与示例使用合成内容，本地实例放在已忽略的 `.local/`；不要提交个人资料、凭据或 Agent 用户目录。

### 本地开发

需要 Python 3.11+、Node.js 24+ 和 uv。先构建 UI，再安装 Python 环境：

```sh
git clone https://github.com/ZhuchenZhong/AgentWiki.git
cd AgentWiki
npm ci --prefix web
npm run build --prefix web
npm test --prefix web
uv sync --locked --all-groups
uv run agentwiki --instance .local/demo init --name Demo
uv run agentwiki --instance .local/demo workspace open
uv run pytest -q
uv run ruff check src tests hatch_build.py .github/scripts
uv run python -m build
uv run python .github/scripts/check_dist.py dist --smoke
```

UI 修改后重建并刷新页面，Python 服务代码修改后关闭并重新打开看板。发行包内含静态资源，使用者不需要 Node.js；缺少 UI 的构建会明确失败。源码包也附带静态资源。

`src/agentwiki/` 包含存储、CLI、接入和本机服务；`web/` 为 React/Tabler 看板；`tests/` 验证数据保护、迁移、注册与 HTTP 边界。采用 Git Flow、Conventional Commits 和无扩展名 [CHANGELOG](CHANGELOG)。

GitHub Actions 会自动检查各开发分支和 PR，在 Windows、macOS、Linux 上测试、构建并保留安装包。版本标签通过全部检查后，自动将云端构建的 wheel、源码包、启动脚本和 SHA256SUMS 发布到 Releases。普通分支构建不会发布版本。分支关系、发布步骤和故障处理见 [发布流程](docs/releasing.md)。

## 许可

采用 [MIT License](LICENSE)。第三方组件版权与许可见 [THIRD_PARTY_NOTICES](THIRD_PARTY_NOTICES)。

## 联系与反馈

维护者：[k1d](https://github.com/ZhuchenZhong)。问题和功能建议请提交到 [AgentWiki Issues](https://github.com/ZhuchenZhong/AgentWiki/issues)，附程序版本、平台和不含私人信息的复现步骤。

## 致谢

- [PowerContext](https://github.com/oceanbase/powercontext)：公开界面的信息密度与目录/详情结构参考；AgentWiki 是独立实现。
- [Best-README-Template](https://github.com/othneildrew/Best-README-Template)：README 章节组织参考。
- Tabler、React、Heroicons、react-markdown 与 remark-gfm：看板组件、图标及 Markdown 渲染。

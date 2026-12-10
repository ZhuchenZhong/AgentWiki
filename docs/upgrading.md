# 从 0.1 升级到 0.2

升级分为程序更新、客户端重新注册和规则读取验收。保留现有实例，不执行 init 或重新导入。

## 1. 停止写入并备份

暂停会修改实例的 Agent 任务，用当前安装的 CLI 创建数据库快照：

```sh
agentwiki --instance PATH status
agentwiki --instance PATH backup PRIVATE_NEW_BACKUP.json
```

备份文件必须使用新路径，不覆盖既有文件。JSON 包含记录、完整修订历史、凭证引用与导入记录；文件型凭据、附件、服务脚本等另按实例规则备份。工具原生认证保留在原工具中，不为升级导出 Token。

若后台看板正在运行，用 `agentwiki --instance PATH workspace stop` 停止。前台看板用 Ctrl+C 或原启动窗口关闭。确认旧版进程结束后再更新；不要让新旧程序同时操作一个实例。

## 2. 更新独立安装环境

从 [0.2.0 Release](https://github.com/ZhuchenZhong/AgentWiki/releases/tag/v0.2.0) 下载 wheel 和 SHA256SUMS，核对散列。以下示例沿用 README 的安装布局；有其他路径时替换为现有解释器，保持原数据目录。

Windows PowerShell：

```powershell
Get-FileHash ./agentwiki-0.2.0-py3-none-any.whl -Algorithm SHA256
& "$HOME/AgentWiki-app/Scripts/python.exe" -m pip install --upgrade ./agentwiki-0.2.0-py3-none-any.whl
& "$HOME/AgentWiki-app/Scripts/python.exe" -m agentwiki --version
```

macOS / Linux：

```sh
# macOS；Linux 可用 sha256sum 替代 shasum -a 256
shasum -a 256 ./agentwiki-0.2.0-py3-none-any.whl
"$HOME/AgentWiki-app/bin/python" -m pip install --upgrade ./agentwiki-0.2.0-py3-none-any.whl
"$HOME/AgentWiki-app/bin/python" -m agentwiki --version
```

版本应为 `0.2.0`。后续命令使用这套安装环境的 agentwiki；也可始终用上面的解释器加 `-m agentwiki`，避免 PATH 指到另一版本。`git pull` 仅更新源码，不会替换已安装程序。

## 3. 更新两个客户端入口

```sh
agentwiki --instance PATH register plan codex --replace-skill
agentwiki --instance PATH register plan copilot --replace-skill
```

检查预览中的解释器和实例路径，以及新的完整目录、按需展开和输出恢复指引。使用自定义客户端目录时，每个命令都带上相同的 `--agent-home DIR`。确认后应用：

```sh
agentwiki --instance PATH register apply codex --replace-skill
agentwiki --instance PATH register apply copilot --replace-skill
agentwiki --instance PATH register status codex
agentwiki --instance PATH register status copilot
```

新模板保留受管理区块以外的指令和配置，并备份原 Skill。分别保存返回的 `rollback_id`。实例偏好由 Wiki 记录维护，不要只写在会被重新生成的 Skill 文件里。

## 4. 验收读取与展开

```sh
agentwiki --instance PATH status
agentwiki --instance PATH context --scope global
agentwiki --instance PATH context --scope PROJECT_SCOPE
```

使用已知精确项目 scope。确认退出码 0、有效完整 JSON、`ok=true`、`data.complete=true`、`data.omitted=0`，并读完 catalog 和 records。旧 rule/preference 没有 loading 时仍必读，不能因升级自动改成按需。

新建聊天或明确让已有聊天重新读取 Skill，分别检查 Codex 和 Copilot 是否在项目工作前读取规则。若已配置按需模块，按其条件验证展开和任务阶段切换；尚未配置时不必为验收改写真实规则，可使用独立合成实例。注册状态只能证明文件和绑定，模型是否实际遵循需要单独观察。

私人资料、服务和凭据不应进入启动规则目录。过长输出由 Agent 依照 `references/context.md` 自动保存并连续读取，详见[规则读取与按需展开](context.md#预算输出文件与自动分段)。看板按原先的开启状态处理，需要启动时确认页脚与 CLI 版本一致。

## 兼容性与回退

| 变化 | 对已有使用的影响 |
| --- | --- |
| context 返回完整 catalog 与选中 bodies | 消费旧 JSON 的脚本须调整：records 只含 id、revision、body，其余元数据从 catalog 对应项读取。 |
| 默认不设预算 | 不再按 12000 字符省略规则；显式预算不足退出 2，不返回部分成功。 |
| 可选 loading / source_summary | 只读旧内容不会迁移格式。第一次保存新字段时数据库及备份格式升为 2，此后使用 0.2+。 |
| 注册器模板更新 | 升级程序后还需 plan/apply --replace-skill；已有聊天不会自动刷新上下文。 |

首次启用新字段前确保完整备份可用。格式 2 保留读取配置及其修订历史，旧版会拒绝数据库访问。即使后来清除字段，也不会自动降级历史和格式号。

回退客户端入口使用 `agentwiki register rollback CLIENT ROLLBACK_ID`；后续文件发生变化时拒绝覆盖，先人工核对。它不会回退程序或数据。回退到 0.1.x 程序时，恢复启用格式 2 之前的备份到另一个空实例，再核对内容、凭据路径和客户端绑定；这不会包含备份之后的新修改。保留当前完整备份，不手动降低数据库格式号。

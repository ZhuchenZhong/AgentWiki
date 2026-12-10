# 从已有 Wiki 迁移

流程是：提取与备份 → 整理内容 → 安装空实例与替换入口 → 重新导入与验收 → 退役旧目录。源码升级与私人数据迁移是两件事，发布版本不会自动替换或删除任何资料。

本页用于旧 Markdown Wiki 的首次迁入。已经使用 AgentWiki 0.1 的实例直接按[升级指南](upgrading.md)更新，不重复初始化或导入。

## 1. 先保全旧内容

暂停会改动旧 Wiki 的任务，制作整个目录的独立私有备份，包括 Git 忽略的凭证、收件箱和附件。Git 历史不能代替被忽略内容的备份。记录原客户端指引、Skill 链接和真实目标，确认备份可读取。

不要先删除客户端入口。注册器会在替换时备份旧入口；如果它原本是 Junction/软链接，回滚副本仍指向旧目标。最终删除旧目录前，必须另外保存目标目录的真实内容，不能只保存链接。

## 2. 提取并重新整理

```sh
agentwiki migrate scan LEGACY_ROOT --output private-review.json
```

扫描只提取 Markdown，跳过隐藏目录、凭证目录、`.git`、虚拟环境、看板程序、依赖、链接和过大文件。它不是完整备份，也不能保证普通文档中没有误写的密码。审核文件包含旧正文，不得提交或上传到公开仓库。

将每个 `items[]` 的 `decision` 从 `pending` 改为 `import` 或 `skip`。按需要重写、拆分 `records[]`，保留原 `path` 和 `sha256`：

| 旧内容 | 新归属与处理 |
| --- | --- |
| 姓名、联系方式、身份等 | `profile`，保留已确认来源和适用范围，不补猜测字段 |
| 表达习惯、工具偏好 | `preference`，区分全局与项目约定 |
| 授权边界、Git/提交要求 | `rule`，去重，当前明确纠正优先 |
| 服务说明与验证方法 | `service`，凭证值改成 `secret://ALIAS` 引用 |
| 可复用操作方法 | `workflow`，重写失效的文件路径和命令 |
| 旧 Wiki 写锁、收件箱、分支操作 | 按新系统的修订机制重写，不能继续要求直接编辑旧 Wiki 文件 |
| 项目进度、实验成绩、待办 | 留在所属项目，通常 `skip` |
| 脚本、附件、凭证、原生密钥环 | 独立盘点与迁移，扫描器不复制 |

扫描清单外的资源需另行核对。清单全部通过并不代表旧目录可以删除。

## 3. 安装空实例并替换入口

将软件安装到稳定环境，为数据另建私人目录；不要将客户端绑定临时开发环境。

```sh
agentwiki --instance NEW_INSTANCE init --name "My Wiki"
agentwiki --instance NEW_INSTANCE migrate apply private-review.json
```

不带 `--apply` 只校验与预览。存在 `pending`、越界路径、源文件变更或无效字段时拒绝导入。

将各客户端原指引中完整的旧 Wiki 区块逐字另存为私人 UTF-8 文件，保留换行符。预览替换效果，保留所有不相关指引：

```sh
agentwiki --instance NEW_INSTANCE register plan codex --legacy-block old-codex-block.txt --replace-skill
agentwiki --instance NEW_INSTANCE register plan copilot --legacy-block old-copilot-block.txt --replace-skill
```

没有旧区块或旧 Skill 时省略相应参数。核对后将 `plan` 换成 `apply`，分别执行并记录两个 `rollback_id`。不要先批量删除所有 Wiki 相关文件。

## 4. 导入并验收

```sh
agentwiki --instance NEW_INSTANCE migrate apply private-review.json --apply
agentwiki --instance NEW_INSTANCE search --status draft
```

导入事务要么全部成功，要么不写入。相同审核计划再次执行不会重复导入；另做或修改计划可能产生重复内容，需核对已有记录。导入内容一律 `draft`，逐项核实来源和语义后，经 UI 或带 `--expect` 的更新设为 `active`。

确认后的 rule/preference 默认完整必读。确需按任务展开的条目再明确填写 loading 的条件、目录摘要和主题；workflow 只有显式设置 loading 才进入启动目录。不要仅为减少输出把旧规则自动降为按需或改写约束。配置、格式 2 备份和范围规则见[规则读取与按需展开](context.md)。

先确认新实例的凭据存储与备份规则，再把凭证迁入选定的密钥环或私有文件目录；要求文件存储时使用 `file` 引用，不调用 `secret set`。原生工具认证继续由原工具管理，不额外导出 Token。重写服务文档中的脚本、附件和绝对路径，使日常操作不再依赖旧目录。完整私人备份需包含一致的数据库快照、实例内文件及规则要求的外部资源；CLI JSON 数据库备份只含凭据引用。

在 Codex、Copilot 各开新会话，验证新 Skill 的发现、全局与精确项目 scope 的完整规则读取、按需模块展开、指定偏好的查询、个人资料读取、一次纠正与历史查看，以及服务认证入口读取。检查 complete、omitted、目录/正文数量与实际读到的内容；工具截断时由 Agent 自动连续读取快照。凭证验证不得打印值。需要验收看板时执行 `open-dashboard`，确认页面可用，再点击关闭看板并核验服务停止。

生成新实例备份，并恢复到另一空实例核对条目和历史。

## 5. 最后退役旧目录

内容、凭证、脚本与附件全部迁移，两个客户端均通过验收，独立备份可恢复后，才清理旧目录。先保留可恢复归档，观察实际使用；已打开的旧会话可能缓存旧指引，需要重新开始。

核对所有新记录、指引、Skill 和服务引用是否仍指向旧路径。删除旧目录后，基于旧链接的回滚将失效；恢复时须先从独立备份还原旧目录，再执行 `register rollback`。

注册异常中断时保留 `.agentwiki-backups/` 和注册锁，查看 `manifest.json` 的状态后恢复，不按文件年龄盲目删除锁或备份。

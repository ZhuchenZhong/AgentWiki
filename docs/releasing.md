# Git Flow 与云端发布

AgentWiki 发布带版本号的安装包，保留 `main` / `develop` 的 Git Flow 分工。

| 工作 | 分支来源 | 完成后 |
| --- | --- | --- |
| 功能和一般修复 | `develop → feature/*` | `--no-ff` 合回 `develop` |
| 准备稳定版本（也包括补丁版本） | `develop → release/X.Y.Z` | `--no-ff` 合入 `main`，打标签，再将 `main` 合回 `develop` |
| 已发布版本的紧急修复 | `main → hotfix/X.Y.Z` | `--no-ff` 合入 `main`，打标签，再合回 `develop`；有活动发布分支时也同步修复 |

`hotfix` 从已发布的 `main` 分出，以免带入尚未准备发布的开发内容。不是所有补丁版本都要走 `hotfix`。已经集成在 `develop` 的普通修复可以通过 `release` 发布。参见 [Git Flow 原始说明](https://nvie.com/posts/a-successful-git-branching-model/)。

## 自动检查与构建

[CI and Release](../.github/workflows/ci.yml) 在推送 `main`、`develop`、`feature/*`、`release/*`、`hotfix/*`、`v*` 标签，以及 PR 和手动运行时触发。

每次在 Windows、macOS、Linux 上检查 Markdown 渲染与不可信内容处理、构建 UI、安装锁定的开发依赖、执行 Ruff 和测试、从源码包构建 wheel。随后检查版本与静态资源，并在干净虚拟环境安装 wheel，以合成实例验证运行版本、规则目录、按需展开、完整分段读取和两个客户端的首次注册、重新注册。运行不会访问维护者的私人 Wiki、凭据或 Agent 配置。Markdown 自动检查验证组件输出；浏览器中的布局、主题和编辑流程须另行实测。

各平台的 `dist-*` Artifact 保存 wheel、源码包、Windows/macOS/Linux 启动脚本和 SHA256SUMS，保留 14 天；分支构建供验证下载，不等于正式版本。正式 Release 采用同一次运行中 Ubuntu 构建并验证的这些文件。

## 发布版本

1. 从合适的来源创建 `release/X.Y.Z` 或 `hotfix/X.Y.Z`。同步 `pyproject.toml`、`src/agentwiki/__init__.py`、`uv.lock` 中项目版本、两个前端 package 文件、README 安装示例和 DSL `CHANGELOG`。依赖未变化时不顺便更新依赖。0.x 新能力或破坏性变化升次版本，兼容修复升补丁版本。编写 `docs/releases/X.Y.Z.md`：按更新、修复、下载和完整变更组织，必要时补充兼容性和迁移；内容与 CHANGELOG 一致，链接使用固定版本的完整 GitHub URL。
2. 完成分支检查，使用 `--no-ff` 合入 `main`。在该合并提交上创建附注标签 `vX.Y.Z`，将 `main` 合回 `develop`。推送分支和标签仍须在维护者当次授权范围内；可以使用 `git push --atomic` 同步。
3. 标签运行再次执行完整检查。发布任务要求标签为 `vMAJOR.MINOR.PATCH`、所有版本相同，且提交已经存在于远端 `main` 历史中。任一平台失败均不发布。
4. 发布任务下载并复核本次云端 Artifact，确认 CHANGELOG 的版本段存在，并使用已审阅的 `docs/releases/X.Y.Z.md` 作为 Release 正文；缺少或为空时停止。上传安装包、源码包、两个启动脚本和校验和文件到草稿 Release，成功后公开。使用 GitHub 自带的临时 `GITHUB_TOKEN`；只有发布任务具有 `contents: write`，无需添加私人 Token。普通分支、PR 和手动构建不会执行发布任务。
5. 使用者从 Release 下载 wheel，核对 SHA256SUMS，再更新自己的独立环境。`git pull --ff-only` 仅更新源码，不更新已经安装的程序。对已有客户端先执行 `register plan CLIENT --replace-skill`，核对实例路径与规则后执行 `register apply CLIENT --replace-skill`。注册保留无关指令并产生回滚副本；已有会话是否加载新 Skill 须另行验证。

## 失败与重试

检查失败时修复代码后发布新的版本标签，不移动已经公开的标签。上传中断会留下草稿，可在确认原因后重跑失败任务；仅草稿资产允许替换。已经公开的 Release 拒绝覆盖，修正以新版本交付。Artifact 过期后需要重新运行检查才能再次下载。

流水线提供自动检查和构建，不自动修改分支保护、合并 PR、升级用户实例或同步私人内容。当前检查覆盖合成数据、安装、注册和已有风险测试，不代表模型在每轮对话中都会自动调用 Skill。

0.2 的数据格式与客户端升级步骤见[升级指南](upgrading.md)。先在隔离实例验证安装包，再由实例维护者执行私人升级和重新注册；程序发布不自动改写已有规则的读取方式。

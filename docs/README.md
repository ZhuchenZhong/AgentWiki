# AgentWiki 文档

AgentWiki 0.2 使用总 Skill、按需模块和 CLI，让 Codex 与 GitHub Copilot 共享一个私人知识实例。

| 需要完成的事 | 文档 |
| --- | --- |
| 安装程序、注册客户端、打开看板 | [开始使用](../README.md#开始使用)与[使用](../README.md#使用) |
| 从 0.1 升级，保留内容和客户端配置 | [升级指南](upgrading.md) |
| 配置必读规则与按需模块，处理输出过长 | [规则读取与按需展开](context.md) |
| 查命令、参数、退出码、输入输出 | [CLI 参考](cli.md) |
| 创建和修正记录，了解字段及修订结构 | [条目格式](records.md) |
| 迁入旧 Markdown Wiki，核验后退役旧目录 | [迁移指南](migration.md) |
| 本地开发、构建安装包 | [参与贡献](../README.md#参与贡献) |
| Git Flow、云端构建与正式 Release | [发布流程](releasing.md) |

程序、私人实例和客户端入口各自独立：升级代码不会搬迁数据或重新注册客户端。个人资料和服务按需查询；凭据按实例约定存放，知识条目只引用位置。

版本历史见 [CHANGELOG](../CHANGELOG)，成品见 [Releases](https://github.com/ZhuchenZhong/AgentWiki/releases)。

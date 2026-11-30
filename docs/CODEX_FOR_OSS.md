# Codex for Open Source 申请要点（meshweave）

Source: https://openai.com/zh-Hans-CN/form/codex-for-oss/

## 项目一句话

meshweave 是一个零依赖的 MCP 联邦网关，让多个编程 Agent（Claude Code / Codex / Cursor / Cline）通过同一个 stdio MCP endpoint 协同：共享任务队列、消息、黑板、Agent 注册，并把任意外部 MCP server 的工具聚合成一个命名空间。

## 申请表字段建议

- 角色：主要维护者 / 核心维护者（本项目由申请人创建并维护）。
- GitHub 仓库：public，README / CONTRIBUTING / LICENSE / CI 齐全。
- GitHub 星标数 / 月下载量：如实填写当前数据；早期可用下面"生态重要性"论证补强。
- 为什么项目对生态重要（500 字以内，示例）：

  > MCP 让单个 Agent 连上工具，但没有让多个 Agent 互相协作。meshweave 填补这一空白：它把任务分发、原子认领、Agent 间消息、共享上下文做成一组 MCP 工具，任何支持 MCP 的客户端零改造即可接入。项目纯 Python 标准库实现、零运行时依赖，跨 Linux/macOS/Windows，CI 覆盖 3 系统 × 2 Python 版本。随着多 Agent 工作流普及，这类"协作总线"是基础设施层组件，服务于整个 MCP 生态而非单一厂商。

## 维护活动证据（随申请附上）

- 提交历史与 release 记录
- PR review / issue triage 截图或链接
- CI 通过状态（tests + lint 矩阵）
- 采用案例：某个真实多 Agent 工作流（例如 planner→implementer→reviewer）

## 用 Codex 做维护的具体场景（申请表会问）

- 评审 PR：让 Codex 检查新工具是否正确定义 schema、是否写进 README、是否有测试。
- 分类 issue：按 adapter / provider / bug 自动打标签并起草回复。
- 发布流程：生成 changelog、检查版本号、跑 CI 矩阵。
- 核心开发：实现新的 MCP 工具、补跨平台测试、写文档。

# 文档索引

| 文档 | 适合谁 | 内容 |
| --- | --- | --- |
| [设计报告](设计报告.md) | 提交/答辩 | 需求、架构、详细设计、先进方法、安全、测试、创新、局限、部署 |
| [先进方法](先进方法.md) | 想深入理解 | RAG、Agent、静态分析、测试驱动、模型路由、微调、LSP 的通俗解释 |
| [零基础学习路线](零基础学习路线.md) | 初学者 | 7 天从启动到能讲清楚；命令、阅读顺序、改代码练习、术语表 |
| [使用指南](使用指南.md) | 使用者 | 安装、快捷入口、编辑区、网页端与故障排查 |
| [答辩手册](答辩手册.md) | 答辩者 | 10 分钟脚本、30 秒版本、56 个问答、故障预案 |
| [更新说明-1.8.11](更新说明-1.8.11.md) | 深色科技感半透明配色、1.8.11 |
| [更新说明](更新说明-1.8.9.md) | 1.8.9 / 2.12.3 / Web 2.8.10 的三项增强与验证 |
| [测试报告](测试报告.md) | 评审/复现 | 环境、199 个测试、24 个模板、生成的测试、UI 冒烟、未覆盖项 |
| [Vivado 工程诊断](Vivado工程诊断.md) | 本项目的核心主线 | 真实 .xpr、日志根因/级联、RTL/XDC、真实 xvlog/xelab、方法学/时序、EGO1 确认式打包、Vivado Tcl 菜单 |
| [参考资料](参考资料.md) | 所有人 | 产品、论文、基准、安全、学习链接 |
| [Vivado Tcl 集成](../ide/vivado/README.md) | 在 Vivado 内使用 | 启动钩子、菜单命令、安装/卸载、后端要求 |
| [模型接入](模型接入.md) | 想接入 OpenAI/Anthropic/OpenRouter 等平台的使用者 | 16 个平台预设、多任务路由、Key 隔离、VPN HTTP 代理与付费边界 |
| [OpenAPI 快照](openapi.json) | 接口使用者 | `/api/openapi.json` 的离线快照 |
| [文案风格预览](style-preview.html) | 产品/界面定调 | draw.io、GitHub、Stripe Docs、VS Code 四种文案风格的同一份 Vivado 报告 |

## 截图

| 文件 | 内容 |
| --- | --- |
| [cursor-context.png](screenshots/cursor-context.png) | 光标符号上下文面板（Hover 展开后的侧边 Webview） |
| [symbol-errors.png](screenshots/symbol-errors.png) | 当前文件有 VS Code 诊断时的符号面板：错误横幅、关系不可信、禁用生成测试 |
| [diagnosis.png](screenshots/diagnosis.png) | 面向初学者的错误路径分析（含“编辑错误文件”入口） |
| [edit-area.png](screenshots/edit-area.png) | Keryx 编辑区：暂存修改稿、已修改状态、载入文件、将 Keryx 修改载入文件 |
| [low-risk-issues.png](screenshots/low-risk-issues.png) | 深色主题下低风险问题卡：可读的“低”徽标、放大后的正文与建议 |
| [workspace-edit-entry.png](screenshots/workspace-edit-entry.png) | 项目检查报告右上角的“在 Keryx 编辑区打开”入口 |
| [home.png](screenshots/home.png) | 首页/Vivado 工程诊断 |
| [generate.png](screenshots/generate.png) | 生成结果、Agent 轨迹 |
| [review.png](screenshots/review.png) | 代码审查、问题卡片 |
| [docs.png](screenshots/docs.png) | API 文档生成 |
| [workspace.png](screenshots/workspace.png) | 多文件项目检查 |
| [vivado.png](screenshots/vivado.png) | Vivado 工程诊断（GitHub 风格 + 摘要 + 终端式日志） |
| [vivado-issues.png](screenshots/vivado-issues.png) | 问题卡片：说明 / 解决步骤 / 忽略条件 / 高级；含开始之前与完成后 |
| [vivado-stream.png](screenshots/vivado-stream.png) | 流式检查：阶段进度、部分结果和取消 |
| [vivado-dark.png](screenshots/vivado-dark.png) | GitHub 深色主题 |
| [vivado-bundle.png](screenshots/vivado-bundle.png) | EGO1 确认式打包与 manifest |
| [style-preview.png](screenshots/style-preview.png) | 四种文案风格对比预览 |
| [history.png](screenshots/history.png) | 本地历史 |
| [dark.png](screenshots/dark.png) | 深色主题 |
| [mobile.png](screenshots/mobile.png) | 移动端 |

## 推荐的阅读顺序

### 如果你只有 10 分钟

1. 根目录 [README](../README.md)；
2. [答辩手册](答辩手册.md) 的“30 秒版本”和“10 分钟演示脚本”。

### 如果你要自己学

1. [零基础学习路线](零基础学习路线.md)；
2. [先进方法](先进方法.md)；
3. [设计报告](设计报告.md) 第 3、4 章；
4. 打开 `app/service.py`，跟着 “生成一个请求” 的路径读。

### 如果你要提交

1. [设计报告](设计报告.md)；
2. [测试报告](测试报告.md)；
3. [答辩手册](答辩手册.md)；
4. 根目录 README 和截图。

## 文档里的数字

- 自动化测试：199；
- 离线模板：6 任务 × 4 语言 = 24；
- 内置规范：12 条；
- 前端视图：10 个（生成、补全、审查、解释、测试、文档、诊断、项目检查、Vivado 工程、历史）；
- 浏览器端第三方库：Prism.js、marked、DOMPurify（详见 vendor NOTICE）。

# 文档索引

| 文档 | 适合谁 | 内容 |
| --- | --- | --- |
| [设计报告](设计报告.md) | 提交/答辩 | 工程历史、详细设计、先进方法、安全、测试与部署 |
| [课程设计报告](课程设计报告.md) | 提交/答辩 | 按问题、探索过程、实践设置、结果、分析与体会组织的完整设计报告 |
| [开发教材](开发教材.md) | 刚完成项目的开发者 | 从终端、HTTP、模型到 Keryx 代码的完整入门教材 |
| [PPT 演示材料](PPT演示材料.md) | PPT 制作/演示 | 演示叙事、视觉与动效、逐页脚本、Planlist 与真实性边界 |
| [审优答辩口述与演示](审优答辩口述与演示.md) | 答辩者 | 21 页逐页口述、现场 Python/Vivado 演示、PPT 风险与备用方案 |
| [Vivado 补充页提示词](提示词-Vivado页面.md) | PPT 制作 | 可直接交给另一段对话的 Vivado 单页提示词 |
| [先进方法](先进方法.md) | 想深入理解 | RAG、Agent、静态分析、测试驱动、模型路由、微调、LSP 的通俗解释 |
| [零基础学习路线](零基础学习路线.md) | 初学者 | 7 天从启动到能讲清楚；命令、阅读顺序、改代码练习、术语表 |
| [使用指南](使用指南.md) | 使用者 | 安装、快捷入口、网页端与故障排查 |
| [答辩手册](答辩手册.md) | 答辩者 | 10 分钟脚本、30 秒版本、56 个问答、故障预案 |
| [更新说明-2.8.53](更新说明-2.8.53.md) | 工作台和 iframe 的界面简化、2.8.53 |
| [更新说明-1.8.17](更新说明-1.8.17.md) | 助手浅色/黑色极简、孔雀青蓝、签名页、1.8.17 |
| [更新说明-1.8.16](更新说明-1.8.16.md) | 助手 Keryx Signal 视觉、整物体图标、签名动画预览、1.8.16 |
| [更新说明-1.8.15](更新说明-1.8.15.md) | Vivado 上下文按需注入、后台预热、签名缓存与耗时 meta、1.8.15 |
| [更新说明-1.8.14](更新说明-1.8.14.md) | 深色科技感半透明配色、1.8.14 |
| [更新说明-2.12.5](更新说明-2.12.5.md) | 任务级专业模型失败回退链、统一文风覆盖审计、review A/B 脚本、C 组 Vivado 基础功能 |
| [更新说明](更新说明-1.8.9.md) | 1.8.9 / 2.12.3 / Web 2.8.10 的三项增强与验证 |
| [测试报告](测试报告.md) | 评审/复现 | 环境、346 个后端测试、24 个模板、生成的测试、UI 冒烟、C 组 Vivado、初学者错误卡片、图表重绘、结构化位置与未覆盖项 |
| [Vivado 工程诊断](Vivado工程诊断.md) | 本项目的核心主线 | 真实 .xpr、日志根因/级联、RTL/XDC、真实 xvlog/xelab、设计+Testbench 仿真检查、严格结构门禁、数据通路、离线 draw.io、方法学/时序、EGO1 确认式打包、Vivado Tcl 菜单 |
| [Vivado 错误知识库](Vivado错误知识库.md) | 初学者/高级工程师 | 34 个工具/日志错误码、35 个静态/报告规则、阶段、修复步骤和参考文档 |
| [Vivado 学生学习流程](Vivado学生学习流程.md) | 第一次用 Vivado 的学生 | 从 Testbench 端口错误、timescale、运行期 $error 到最终无错误卡片的真实流程 |
| [Vivado 诊断优化计划](Vivado诊断优化计划.md) | 想继续扩展错误库/评测的人 | 结构化字段、真实修复验证、保留评测、运行期仿真与公开数据集计划 |
| [参考资料](参考资料.md) | 所有人 | 产品、论文、基准、安全、学习链接 |
| [Vivado Tcl 集成](../ide/vivado/README.md) | 在 Vivado 内使用 | 启动钩子、菜单命令、安装/卸载、后端要求 |
| [模型接入](模型接入.md) | 想接入 OpenAI/Anthropic/OpenRouter 等平台的使用者 | 16 个平台预设、多任务路由、失败回退链、本地 7B 许可证/延迟评估、review/diagnose A/B、Key 隔离、VPN HTTP 代理与付费边界 |
| [OpenAPI 快照](openapi.json) | 接口使用者 | `/api/openapi.json` 的离线快照 |
| [Vivado draw.io 示例](examples/vivado/pipeline_cpu-structure.drawio) | 想直接查看结果 | 真实 CPU 工程的模块结构 + 数据通路两视图 `.drawio` |
| [Vivado 真实工具证据](examples/vivado/real-tool-evidence-2026-12-26.txt) | 评审/复现 | Vivado 2024.2、退出码、xvlog/xelab 原始输出与错误夹具证据 |
| [文案风格预览](style-preview.html) | 产品/界面定调 | draw.io、GitHub、Stripe Docs、VS Code 四种文案风格的同一份 Vivado 报告 |

## 截图

| 文件 | 内容 |
| --- | --- |
| [cursor-context.png](screenshots/cursor-context.png) | 光标符号上下文面板（Hover 展开后的侧边 Webview） |
| [symbol-errors.png](screenshots/symbol-errors.png) | 当前文件有 VS Code 诊断时的符号面板：错误横幅、关系不可信、禁用生成测试 |
| [diagnosis.png](screenshots/diagnosis.png) | 面向初学者的错误路径分析 |
| [low-risk-issues.png](screenshots/low-risk-issues.png) | 深色主题下低风险问题卡：可读的“低”徽标、放大后的正文与建议 |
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
| [vivado-structure.png](screenshots/vivado-structure.png) | 结构验证通过后的模块列表与离线 draw.io 下载 |
| [vivado-beginner-issue.png](screenshots/vivado-beginner-issue.png) | 初学者根因卡片：修改方法、改前/改后和步骤 |
| [vivado-beginner-source.png](screenshots/vivado-beginner-source.png) | 源码预览：修改方法、错误行、修改行和根因行 |
| [vivado-green-gate-button.png](screenshots/vivado-green-gate-button.png) | 结构门禁被阻断时的绿色“跳到第一个阻塞错误”按钮 |
| [vivado-module-hierarchy.png](screenshots/vivado-module-hierarchy.png) | 自顶向下、父节点居中的模块层次图 |
| [vivado-data-path.png](screenshots/vivado-data-path.png) | 从左到右、带总线通道的数据通路图 |
| [vivado-checking-modal.png](screenshots/vivado-checking-modal.png) | 运行检查时的不可取消模态遮罩 |
| [style-preview.png](screenshots/style-preview.png) | 四种文案风格对比预览 |
| [history.png](screenshots/history.png) | 本地历史 |
| [dark.png](screenshots/dark.png) | 深色主题 |
| [mobile.png](screenshots/mobile.png) | 移动端 |

## 推荐的阅读顺序

### 如果你只有 10 分钟

1. 根目录 [README](../README.md)；
2. [审优答辩口述与演示](审优答辩口述与演示.md) 的逐页口述；历史版本可参考 [答辩手册](答辩手册.md)。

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

- 自动化测试：346；
- 离线模板：6 任务 × 4 语言 = 24；
- 内置规范：12 条；
- 前端视图：10 个（生成、补全、审查、解释、测试、文档、诊断、项目检查、Vivado 工程、历史）；
- 浏览器端第三方库：Prism.js、marked、DOMPurify（详见 vendor NOTICE）。

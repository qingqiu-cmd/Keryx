# Keryx for IntelliJ

> The herald of executable thought.

这是 Keryx 的 IntelliJ 插件（0.3.0）。它复用同一个本地 HTTP 后端，不重复
实现模型调用和静态分析。与 VS Code 扩展相比，它仍没有内联补全和 Problems
diagnostics collection；项目检查结果先在对话框中展示，同时可打开网页工作台
查看完整会话。0.3.0 增加右侧 JCEF 工具窗口，内部直接加载工作台。

> 状态说明：源码已通过 Java 语法/类型检查（使用与 IntelliJ API 对齐的最小桩），
> 但本仓库的构建环境没有安装 Gradle 9 和 IntelliJ SDK，因此没有执行真实的
> `gradle buildPlugin`。第一次构建需要下载较大的 IDE 依赖，请预留网络和时间。

## 功能

在编辑器右键菜单或 `Tools → Keryx` 中：

- 生成代码（会插入当前光标处，选中的代码作为上下文）；
- 审查选中代码或当前文件；
- 生成单元测试；
- 生成 API 文档；
- 解释代码；
- 诊断选中的错误/堆栈；
- 检查当前 Vivado 工程（自动运行 xvlog/xelab）；
- 运行 Vivado 规则与时序检查；
- 扫描项目文件，检查跨文件导入、依赖和结构；
- 在右侧工具窗口打开 Keryx 工作台；
- 查看后端版本、模型和 LLM / 离线状态；
- 设置后端地址。

## 环境要求

- JDK 17；
- Gradle 9.0.0 或更高（IntelliJ Platform Gradle Plugin 2.x 的要求）；
- IntelliJ IDEA 2023.3 或更高（首次构建时会下载 Community 版作为 SDK）；
- 已启动的 Keryx 后端：在项目根目录运行 `./start.sh`（Windows 用 `start.bat`）。

## 构建和试用

```bash
cd ide/intellij
gradle runIde
```

`runIde` 会启动带插件的沙箱 IDE。第一次运行会下载 IntelliJ Platform，时间较长。

打包：

```bash
gradle buildPlugin
```

输出在 `build/distributions/`。在 IntelliJ 的“设置 → 插件 → 从磁盘安装”中选择
生成的包。

如果你使用 IntelliJ IDEA 自带的 Gradle 集成，也可以用 IDE 打开
`ide/intellij`，等待 Gradle 同步后运行 `runIde`。

## 代码结构

```text
src/main/java/com/keryx/plugin/
├── KeryxClient.java       # Java 11 HttpClient + Gson，调用本地 API
├── KeryxAction.java       # AnAction 基类、语言识别、插入代码、审查格式化
├── GenerateAction.java
├── ReviewAction.java
├── TestsAction.java
├── DocsAction.java
├── ExplainAction.java
├── DiagnoseAction.java
├── VivadoAction.java         # 查找 .xpr、打开检查页
├── VivadoCheckAction.java
├── VivadoReportsAction.java
├── WorkspaceReviewAction.java # 扫描项目文件并发起跨文件检查
├── OpenWorkbenchAction.java
├── ShowProviderAction.java
└── SettingsAction.java
src/main/resources/META-INF/plugin.xml
```

## 设计取舍

- 用 `Messages` 对话框展示结果，代码最少、最容易在答辩时解释；
- 工作台通过 JCEF 内嵌，不跳转系统浏览器；
- 不把 API Key 放进 IntelliJ 设置，只保存后端地址，密钥永远留在后端 `.env`；
- 语言由当前文件扩展名推断：`py`、`java`、`js/jsx/ts/tsx`、
  `cpp/cc/cxx/h/hpp`、`v/sv/vh/svh`；
- 如果后续要做得更完整，优先补充：内联补全、Problems/Diagnostics 集成和聊天式交互。
  当前已经补齐 JCEF 工作台工具窗口、项目级检查、Vivado 入口和连接状态。

## 已知限制

- 结果以纯文本对话框展示，长文档阅读体验一般；
- 没有内联补全；
- 项目检查先显示前 12 条问题，完整结果在网页工作台查看；
- 没有一键“插入测试/文档到新文件”的动作（当前是对话框）；
- 生成代码会插入当前光标位置，请先确认选区；
- 如果后端不可达，会显示错误对话框，不会自动切换模型。

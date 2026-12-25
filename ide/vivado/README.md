# Keryx Vivado 集成

这里把 Keryx 做成 Vivado 内部的菜单入口。需要注意的是：Vivado 的第三方扩展点只有 Tcl 菜单/custom command，官方没有给插件用的 WebView 或可嵌入面板 API；因此完整工作台不能像 VS Code/IntelliJ 一样嵌进 IDE；当前优先用 Edge/Chrome 的 `--app` 独立窗口打开（没有浏览器标签和地址栏），找不到时再回退系统浏览器。

## 安装了什么

`install_integration.py` 会写两个启动钩子（可只选一个）：

- `%APPDATA%\Xilinx\Vivado\Vivado_init.tcl`：当前 Windows 用户的 Vivado 启动钩子，推荐；
- `<Vivado>\scripts\Vivado_init.tcl`：当前 Vivado 安装的全局启动钩子。

钩子只做一件事：`source` 本目录的 `keryx_vivado.tcl`。后者定义 Tcl 帮助命令，并通过 Vivado 的
`create_gui_custom_command` 注册菜单。

本机已经执行：

```bash
python3 ide/vivado/install_integration.py --scope both
```

实际路径：

```text
C:/Users/86138/AppData/Roaming/Xilinx/Vivado/Vivado_init.tcl
E:/Xilinx/Vivado/Vivado/2024.2/scripts/Vivado_init.tcl
```

> 升级/重装 Vivado 可能覆盖安装目录下的 `scripts/Vivado_init.tcl`；升级后重新执行安装脚本即可。
> 如果移动了 `software_design` 项目目录，也需要重新执行。

## 使用方法

1. 先启动 Keryx：在项目目录执行 `keryx serve`（默认 `http://127.0.0.1:8000`）；
2. 重启 Vivado；
3. 打开工程；
4. 在 `Tools > Custom Commands` 中可以看到：
   - `Keryx: Check current project`：打开当前 `.xpr` 的检查页，自动做静态/日志检查，并自动运行 xvlog/xelab；
   - `Keryx: Run methodology and timing checks`：在检查页中额外运行 `report_methodology` 与 `check_timing`；
   - `Keryx: Generate code`：打开 Keryx 的代码生成页；
   - `Keryx: Open Keryx`：打开主工作台。
5. `Keryx: Check current project` 也放在工具栏。 
6. 若当前没有打开工程，命令会提示先打开工程；若后端未运行，会提示先执行 `keryx serve`。

菜单命令在 `Vivado_init.tcl` 启动时注册；已经打开的 Vivado 窗口需要重启才能看到新菜单。

## 它做了什么

`keryx_current_xpr` 读取当前 Vivado 工程的 `DIRECTORY` 和 `NAME`，构造 `.xpr` 路径，然后
打开：

```text
http://127.0.0.1:8000/?vivado=<encoded-xpr>&vivado_run=1#vivado
```

方法学/时序菜单额外带：

```text
&vivado_reports=1
```

网页负责解析和调用真实工具。Vivado Tcl 不直接伪造分析结果，也不修改工程。

## 配置后端地址

编辑 `ide/vivado/keryx_vivado.tcl` 顶部的：

```tcl
set keryx_endpoint "http://127.0.0.1:8000"
```

保存后重启 Vivado。

## 卸载

```bash
python3 ide/vivado/install_integration.py --scope both --remove
```

这会删除两份 `Vivado_init.tcl` 中的 Keryx 标记块；若文件没有其他内容，会保留文件本身。

## 常见问题

### 点击菜单后弹出“Windows 找不到 '\' 文件”

旧版本使用 `cmd.exe /c start "" "<url>"` 打开浏览器。URL 里有百分号编码的路径和 `&` 查询参数，经过 `cmd.exe` 时容易被解释错，Windows 就会弹出类似“找不到 '\' 文件”的错误。

现在已经改成：

```tcl
rundll32.exe "url.dll,FileProtocolHandler" $url
```

它直接把 URL 作为一个参数交给 Windows，不经过 `cmd.exe`。更新 Tcl 文件后，**必须关闭并重新打开 Vivado**，让 `Vivado_init.tcl` 重新加载新的命令实现。

如果仍然弹框，请打开 Vivado 的 Tcl Console，查看有没有：

```text
Keryx: http://127.0.0.1:8000/?vivado=...
```

把这一行和弹框内容一起保留，便于排查。

## 限制

- 这属于 Vivado 的“自定义命令 + 浏览器工作台”集成，不是在 Vivado 内重建一个聊天窗口；
- 菜单打开的是本机 Keryx，不会把工程文件上传到云；
- 代码生成/审查仍由 Keryx 工作台完成，Vivado 菜单目前不注入整个工程的源码上下文；
- 安装目录的启动钩子会影响这台机器上的所有 Vivado 会话；不需要时可只保留用户级钩子。

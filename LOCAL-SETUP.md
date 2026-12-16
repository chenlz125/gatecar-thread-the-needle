# 穿针引线场地工作室 3.1.0 使用说明

## 一个 ZIP 直接试跑

适用于 Windows x64 和原版 GateCar 1.4.5 或兼容新版。运行程序、Python 3.14.11、C11 / C++17 编译器、控制器 SDK、STEP 读取器和两款默认车都在 **thread-the-needle.zip** 内。无需安装 Unity、Godot 编辑器、.NET SDK、Visual Studio 或 SOLIDWORKS，也无需账号登录或联网下载依赖。

1. 如已使用旧版，先在场地编辑器导出地图，保存调校设置、便携车模和回放。保留旧版安装包以便回退。
2. 打开 GateCar 的「插件市场 → 安装插件 → 本地插件包」。直接选择安装 ZIP，检查本地包。核对 ID 为 `thread-the-needle`，版本为 `3.1.0`。检查无误后安装、启用。如宿主不允许覆盖同 ID，完成备份后停用并移除旧版，再安装新包。
3. 打开「场地工作室 → 物理试跑」。首次启动时插件会校验并展开 Godot 到当前会话的临时目录。等右上角显示「Godot 已连接」。引擎在后台运行，试跑画面位于 GateCar 窗口内。
4. 选择「三门直线训练」和「感知闭环」。先单步，确认时间从 00:00.000 到 00:00.005，再复位并开始试跑。暂停时计时和模拟位置应保持不变。
5. 需要结束后台进程时先保存数据，再到「记录」页释放引擎。插件停用时也会清理后台进程。重新进入可以再次启动。

安装文件和临时盘建议各留出 1 GB 以上可用空间，长时间录制另留空间。Godot 展开约 185 MB。首次编译 C 或 C++ 会额外展开约 248 MB 工具链。程序按会话管理这些文件，无需修改系统 PATH。

## 换场地和车模

- **换布局**　在场地编辑器调整起点、车辆朝向、门、圆柱、网格和矮丘。导出地图留档。回到物理试跑，在场地选择器选「编辑中的场地」。从原生视图应用布局会保留 GateCar 当前差速或舵机车型，原生视图和工作室分别计算状态。
- **试推圆柱**　选「推柱与倒车」和「手动驾驶」。按 W/S 前进或倒车，A/D 转向，空格制动。观察圆柱位移、接触记录和网格覆盖。可调整风机并对比轮载变化。
- **切换视觉**　选择「线阵 CCD」或「模拟 PAL」。两者分开保存相机参数。CCD 默认 1500 点、200 行/秒，主时钟 2 MHz、读出 1 MHz。PAL 接收 27 MHz、50 场/秒、25 帧/秒。30 MHz 表示车端采集时钟上限，与页面帧率无关。
- **换车**　车模页可下载默认 SOLIDWORKS 工程，或导入 STEP、GLB、glTF、便携包 `.nmc`。STEP 离线可读。导入自制模型后核对单位、方向、车轮、转向和传感器安装位。单个零件只能预览。直接转换 `.SLDASM` 和 `.SLDPRT` 需要本机已安装并可使用的 SOLIDWORKS。没有 SW 时请从建模端导出 STEP。
- **标定**　将实测数据按「调校」页模板导入，核对偏差、保留旧值并在独立工况复验。默认参数、合成数据和自测通过均不能代替实车测量。训练预设包含 7 类 16 路设备。竞赛预设暂关编码器，参赛前核对组别规则。

## 运行自己的 C、C++ 或 Python

1. 从「记录」导出 SDK，参考 `guide.c`、`guide.cpp`、`guide.py`。单文件上限 1 MiB。C/C++ 引用 `needle.h` 并实现 `needle_step`。不要占用标准输入输出。
2. 「驾驶方式 → 只检查源码…」可以检查 Python 语法或编译链接 C/C++，不会启动、替换当前控制器。需要运行时选「导入本机源码…」并选文件，再点「开始试跑」。本机程序拥有当前用户权限，只选择可信文件。
3. 对使用电磁和模拟摄像头的控制器，选择「模拟 PAL」，确保 `eye`、`coilL`、`coilR` 和按需使用的 `coilQ` 已启用。切换场地后核对驾驶方式和通道状态。接口每 5 ms 传递观测，不提供场地图、真实车身位姿或裁判目标。
4. 保存回放 `.nmr` 后可从「记录」打开并单步、拖动或退出。旧版录制回放沿用原有数据。不同引擎的重新试跑轨迹可能有差异。

## 常见问题

| 现象 | 处理 |
| --- | --- |
| 只显示「车模与回放」 | 核对 Windows x64、完整安装 ZIP 及其版本。请勿安装源码归档或拆分目录。缺少运行组件时可以编辑、预览和回放。 |
| 加载中断或连接失败 | 先确认 GateCar 仍在运行。使用「重新加载」或点击右上角重连，检查临时目录可写及可用空间。检查防护软件记录，校验包来自可信来源。不要关闭防护软件。 |
| 校验失败 | 用 PowerShell 执行 `Get-FileHash .\thread-the-needle.zip -Algorithm SHA256`，与外部校验清单对照。重新取得完整包后安装。压缩包内的 SHA256SUMS.txt 用于逐文件核验。 |
| 只有平面视图 | 核对浏览器 WebGL 和显卡驱动。Jolt 运行在后台，浏览器负责视图。 |
| 接入程序后没有动作 | 检查驾驶方式、相机类型、传感器的 valid、fresh 和延时。确认编译通过、文件受信任，且未向标准输出打印调试信息。 |
| 需要回退 | 先备份，再停用、移除当前插件。装回旧版 ZIP，先验证默认场景，再按兼容性逐项恢复地图和设置。避免直接覆盖 GateCar 安装目录。 |

## 开发者可选重建

仅在修改 C# 物理代码时需要。将安装 ZIP 完整解压到一个新目录，保留相对路径。以下步骤会在这个副本中更新 `runtime/godot-win64.zip` 及其元数据，输出全新的插件 ZIP。请保留原件。

1. 获取 [Godot 4.6.3 stable .NET](https://godotengine.org/download/archive/4.6.3-stable/) Windows x86_64 编辑器和同版本 .NET 导出模板，以及 [.NET 8 x64 SDK](https://dotnet.microsoft.com/download/dotnet/8.0)。模板可通过编辑器安装，也可从 .tpz 中提取 `templates/windows_release_x86_64.exe`。保持编辑器和旁边的 GodotSharp 目录在一起。
2. 在解压目录启动 PowerShell。下方两个路径须替换为本机实际路径。已由编辑器安装模板时，可以省略两处 `-Template $template`。

```powershell
$editor = "D:\Tools\Godot\Godot_v4.6.3-stable_mono_win64.exe"
$template = "D:\Tools\Godot\templates\windows_release_x86_64.exe"
.\Build-Local.ps1 -Godot $editor -Template $template -CheckOnly
.\Build-Local.ps1 -Godot $editor -Template $template
```

脚本使用包内 Python。预检只确认工具和工程，完整命令才会编译、导出、封装和核验。重建默认使用编辑器的本地 NuGet 包和 nuget.org。离线开发者可附加 `-OfflinePackages D:\Tools\NuGet`，目录中应提供与所用 .NET 8 SDK 匹配的 win-x64 运行时包。本版验证环境为 SDK 8.0.428 和 Microsoft.NETCore.App.Runtime.win-x64 8.0.34。

3. 以最后一行 `GODOT BUILD OK` 后方的文件为准，通常在 `build\godot-日期时间-进程号\thread-the-needle.zip`。若导出失败，检查同一目录的 import.txt 与 export.txt。包中不含编辑器和 SDK。
4. 只改了页面或 Python 逻辑时，用下述命令复包和校验，无需引擎编辑器。避免直接修改已安装插件。

```powershell
.\runtime\python\python.exe -I -B -X utf8 .\tools\package.py .\build\thread-the-needle.zip
.\runtime\python\python.exe -I -B -X utf8 .\engineering\tools\verify.py .\build\thread-the-needle.zip
```

### 最小验收清单

- [ ] 新的隔离配置可用本地 ZIP 安装，物理试跑显示「Godot 已连接」。未修改 GateCar 程序。
- [ ] 单步恰为 5 ms，暂停后计时保持，复位清空前一轮传感器状态。CCD 和 PAL 各跑完三门直线训练且罚时为零。
- [ ] 切换为编辑中的地图后，导出的设置保留对象位置与方向。推柱试验产生非零位移和接触记录。
- [ ] 选择示例控制器可以闭环，错误源码被拒绝且保留原选项。回放可以导入、拖动和单步。
- [ ] 释放引擎后对应的 NeedleMini 进程退出，再次进入能重新连接。停用插件后工作室入口消失。

这些步骤检查软件行为。轮胎系数、气密性、视觉噪声、真车执行器延迟与比赛资格需要另行验证。

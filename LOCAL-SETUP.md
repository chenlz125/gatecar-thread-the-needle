# 穿针引线 2.2.0 · 在自己的电脑上启用物理试跑

只做场地编辑、GateCar 原生仿真、车模预览、传感器配置、标定、回看已有记录或检查控制器，完成第一节就可以了。要使用可推圆柱、网格与负压、实时采样和控制器闭环，再完成后面的本机构建。

**只下载一份 [thread-the-needle.zip](https://github.com/chenlz125/gatecar-thread-the-needle/releases/download/v2.2.0/thread-the-needle.zip)。** 公开包内含内嵌 Python 3.14.11、LLVM-MinGW、SDK、C11/C++17/Python 示例、默认微型阿克曼车模、两套相机配置、Unity 工程源码和构建脚本。Unity 编辑器与预编译播放器均未随包提供。插件沿用 `thread-the-needle` 这个 ID，构建不会改动 GateCar。

## 1　先装公开版

1. 使用 [GateCar](https://github.com/qq735/gatecar-simulator) 1.4.5 或更高版本。以下步骤按 Windows x64 和原版 1.4.5 验证。先在旧版导出要保留的布局、项目设置和回放，备份自己的代码。保留原来的 ZIP 以便回退。
2. 从[发布页](https://github.com/chenlz125/gatecar-thread-the-needle/releases/tag/v2.2.0)下载上述 ZIP 和 `SHA256SUMS.txt`。在下载目录的 PowerShell 中运行以下两行，两处的 64 位十六进制摘要应相同，大小写可不同。如果不一致，停止安装，重新从同一版本下载。

```powershell
Get-FileHash -Algorithm SHA256 .\thread-the-needle.zip
Select-String -Path .\SHA256SUMS.txt -Pattern '  thread-the-needle\.zip$'
```

3. 在「插件市场 → 安装插件 → 本地插件包」选择原 ZIP，检查名称、ID、版本与来源后确认，在「插件管理」启用。也可以在「插件市场 → 索引来源」添加下面这一行，再查找「穿针引线」。使用市场安装后，需要本机构建时仍请下载同版 ZIP 到独立目录，不要在 GateCar 的安装目录或插件缓存里构建。

```text
https://raw.githubusercontent.com/chenlz125/gatecar-plugin-index/main/index.json
```

4. 「场地工作室 → 场地编辑」中移动一扇门，应用后在 GateCar 主界面核对位置。三轮差速与四轮舵机使用宿主原有仿真。切换「车模与回放」，在左上角选「编辑中的场地」，切换「线阵 CCD」和「模拟 PAL」。预览只展示几何和配置，已有 `.nmr` 可在「记录 → 打开回放」查看。
5. 检查控制器时，点「感知 → 检查控制器 → 导出 SDK」，将 SDK 解压。再点「选择可信源码」，用 `guide.c`、`guide.cpp` 或 `guide.py` 试一次。文件限 1 MiB。首次 C/C++ 编译会在临时目录解开工具链。Python 做语法检查，C/C++ 编译并链接。检查通过只说明通过此步骤，尚未运行算法。无需另装 Python、Visual Studio、GCC 或 SOLIDWORKS。

## 2　准备 Unity 环境

- 从 [Unity 官方下载页](https://unity.com/download)安装 Unity Hub，在本机登录，按自己的使用条件完成激活。脚本不读取账号密码，不代为激活。仅在自己具备相应使用条件时构建和使用。
- 选择 [Unity 6000.3.30f1](https://unity.com/releases/editor/whats-new/6000.3.30f1) 的 Windows x64 编辑器，工程记录的修订号为 `2fdaaa454674`。Hub 的常用列表里没有这个小版本时从上述版本页打开 Hub 安装。使用 Windows Standalone **Mono**，无需为了本项目安装 Android、WebGL 或 IL2CPP 模块。
- 首次安装时联网完成初始化，确认 Hub 中编辑器可启动。关闭打开该工程的编辑器实例，Hub 可以保留。给安装盘、构建目录和系统临时目录预留空间。建议选较短、可写的本地路径，避免同步盘、受保护目录及过长的路径。
- 默认小车直接可用。只有直接转换 `.SLDASM`、`.SLDPRT` 才需要本机可用的 SOLIDWORKS，样车按 2026 版验证。也能导入 STEP、GLB 或便携车模 `.nmc`。

## 3　解压并检查

在 PowerShell 中进入下载目录。下面使用个人目录下新建的 `Needle22` 文件夹。若该文件夹已有内容，改用新目录。先确认 ZIP 的摘要，再执行里面的脚本。

```powershell
$dest = Join-Path $HOME 'Needle22'
Expand-Archive -LiteralPath .\thread-the-needle.zip -DestinationPath $dest
Set-Location -LiteralPath $dest
Get-ChildItem -Name
.\Build-Local.ps1 -CheckOnly
```

当前层应有 `Build-Local.ps1`、`gatecar-plugin.json`、`engineering`、`tools`、`runtime`、`models`。脚本会检查编辑器版本、Windows Mono 支持文件、工程及内置 Python。看到 `Windows Mono support and source files OK` 表示文件检查通过。这一步不启动编辑器，也无法验证登录状态。

默认查找 `C:\Program Files\Unity\Hub\Editor\6000.3.30f1\Editor\Unity.exe`。如果安装到了其他盘，用实际路径替换下面的示例。此环境变量只影响当前 PowerShell 及其子进程。

```powershell
$env:UNITY_EDITOR = 'D:\Unity\Hub\Editor\6000.3.30f1\Editor\Unity.exe'
.\Build-Local.ps1 -CheckOnly
```

## 4　生成只在本机使用的 ZIP

保持上一步的窗口和目录，运行一条命令。

```powershell
.\Build-Local.ps1
```

也可以给单次构建指定路径，例如 `.\Build-Local.ps1 -Editor 'D:\Unity\Hub\Editor\6000.3.30f1\Editor\Unity.exe'`。无需打开工程或手动创建场景。脚本会复制独立的工程副本，后台调用 Unity 生成 Windows x64 Mono 播放器，打包后逐项核对哈希、车模、SDK 与播放器文件。首次导入工程需要时间，保留窗口直到出现 **LOCAL BUILD OK**。日志和结果在本次独立的子目录中。

```text
build\<时间戳-进程号>\
    thread-the-needle-local.zip
    work\reports\player-build.log
    work\unity\
    work\plugin\
```

只安装成功提示中打印的 `thread-the-needle-local.zip`。不要把工作目录重新压缩，不要单独启动 `NeedleMini.exe`，也不要从别处拼接 Unity DLL。每次构建都会生成新目录，本机包的 SHA-256 会随构建变化。脚本不会安装、上传或覆盖现有插件。请勿把本机生成的播放器和本机包放入公共仓库或转发。

## 5　替换与验收

1. 导出「场地编辑」里的地图，以及「调校 → 项目设置 → 导出 JSON」。自定义车模单独保存，回放另存到插件目录以外。停止仿真、关闭工作室，在插件管理中停用旧包。同一 ID 和版本只能启用一份，如果提示已存在，备份后卸载原插件，再从「本地插件包」装入刚生成的 ZIP 并启用。无需修改 GateCar 文件。
2. 顶部入口应从「车模与回放」变为「物理试跑」。等待「Unity 已连接」，保留「三门直线训练」和「感知闭环」，点「开始试跑」。核对车辆在运动、计时增长、三门依次通过。在「感知」核对采样，暂停后单步应推进 5 ms。切换 CCD 和模拟 PAL 各试一次。
3. 在「记录」保存完整 `.nmr`，打开后拖动时间轴，对比事件与图像。回放时不发控制命令。选「推柱与倒车」，用 W/S、A/D 和空格驾驶，检查圆柱位移，再查看轮胎、网格和下压力。上述指标用于训练，仍需独立实车数据标定。
4. 换场地时先在「场地编辑」摆放起点、门和障碍，再回到「物理试跑 → 编辑中的场地」。选择手动驾驶或导入自己的可信控制器。自带三门示例针对直线场地，不保证能走完任意布局。控制器使用传感器观测，实际运行具有当前用户权限。
5. 回退时先导出数据，停用并移除本机包，重装原始公开 ZIP 即可。回到 [2.1.0](https://github.com/chenlz125/gatecar-thread-the-needle/releases/tag/v2.1.0) 时仅导入兼容的场地布局，保留新版本的车模、项目和回放备份。

## 遇到问题

| 现象 | 处理 |
| --- | --- |
| 找不到脚本或工程 | 检查是否完整解压了同一版本的插件 ZIP。SW、SDK、STEP 源码附件都不能单独安装。 |
| PowerShell 阻止脚本 | 核对来源、哈希并审阅脚本。若是下载标记且设备策略允许，在原 ZIP 的“属性”里解除锁定并重新解压到新目录。受组织管理时请遵循设备策略，无需修改全局执行策略。 |
| 找不到 Unity、版本不符 | 指向实际的 `Editor\Unity.exe`，不要指向 Hub 或播放器。核对版本号中的 `f1`。 |
| 缺少 Windows Mono 文件 | 用 Hub 检查对应版本的 Windows 编辑器是否完整。脚本会显示缺失项的完整路径。 |
| Unity 返回 198 或提示 No valid Unity Editor license | 请在自己电脑的 Unity Hub 中登录，完成适用的编辑器激活，确认能正常打开编辑器后关闭工程再重试。仅通过文件检查不能替代激活。 |
| 构建报错或长时间无结果 | 打开终端打印的 `player-build.log` 查首个错误。核对 Hub 登录、激活、网络、磁盘、写权限与工程是否被占用。每次重试会保留上一次目录。 |
| 仍显示“配置试跑” | 核对安装的 ZIP 名称是否有 `-local`，以及最后的 `LOCAL BUILD OK`。不要同时保留两个同 ID 的包。 |
| 编译检查失败 | 确认使用单文件和 SDK 的 `needle.h`，检查语法、临时目录空间和编译提示。仅使用可信源码，不要关闭安全软件。 |
| 车模只显示平面图 | 检查浏览器或系统 WebView 的 WebGL 支持与显卡驱动。可继续使用场地编辑器。 |

[返回插件库](https://github.com/chenlz125/gatecar-thread-the-needle) · [版本文件和校验表](https://github.com/chenlz125/gatecar-thread-the-needle/releases/tag/v2.2.0) · [第三方说明](https://github.com/chenlz125/gatecar-thread-the-needle/blob/v2.2.0/NOTICE.md)

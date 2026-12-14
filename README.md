# 穿针引线 · 场地工作室 2.2.0

**[下载插件 ZIP](https://github.com/chenlz125/gatecar-thread-the-needle/releases/download/v2.2.0/thread-the-needle.zip)　·　[本机环境配置与完整试跑教程](https://github.com/chenlz125/gatecar-thread-the-needle/blob/v2.2.0/LOCAL-SETUP.md)　·　[发布文件与 SHA-256](https://github.com/chenlz125/gatecar-thread-the-needle/releases/tag/v2.2.0)**

安装目标为 Windows x64 和原版 [GateCar](https://github.com/qq735/gatecar-simulator) 1.4.5 及以上。插件 ID 为 `thread-the-needle`。无需修改 GateCar 本体。

**需要完整物理试跑的用户可以直接从第 2 步开始。** 同一个 ZIP 内有完整仿真工程、Python 3.14.11、C11/C++17 离线编译器、控制器示例、SDK、STEP 读入器和两套相机配置的微型阿克曼车。公开包不提供预编译的 Unity 播放器。需要试跑时，由使用者在自己的电脑配置 Unity，脚本生成带播放器的本机包。

## 两种安装方式

### 1　直接安装，使用场地编辑和原生仿真

从 GateCar「插件市场 → 安装插件 → 本地插件包」选择 `thread-the-needle.zip`，点「检查本地包」，核对后安装、启用。也可添加[社区索引](https://github.com/chenlz125/gatecar-plugin-index)。旧版用户先备份地图和设置。

- **场地编辑**　新建、导入、修改和导出开放场地，调整门、圆柱、网格与矮丘。应用后在原生三轮差速或四轮舵机车型中调试，使用 GateCar 原有的物理与传感器行为。
- **车模与回放**　切换 CCD 或模拟 PAL、检查装配、配置设备、标定参数、打开已有 `.nmr`。选择「编辑中的场地」即可预览当前布局。静态预览不会生成实时传感器读数。
- **感知 → 检查控制器**　可导出 SDK，选择可信的单文件源码，在本机检查 Python 语法或编译并链接 C/C++。运行控制器闭环请按下一节操作。

### 2　在自己的电脑生成带 Unity 的本机包

1. 在 [Unity Hub](https://unity.com/download) 登录、完成激活并安装 [6000.3.30f1 Windows x64](https://unity.com/releases/editor/whats-new/6000.3.30f1)，使用 Windows Standalone Mono。无需另装 Python、C/C++ 编译器或 SOLIDWORKS。
2. 核对发布页的 SHA-256，将 `thread-the-needle.zip` 完整解压到独立目录。在有 `Build-Local.ps1` 的目录中打开 PowerShell。

```powershell
.\Build-Local.ps1 -CheckOnly
.\Build-Local.ps1
```

3. 看到 `LOCAL BUILD OK` 后，在 GateCar 安装输出路径中的 `build\<时间戳-进程号>\thread-the-needle-local.zip`。两种包的 ID 与版本相同。如果已装公开版，先导出场地、项目和回放，停用并按宿主提示替换，遇到同 ID 冲突则移除原插件再装本机包。
4. 打开「场地工作室 → 物理试跑」，等「Unity 已连接」，选择「三门直线训练 → 感知闭环 → 开始试跑」。自定义场地选「编辑中的场地」，可手动驾驶或导入自己的控制器。自带直线示例只针对三门直线布局。

**[详细教程](LOCAL-SETUP.md)** 包括自定义安装路径、校验、排错、验收与回退。公开包也能从「配置试跑」保存这份教程。本机生成的播放器请留在自己电脑上。

## 物理试跑与控制器

- 选择「推柱与倒车」，按 W/S 前进或倒车、A/D 转向、空格制动。对比网格覆盖、下压力、轮胎抓地和圆柱位移。跟车、自由、俯视只供观察。
- 每步 5 ms。可调工作门切换、保持、停发与随机种子。训练判定中，推柱超过 100 mm 记事件，连续穿错门从第二次起每次加 30 s，穿过目标门后重计。原目标在停发中仍有效。
- 「感知」显示各路采样和图像，可注入故障。「记录」可保存完整回放和数据。换车、换场地、复位或退出前记得另存。控制器接口只提供传感器观测，不下发地图、裁判状态或观察标注。用户选择的程序会以本机用户权限运行，仅运行可信来源代码。

## 默认车、传感器与文件

- [原生 SOLIDWORKS 车模](models/NeedleMini_SW.zip)含零件、装配、图纸和 STEP。解压时保留相对路径。前轮主销、转向节和横拉杆联动，后轮驱动。可加载 `.nmc`、STEP、GLB 或 glTF。直接转换 `.SLDASM` 或 `.SLDPRT` 需要本机可用的 SOLIDWORKS，样车用 2026 版验证。
- 默认 7 类 16 路设备，含 3 路电磁、1 路视觉、6 路反射光电、1 路 ToF、1 路惯性、2 路超声和 2 路轮速。训练预设可用编码器，竞赛预设保守关闭。传感器支持范围与比赛允许范围需分别核对，见 [NOTICE](NOTICE.md)。
- 车端图像采集时钟上限 30 MHz。CCD 默认 2 MHz 主时钟、1 MHz 读出、1,500 个有效像元、200 行/秒。模拟 PAL 采用 27 MHz 接收、50 场/秒、25 帧/秒。两种装配可切换，另有 128 点光电线阵实验模式。详见[控制器 SDK](models/NeedleMini_SDK.zip)和[采集预算](sdk/采集预算.md)。
- 「调校」可导入台架数据、检查差异和回滚。先备份设置。合成模板只做自检，独立实测前各参数均用于训练。

## 验收范围

公开包验证覆盖原版 GateCar 1.4.5 的双车型安装、场地应用与复位、导入导出、车模与相机切换、离线回放、控制器检查及卸载清理。[工程与测试](https://github.com/chenlz125/gatecar-thread-the-needle/tree/v2.2.0/engineering)保留开发记录，早期本地播放器的实测记录不构成本次公开包或实车的验收结论。

本机试跑使用 Unity PhysX 求解平面刚体与碰撞。轮胎、吸口漏气、坡面姿态和传感器为参数化模型。圆柱可平移和自转，未模拟任意倾倒或破损。模拟视频使用亮度与时序等效链。实车标定、板端采集余量和比赛合规仍需独立验证。

自有插件代码沿用 [MIT](LICENSE)。第三方组件与可替换的 STEP 库源码见 [NOTICE.md](NOTICE.md)。

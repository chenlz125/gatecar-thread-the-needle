# NeedleMini 3.7.0 工程与复验

## 在线调参与日志分析复验

~~~powershell
python -B -X utf8 -m pytest tests/test_lab.py tests/test_nt1.py tests/test_instruments.py -q
node tests/instruments.mjs
node tests/metrics.mjs
~~~

以上串口测试使用进程内模拟设备。装有 GCC 或 Clang 时，协议测试会在临时目录编译 C90 参考头，核对拒绝错误输入、应答、更新代号与独立回读。界面操作与台架限制见 [调试指南](../sdk/调试指南.md) 和 [NT1](../sdk/NT1.md)。

## Keil 5 工程复验

在 Windows x64 的仓库根目录运行以下命令。最后一项使用内置 Godot 程序，两种相机各跑六个目标。操作步骤和支持范围见 [Keil 5](../sdk/Keil5.md)。

~~~powershell
python -B -X utf8 -m pytest tests/test_keil.py -q
python -B -X utf8 tests/verify_keil.py thread-the-needle.zip
$env:NEEDLE_PLUGIN = (Get-Location).Path
python -B -X utf8 engineering/tests/keil_loop.py
~~~

插件入口在仓库根目录。普通用户按[安装说明](../LOCAL-SETUP.md)直接安装 ZIP。开发者修改运行程序时，使用其中的 PowerShell 命令调用 `Build-Local.ps1`。该脚本在 build 下导出，之后更新插件的运行包和摘要。工程可在 [Godot 4.6.3 .NET](https://godotengine.org/download/archive/4.6.3-stable/) 中打开。物理程序等待宿主传入会话目录和通信参数，单独启动不会显示赛场。

## 3.2 增量复验

在下文的独立测试目录运行 python -B work/tests/topple.py，python -B work/tests/rolling.py 检查滚阻和柱间碰撞，再运行 node work/tests/pairing.mjs
node work/tests/rules.mjs。前者分别加载两种车模，测试静置、回正、失稳、侧躺、推移和正碰，输出 NMR、参考 CSV 与逐帧姿态。后者测试时钟偏移、丢帧、独立验证、重复基准及日志回读。toppleqa.py 与 rigqa.py 在隔离的原版宿主中测试 UI。回放文件仍为 NMR3，按块长度区分旧版 9 个字和新版 20 个字的柱体记录。旧记录没有倾角。

## 模块

- `godot/Player.cs` 通过 Godot 的物理回调同步控制线程。每次推进恰有五个 1 ms 子步。除推进请求外，私有物理空间保持暂停。
- `godot/GodotWorld.cs` 通过 PhysicsServer3D 建立独立 Jolt 空间、静态门体、车体、随转向运动的形状及可动圆柱。求解器使用放大 20 倍的长度单位，接口和日志使用 SI。仅车身锁定垂向及绕两个水平轴的转动。圆柱接入六自由度刚体、水平支撑和重力。车轮和地形模型给出姿态与轮载。
- `godot/Dynamics.cs`、`Support.cs`、`Devices.cs`、`Optics.cs`、`Vision.cs` 负责轮胎、吸力、地形、采样与成像。`Core.cs`、`Channel.cs`、`Journal.cs` 分别管理会话、父进程校验的 Windows 命名管道和分段录制。
- `../bridge.py` 调度后台程序和控制器，`../runtime/godot_runtime.py` 校验并展开会话文件。浏览器端继续使用 Three.js。`../studio/boot.js` 分批加载本地模块，首次请求失败时可以重试。
- `../tools/pack_godot.py` 只收集 Windows 导出目录中的运行文件。`../tools/package.py` 按清单组装，`tools/verify.py` 核验 ZIP、组件摘要、架构、时钟、默认设备与排除项。版本位于插件描述文件、工程设置、导出预设、csproj 和 Core 的响应中。

## 复验

测试在独立的副本中进行。原版 [GateCar 1.4.5](https://github.com/qq735/gatecar-simulator) 的源码及 EXE 不在此工程内。准备 Python 3.12 或兼容版本、宿主开发依赖、NumPy、pytest、Playwright 和 Chromium。示例路径请按实际环境修改。

```powershell
$env:PYTHONUTF8 = '1'
$env:GATECAR_SOURCE = 'D:\Test\gatecar-simulator-1.4.5'
python -m pytest tests -q
python -B tools/package.py
python -B engineering/tools/verify.py thread-the-needle.zip
$env:NEEDLE_PLUGIN = (Get-Location).Path
python -B engineering/tests/power.py
python -B engineering/tests/parking.py
python -B tests/verify_in_app.py
python -B tests/verify_toolchain.py thread-the-needle.zip
python -B tools/stage_source.py --target build/source
Set-Location build/source
```

`verify_in_app.py` 使用隔离数据目录，检查原生双车型、地图身份、场地应用与重载、模块请求失败后恢复、试跑和卸载。设置 `NEEDLE_TEST_REPLAY` 为一个有效回放路径，还会检查旧录制导入、单步和退出。

以下命令以 `build/source` 为工作目录。单元测试使用 .NET 8 SDK，只验证数值模型。实物接触与步进由后面的真实运行程序测试负责。复验脚本只读取工程副本，结果写入其 work/reports 和 work/testout。

```powershell
.\work\tests\build.ps1 Suite
dotnet .\work\tests\bin\Suite\Release\net8.0\Suite.dll --long
.\work\tests\build.ps1 ProbeSdk
dotnet .\work\tests\bin\ProbeSdk\Release\net8.0\ProbeSdk.dll
python -X utf8 -B work/tests/clock_lab.py
.\work\tests\run-world.ps1 -Tag godot
python -X utf8 -B work/tests/compiler.py
```

- `run-world.ps1` 启动随包的真实 Godot 程序，依次检查行驶与推柱、门框接触、小门计时与预排抽签、七种门区工况（通过 Node 读取浏览器使用的同一份场地参数）、计分、示例控制器、进程通信、回放、地形、采集与车模参数。单独调用 `collect_replay.py --godot` 前须先运行 `ipc.py`。
- Windows EXE 复验另需 Edge。复制干净的原版程序及配套文件到 `work/host`，把宿主源码放入 `work/deps/gatecar-simulator-1.4.5`，重新设置 `GATECAR_SOURCE` 指向该副本。先将安装 ZIP 复制到 `work/plugin/thread-the-needle.zip`。步骤示例见下方。
- `stepqa.py` 还需把随包的两份 STEP 解压到 `work/release/SWC`。`garageqa.py` 使用 SW 生成的专门转换测试样本，通过 `NEEDLE_SW_TEST` 指定路径。它检查输出文件的导入行为。直接从 SW 生成新文件需要单独的 SW 环境。
- 检查真实 CAD 几何时使用 `cadC` 中的独立脚本。默认车型的几何姿态数据在 `reports/geometry/poses.json`。如更换实际车模，需重新生成并核对这些测量值。历史 3.0.0 CSV 仅供查阅，3.7.0 的验收见本次交付报告。

```powershell
$env:GATECAR_SOURCE = (Resolve-Path work/deps/gatecar-simulator-1.4.5).Path
$zip = (Resolve-Path work/plugin/thread-the-needle.zip).Path
python -B work/tests/offline.py --zip $zip
python -B work/tests/upgrade.py --zip $zip --previous D:\Test\2.2.0\thread-the-needle.zip
python -B work/tests/actionqa.py --zip $zip --crash
python -B work/tests/cycleqa.py --zip $zip
python -B work/tests/endurance.py --zip $zip --seconds 180 --warmup 20
```

可选的通信测试可先执行 `.\work\tests\build.ps1 LocalChannel`，再运行 `python -B work/tests/ipc.py --fixture`。该测试只验证管道与控制循环，使用无碰撞的独立计算模型，不能用于 Jolt 物理验收。离线生成夹具时可将 `NEEDLE_NUGET` 指向本地 NuGet 包目录。

升级回退测试的 previous 参数指向未修改的 2.2.0 安装 ZIP。该用例在隔离配置中切换版本，对比自定义场地和模拟 PAL 选择是否保留。

引擎与第三方库的许可、STEP 组件固定版本和对应源码见 [NOTICE](../NOTICE.md)。工程未附带用户配置、激活文件、宿主程序或编辑器缓存。

### 3.3 规则复验

在上文的暂存目录执行 `node work/tests/rules.mjs`，再用 `dotnet work/tests/bin/Suite/Release/net8.0/Suite.dll --rules` 检查双车判定。完整 `--long` 包含这些检查。`run-world.ps1` 中的 `rulesworld` 用真实 Godot 归档复核计时、重复、停发、提前换门、十门抽签及超时，`exercises` 只做低速底盘对照。使用已安装的原版 EXE 副本执行以下测试。

```powershell
python -X utf8 -B work/tests/rulesqa.py --zip $zip
python -X utf8 -B work/tests/upgrade.py --previous $previousZip --zip $zip
```

其中 `$previousZip` 是旧版 3.2.0 或 2.2.0 安装包。复验用临时工作区，不接触用户已安装插件。运行 `node work/tests/heat-replay.mjs` 可逐事件复核抽签回放，后面可追加 3.2 或更早的 .nmr 文件路径。通过标准见 [规则与验收](../sdk/规则与验收.md)。

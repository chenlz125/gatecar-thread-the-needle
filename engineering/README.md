# NeedleMini 2.2.0 | 本地工程与复验

仓库根目录是插件，当前目录存放配套工程。先在仓库根目录执行 `python tools/stage_source.py`，随后进入 `build/source` 目录，以下路径均以此为起点。请在空目录生成副本，避免旧构建混入。完成构建后安装本地生成的 ZIP。一般用户只需按 [本机教程](../LOCAL-SETUP.md) 操作。下文供克隆完整仓库的开发者复验。

本仓库使用独立、未经修改的 STEP 库。下列三个可选上游源码与发行件用于复核或替换，重建默认应用无需额外下载。

- [occt-import-js 源码](https://github.com/kovacsv/occt-import-js/archive/c2148e54b456b571238d35cac037d304053d64b2.zip)
- [OCCT 对应源码](https://github.com/Open-Cascade-SAS/OCCT/archive/d2abb6d844231cb8f29be6894440874a4700e4a5.zip)
- [npm 源包](https://registry.npmjs.org/occt-import-js/-/occt-import-js-0.0.23.tgz)

目标为 Windows x64 的 GateCar 1.4.5。这里保留开发目录的相对布局。解压至路径较短的新目录，从含 work 的根目录运行 PowerShell。使用者只需安装交付的 thread-the-needle-local.zip。开发环境与正常试跑相互独立。

## 修改位置

|目录|职责|
|---|---|
|work/plugin|V2 入口、内嵌页面、工作室、只读转换入口、离线依赖、示例、SDK 与模板。LICENSE、NOTICE.md、README.md 是交付条款和使用说明|
|work/unity|Unity 6000.3.30f1 工程。Assets/Needle 下含动力学、轮胎与吸力、门脚支撑、碰撞、计分、时序、采样和日志。Assets/Editor 是批量构建入口|
|work/cadC|SW 互操作、几何生成、转向扫描、间隙与视线分析、装配导出及可复核的 STEP。编辑原生模型请解压 work/plugin/models/NeedleMini_SW.zip，保持引用关系|
|work/tests|组件测试、Unity 实测、控制、回放、时钟、标定、原版宿主集成与运行性能|
|work/deps|可选依赖目录。上游获取地址见本页开头。未包含 Unity 编辑器、账号、SW 授权文件或 GateCar 主程序|

## 构建

1. 使用 Windows PowerShell 兼容的 PowerShell 7、Python 3.14、可构建 Windows Mono x64 的 Unity 6000.3.30f1。将 UNITY_EDITOR 指向已授权的 Unity.exe。系统仅运行前端时不需要这些开发工具。
2. 在根目录运行 `.\work\tools\Rebuild.ps1`。程序生成私有播放器，重建 SDK，编制插件内哈希表并校验 `work/plugin/thread-the-needle-local.zip`。Unity 产物含构建标识，不承诺两次编译哈希完全相同。只改网页或 Python 且已有播放器时可加 -UseExistingPlayer。
3. 默认保留包内工具与两款示例。要一并重建 C# 桥和代码选择器，设置 SW_REDIST 指向 SW 2026 的 api/redist，然后加 -RebuildSw。使用系统 .NET Framework 4 的 64 位 csc。加 -RebuildSamples 会使用包内 Python 3.14.11 与 LLVM-MinGW 编译 C11 / C++17 示例。
4. 重制工具链的可选输入是 [llvm-mingw-20261202-ucrt-x86_64.zip](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261202)，放到 work/deps 下，再加 -RebuildCompiler。plugin/tools/toolchain.py 内置 SHA-256。CPython 使用 [Windows embeddable package x64](https://www.python.org/ftp/python/3.14.11/python-3.14.11-embed-amd64.zip)，保持嵌入隔离。OCCT 替换说明见 work/plugin/NOTICE.md。
5. 核对本机包可运行 `python -B work/tools/verify.py work/plugin/thread-the-needle-local.zip --local-player`。同目录如另放独立 SW 和 SDK 压缩包，会额外核对内外两份是否一致。

## 复验次序

在独立副本进行。下列脚本写入 work/reports、work/testout 或更新测试模板。需要 .NET Framework 编译器、Node 24、Python 3.14 及 numpy。宿主测试另需项目依赖、pytest、Playwright 和本机 Edge。CAD 附加分析还会使用 SciPy、Pillow、支持 C++17 的编译器和 FFmpeg。

```powershell
.\work\tests\build.ps1 Suite 'FreeSpace.cs,SuiteDrive.cs,SuiteBank.cs,SuiteTrace.cs'
.\work\tests\Suite.exe --long
python -X utf8 -B work/tests/clock_lab.py
.\work\tests\run-world.ps1 -Tag rerun
node work/tests/step.mjs work/cadC/CCD_LINE.step work/cadC/ANALOG_VIDEO.step
foreach ($name in 'geometry','seeking','calibrate','validation','clocks','bench','allowances'){node ("work/tests/"+$name+".mjs")}
```

- 首次运行顺序为 ipc 后 collect_replay，后者读取前者的实际录制。需要重读时单独运行 `python -X utf8 -B work/tests/collect_replay.py --unity`。
- 将未修改的 [GateCar 1.4.5](https://github.com/qq735/gatecar-simulator) 开发源码放入 work/deps/gatecar-simulator-1.4.5，GATECAR_SOURCE 指向该目录。在仓库根目录运行 `python -m pytest tests -q` 和 `python tests/verify_in_app.py`。
- EXE 实测另需授权的干净 GateCar.exe 及其配套文件置于 work/host。将 SW 工程解压到 work/release/SWC，确认该层含两份 NeedleMini_*.step。原生导入测试需要先按 cadC/ImportAudit.cs 建立仅含测试车的 import_* 夹具。不要将个人资料放进测试目录。测试会主动结束其创建的验证进程。单测例为 `python -X utf8 -B work/tests/offline.py --zip work/plugin/thread-the-needle-local.zip`。完整长测为 `python -X utf8 -B work/tests/endurance.py --zip work/plugin/thread-the-needle-local.zip --seconds 1800 --warmup 120`。主程序不随工程提供。
- 不更换整车时无需执行 cadC 生成脚本。需要重做几何时，使用独立 SW 会话，先检查各脚本的路径、驱动盘符和输入。CAD 生成中间件未打包全部截图、私人目录或第三方门体。参考门几何依据见验收记录中的 gate-dims.json。门的上游开源资料可另行获得。
- 运行通过标志仅表明对应工况达到阈值。许可范围、实车硬件及比赛资格请按交付验收记录单独签收。

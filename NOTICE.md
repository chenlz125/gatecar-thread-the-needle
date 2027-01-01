# 来源、权利与适用范围

3.7.0 包含 Windows x64 物理运行程序、工程代码和可选的重建工具。上游引擎与依赖各自适用其许可。

## 工程

Keil 5 导入器、仿真适配层和随包示例由本工程实现。包内不含 Keil 工具、厂商固件或用户工程。型号、文件格式和接口名称只用于说明适配范围。

Copyright (c) 2026 GateCar Simulator contributors

- 源自 [chenlz125/gatecar-thread-the-needle](https://github.com/chenlz125/gatecar-thread-the-needle) 2.1.0，本版自有代码采用 [GPL-3.0-only](LICENSE)。接口基线取 [qq735/gatecar-simulator](https://github.com/qq735/gatecar-simulator) 1.4.5，参考 [插件索引](https://github.com/chenlz125/gatecar-plugin-index)。不分发 GateCar 本体。
- [Godot Engine 4.6.3 .NET](https://godotengine.org/download/archive/4.6.3-stable/) 使用官方 Windows 导出模板，物理解算使用其中的 Jolt Physics。见 [Godot 许可](https://godotengine.org/license/)、[引擎许可全文](notices/GODOT-LICENSE.txt)与[引擎及第三方组件的版权和许可](notices/GODOT-COPYRIGHT.txt)。引擎编辑器不随插件分发。
- 随程序部署 .NET 8 Windows x64 运行时。见 [.NET 许可](notices/DOTNET-LICENSE.txt)与[第三方声明](notices/DOTNET-THIRD-PARTY-NOTICES.txt)。SDK 只在重新构建时使用。
- 三维界面采用 Three.js 及加载器，见 studio/vendor/LICENSE_three.txt。Python 3.14.11 嵌入版见 runtime/python/LICENSE.txt。编译环境选自 [LLVM-MinGW 20261202 UCRT x86_64](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261202)，LLVM 23.1.7、libc++、MinGW-w64 等许可与文件清单在 notices/llvm-mingw-*。不转授第三方商标或作者权利。
- STEP 导入采用 [occt-import-js 0.0.23](https://github.com/kovacsv/occt-import-js) 与 [Open CASCADE](https://github.com/Open-Cascade-SAS/OCCT)。原发行 JS、WASM 在 studio/vendor/step，独立加载，未修改库。见 notices 下的两份 license 与 OCCT_LGPL_EXCEPTION。允许在对应许可范围内修改、替换库及调试有关修改。[STEP 对应源码归档](https://github.com/chenlz125/gatecar-thread-the-needle/releases/download/v2.2.0/STEP-Sources.zip) 单独提供，本版 STEP 组件与该归档对应的版本一致。上游为 [occt-import-js c2148e54](https://github.com/kovacsv/occt-import-js/archive/c2148e54b456b571238d35cac037d304053d64b2.zip) 与 [OCCT d2abb6d8](https://github.com/Open-Cascade-SAS/OCCT/archive/d2abb6d844231cb8f29be6894440874a4700e4a5.zip)。可从上游源码构建后替换同名文件，重新运行 tools/package.py，再安装生成包。
- SW 文件为本项目自主构建的训练样车。SOLIDWORKS 及其许可不随包提供。直接导入调用已安装的 SW。参考[逐飞公开电磁门项目](https://gitee.com/seekfree/Electromagnetic_Door_Project)尺寸，用解析体独立实现门框、地脚和坡面，未附带该项目的模型、固件或贴图。

## 赛题依据

- [比赛任务细则](https://blog.csdn.net/zhuoqingjoking97298/article/details/171078834) 和[组别答疑](https://blog.csdn.net/zhuoqingjoking97298/article/details/171080730)用于核对传感器、机械转向与判罚。第 15 问涉及超声波，第 18 问涉及线阵与模拟摄像，第 23、30 问涉及转向及结构。
- [通用硬件与限定配件](https://blog.csdn.net/zhuoqingjoking97298/article/details/171411637)列出编码器，但没有据此推定该组明确允许所有型号。训练预设提供，竞赛预设暂关。另参看 [ST 支持说明](https://blog.csdn.net/zhuoqingjoking97298/article/details/171435581)。
- 电磁参考 [门体说明](https://www.eet-china.com/mp/a540577.html) 和[信号处理说明](https://www.eet-china.com/mp/a545407.html)。150 kHz 是载波。激励安匝数、材料、照明与噪声为可调假设。
- 本地资料站仅作历史参考。原文与媒体权利归作者，未复制文章、媒体或配套程序。30 MHz 上限由本项目指定。赛前仍需对照最终版规则、配件限制与实物验车。

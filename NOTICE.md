# 来源、权利与适用范围

公开版包含可在本机生成播放器的工程源码和构建脚本。Unity 编辑器和预编译播放器均不在公开包内。

## 工程

- 源自 [chenlz125/gatecar-thread-the-needle](https://github.com/chenlz125/gatecar-thread-the-needle) 2.1.0，原 MIT 声明见 LICENSE，新增自有插件代码沿用 MIT。接口基线取 [qq735/gatecar-simulator](https://github.com/qq735/gatecar-simulator) 1.4.5，参考 [插件索引](https://github.com/chenlz125/gatecar-plugin-index)。不分发 GateCar 本体。
- 使用者按 [本机构建说明](LOCAL-SETUP.md) 在自己的 Windows x64 环境配置 [Unity 6000.3.30f1](https://unity.com/releases/editor/whats-new/6000.3.30f1) 和 Windows Mono。编辑器和本机生成的播放器适用 [Unity 独立条款](https://unity.com/legal/editor-terms-of-service/software)。请将本机构建留在本机。
- 三维界面采用 Three.js 及加载器，见 studio/vendor/LICENSE_three.txt。Python 3.14.11 嵌入版见 runtime/python/LICENSE.txt。编译环境选自 [LLVM-MinGW 20261202 UCRT x86_64](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261202)，LLVM 23.1.7、libc++、MinGW-w64 等许可与文件清单在 notices/llvm-mingw-*。不转授第三方商标或作者权利。
- STEP 导入采用 [occt-import-js 0.0.23](https://github.com/kovacsv/occt-import-js) 与 [Open CASCADE](https://github.com/Open-Cascade-SAS/OCCT)。原发行 JS、WASM 在 studio/vendor/step，独立加载，未修改库。见 notices 下的两份 license 与 OCCT_LGPL_EXCEPTION。允许在对应许可范围内修改、替换库及调试有关修改。[STEP 对应源码归档](https://github.com/chenlz125/gatecar-thread-the-needle/releases/download/v2.2.0/STEP-Sources.zip) 单独提供，也可从 [工程说明](https://github.com/chenlz125/gatecar-thread-the-needle/blob/v2.2.0/engineering/README.md) 的上游固定版本链接获取，版本分别为 c2148e54 和 d2abb6d8。可从上游源码构建后替换同名文件，重新运行 tools/package.py，再安装生成包。
- SW 文件为本项目自主构建的训练样车。SOLIDWORKS 及其许可不随包提供。直接导入调用已安装的 SW。参考[逐飞公开电磁门项目](https://gitee.com/seekfree/Electromagnetic_Door_Project)尺寸，用解析体独立实现门框、地脚和坡面，未附带该项目的模型、固件或贴图。

## 赛题依据

- [比赛任务细则](https://blog.csdn.net/zhuoqingjoking97298/article/details/171078834) 和[组别答疑](https://blog.csdn.net/zhuoqingjoking97298/article/details/171080730)用于核对传感器、机械转向与判罚。第 15 问涉及超声波，第 18 问涉及线阵与模拟摄像，第 23、30 问涉及转向及结构。
- [通用硬件与限定配件](https://blog.csdn.net/zhuoqingjoking97298/article/details/171411637)列出编码器，但没有据此推定该组明确允许所有型号。训练预设提供，竞赛预设暂关。另参看 [ST 支持说明](https://blog.csdn.net/zhuoqingjoking97298/article/details/171435581)。
- 电磁参考 [门体说明](https://www.eet-china.com/mp/a540577.html) 和[信号处理说明](https://www.eet-china.com/mp/a545407.html)。150 kHz 是载波。激励安匝数、材料、照明与噪声为可调假设。
- 本地资料站仅作历史参考。原文与媒体权利归作者，未复制文章、媒体或配套程序。30 MHz 上限由本项目指定。赛前仍需对照最终版规则、配件限制与实物验车。

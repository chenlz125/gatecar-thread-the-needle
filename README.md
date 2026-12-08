# 穿针引线仿真插件

用于 GateCar Simulator 的独立场景插件，提供三门训练场和可离线使用的地图编辑器。

[下载插件 ZIP](https://github.com/chenlz125/gatecar-thread-the-needle/archive/refs/heads/main.zip) · [GateCar Simulator 本体](https://github.com/qq735/gatecar-simulator) · [本体正式版下载](https://github.com/qq735/gatecar-simulator/releases/latest)

## 当前兼容情况

**GateCar v1.2.1 统一 APP 可以安装和保存场景包，但尚不支持载入本插件的自定义场地进行仿真。** 本插件声明为 `gatecar.scenario.v1`，包含 `map`；当前统一适配器仅支持载入白道 track 场地，不能把本插件直接当作白道赛道使用。

| 使用方式 | 当前情况 |
| --- | --- |
| 浏览器打开 `map-editor.html` | 可独立编辑、导入与导出场地，无需启动本体 |
| v1.2.1 插件市场 | 支持安装和保存场景包；安装成功不代表场地已可运行 |
| v1.2.1 载入场地、按门序规划与仿真 | 当前统一适配器不支持，需本体接入对应场地引擎 |
| 旧版场景仿真接口 | 仅适用于实现了自定义 map、路线规划及插件编辑器接口的本体版本，需按实际版本验证 |

兼容范围以本体的 [统一 APP 与模块接入说明](https://github.com/qq735/gatecar-simulator/blob/main/docs/UNIFIED_APP.md) 为准。

本插件单独下载和安装，未内置于 GateCar v1.2.1 源码发布包。

## 场地内容

默认场地为 **4 m × 3.65 m**，包括起点、三扇电磁门、栅格地、矮丘和两个白色圆柱。白色圆柱的直径和高度均为 20 cm，门序为 `gate-1 → gate-2 → gate-3`。

仓库文件：

| 文件 | 用途 |
| --- | --- |
| [gatecar-plugin.json](gatecar-plugin.json) | 场景声明、物件参数和门序 |
| [map-editor.html](map-editor.html) | 浏览器场地编辑器 |
| [NOTICE.md](NOTICE.md) | 来源说明 |
| [LICENSE](LICENSE) | 许可证 |

场地数据用于描述训练环境，地形、碰撞和运行效果取决于本体对应场地引擎的实现。

## 离线编辑场地

1. 下载本仓库 ZIP 并解压。
2. 双击 `map-editor.html`，用浏览器打开。
3. 拖拽摆放物件，调整朝向、物件参数和门序；“新手防错”默认开启，导出前会检查摆放。
4. 点击“导出插件清单”，保存新的 `gatecar-plugin.json`。

编辑器可重新打开已导出的插件清单，也可读入旧版地图 JSON。绿色线是初始样例路线；编辑后的仿真路线需要由支持该场景的本体重新规划，不能把编辑器显示的路线当作已验证的运行结果。

## 在当前本体中安装

### 启动本体

- **Windows 桌面版**：下载并双击 `GateCar.exe`，无需另装 Python；窗口依赖 WebView2 Runtime。
- **源码版**：安装 Python 和本体依赖后，在本体目录执行 `python start.py`。
- v1.2.1 已移除 `Start.cmd` 和 `Start-threewheel.cmd`。具体启动步骤见 [本体 README](https://github.com/qq735/gatecar-simulator#readme)。

### 从 GitHub 安装

1. 启动本体并打开“插件市场”。
2. 在“GitHub 插件仓库链接”中填入：

   ```text
   https://github.com/chenlz125/gatecar-thread-the-needle
   ```

3. 点击“检查安装包”，查看检查结果后确认安装。

也可使用插件市场中的本地 ZIP 或本机路径入口安装解压目录。安装操作会复制检查过的内容，不会修改你的插件源目录。

**当前版本到此只能完成场景包安装和保存。** 如载入时提示需要相应场地引擎，这是本体的兼容范围限制；配置 AI API 不能补齐缺失的仿真引擎。

## 支持旧版场景引擎时的操作

以下步骤仅供已实现本插件所需接口的本体版本参考，不适用于 v1.2.1 统一 APP 的当前场地适配器：

1. 安装插件后，在“场景插件”中刷新列表。
2. 选择“穿针引线仿真插件”，点击“载入插件场地”。
3. 本体按场地门序规划路线，再开始仿真。
4. 如本体支持随插件安装的地图编辑器，可点击“编辑场地”，修改后“应用到仿真”；当前会话的修改可通过“导出插件清单”保存。

不同本体版本的按钮、接口和端口可能不同，以对应版本说明为准。

## 保存与共享自己的场地

默认插件 ID 为 `thread-the-needle`。需要保留多个场地版本时，为各清单设置不同的 ID；ID 为 3–48 位小写字母、数字或短横线，并以字母开头。

可以将导出的清单与编辑器一起放到自己的插件目录或仓库，再通过本体的插件市场检查和安装。更新前先导出需要保留的场地；若本体提示 ID 冲突，按该版本的更新或移除流程处理。

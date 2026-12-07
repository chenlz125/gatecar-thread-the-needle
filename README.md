# 穿针引线仿真插件

**本插件必须配合 [GateCar Simulator 本体](https://github.com/qq735/gatecar-simulator)使用。** 启动插件前请先运行本体，并保持本体在线。本体关闭后，插件会自动退出。

## Windows 使用方法

1. 分别下载并解压 [GateCar Simulator 本体](https://github.com/qq735/gatecar-simulator) 和本插件。将本插件解压后的文件夹放进本体的 `plugins` 目录，并重命名为 `thread-the-needle`。没有 `plugins` 目录时先创建它。安装后应能找到 `本体目录/plugins/thread-the-needle/Start-Plugin.cmd`。
2. 按[本体中文教程](https://github.com/qq735/gatecar-simulator/blob/main/docs/%E4%B8%AD%E6%96%87%E4%BD%BF%E7%94%A8%E6%95%99%E7%A8%8B.md)准备 Python 和依赖。在仓库根目录双击 `Start.cmd`，等待浏览器打开本体页面。
3. 双击 `plugins/thread-the-needle/Start-Plugin.cmd`。插件会在另一个本地地址打开，默认是 `http://127.0.0.1:8880`。以控制台显示的实际地址为准。
4. 在插件里点 **打开场地编辑器**。可拖动电磁门、栅格地、矮丘和白色圆柱。新手防错默认开启，违规摆放会提示距离并退回原位。
5. 在右侧调整预览门序，再点 **规划路线**。看过绿色路线后点 **导入仿真器**，回到插件页面点 **演示规划路线**。
6. 点 **导出 JSON** 可保存地图。下次可在编辑器打开该文件，也可从插件仿真页面的 **导入地图 JSON** 载入。

插件保持本体启动入口和页面独立，生成的构建文件、仿真数据和导入的控制器放在自己的 `runtime` 下。默认复用本体的 Python 环境。若启动时提示找不到本体，请先等待本体页面加载完成，再试一次。

样例包含三扇电磁门，白色圆柱统一为直径、高度各 20 cm。抓地、打滑、矮丘和碰撞为训练用近似模型。自动规划在给定门序下搜索前进路线。

## 开发验证

在仓库根目录运行：

```powershell
.\.venv\Scripts\python.exe plugins/thread-the-needle/start_plugin.py --test
```

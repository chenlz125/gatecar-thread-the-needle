# 穿针引线仿真插件

本插件依赖 [GateCar Simulator 本体](https://github.com/qq735/gatecar-simulator)。请使用支持「插件市场」「场景插件」及 `gatecar.scenario.v1` 的本体版本。只需启动本体。

## 从 GitHub 安装

1. 双击本体的 `Start.cmd`，等仿真台打开。
2. 打开「插件市场」→「接入 AI API」，填入本仓库地址 `https://github.com/chenlz125/gatecar-thread-the-needle`，点击「用 AI 检查适配」，再点击「添加到本体」。没有配置 DeepSeek 时，本体仍会检查插件格式。
3. 回到仿真台，展开「场景插件」，点击「刷新列表」，选择「穿针引线仿真插件」，点击「载入插件场地」。
4. 本体按场地的门序规划路线。点击「开始仿真」运行。

示例有三扇电磁门、栅格地、矮丘和白色圆柱。白色圆柱的直径和高度均为 20 cm。地形和碰撞效果由本体模拟。

## 在本体中直接编辑

本体须支持 `map.tool:` 插件扩展接口。先安装上面的地图插件，再下载本仓库的 `thread-the-needle-editor.zip`。在 ZIP 所在目录运行以下 PowerShell 命令，端口以本体启动窗口为准。

```powershell
$zip = (Resolve-Path '.\thread-the-needle-editor.zip').Path
$body = @{
    format = 'gatecar.plugin.v1'
    archive_base64 = [Convert]::ToBase64String([IO.File]::ReadAllBytes($zip))
} | ConvertTo-Json -Compress
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8942/api/plugins/v1/import' `
  -ContentType 'application/json' -Body $body
```

回到「场景插件」刷新列表，在「穿针引线场地编辑器」一行点「启用」。载入地图后，点击「编辑场地」。拖动完成后点「应用到仿真」，本体会按修改后的场地重新规划。修改只应用于当前仿真会话。需要保存时，用编辑器的「导出插件清单」。停用编辑器后，入口随之移除。


## 编辑自己的场地

解压仓库 ZIP，双击 `map-editor.html`。可拖拽摆放物件、调整朝向和门序。新手防错默认开启，导出前会检查摆放。编辑器可重新打开已导出的插件清单，也可读入旧版地图 JSON。编辑器中的绿色线是初始样例路线，编辑后由本体重新规划。

点击「导出插件清单」，获得新的 `gatecar-plugin.json`。可将它提交到自己的公开插件仓库，再按上述流程添加。也可以直接提交给本地本体，端口以本体启动窗口为准。

```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8942/api/plugins/v1/import' `
  -ContentType 'application/json' -InFile '.\gatecar-plugin.json'
```

默认插件 ID 为 `thread-the-needle`。更新场地前，先在「场景插件」移除旧条目。需同时保存多个版本时，可为各清单设置不同的 ID。ID 为 3–48 位小写字母、数字或短横线，并以字母开头。

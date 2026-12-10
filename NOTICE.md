# 来源与范围

本包提供穿针引线开放训练场和 APP 内地图编辑器。仿真、车型、物理与场地转换使用 qq735/gatecar-simulator 1.4.4 的公开服务：https://github.com/qq735/gatecar-simulator 。

规则与尺寸参考卓晴的任务细则和答疑（核对日期 2026-12-10）：
https://blog.csdn.net/zhuoqingjoking97298/article/details/171078834
https://blog.csdn.net/zhuoqingjoking97298/article/details/171080730
只依据公开事实重新实现；未复制文章媒体或程序。原文遵循原作者声明的 CC BY-SA 4.0，插件实现沿用本仓库 MIT。

插件使用 V2 UI 贡献和宿主 HTTP 路由，不打开外部浏览器，不创建独立监听服务器。前端窗口、事件监听和请求随 UI 贡献销毁，后端路由随插件停用撤销。

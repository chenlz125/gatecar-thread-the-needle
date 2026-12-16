# Needle SDK 1.0

Windows x64 完整包内置 Godot、Python 和 C/C++ 编译器。在「场地工作室 → 物理试跑」选择自带示例，或导入自己信任的单个 .py、.c、.cpp。源码可执行本机操作。Python 使用标准库和包内解释器，函数签名见 guide.py。C11 与 C++17 引用 needle.h，实现 needle_step。输入缓冲仅本步有效。标准输入输出由协议占用，请勿用 print 或 printf 记录调试信息。

## 控制循环

每步 5 ms。Python 收到 frame 和独立 state，返回速度 m/s、内轮目标转角 °、风机 0 至 1。正转角左转。C/C++ 见 NeedleDrive。仅按 ID 取设备，勿依赖列表顺序。未交付、掉线或冻结时检查 valid、fresh、age_ms、status 与 seq。sample_s 和 delivery_s 均为仿真秒。控制器收不到门号、模式真值、车身位置或未来信息。

|kind|默认 ID 或功能|读数|
|---|---|---|
|mag|coilL、coilR 等|data 首项为 ADC。开启同步检波时 aux 前 8 项为载频、采样频率、起点、直流、I、Q、相位与饱和标志，其后为原始 64 点|
|camera|eye|image 为逐行灰度字节。CCD 为 1500×1，实验线阵为 128×1。PAL 为 320×240，tiny 为 80×60，rgb 是测试图，wave 为采样波形|
|photo|反射阵列|ADC、滞回逻辑量、环境基线|
|tof|tof|data 按行存 mm，quality 按区标记。开启双回波时第二平面紧随第一平面，空值不可当作零距离|
|imu|imu|陀螺 °/s 三轴，随后加速度 g 三轴。九轴追加磁场 µT。仅加速度配置以 aux 首项 2 标识|
|sonar|双路错时|毫米与往返微秒，aux 记录触发和结束时刻|
|encoder|rearL、rearR|累计脉冲、增量、方向和 rad/s，aux 给出解码模式与 A/B 电平。旧接口只在 fresh 时累计增量|

测距质量序号 0 至 7 依次为有效、无回波、盲区、超量程、混合、超时、斜面、干扰。兼容视图按旧接口翻转陀螺 Z 轴符号，线阵不伪造面阵帧。原始导出可用 `python unpack.py 传感器.zip 新目录 --images` 解析，可加 `--id eye`。该脚本用于二次分析，插件试跑无需另外配置 Python。

## 标定与验证

1. 将车模、相机倾角、吸口、固件、电源和测量条件定版，导出原配置。根据 templates 下相机名选择 CSV。文件名含 synthetic 或 demo 的数据只能自检。
2. 参见[实车标定与倾倒验收](实车标定.md)。台架表逐行填称重、轮周、舵机中位、左/右定圆、舵机和风机时间常数、滑行、抓地、负压和推柱。以 bench 表头为准，单位由列名给出。导入后先审查估算差异，再应用。空缺参数保留原值。
3. 传感器表按 blank.csv 填写。source 为 real 或 synthetic，split 为 fit 或 verify，config 对应当前相机。每轮使用唯一 session，按时间递增，拟合与独立验证分开。保留原始文件、哈希、仪器分辨率及无效样本。用独立日志验证时附上工况、参考值、观测值和延迟。
4. 「调校」预览拟合，导出报告并复测。失败时回滚。按各自 conditions.csv 检查覆盖，不能把同轮自检算成实测验收。
5. 图像采集时钟、测量不确定度与缓存要求详见《采集预算》。capture.csv 用于上电、持续与恢复三阶段。没有实测文件时保留待验证。

# B02 软件复验

**硬件仍为 UNKNOWN。** 本页中的测试使用合成输入，不能用来证明空中中继、距离、时延、供电或失效保护。操作前先确认程序名称。run-relay.cmd 为纯软件实验台，build-bridge.ps1 才是母机固件构建入口，build.ps1 编译旧版只读监视器。

## 本轮审查结论

| 发现 | 修订与证据 |
|---|---|
| v1.3.0 公开源码只有回环和观测，板间桥在本地 B01 | 公开桥固件、两端 Python 程序、配置、接线、BOM 和测试。原有展台继续使用独立端口 |
| B01 的单线回口只测忙闲，无法把子机传感器帧交回第一跳 | GPIO16 读取缓冲后的模块返回字节，GPIO15 输出三类白名单帧。逐字节比对 26 字节回读，超时、回读错误和首帧油门异常均锁止 |
| 仅有本地发送计数不能证明目标端能解析 | 运行实际 sketch 的 setup 和 loop，取 UART 输出交给独立读取器和上游 ExpressLRS RXhandleUARTin。验证进入队列的调用，不执行射频队列 |
| 旧版板间程序启动时串口故障会连带停止视频 | 串口故障锁止单一输出，视频独立。另测错误来源、坏包、异常机号、超时和先后恢复 |

## 复跑

Windows x64、Python 3.12 和 VS 2022 C++ Build Tools 环境可运行 `run-check.cmd`。首次需要网络或匹配的 wheels 目录。程序不打开任何实物串口。找不到 C++ 工具链时原生项目为 UNKNOWN，退出码 2。上游交叉校验及实际 ESP32-S3 编译另行执行。

在源码根目录的独立 Python 环境内，也可以按步骤运行。

```sh
python -m pip install -r requirements.txt -r requirements-openhd.txt
python -m unittest -v tests.test_bridge elrs_demo.test_exhibit tests.test_forwarding tests.test_openhd tests.test_relay tests.test_hop
python -m tests.check_b02
python -m tests.check_relay
```

- 41 个 Python 用例包含 9 个 B02 测试。用例覆盖监视模式无输出、错误网口、SYSID、SSRC、CRC、串口异常、混合消息、被动旁听过期等。
- [双进程测试](../tests/check_b02.py) 启动两个生产适配器的 run_node 循环。仅测试夹具替换专线地址和串口。70 个真实本机 UDP 视频包按字节比较，重组并解码 10 帧 320 × 180 色卡。pySerial loop:// 检查 3 帧 MAVLink，包含断流后的恢复心跳。不会运行 OpenHD 操作系统镜像。
- [原展台复验](../tests/check_relay.py) 另测三台虚拟子机共 570 个包，不能与两端硬件程序的结果合并计算。

在 VS x64 开发者命令提示符，或安装了 C++17 编译器的 Linux 环境运行可选的上游比对。

```sh
python -m tests.check_elrs --fetch
```

该命令从 [ExpressLRS 固定提交](https://github.com/ExpressLRS/ExpressLRS/tree/ee188b4efb9a707f682e8b2d966cd670de92ab50) 获取 telemetry.cpp、crc.cpp、crc.h 并核对文件摘要。离线可将三个文件放在一个目录，用 `--local 路径` 替代 `--fetch`。不要使用 Python 优化模式关闭测试断言。

- [固件夹具](../tests/sketch.cpp) 使用 UART 与 GPIO 替身，调用真实固件入口，采集电池、升降率、姿态的完整输出字节。
- [交叉校验](../tests/check_elrs.py) 编译上游的原始 UART 解析函数及 CRC 算法，邻接的队列和设备检测函数用计数替身。三帧有效，分别翻转 CRC 位后的三帧都应拒绝。这个结果不代表接收机已在无线频段投递，也不证明手台已经发现传感器。

## 重新构建

```powershell
.\tests\bridge.cmd
.\build-bridge.ps1
```

B02 原生测试共 8 组，输出位于 build/bridge-tests。编译使用 Arduino CLI 1.6.0 与 ESP32-S3 8 MB，USB CDC on boot 关闭。开发环境实际核心为 3.3.12-cn，程序 305854 字节，全局变量 22440 字节。公开版 ESP32 3.3.12 核心与该环境的二进制一致性 UNKNOWN。编译产物保存在 build/mother-bridge，烧录前请阅读 [接线与使用约束](../hardware/B02/README.md)。

## 实物判定

以 [18 项验收表](../hardware/B02/验收记录.csv) 逐项记录原始波形、设备编号、固件和现场日志。重点区分发射模块总线回读、母机接收机输入、地面手台实际收妥。OpenHD 也需分别保留两套 Air/Ground 的最终画面标记和正确机号的遥测证据。

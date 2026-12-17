# 天枢只读链路监视器 1.0.0

ESP32-S3 实验固件、USB 采集桥和可单独启动的 ExpressLRS 软件展台。支持 ELRS 2.4 GHz 接收端的 CRSF 串行状态观测。实机侧只读，软件模拟与硬件采集独立运行。固件没有遥控发射、自动驾驶或视频转发路径。

## 能验证什么

| 入口 | 数据来源 | 如何判断结果 |
| --- | --- | --- |
| 中继演示台 | 本机虚拟收发端与中继进程 | 先发现设备，再绑定。两端 UID 一致、有回读序号、画面序号递增。暂停后画面清空，恢复后继续递增 |
| monitor.pyz | 无参数使用合成样本 | 样本标记 synthetic。S02 为 −78 dBm、8% 丢包、125 ms 往返。S03 只给出 −71 dBm，其余两项缺测 |
| ESP32-S3 固件与采集桥 | 实验串口输入 | 状态帧通过校验后读出接收信号强度、链路质量与信噪比，USB 每 250 ms 报告一次。没有独立回显时不生成往返时间 |

模拟数据不代表无线实测。接收信号强度 RSSI 以 dBm 表示，链路质量 LQ 以百分比表示，信噪比 SNR 以 dB 表示。LQ 不能替代端到端丢包率。此仓库不包含赛事组合版 EXE、真实设备配置或飞控指令。

## 离线演示和测试

安装 Python 3.12 x64 后，双击 run-demo.cmd 即可打开演示页面。启动器依次查找 py -3.12 和 PATH 中的 python，也可设置 TS_PYTHON 指向 3.12 解释器。运行 run-demo.cmd --test 可独立检查软件。若有地面站离线包，可把其中的 wheels 目录放到此文件旁，启动器优先离线安装。没有 wheels 时可按下文命令联网安装。

Windows x64，Python 3.12。以下命令在源码根目录执行。首次安装依赖需有网络或准备相应 wheel。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v tests.test_bridge elrs_demo.test_exhibit
.\.venv\Scripts\python.exe ground-station/build.py
.\.venv\Scripts\python.exe build/monitor.pyz
.\.venv\Scripts\python.exe -m elrs_demo --open
```

展台地址 http://127.0.0.1:8767/binding 。点击发现设备、选择 S01、绑定，再发送上行检测脉冲。比较两端 UID，观察回传画面与计数，暂停和恢复后解绑，可轮流选择 S02 和 S03。每次只绑定一个虚拟端点。所有演示进程仅在本机通信，画面由 OpenCV 生成，模拟器的 UID 算法仅用于展示。

无参数运行 monitor.pyz 只在临时目录生成一次样本并打印。现场配置走独立入口。

```powershell
.\.venv\Scripts\python.exe build/monitor.pyz --config configs/monitor.example.json --once
```

空端口表用于无设备检查。连续监视使用核对过的配置文件并去掉 --once。采集桥依赖 pyserial 3.5。生成的 links.local.json 兼容天枢地面站 2.1。随包提供独立展台，地面站 2.1 与赛事组合程序由对应项目提供。

## 编译实验固件

已验证本地 Arduino CLI 1.6.0、Espressif Arduino 3.3.12-cn、ESP32-S3 8 MB Flash、USB CDC on boot 关闭。公开核心 3.3.12 可按下列命令准备，公开版与本机镜像的字节级一致性 UNKNOWN。已有同版工具链可直接执行 build.ps1。

```powershell
arduino-cli core update-index --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core install esp32:esp32@3.3.12 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
.\build.ps1
.\tests\native.cmd
```

build.ps1 可传 -Cli 和 -Out，使用新临时构建目录，输出应用、分区、引导和合并镜像。native.cmd 需要 VS 2022 C++ Build Tools；其他平台可用 C++17 编译并运行 tests/decoder.cpp。编译与软件复验均可脱离实物进行。

[台架 BOM 与接线](hardware/README.md) · [协议及缺测行为](protocols/README.md) · [联调、版本与回退](docs/bench.md) · [许可及组件](THIRD_PARTY.md)

[GitHub 源码与版本](https://github.com/GEZI-feather/TianShu-Monitor) · [GPL-3.0-only](LICENSE)

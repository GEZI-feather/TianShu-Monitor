![凌渊计划 · 由 FreeCAD 原生模型渲染的 D01 中继器](docs/images/cover.png)

# 凌渊计划，一种子母机空中信号中继系统

**[母机固件与接线](hardware/B02/README.md)　·　[复验方法](docs/verification-b02.md)　·　[模拟实验台](docs/relay.md)　·　[OpenHD 接入](docs/openhd.md)　·　[下载源码](https://github.com/GEZI-feather/TianShu-Monitor/archive/refs/tags/v1.4.0.zip)　·　[操作指南](docs/guide.md)　·　[中继协议](protocols/README.md)　·　[模型下载](hardware/D01/README.md)　·　[硬件接入](hardware/README.md)　·　[更新记录](CHANGELOG.md)**

> [!IMPORTANT]
> **此系统正处于前期开发试验阶段。大部分功能仍处于待测状态。**  
> 当前可在电脑上演示虚拟绑定、检测信号上行、遥测与图像经母机进程回传。真实 ELRS 2.4 GHz 空口绑定、遥控转发、无线图传、空中两跳性能均待测。请勿将展台用作飞行控制设备。

凌渊计划研究地面站如何通过一架母机，接收三架子机各自的链路状态和画面。虚拟绑定展台使用三个本机进程复现通信过程。你可以轮流选中 **S01、S02、S03**，观察脉冲是否到达指定子机、图像是否来自当前会话，以及某条通道中断时另一条能否继续工作。

## B02　母机硬件接口　·　v1.4.0

**[接线图 PDF](hardware/B02/台架接线图.pdf)　·　[物料表](hardware/B02/BOM.csv)　·　[固件构建](build-bridge.ps1)　·　[实物验收表](hardware/B02/验收记录.csv)**

B02 面向单架子机、无动力台架。母机分别接入两对 ELRS 收发端和两套 OpenHD 链路。代码包含硬件输出，必须先核对电平、实体使能与回读线路。B01 原接线不能直接使用。

| 数据流 | 实现 | 当前证据 |
|---|---|---|
| 地面 → 母机 → 子机 | [ESP32-S3 固件](firmware/mother_bridge/mother_bridge.ino) 校验 CRSF 0x16，受控送入第二跳发射模块，独立检查总线回读 | 固件已编译，串口与引脚使用主机测试替身 |
| 子机 → 母机 → 手台 | [回传解析](firmware/mother_bridge/bridge.h) 筛选电池、升降率和姿态，发给第一跳接收机 | 三类帧通过上游 ExpressLRS 串口入口，损坏样本被拒收 |
| 子机 → 母机 → 地面站 | [OpenHD 两端程序](openhd_hop.py) 通过独立网线传 H.264/RTP，通过单向串口传 MAVLink | 两进程 UDP 回环、虚拟串口及视频解码通过 |

软件验证范围止于串口解析和视频解码。尚无真正装机、地面手台收妥、抗干扰能力或飞行可靠性证据。请按 [台架手册](hardware/B02/README.md) 分项验收。原只读监视器和下方纯软件展台仍可独立运行。

## 两跳中继实验台　·　软件模拟

**双击 `run-relay.cmd`**，选择 S01、S02 或 S03。观察每一包如何从源端经过母机到达接收端。暂停某一通道，检查其他三条路径是否继续工作。Windows x64 需 Python 3.12，首次启动联网安装依赖或使用本地 wheels。

![两跳实验台，合成输入的实际浏览器截图](docs/images/relay.png)

- **地面 → 母机 → 子机**　按 CRSF 0x16 转发 16 个通道的二进制帧，在子机监视端解包回读。
- **子机 → 母机 → 地面**　回传 CRSF 链路统计、OpenHD 格式的 MAVLink 遥测和 H.264/RTP 视频。飞控数传按 SYSID 检查，视频独立锁定 SSRC。
- **实机边界**　两个跳段均使用本机 UDP。支持采样文件和只读串口输入，不向发射模块、飞控或其他实物写入控制数据。射频中继与空中两跳仍需硬件验证。

[配置与协议](docs/relay.md) · [两跳复验](tests/check_relay.py) · [异常测试](tests/test_relay.py) · [配置样例](configs/relay.example.json)

## OpenHD 地面接入

**只看演示**　在安装 Python 3.12 x64 的 Windows 上双击 `run-openhd.cmd`。首次安装依赖需联网或自备 wheels。浏览器每 24 秒循环一次，先断开 S01 图传，再断开 GM 心跳。观察另一条通道继续计数，以及恢复后接收端是否重新收包。

**接收已有下行**　使用 [独立配置](configs/openhd.example.json) 连接同机 OpenHD Ground。视频通过 H.264/RTP 逐包转发给本机播放器。遥测只转发通过来源检查的六类 MAVLink 帧。ELRS 2.4 GHz 强度由可选 USB 采集文件单独提供。程序不向飞控回发指令。

![OpenHD 地面接入的浏览器实测截图，输入为两路合成样本](docs/images/openhd.png)

[配置、播放与失流判据](docs/openhd.md) · [分路和异常测试](tests/test_openhd.py) · [接收端解码复验](tests/check_h264.py)

## 第一次运行虚拟绑定展台

在 Windows x64 上安装 Python 3.12 x64，解压源码，双击 **`run-demo.cmd`**。首次启动会创建独立环境并安装依赖。浏览器打开 [本机中继实验台](http://127.0.0.1:8767/binding)，无需接收机、摄像头或开发板。

1. **发现并绑定**　按「发现设备」，选择 S01，点击「绑定所选子机」。比较独立读回的 TX UID 与 RX UID。
2. **检查转发**　发送检测脉冲，核对回读编号与本机往返时间。画面上的编号会随新帧递增。
3. **模拟中断**　单独关闭图传，检查遥测计数是否继续增长。恢复图传后，再关闭遥测做反向验证。
4. **切换子机**　解绑后选择 S02 或 S03。新会话从头计数，旧图像和回读记录清空。

![实际浏览器截图，使用虚拟收发端与 OpenCV 测试卡](docs/images/console.png)

*截图来自本机软件演示。UID 为临时模拟值，画面为合成测试卡。上、下行质量与接收强度由 ExpressLRS Lua 模拟器提供。*

## 一次传输经过哪里

```mermaid
flowchart LR
    G["地面站 · 浏览器与服务"] -->|检测编号| M["M01 · 母机中继进程"]
    M -->|已绑定的端点| R["子机进程 · 三选一"]
    R -->|编号回读 · 遥测 · JPEG| M
    M -->|核对会话、序号和校验值| G
    R --- S["S01 · S02 · S03"]
```

| 数据 | v1.4.0 的行为 | 可观察的结果 |
|---|---|---|
| 检测脉冲 | 按当前绑定对象发送随机编号，原路回读 | 机号、编号、本机进程往返毫秒数 |
| 图像 | 转发测试卡或本地 MP4 / AVI 的抽样帧 | 帧号、CRC32、累计有效帧数和 JPEG 字节数 |
| 遥测 | 与图传独立启停 | 上下行质量、接收强度、信噪比、最近 40 组上行质量 |
| 只读观测 | 可选读取采集桥的 ts-usb 文件 | 独立显示 GM 与三条子机链路，缺失或过期显示空值 |
| 异常输入 | 拒绝错机号、旧会话与重复序号，丢弃校验失败的图像 | 拒收计数增加，不复用旧画面 |

**可选输入**　用自己的短片替代测试卡，或将采集桥文件作为独立观测源。启动前先退出旧展台。两个选项可以组合使用。

```powershell
.\run-demo.cmd --video ".\example.mp4"
.\run-demo.cmd --observations ".\configs\monitor-data\links.local.json"
.\run-demo.cmd --test
```

图像随浏览器采样请求转发，文件按帧读取并循环。播放速度取决于本机轮询与解码耗时。采集文件只读，虚拟子机选择不会更改 USB 设备映射。

## D01 中继器外观

| 斜视 · 外形与识别条 | 俯视 · 顶盖与标志 |
|:---:|:---:|
| ![中继器斜视渲染](elrs_demo/web/relay.png) | ![中继器俯视渲染](docs/images/top.png) |

![中继器前侧低视角渲染](docs/images/front.png)

**[FreeCAD 源模型](hardware/D01/凌渊LY－中继器概念外观.FCStd)　·　[STEP 交换文件](hardware/D01/凌渊LY－中继器概念外观.step)　·　[重建脚本](hardware/D01/重建.ps1)　·　[几何复核记录](hardware/D01/复开核查.json)**

图片由 FreeCAD 复开的 67 个实体生成网格，再由 Blender 渲染，均为数字模型视图，非实拍。模型外廓为 140.44 × 96.17 × 32.82 mm。D01 仅展示外形与配色，内部为空间未划分的实心造型，无电路、接口、安装结构或防护设计。

## 当前验证范围

| 范围 | 状态 | 依据 |
|---|---|---|
| 两跳实验台 S01 至 S03 轮测 | 软件通过 | 570 个包逐字节核对，30 帧视频解码，硬件待测 |
| 三个虚拟端点轮换绑定、独立图传与遥测、断流恢复 | 软件通过 | [展台用例](elrs_demo/test_exhibit.py) · [转发用例](tests/test_forwarding.py) |
| OpenHD 格式的本机 UDP 转发 | 软件通过 | 两路共 140 包逐字节一致，接收端解码 20 帧合成测试卡。OpenHD 设备接入待测 |
| USB 文件读取、异常解析、断开重连 | 软件通过 | [桥接测试](tests/test_bridge.py)，串口由测试输入模拟 |
| ESP32-S3 固件 | 已编译，实物待测 | [解析器测试](tests/decoder.cpp) · [台架计划](docs/bench.md) |
| 外观模型 | 几何复核通过 | 两种文件均为 67 个有效实体，未检出体积重叠 |
| 无线转发、距离、带宽、视频时延、功耗、温升及飞行可靠性 | **待测** | 需要按具体设备、固件和环境分别记录 |

<details>
<summary><b>展开查看手动安装、只读采集与 ESP32-S3 编译命令</b></summary>

## 离线演示和测试

安装 Python 3.12 x64 后，双击 run-demo.cmd 即可打开演示页面。启动器依次查找 py -3.12 和 PATH 中的 python，也可设置 TS_PYTHON 指向 3.12 解释器。运行 run-demo.cmd --test 可独立检查软件。若有地面站离线包，可把其中的 wheels 目录放到此文件旁，启动器优先离线安装。没有 wheels 时可按下文命令联网安装。

Windows x64，Python 3.12。以下命令在源码根目录执行。首次安装依赖需有网络或准备相应 wheel。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest -v tests.test_bridge elrs_demo.test_exhibit tests.test_forwarding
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

## 编译原只读监视固件

已验证本地 Arduino CLI 1.6.0、Espressif Arduino 3.3.12-cn、ESP32-S3 8 MB Flash、USB CDC on boot 关闭。公开核心 3.3.12 可按下列命令准备，公开版与本机镜像的字节级一致性 UNKNOWN。已有同版工具链可直接执行 build.ps1。

```powershell
arduino-cli core update-index --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
arduino-cli core install esp32:esp32@3.3.12 --additional-urls https://espressif.github.io/arduino-esp32/package_esp32_index.json
.\build.ps1
.\tests\native.cmd
```

build.ps1 可传 -Cli 和 -Out，使用新临时构建目录，输出应用、分区、引导和合并镜像。native.cmd 需要 VS 2022 C++ Build Tools；其他平台可用 C++17 编译并运行 tests/decoder.cpp。编译与软件复验均可脱离实物进行。

</details>

## 参与开发

请在 [Issues](https://github.com/GEZI-feather/TianShu-Monitor/issues) 说明版本、操作系统、输入来源、复现步骤、期望和实际结果。请用测试样本替代设备密钥、绑定短语、视频凭据与个人路径。接口变化请同时提供异常值和断流恢复用例。

[操作与排障](docs/guide.md) · [验证方法](docs/validation.md) · [台架 BOM](hardware/README.md) · [第三方归属](THIRD_PARTY.md) · [GPL-3.0-only](LICENSE)

Lingyuan Project · Experimental airborne relay demonstrator. Local virtual binding, independently switchable video and telemetry, and a read-only USB observation path. Radio and flight performance remain unverified.

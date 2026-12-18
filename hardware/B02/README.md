# 凌渊计划 · 母机双链路台架 B02

**用途为一架母机、一架子机、地面端的无动力桌面试验。固件能从真实 UART 收发，不是 v1.3 的本机仿真程序。当前实物与射频判定均为 UNKNOWN。** 不接电调、动力、舵机或飞控遥控输入。首轮只用接收机输出和独立采集器验收。此配置不适航，不能直接装机飞行。

[打印接线图](台架接线图.pdf) · [接线表](接线表.csv) · [模块级 BOM](BOM.csv) · [测试记录表](验收记录.csv) · [原厂依据](依据.md) · [可复验测试](../../docs/verification-b02.md)

## 设计范围

| 路径 | 数据流 | 此版终点 |
|---|---|---|
| 遥控 | 地面 ELRS TX A → 母机 RP1 A → ESP32-S3 → Ranger Micro B → 子机 RP1 B | 子机接收机 TX 引脚，经 USB 见证器读取，严禁接入执行器 |
| ELRS 回传 | R15 传感器 → 子机 RP1 B → 母机 Ranger B → ESP32-S3 → 母机 RP1 A → 手台 | 电池、升降率、姿态，须在原手台核对 |
| 数传 | 子机飞控 TX → 子 Air A → 母 Ground A → 隔向串口 → 母 Air B → 地 Ground B | 接收子机 MAVLink 心跳与五类只读遥测 |
| 图传 | 子机相机 → 子 Air A → 母 Ground A → 独占网线 → 母 Air B → 地 Ground B | H.264/RTP，最终解码与画面标记由地面站核查 |

两对 ELRS 分别绑定。母机把接收机的通道帧转换为发射模块接口帧，真正的 2.4 GHz 收发由 ELRS 硬件完成。OpenHD 使用两个各自配对的 Air/Ground 组合，母机上的两台计算机分别终止第一跳、发起第二跳。各板沿用上游固件，本仓库提供 ESP 转发固件和板间适配软件。ELRS 的反向通道仅处理三类真实传感器帧。没有空口复制、飞控命令上行、自动切机或三子机并行。

## 1　采购与台架布置

先核对现有遥控器是否已装 **ELRS 2.4 GHz**，核对接收机、发射模块、OpenHD 版本、USB 网卡硬件 ID。BOM 为候选模块级清单，按实物扣除库存。原站的 8 MB ESP32-S3 可专用一块，刷入后会替代旧监视固件。建议单独准备开发板。实测前不改变项目机载质量、功耗、成本或 PCB 基线。

- 首批可只准备 BOM 的 R、P03、P04、T 项以及两只 V07，先验遥控链。两只 RP1 均选串行输出版本。普通的 USB 摘要监视固件没有原始通道，不能代替桥接固件。
- 数字链路采用四个 OpenHD 节点。四只无线网卡需要核对芯片与驱动，不能按商品名推断兼容性。优先用两个已验证的完整套件。先借测一对，验证同版本的外部视频输入及串口接入再配第二对。Pi 4 逐板独立供电，按峰值另核 USB 负载，需求是台架配置，不代表机载方案。
- 只使用获准的无线设备、地区设置和实验条件。先做有线验证，再按链路在隔离环境测试。两跳分别使用不同配对凭据。不同绑定身份不能消除近距离接收机阻塞。两套 2.4 GHz 同平台共存、两套 OpenHD 并发均为关键风险。模块通电前按原厂要求连接天线，禁止空载发射。控制和无线供电均应有可触及的独立断电开关。

## 2　ELRS 与 MCU

[ELRS 接线图](ELRS接线.png)　[转发逻辑](../../firmware/mother_bridge/bridge.h)　[ESP32 程序](../../firmware/mother_bridge/mother_bridge.ino)

### 配置与供电

1. 使用各硬件适配的上游 ExpressLRS 固件，参考代码版本为 3.5.6。逐对核对主版本、精确目标和地区。A 对为原手台与母机接收机，B 对为母机 Ranger 与子机接收机。在原厂支持的手台或配置工具中分别完成配对与单跳验收。核对 B 模块不依赖本桥未实现的手台模型 ID 消息。本桥不写配对参数。检查仅开 A 时 B 不响应，反向同验。
2. 两只 RP1 按手册用 5 V 独立稳压，检查 TX 电平与串行配置。此版首跳仅接收 3.3 V 非反相、420000 8N1、0xC8 开头的标准 CRSF 0x16 与 0x14。若现场为反相、其他波特率、SBUS、MAVLink 或不输出链路统计，停止并重新适配。先用见证器直接验证 A 端。
3. 模块型号限定为标准 JR 的 Ranger Micro，按原厂图辨认 **CRSF 与 GND**。不要照网络图片从左数脚。只用 XT30 作为电源入口，原厂标称 6–16.8 V，本方案候选 8 V。仓内正电源及 NC 均绝缘。XT30 电源电流上限、保险、线径按核实的模块和峰值确定。3.3 V 逻辑假设、反相、空闲低及回传电平必须先用原装手台与示波器确认。若不符，不接本桥。
4. 逐条核对接线表。U1、U2 采用 TI 的 DBV 封装，必须按顶视图找 1 脚。GPIO17 只能经 U1 进入单线总线，不能把两个推挽 TX 直接相连。U2 的 Y 同时接 GPIO6 和 GPIO16，前者检查忙闲，后者回读本桥发送的字节并接收模块回复。R6 对总线的偏置影响需结合实测。实体双刀按钮松开时，U1 输出高阻。它不能切断 Ranger 供电。
5. 输入映射固定 CH3 油门、CH5/AUX1 解锁，11 位原始码。若通道排序或安全开关方向不同，请勿按下使能。前五通道允许 100–1900，首次授权需连续五帧 CH3 ≤300、CH5 ≤400，且链路统计新鲜、LQ 非零。运行期间 CH5 超过 400 锁止。**不支持经此桥解锁飞行。**

### B01 升级到 B02 必查

**B01 原接线不能直接运行 B02。** 新增 GPIO16 采集和 GPIO15 回传。未接 GPIO16 时发送首帧后会触发回读超时锁止。对照 [逐线表](接线表.csv)，每个 UART 的 RX 只允许一个驱动源。

1. U2-4 接 GPIO6 的同时并接 J1-9 GPIO16。ESP 的反相串口从 U2 读取总线电平。先验证本端 26 字节回读，不计作子机收到。回读不一致或约 12 ms 内未读全即锁止。U2 输出不能与任何 TX 短接。
2. GPIO15 经 R7 接母机 RP1 A 的 RX，V07-E 的 RXD 在接收机侧旁听。UART 为 420000、8N1、非反相。供电条件不明或任一端未上电时不要驱动对方输入。核对 RP1 A 未另接飞控 TX。
3. 子机 RP1 B 的 RX 接 R15 的独立 CRSF 遥测 TX 与信号地，先核实是 3.3 V 非反相 420000 数据，不能与 MAVLink 串口或 RP1 B 的 TX 并线。RP1 B 的 TX 只接被动见证器。两对 ELRS 均需支持并开启遥测，逐对验证回传。无传感器数据时不要期待返回读数。
4. 桥只在实体使能、通道新鲜且本端回读通过时允许回传。模块侧接收地址 0xEA，帧长和 CRC 都通过才处理。仅电池 0x08、升降率 0x07、姿态 0x1E 改以 0xC8 同步字送到 A。0x14 单独记第二跳统计，控制帧、命令和扩展参数均不转发。反馈允许跨发送窗口分段，字节间断超过 80 ms 则丢弃未拼完的帧。模块回口时序和可用遥测带宽须现场核实。
5. 比较传感器端、A 端旁听与地面手台的时间序列。仅凭电压值可能与接收机自带电压混淆，优先采用可识别的多次变化，并查验断源后的更新是否停止。弹簧按钮松开或锁止后停止发送新帧，已在队列中的字节可能仍会送达，按现场日志判定。

### 固件与烧录

本文所有命令从开源仓库根目录执行。用 [独立构建脚本](../../build-bridge.ps1) 生成 B02。根目录 build.ps1 编译的是旧版只读监视器。

使用 8 MB ESP32-S3-DevKitC-1，板载 USB-to-UART。先拔掉外部信号与发射模块电源，仅接 USB。刷写会覆盖原 Flash，包含已有配置。请只使用专用空白板或已备份的试验板。镜像目录内四份 BIN 来源相同，整片写入只选 merged。不要把应用单独写到 0 地址。

```powershell
# 本地重编需要 Arduino CLI 及已安装的 ESP32-S3 平台
.\build-bridge.ps1
# esptool 5，COM7 为示例。先读取芯片信息和 Flash 容量
esptool --chip esp32s3 --port COM7 flash-id
esptool --chip esp32s3 --port COM7 write-flash 0x0 build/mother-bridge/mother_bridge.ino.merged.bin
esptool --chip esp32s3 --port COM7 verify-flash 0x0 build/mother-bridge/mother_bridge.ino.merged.bin
```

仅适用于普通未启用安全启动或 Flash 加密且已核实引脚与容量的开发板。实物烧录未经验证。固件工具链见 [复验方法](../../docs/verification-b02.md)，普通版 Arduino-ESP32 和 3.3.12-cn 的二进制等价性 UNKNOWN。

### 门控和示波器检查

- 首次检查 **完全断开 JR 信号线和模块电源**。替代测点为 R5 后端，保留 R6 和 U2。观察 GPIO18、GPIO17、U1-1 及总线。开机按住按钮不得输出。松开至少 60 ms，在 ready=1 后再按住，触点闭合才允许发。空闲总线应低，输出 400000、8N1、反相、首字节 0xEE、长度 0x18、类型 0x16、总长 26 字节，理论单帧 650 μs。核对 OE 覆盖停止位，末位后释放总线。检查门控释放期间没有冲突或振铃。50 Hz 为上限，实际由有效输入到达时间决定。
- 只转发新收到且 CRC 通过的 0x16，不重复最近一帧。RC 空窗 ≥100 ms、统计空窗 ≥700 ms、LQ 为零、总线在发送前非空闲、UART 错误或积压超限均会阻断转发。松手立即硬件断开，重新按下需再次通过条件。短帧或错误 CRC 直接丢弃且不续期。GPIO6 的 45 μs 空闲检查不能替代总线仲裁和时序实测。
- 确认断电后再接入 JR。保持按钮松开，先核对模块有电、供电稳定、总线空闲，再进行首帧测试。不要向未供电模块驱动信号。测量 B 模块自动识别、遥测回口时间及子端输出。上游 TX 有独立的旧数据策略，串口断流不保证子机立即失联。需要单独计时并确认实际接收机失效行为。禁止将本地 100 ms 门限当作无线停发时间。

### 实物见证接口

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-openhd.txt
.\.venv\Scripts\python.exe witness.py bridge COM7
# 在另一终端，USB 串口仅接子接收机 TX 和 GND
.\.venv\Scripts\python.exe witness.py receiver COM8
# 独立接收器旁听母机送入 RP1 A 的传感器帧
.\.venv\Scripts\python.exe witness.py return COM9
```

板载串口输出 115200 8N1，每 250 ms 一条 ly-b02/1 JSON。run 为软件门，ready 表示允许一次新按下，why 表示最近启动或停止原因，rc、link 为有效输入计数，lq 过期为 −1，tx 仅为发送调用正常结束，bad 为帧错误与通道拒收之和，busy 为总线阻断次数。echo 表示完整读回的发送帧，mismatch 是回读故障。return、battery、attitude、vario 表示本桥提交给串口的回传总数及分类，lq_b 为 B 端统计或 −1，filtered 和 bad_return 为过滤和格式错误计数。return 旁听模式输出原始有效载荷的十六进制字符串，1 秒过期。见证器输出 JSON 行，通道超时为 null。串口打开可能复位开发板，连接前松手。见证时记录源端与子机的 CH1/2/4 的不同变化次序，允许 ELRS 量化差异。只有子机独立接收结果能证明第二跳。

## 3　OpenHD 数传与图传

[OpenHD 接线图](OpenHD接线.png) · [板间进程](../../openhd_hop.py) · [示例配置](../../configs/b02.example.json)

采用 OpenHD **v2.6.0 源码接口**作为对照。各节点需自行取得与其硬件兼容且接口匹配的 OpenHD 镜像。本包不含系统镜像、网卡驱动和配对密钥。当前尚未确认手头有匹配镜像。以下按功能及源码字段配置，菜单名称以所用版本为准。

| 节点 | OpenHD 设置与输入 |
|---|---|
| 子机 Air A | 配对 A，先用内置测试图，再接摄像头，H.264/RTP PT96。飞控串口接 V07-C，FC_UART_CONN 选实际设备，FC_UART_BAUD=115200、FC_UART_FLWCTL 关闭 |
| 母机 Ground A | 配对 A。确认本机视频 5600、MAVLink 14550 真实输出。关闭冲突的本机播放器及占用端口的 GCS。关掉地面跟踪串口，释放 V07-A |
| 母机 Air B | 配对 B，主视频源选 External (DEV) 类型 2，编码格式 H.264，本机 127.0.0.1:5500。飞控输入改为 V07-B，115200，无流控。不接本机真实飞控 |
| 地面 Ground B | 配对 B。直接用 QOpenHD，或让出两个输入端口使用本包只读网关。核对画面、原始飞控 SYSID 及相对高度 |

**物理连接**　两台母机板之间用独立网线直连，Ground A 用 192.168.241.1/30，Air B 用 192.168.241.2/30，无默认路由、无转发、无互联网共享。先核对接口名与地址占用，确认 OpenHD 热点或 DHCP 不管理此接口，避免污染其他网络。专线只承载视频。另一路用两只 USB TTL 转换器，均设 3.3 V，A 的 TXD 接 B 的 RXD，A 的 GND 接 B 的 GND，反向、流控及电源均不接。数字地高差异常时改用匹配的隔离器。子机飞控的 TELEM TX 和 GND 接 V07-C 的 RXD 和 GND，使用 MAVLink 2、115200、无流控，确保有心跳和需要的消息。样例 SYSID=2，飞控组件 1。无飞控控制上行。

两台计算机分别检查并运行。以下为 Linux 示范命令，网口名 eth0、串口名及解释器需结合现场，切勿替换正在使用的管理网设置。

```sh
ip -br addr
ls -l /dev/serial/by-id/
# 仅用于独立直连的网口。在 A 上执行第一条地址命令，B 上执行第二条
# sudo ip address add 192.168.241.1/30 dev eth0
# sudo ip address add 192.168.241.2/30 dev eth0
# sudo ip link set eth0 up
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-bridge.txt
cp configs/b02.example.json configs/bench.local.json
```

将 A 端 serial_tx 改成 V07-A 实测路径，优先 /dev/serial/by-id/，不能误指飞控。B 端 V07-B 交给 OpenHD 独占。两板共用同一套映射，ssrc 为 null 时锁定首个有效 RTP 源，核验后可填实测值。源重启换 SSRC 时需重新确认并重启适配进程。

```sh
# B 先启动，只观察网线输入
.venv/bin/python openhd_hop.py air --config configs/bench.local.json
# A 另一个终端，先只观察 Ground A 的本机输出
.venv/bin/python openhd_hop.py ground --config configs/bench.local.json
```

默认不转发。核对 A 的 rtp 与 heartbeat 后 Ctrl+C 停止 A，给 A 的命令追加 `--enable` 重启。此时 A 同时输出视频和只读串口数传，B 可观察视频。核对 B 的 rtp，再停止 B 并给 B 的命令追加 `--enable` 重启。验证 B 的 5500 接收和地面画面。关闭进程用 Ctrl+C。B 若没有 External 输入、载荷类型不匹配或没有正确的串口选项，则此组合不通过，不能据本地计数判为已接通。

- 可选 `--status /tmp/b02-ground.json` 或 `--status /tmp/b02-air.json`，原子更新 JSON 每 0.5 秒一次。接入方须检查 at 的新鲜度，超过 2 秒或时间异常清空显示。rtp、heartbeat 为 WAIT、LIVE 或 STALE。Air 端无串口监视，heartbeat 为 null。packets_out 和 frames_out 表示提交发送的数量，非远端收妥。
- 视频按来源 IP 与端口、PT、SSRC、序号检查。B 不转码。原始 UDP 没有认证，只能在独占物理网线使用。仅支持 H.264/RTP 单 NAL、STAP-A 与 FU-A。视频 2 秒过期。OpenHD 重新打包可能改变 SSRC、时间戳或序号，终点请核对画面标记。
- 数传仅接收未签名 MAVLink 1/2 的 ArduPilot 飞控心跳、SYS_STATUS、GPS_RAW_INT、ATTITUDE、GLOBAL_POSITION_INT、VFR_HUD。需 3 秒内有效心跳。不接受控制指令与写参数。保留原有签名策略，若必须签名，本版不适用。串口无法打开、积压或异常置 serial_halted，保持视频路径独立，查明原因后人工重启 A。地面仅观察实际收到的飞控数据。
- 可在最终 Ground B 使用 `.venv/bin/python openhd_ground.py --config configs/ground-final.json` 打开本机 http://127.0.0.1:8786 ，状态页显示包与心跳，播放器监听 15600，地面站监听 15550。若用 QOpenHD 原端口则不要并开这一网关。

## 4　验收顺序与退出条件

按 [验收记录](验收记录.csv) 逐行填日期、设备号、镜像、原始日志和结果。PASS 只代表该行。任何未知电平、争驱、交叉配对、旧数据持续、掉电重启、网卡脱落、供电告警或异常升温，立即松手并断开模块电源。所有安全和性能门限需由实测定义，当前无飞行放行结论。

软件复验在仓库根目录执行。下方 C++ 命令需要 Windows VS 2022 Build Tools。Python 测试使用短 UDP 回环、pySerial 内存环回，不打开 COM 口。Linux ARM 镜像、系统依赖和实际 UART 尚无验证。源程序沿用 TianShu-Monitor v1.3.0 的解析实现，详见 [来源与许可](依据.md)。

```powershell
.\tests\bridge.cmd
.\.venv\Scripts\python.exe -m unittest -v tests.test_hop
```

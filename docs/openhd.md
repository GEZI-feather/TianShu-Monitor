# OpenHD 地面接入与验收

**凌渊计划 v1.2.0 · 前期开发试验阶段，大部分功能仍处于待测状态。** 当前可在已有地面下行之后接收、筛选、转交给本机播放器和地面站。此程序没有无线电驱动、配频、对频、飞控写入或空中转发端。请在隔离台架使用，勿以此页判断飞行安全。

## 三条独立的数据路径

```mermaid
flowchart LR
  V["OpenHD Ground 本机视频"] -->|"UDP 5600"| R["H.264/RTP 校验"]
  R -->|"UDP 15600"| P["独立播放器"]
  T["本机 MAVLink 输出"] -->|"UDP 14550"| H["SYSID 与飞控心跳"]
  H -->|"UDP 15550"| G["地面站只读接收"]
  U["ELRS 2.4 GHz 采集桥"] -->|"ts-usb 文件"| W["本机状态页"]
  R --> W
  H --> W
```

端口依据 [OpenHD 视频转发源码](https://github.com/OpenHD/OpenHD/blob/9a99b61a21b2ee71190af4709719c90d69d1df5c/OpenHD/ohd_video/src/ohd_video_ground.cpp) 和 [GroundTelemetry](https://github.com/OpenHD/OpenHD/blob/9a99b61a21b2ee71190af4709719c90d69d1df5c/OpenHD/ohd_telemetry/src/GroundTelemetry.cpp)。该版本向本机 5600、5601 输出主、副视频。实际版本、编解码器和本机映射须现场核对。两个视频口可能来自同一飞行器。**RTP 不携带 MAVLink SYSID**。没有独立端口和可信来源对应关系时，请勿将副画面标成另一架飞机。

## 模式和运行方式

| 启动方式 | 输入 | 接收端 | 页面 |
|---|---|---|---|
| 双击 run-openhd.cmd | 临时两路合成 H.264 与心跳 | 独立的本机 UDP 套接字 | 自动打开，标为本机模拟 |
| 指定 --config | 同机回环 UDP | 用户配置的同机播放器与地面站 | 示例为 http://127.0.0.1:8784 |
| 双击 run-demo.cmd | 虚拟 ELRS 绑定与 JPEG 演示 | 展台进程 | 独立运行，不连接 OpenHD |

Windows x64 推荐 Python 3.12。首次运行启动器自动在 .ground 安装 [专用依赖](../requirements-openhd.txt)。离线环境在根目录 wheels 中放齐该文件中的三个匹配 wheel。Ctrl+C 停止服务。演示不读取 USB 文件，不占用示例固定端口。24 秒一轮，6 至 11 秒停 S01 视频，14 至 20 秒停 GM 心跳。演示静态测试卡循环发包，屏幕仅展示链路状态。

```powershell
.\run-openhd.cmd
.\run-openhd.cmd --test
Copy-Item configs/openhd.example.json configs/openhd.local.json
.\run-openhd.cmd --config configs/openhd.local.json --open
```

在同机运行 OpenHD 的 Linux 环境可使用 Python 3.12 虚拟环境，安装依赖后启动。以下 Linux 命令供适配，当前复验平台为 Windows。

```sh
python3 -m venv .ground
.ground/bin/python -m pip install -r requirements-openhd.txt
.ground/bin/python -m openhd_ground --config configs/openhd.example.json
```

## 接收下行

1. 核对 [示例配置](../configs/openhd.example.json) 与现场输入。所有监听和输出均固定在 IPv4 回环 127.0.0.1。不同主机上的 Ground 需要先提供可信的同机副本。已被 QOpenHD 或地面站占用的端口会导致启动失败，请使用独立副本或调整接收软件端口，勿抢占。
2. 在 routes 中每台机分配一条独立输入，最多四条。slot 仅限 GM、S01、S02、S03，sysid 取实际飞控编号 1 至 255，两者各自唯一。示例 GM 为 1。共用一个 MAVLink 多机端口时须先按机分流。每条路由的 video_in、video_out、mav_in、mav_out 均须独占，端口 1024 至 65535，禁止使用 14551。http 为只读 TCP 端口。
3. 视频需符合 [RFC 6184](https://www.rfc-editor.org/rfc/rfc6184.html)，PT 取设备实际动态值 96 至 127。支持单 NAL、STAP-A、FU-A，拒绝格式不符的包。H.265、裸 Annex B、加密流不在支持范围。检查是封装级，无法从 PT 确认编码器或保证每帧可解码。ssrc 为十进制无符号 32 位数，建议按可信配置固定。null 在首个符合格式的包锁定，失流不重新学习。来源重启更换 SSRC 后先核实映射并重启服务。端口与 SSRC 仅隔离误接，无法认证身份。
4. 让本机播放器监听 video_out。PT 96 的 GStreamer 示例见下方。地面站只读 UDP 监听 mav_out，禁用自动回写。输出为原始的逐帧 MAVLink 数据。网关没有用于接收回程命令的端口，也不会发送请求心跳。
5. 如有 [只读采集桥](../ground-station/bridge.py)，给配置启动命令附加 `--observations configs/monitor-data/links.local.json`。仅取 source 为 ts-usb、version 为 ts-monitor/1.0、机位相符且 3 秒内的负 dBm 值。文件缺失、冲突、合成或过期均显示无数据。该值不说明中继两跳质量，不能用视频或 MAVLink 状态推算。映射由操作者核实。

```sh
gst-launch-1.0 udpsrc address=127.0.0.1 port=15600 caps="application/x-rtp,media=video,clock-rate=90000,encoding-name=H264,payload=96" ! rtpjitterbuffer latency=80 ! rtph264depay ! h264parse ! avdec_h264 ! videoconvert ! autovideosink
```

播放命令依赖外部 GStreamer 插件，现场链路与播放器组合待测。丢片后可能需等待下一个关键帧，网关不缓存旧画面、不重传、不转码。外部播放器应自行清屏。

## 遥测与失流

- 使用 ardupilotmega 方言，从每个 UDP 数据报独立解析完整 MAVLink 1 或 2 帧，可含多帧。仅接收校验通过、配置 SYSID 和组件 1 相符的帧。接受 ArduPilot 飞控 HEARTBEAT，排除地面站和机载计算机类型。参考 [MAVLink 心跳协议](https://mavlink.io/en/services/heartbeat.html)。仅支持未签名帧，签名链路请继续使用原有验证端，不要关闭签名。
- 仅在心跳有效时转发 SYS_STATUS、GPS_RAW_INT、ATTITUDE、GLOBAL_POSITION_INT、VFR_HUD。命令、参数写入和其他消息均过滤。心跳 3 秒过期后清空 custom_mode 并暂停这五类下行。有效心跳恢复时解除暂停。
- RTP 连续输入时按 16 位序号处理回绕，丢弃重复、倒序和半周期以上跳变。2 秒无有效包显示中断。恢复允许同 SSRC 的序号重新起算。无密码学防重放，旧包在超时后可能重新被接纳。不能把恢复计数当作视频恢复解码。视频与心跳互不替代，缺一个时另一个仍独立转发。

## 只读接口

GET /status 返回 JSON，约 250 ms 更新。顶层 version 为 lingyuan-ground/1，source 为 synthetic 或 local-udp。后者仅描述输入接口，不能证明已连接实机。routes 保留对应配置与下列字段。演示另含 phase 和 received，后者为各接收套接字的累计包数。

| 字段 | 含义 |
|---|---|
| video、heartbeat | WAIT 从未收到，LIVE 期限内收到，STALE 过期 |
| locked_ssrc、custom_mode、elrs_dbm | 锁定的视频源、当前心跳模式编号、独立接收强度，缺值为 null |
| video_sent、video_bytes、mav_sent | 由系统接受的发送包数、RTP 字节数和遥测帧数，接收情况需独立确认 |
| gaps、recoveries | 连续输入期间序号缺口、失流后重新收包次数 |
| video_drop、mav_drop、send_errors | 拒收视频包、无可转发帧的遥测数据报、发送异常次数 |

## 离线复验

在同一 Python 3.12 环境安装两份依赖后运行。全部使用本机随机端口。第二条命令通过接收端重组 H.264 并使用 OpenCV/FFmpeg 解码。禁止优化模式关闭断言。

```sh
python -m pip install -r requirements.txt -r requirements-openhd.txt
python -m unittest -v tests.test_openhd
python -m tests.check_h264
```

| 检查 | v1.2.0 软件证据 | 实机状态 |
|---|---|---|
| 错机号、错流、错误 CRC、非白名单命令、过期、端口冲突 | 7 个用例通过 | UNKNOWN |
| 两路静态测试卡 | 每路 70 包字节一致，解码 10 帧 320 × 180 | UNKNOWN |
| 配置模式下独立 FFmpeg 动态测试源 | 两段共 66 包，解码 20 帧，先恢复视频再恢复心跳 | UNKNOWN |
| 浏览器状态 | 两路中断和恢复分开显示，监视服务关闭后清屏 | UNKNOWN |

## 实物验证边界

实物判定至少需要可识别的 Air/Ground 硬件及兼容版本、摄像头与编码器、飞控遥测输出、独立 ELRS 接收机和采集板。先在断桨台架对照视频时间标记、实际机号、独立收包及解码日志、心跳和 USB 来源。对每种中断单独记录停止和恢复时间。空中两跳还需要母机两侧独立收发设备、经过验证的中继实现与两跳分别取证。当前没有硬件接入、射频共存、距离、吞吐、空口延迟或飞行可靠性结论。

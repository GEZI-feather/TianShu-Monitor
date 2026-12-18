# 两跳中继实验台 · v1.3.0

**前期开发试验阶段，大部分功能仍处于待测状态。** 实验台处理 ELRS 接收端常用的 CRSF 串行帧，以及 OpenHD Ground 输出格式的 MAVLink 数传和 H.264/RTP 视频。三端是同一进程的独立 UDP 套接字，两个方向都要经过母机转发和终端复核。无射频收发、空口绑定或硬件控制输出。CRSF 帧本身无法证明使用了 2.4 GHz 空口。

## 三分钟复验

Windows x64 安装 Python 3.12 x64。在解压目录双击 `run-relay.cmd`。首次启动需要联网安装依赖，离线环境需在 wheels 内准备 [四个依赖](../requirements-openhd.txt)。命令窗口显示动态分配的浏览器地址，按 Ctrl+C 退出。

1. 观察 S01 的源端、转发和接收三列计数。接收端解包后才显示 16 路通道值。链路统计独立显示接收强度和质量。所有演示数据由软件生成。
2. 暂停遥控通道，源端仍在发送，母机停止这一类转发。约 300 ms 后子机端清空读数。点恢复后必须收到新帧才会重新显示。
3. 分别暂停链路统计、飞控数传和数字图传。检查另外三条路径独立运行。切换 S02、S03 后，机号、视频源、序号和会话一起更新。旧会话数据会被拒收。
4. 用 `run-relay.cmd --test` 运行协议与链路测试。已有虚拟绑定展台用 run-demo.cmd 启动，独立多路地面监视用 run-openhd.cmd 启动。

![两跳实验台的合成输入](images/relay.png)

## 数据路径

```mermaid
flowchart LR
    G["地面端"] -->|"CRSF 通道帧"| M["母机校验和分路"]
    M -->|"CRSF 通道帧"| C["选定子机 · 只读终端"]
    C -->|"CRSF 统计、MAVLink、RTP"| M
    M -->|"统计、遥测与视频"| G
```

每条路径的两个 UDP 跳段分别接收、校验和计数。会话内封装只用于本机，不要求上游改变格式。通道号、源机位、方向、会话、单调序号、时间戳和 CRC32 在两处复核。超过 300 ms 的遥控封装、超过 1 秒的其他内部封装、未来时间和重复序号均丢弃。时间从本程序接收原始输入后开始计算，无法识别原始采集前的延迟。CRC 用于检错，不提供身份认证。

| 通道 | 方向与有效内容 | 失流处理 |
|---|---|---|
| rc | 地面经母机到子机，0xC8 开头的 CRSF 0x16，26 字节，16 × 11 bit | 300 ms 后 channels 为 null。无保持、补帧或硬件控制输出 |
| link | 子机经母机到地面，CRSF 0x14，14 字节，活动天线 RSSI、LQ、SNR | 2 秒后 stats 为 null。接收点统计不能证明两跳射频质量 |
| mav | 子机经母机到地面，按机号和组件过滤的 MAVLink 1/2 | 3 秒无有效飞控心跳则停发其他遥测。相对高度也独立过期 |
| video | 子机经母机到地面，H.264/RTP，固定 PT、SSRC | 2 秒无包标记中断。收到包无法单独证明解码成功 |

超时为本实验台的显示和处理规则，不是飞控失控保护参数。MAVLink 只放行 HEARTBEAT、SYS_STATUS、GPS_RAW_INT、ATTITUDE、GLOBAL_POSITION_INT 和 VFR_HUD。一个 UDP 包可包含多帧，混合包过滤后才转发，mav_frames 统计通过的帧数。当前不转发上行飞控命令、参数写入或签名帧。保留现场签名验证机制。遥控输入和统计输入均要求 CRC8 DVB-S2 正确。格式依据 [TBS CRSF 规范](https://github.com/tbs-fpv/tbs-crsf-spec/blob/main/crsf.md) 和 [MAVLink 心跳协议](https://mavlink.io/en/services/heartbeat.html)。

## 接入已有数据

仅在隔离环境使用。先复制 [配置样例](../configs/relay.example.json)，将 slot、sysid、ssrc、pt、端口改为已确认的映射。每次运行一个固定机位，监听及输出限 127.0.0.1。配置模式禁用网页切机和故障注入。不与旧版抢占同一端口。配置中机号、端口和 SSRC 须独立核实，CRSF 帧不带本项目的子机编号。

```powershell
Copy-Item configs/relay.example.json configs/relay.local.json
.\run-relay.cmd --config configs/relay.local.json --open
```

| 本机示例 | 内容 |
|---|---|
| UDP 18116、18114 | 分别接收通道、统计，每个数据报一帧。接收终点为本机监视器 |
| UDP 14550 → 15550 | MAVLink 输入与本机地面站下行，示例 SYSID 2，组件 1 |
| UDP 5600 → 15600 | RTP 输入与本机播放器，示例 PT 96，SSRC 7301。参见 [OpenHD 接入与播放](openhd.md) |
| TCP 8785 | 浏览器与 GET /status。顶层 version 为 lingyuan-relay/1 |

在另一个命令窗口中，使用 [只读输入工具](../crsf_input.py) 导入本机二进制采样。采样文件由完整或分片的原始串行字节组成，不含时间戳，回放按有效帧间隔 20 ms 合成时序。回放与现场设备不得混用。

```powershell
.\.ground\Scripts\python.exe -m crsf_input --config configs/relay.local.json --file capture.bin
```

若已配有独立只读串口采集适配器，可用 `--serial` 和确认过的 `--baud` 代替 `--file`。工具只调用串口读取，不发送串口数据。须由硬件隔离保证无回写，端口开启时驱动可能改变控制线。现有 ESP32-S3 监视固件输出摘要 JSON，不会提供原始摇杆帧，不能直接当作这个输入。真实串口接入 UNKNOWN。

## 状态与限制

- /status 的 source 取 synthetic 或 local-udp。后者仅表明输入接口，可能来自文件或其他合成源。均不得作为射频实测依据。
- sent、relay、received 按 rc、link、mav、video 累计源端、转发、终端包数。state 分 WAIT、LIVE、STALE。reject 统计整包拒收，混合包中删除的单帧不计入此项。errors 统计发送失败和超限输入。received 代表实验台终端收到，播放器或地面站是否收到需另行确认。
- 上游输入无项目会话或防重放保障，接错采样源、已过期的原始回放仍可能被当成本次输入。仅用于可信本机。不能将网页读数用于操控决策。
- 真实空中中继仍需母机两侧收发硬件、独立链路配置、射频共存与失控保护验证。未测距离、丢包率、时延、功耗或飞行可靠性。

## 自动化验收

在源码目录用独立 Python 3.12 环境执行，完整解码测试需安装两份依赖。

```sh
python -m pip install -r requirements.txt -r requirements-openhd.txt
python -m unittest -v tests.test_relay tests.test_openhd tests.test_bridge tests.test_forwarding elrs_demo.test_exhibit
python -m tests.check_relay
```

[两跳字节复核](../tests/check_relay.py) 对三架虚拟子机逐一运行。每架对照 100 个遥控帧、10 个统计帧、10 个数传包和 70 个视频包，并解码 10 帧测试卡。[异常用例](../tests/test_relay.py) 覆盖错误方向、错误机号、错误视频源、CRC、会话、时效、非白名单指令、分片、静默与恢复。软件测试不替代实物验证。

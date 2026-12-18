## 母机板间接口 v1.4

[硬件手册](../hardware/B02/README.md) 定义 ly-b02/1（MCU 诊断）和 ly-ohd-b02/1（OpenHD 适配进程）。使用不同的进程和输出文件，不复用 ts-monitor/1.0 的模拟或 USB 标签。只有第二跳终端的独立日志可以作为空口收妥依据。

# ts-monitor/1.0 数据契约

## 两跳接口 lingyuan-relay/1

[两跳中继实验台](../docs/relay.md) 的 /status 提供分路接收状态。与 ts-monitor/1.0 的 USB 实物摘要独立，禁止将合成记录或本机 UDP 标成 ts-usb。

## 本机转发接口 v1.1

GET /api/binding/state 读取当前会话，浏览器轮询驱动取样。POST /api/binding/action 校验同源与本次进程票据，仅接受固定的 action、slot 两个字段。scan 对应空 slot，其余操作使用 S01、S02、S03。bind、unbind、pulse、pause、resume 分别控制虚拟绑定、解绑、检测与整条链路。video_on、video_off、telemetry_on、telemetry_off 只控制当前绑定会话的转发。操作均限定在本机服务。

sample.jpeg 为 Base64 JPEG 或空值。sample.source 为 synthetic 或 file。sample.crc 为通过验证的 JPEG 的八位十六进制 CRC32。forwarding 返回视频和遥测开关、递增序号、成功遥测数、拒收数、主动跳过帧数和本机脉冲往返时间。usb 单列四个接收点的新鲜观测，不填入虚拟遥测。[验证方法](../docs/validation.md)

## 来源与方向

| 来源 | 去向与行为 |
|---|---|
| ELRS 2.4 GHz | 无线链路制式。串口只能证明有串行帧到达。固件无法确认空口绑定、无线频道或二跳转发 |
| CRSF 串行 | 单向 GPIO18 输入。仅同步字 0xC8，长度 2–62，CRC8 DVB-S2。0x14 取活动天线的上行 RSSI 幅度并转负 dBm，另报 LQ 和 SNR；0x16 仅扫描 16 槽，计数排除全零及全一编码。不保留摇杆值。0x15 和其他消息不映射第二跳 |
| 管理 USB | 板载桥 115200 8N1。每 250 ms 一行 UTF-8 JSON。仅本地终端接受 STATUS、BAUD 420000、BAUD 416666 加 LF。速率为实验选项，须匹配实物。设置仅驻留 RAM，切换清空解码器并更换会话号。采集桥只读串口 |
| MAVLink | 地面站从自身独立来源读取心跳并按 SYSID 核对。默认母机 1，S01–S03 对应 2–4。飞控原始 RSSI 不参与逐跳计算 |
| 视频 | 旧版槽 0–5 对应 front/down/side/S01/S02/S03。上视需消费端显式配置。帧龄达到 2 s 失效。独立视频设备和采集链负责输入，串口不承载视频 |

## 串口示例

```json
{"v":1,"boot":123,"ms":1500,"seq":8,"baud":420000,"ready":1,"present":1,"channels":16,"crc_errors":0,"valid":1,"age_ms":32,"dbm":-62,"lq_pct":98,"snr_db":7}
```

boot 为本次启动或速率配置的随机会话号。ms 为板上运行毫秒，seq 只随校验通过的统计帧推进。present 指过去 3 秒有 CRC 正确的 CRSF 数据，channels 是最近 1 秒内非极值的槽数。两者均不证明接收机型号。LQ 为零、天线选择无效或信号缺失时 valid=0。重复上报同一 seq 不延长观测时间。USB 重新打开会清空积压，超过 1024 B 的积压丢弃。断电、会话切换、无数据时只保留有效来源。

## 网关 2.1

bridge.py 以当前采集机 Unix 秒减去 age_ms，并以本次启动观测到的最小主机时钟偏移约束延迟。保留数据时间戳，年龄达到 3 秒或在未来一律省略。该时间以接收机统计帧在板上的到达为基准，未测的串口传输与调度时延存在不确定性。动态输出采用同目录临时文件加原子替换。独占锁仅协调本工具，运行时须确保目录只有一个生产者。

|键|含义|
|---|---|
|GM、S01、S02、S03|按已核对接收点映射。at 为秒；dbm 为 −150 至 0；loss_pct 为 0 至 100；rtt_ms 为 0 至 60000。缺字段省略|
|source、version|实物监听 ts-usb 或隔离样本 synthetic，版本 ts-monitor/1.0|
|route|独立路由回读的 target、sysid、at。实物 CRSF 统计没有机号和路由证据，桥不生成 route。样本测试经映射和网关心跳双重检查|
|接口|GET /state、/api/link-observation、/frame/0 至 /frame/5。修订版 2.1 的两个 JSON 响应均在顶层传递 source 和 version。缺失、非法或两份响应不一致时清空逐跳数据和路由，来源记 UNKNOWN。旧文件需由原采集端核实后升级。心跳和视频独立判定。联调使用临时目录与随机端口|

LQ 只在诊断日志中显示。没有逐跳回显测量时 loss_pct 和 rtt_ms 保持缺测。图像选择与路由身份独立。监视桥没有指令回传、补发或设备复位功能。

[CRSF 规范](https://github.com/tbs-fpv/tbs-crsf-spec/blob/main/crsf.md) · [ExpressLRS 遥测](https://www.expresslrs.org/software/mavlink/)

# 许可与第三方归属

D01 外观的 FreeCAD 文件、STEP 交换件、造型规格、重建代码与渲染图随本项目按 GPL-3.0-only 提供。FreeCAD 1.1.4 和 Blender 5.2.3 为独立使用的建模及渲染工具，仓库不包含工具程序或系统字体。截图中的测试卡由程序生成，虚拟 UID 仅用于演示。用户自行选择的视频文件不随项目发布。

此独立源码包中的原创固件、采集桥、模拟器适配、前端和测试按 GPL-3.0-only 提供，完整条款见 LICENSE。此声明只覆盖包内原创内容。上游版权、许可与标识分别保留。

- [ExpressLRS/Lua](https://github.com/ExpressLRS/Lua/tree/7502ed21fce55e4c8bdd9800d5f8c9dc04386f0f) 的 CRSFSimulator/csrfsimulator.lua、shim.lua 和 ELRS/msp.lua 原样位于 elrs_demo/upstream，随附上游 GPLv3 许可证。展台适配以临时模拟短语读写虚拟节点。
- [Lupa](https://github.com/scoder/lupa) 2.8 与 Lua 5.2、[NumPy](https://github.com/numpy/numpy) 2.5.5、[OpenCV](https://github.com/opencv/opencv-python) headless 5.1.0.95、[pySerial](https://github.com/pyserial/pyserial) 3.5 由用户环境安装。各组件与其二进制依赖适用各自发布包内的许可和声明。
- [Arduino-ESP32](https://github.com/espressif/arduino-esp32/releases/tag/3.3.12)、ESP-IDF 与 Arduino CLI 为外部构建依赖。固件二进制另供实验复验。该源码包不分发工具链、原厂 SDK、私有工程、设备配置或生产凭据。
- CRSF 字段定义参考 [TBS CRSF specification](https://github.com/tbs-fpv/tbs-crsf-spec/blob/main/crsf.md)。解析器独立实现。

## OpenHD 地面接入

- [OpenHD](https://github.com/OpenHD/OpenHD) 是外部输入来源。项目独立实现 UDP 适配，没有打包 OpenHD 或 QOpenHD 程序。
- [pymavlink](https://github.com/ArduPilot/pymavlink) 2.4.50、[fastcrc](https://github.com/overcat/fastcrc) 0.5.0 和 [lxml](https://github.com/lxml/lxml) 6.2.1 由用户环境安装，各自许可与通知见对应发行包。使用 ardupilotmega 方言解析报文。
- configs/pattern.h264 为本项目制作的 320 × 180 静态色卡，由 OpenCV 绘制、PyAV 调用 libx264 编码。源码包不分发编码器。

## B02 台架

[上游交叉校验器](tests/check_elrs.py) 使用 --fetch 时从 ExpressLRS 官方仓库下载固定提交的串口解析和 CRC 文件到临时目录，先核验 SHA-256。上游源码适用其 [GPL 许可](https://github.com/ExpressLRS/ExpressLRS/blob/3.5.6/LICENSE)，不随本项目发布。台架的 OpenHD 与 ELRS 应由使用者另行安装，具体版本及参考源见 [接口依据](hardware/B02/依据.md)。构建固件所用 Arduino-ESP32、ESP-IDF 等外部组件遵循各自许可，GitHub 版本发布本项目源码和文档。

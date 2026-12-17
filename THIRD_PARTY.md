# 许可与第三方归属

D01 外观的 FreeCAD 文件、STEP 交换件、造型规格、重建代码与渲染图随本项目按 GPL-3.0-only 提供。FreeCAD 1.1.4 和 Blender 5.2.3 为独立使用的建模及渲染工具，仓库不包含工具程序或系统字体。截图中的测试卡由程序生成，虚拟 UID 仅用于演示。用户自行选择的视频文件不随项目发布。

此独立源码包中的原创固件、采集桥、模拟器适配、前端和测试按 GPL-3.0-only 提供，完整条款见 LICENSE。此声明只覆盖包内原创内容。上游版权、许可与标识分别保留。

- [ExpressLRS/Lua](https://github.com/ExpressLRS/Lua/tree/7502ed21fce55e4c8bdd9800d5f8c9dc04386f0f) 的 CRSFSimulator/csrfsimulator.lua、shim.lua 和 ELRS/msp.lua 原样位于 elrs_demo/upstream，随附上游 GPLv3 许可证。展台适配以临时模拟短语读写虚拟节点。
- [Lupa](https://github.com/scoder/lupa) 2.8 与 Lua 5.2、[NumPy](https://github.com/numpy/numpy) 2.5.5、[OpenCV](https://github.com/opencv/opencv-python) headless 5.1.0.95、[pySerial](https://github.com/pyserial/pyserial) 3.5 由用户环境安装。各组件与其二进制依赖适用各自发布包内的许可和声明。
- [Arduino-ESP32](https://github.com/espressif/arduino-esp32/releases/tag/3.3.12)、ESP-IDF 与 Arduino CLI 为外部构建依赖。固件二进制另供实验复验。该源码包不分发工具链、原厂 SDK、私有工程、设备配置或生产凭据。
- CRSF 字段定义参考 [TBS CRSF specification](https://github.com/tbs-fpv/tbs-crsf-spec/blob/main/crsf.md)。解析器独立实现。

# D01 ｜ 凌渊中继器外观模型

![LY 斜视](../../elrs_demo/web/relay.png)

[FreeCAD 源模型](凌渊LY－中继器概念外观.FCStd) · [STEP 交换文件](凌渊LY－中继器概念外观.step) · [几何参数](LY.spec.json) · [复核记录及文件摘要](复开核查.json)

## 这份模型包含什么

主体造型、饰面与识别条、顶部标志、侧饰和顶盖纹理分组保存。用 FreeCAD 1.1.4 打开原生文件，展开模型树，选中部件按空格可切换显示。只需查看外形时可导入 STEP。

| 视角 | 图像 |
|---|---|
| 前侧低视角 | ![前侧](../../docs/images/front.png) |
| 顶部 | ![顶部](../../docs/images/top.png) |

图片为 Blender 5.2.3 基于 FreeCAD 模型的光照渲染。发光条为材质效果，尺寸只用于场景比例。纯外观模型不具备可装配的内腔或功能接口，没有承载、工具可达性、公差、热设计、防水或成型试验数据。请勿直接用于生产。

## 从源参数重建

在 Windows PowerShell 中从本目录运行，替换为实际安装路径。使用全新输出目录，避免覆盖已核对的文件。

```powershell
.\重建.ps1 -Destination "$env:TEMP\LY-D01-A" -FreeCAD "$env:USERPROFILE\Apps\FreeCAD-1.1.4" -Blender "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"
```

1. [build.py](build.py) 按规格生成 BRep 实体，分别导出 FCStd 与 STEP。程序从磁盘复开源模型，核对每个实体的有效性。
2. 读取 STEP，与原生模型对照六个包围盒边界，差值要求小于 0.001 mm。对包围盒三轴交叠均大于 0.0001 mm 的实体对求交，记录大于 0.00001 mm³ 的交叠。
3. 复开的模型生成 surface.json。[render.py](render.py) 使用同一份三角网格生成 shell.png、front.png、top.png，分别对应仓库中的 relay.png、front.png、top.png。视角变化不改变几何。
4. 新生成文件可能因时间、内部标识和软件版本而具有不同摘要。请用发布记录核对下载件，用实体数、外廓和重叠记录核对重建结果。

[返回首页](../../README.md)

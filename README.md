# rdk-demo · RDK 开发案例库

用一块 RDK X5、双目相机和触摸屏做一只抱屏熊猫。可以单独装软件，也可以从打印外壳开始。

| [团子相机 · 软件](software/001-panda-x5/) | [抱屏熊猫 · 外壳](hardware/001-panda-x5/) |
| --- | --- |
| [![团子相机五个应用的触屏主页](software/001-panda-x5/images/home_status.png)](software/001-panda-x5/) | [![抱屏熊猫 A5.6 外壳 CAD 效果图](hardware/001-panda-x5/images/cover.png)](hardware/001-panda-x5/) |
| **SW-001**　触屏和手势控制，五种 AI 演示 | **HW-001**　A5.6 试配版，含 STEP、STL 和 3MF |

## 你现在想做什么？

| 手头的条件 | 第一步 | 做完能看到什么 |
| --- | --- | --- |
| 已有团子相机 | [跟着演示一分钟](software/001-panda-x5/demo.md) | 比 V 进入，拇指左右切换，张开手掌回主页 |
| 已有 X5 和可用的双目相机 | [检查配置并安装](software/001-panda-x5/install.md) | 五个入口、深度对照、人体骨架和运行状态 |
| 还没买屏幕 | [微雪官方商城 · 3.5inch RPi LCD (F)](https://www.waveshare.net/shop/3.5inch-RPi-LCD-F.htm) | 选货号 **30896**，配 ST7796S 显示驱动和 GT911 电容触控 |
| 屏幕还没点亮 | [核对 LCD (F) 接线和触控](software/001-panda-x5/rdk-lcd35f/) | 480 × 320 横屏桌面和 GT911 触控 |
| 要打印外壳 | [选整机或单盖工程](hardware/001-panda-x5/) · [五页装配手册](hardware/001-panda-x5/assembly-guide.pdf) | 第一次制作选整机 8 件，已有完好 A5.4 前壳可选单盖 |
| 先在电脑看代码 | [下载仓库 ZIP](https://github.com/xuguosheng110/rdk-demo/archive/refs/heads/main.zip) · [离线检查](#离线检查) | 不接开发板也能验证资料与部分控制逻辑 |

**装壳前先量镜头中心距。** HW-001 图纸按 30 mm 设计，SW-001 实测模组约 32 mm。请核对开孔、固定耳与排线空间，不能仅凭相机名称判断能否装入。深度校正需要本机标定。A5.6 完成几何检查和离线切片，整机试装仍待验收。

## 一分钟体验

1. 点「双目深度」，在镜头前移动带字的盒子。左边看画面，右边看远近，近处偏暖，远处偏蓝。
2. 拇指向右切到「目标检测」，再切到「人体姿态」。举手比 V，看右侧放大的指关节。
3. 张开手掌回首页。右下角的「人脸识别」支持自愿参与的昵称迎宾。临时访客默认保留 10 分钟，长期保存需要主动勾选。

## 离线检查

在解压后的仓库根目录用 Python 3.10 或更新版本运行，无需联网、打印机或开发板。

```sh
python3 tools/verify.py
```

看到 `HW-001 OK` 与 `SW-001 OK` 表示文件、相对链接和离线测试通过。硬件试装、相机校正和 BPU 推理需另行实测。

[软件索引](software/) · [硬件索引](hardware/) · [硬件发布包](https://github.com/xuguosheng110/rdk-demo/releases/tag/panda-a5.6-rc1) · [更新记录](CHANGELOG.md) · [贡献指南](CONTRIBUTING.md) · [案例模板](docs/case-template.md)

原创设计、代码和文档采用 [MIT 许可](LICENSE)。外部模型、系统组件和厂商资料遵循各自许可，见[软件来源说明](software/001-panda-x5/sources.md)。

# 在 X5 上安装或升级

[返回 SW-001](README.md) · [先看操作效果](demo.md) · [模型清单](sources.md)

本例面向已能运行 TROS 双目的 RDK X5 桌面系统。请使用**桌面登录用户**打开终端，应用安装不需要 sudo。屏幕驱动和相机标定单独配置。安装会替换同名的三个用户服务并启动应用，临时访客会随旧进程退出而清空。

## 准备板端环境

| 检查项 | 验证时的条件 |
| --- | --- |
| 系统 | RDK X5 V1.0，系统 3.5.0，Ubuntu 22.04，XFCE/X11，显示号 `:0`，Python 3.10 |
| 相机 | 双 SC132GS，MIPI 通道 2 和 0，LPWM 同步，GDC 校正，544 × 448 NV12，15 帧/秒 |
| 图形 | 480 × 320 横屏。[微雪 LCD (F) 官方购买 · 货号 30896](https://www.waveshare.net/shop/3.5inch-RPi-LCD-F.htm) · [接线与触控配置](rdk-lcd35f/) |
| 系统组件 | [TROS Humble](https://developer.d-robotics.cc/tros_doc/tros?v=3.5.0&p=RDK+X5)、X5 DNN 头文件及 libdnn、板载 pydev_demo、[板载模型及版本](sources.md) |
| 本机标定 | `~/.local/share/rdk-stereo/stereo_local.yaml`，来自自己的相机。已有文件请保留，新模组见[读取与核对](rdk-stereo/) |

先确认系统镜像内已有厂商组件。下面的 Ubuntu 包只用于补齐常规编译和桌面依赖。已满足时跳过。

```sh
sudo apt update
sudo apt install git g++ python3-numpy python3-opencv python3-pil.imagetk \
  python3-tk python3-cryptography fonts-noto-cjk icu-devtools
```

使用系统 Python，保留厂商提供的 OpenCV 和 BPU 软件栈。OpenCV 需包含 `FaceDetectorYN`。如果检查不通过，先核对镜像版本及 `/usr/bin/python3` 实际导入的模块。

## 下载与检查

首次下载在任意可写目录执行。已经克隆的用户在仓库根目录执行 `git pull --ff-only`，然后进入相同的案例目录。

```sh
git clone --depth 1 https://github.com/xuguosheng110/rdk-demo.git
cd rdk-demo/software/001-panda-x5
python3 fetch_models.py
python3 deploy.py check
```

下载脚本仅访问两个固定版本的上游模型，先验证 SHA-256 再写入。已有文件不匹配时会停止。离线环境可把已核对版本的 `faceID.hbm` 和 `yunet.onnx` 放到同一个目录，也可以直接复用此前展机的模型目录。用下面两行替代上面的下载和检查。

```sh
python3 fetch_models.py --from-dir "$HOME/.local/share/rdk-fair/models"
python3 deploy.py check
```

看到两个模型的 `OK` 以及「基础检查通过」即可继续。检查只核对声明的文件、包和服务定义，不会打开相机或重启服务。它不能判断镜头朝向、接线或标定精度。

## 安装并启动

确认没有其他相机程序占用两路 MIPI。以下命令在案例目录执行，安装与升级使用同一入口。

```sh
python3 deploy.py install --autostart
systemctl --user status rdk-stereo rdk-stereo-camera --no-pager
```

安装先在临时目录编译 FaceID 接口、核对模型，再切换应用并启动用户服务。请记下输出的回退命令。加 `--autostart` 会安装 XFCE 登录启动项。仅想手动启动时省略它，已有启动项会保留。

**预期现象**　上面两个服务处于 active，屏幕出现五张卡片。点「双目深度」等待几秒，左右应分别出现现场画面与伪彩深度。主页下深度服务处于 inactive 属于正常现象。更多操作见[一分钟演示](demo.md)。

公开安装器不新建桌面快捷方式。手动启动执行 `systemctl --user start rdk-stereo`。外部屏幕或自定义桌面会话请先确认显示号为 `:0`。

- 程序和配套模块位于 `~/.local/share/rdk-panda/app/`，安装后无需从 Git 工作区启动。
- 用户服务位于 `~/.config/systemd/user/`。安装涉及 `rdk-stereo.service`、`rdk-stereo-camera.service`、`rdk-stereo-depth.service`。可选登录项为 `~/.config/autostart/rdk-stereo.desktop`。
- 脚本不安装驱动，不修改标定或 EEPROM，也不复制访客库。升级沿用当前用户的独立长期库，注意[数据管理](sources.md#访客数据)。

## 诊断与回退

| 现象 | 先检查 |
| --- | --- |
| 屏幕没亮或触控错位 | 先确认 X11 桌面，再查 [SPI 和触摸服务](rdk-lcd35f/)。如果外接显示器，注意缩放和黑边 |
| 有菜单但相机无画面 | 检查通道 2、0、标定路径、相机占用和采集日志 |
| 只有左边有画面 | 在深度页检查深度服务与 StereoNet V2.5 模型，查看[配对条件](rdk-stereo/) |
| 手势不切页 | 看「状态」内开关、完整手型和模型同步。切换后先放下手再做下一个动作 |
| 有框但没有姓名 | 访客库检查保存方式。保持单人正脸，先排除过远、遮挡或临时记录到期 |
| 提示长期库不可用 | 保留原文件和密钥，检查当前登录用户与文件权限。不要生成新密钥覆盖旧密钥 |

```sh
journalctl --user -u rdk-stereo -u rdk-stereo-camera -u rdk-stereo-depth -n 40 --no-pager
systemctl --user stop rdk-stereo
systemctl --user start rdk-stereo
```

第一行查看日志。后两行分别停止与启动，按需执行。取消登录自启可在 XFCE 的「会话和启动」中取消勾选「团子相机」。

**恢复上一版**　运行安装时输出的 `python3 deploy.py rollback backup-年月日-时分秒`，把最后一项换成实际快照名。忘记名称时，查看 `cat ~/.local/share/rdk-panda/app/.snapshot`。快照放在 `~/.local/share/rdk-panda/`，只允许按升级逆序恢复。回退恢复上一次的程序、相关用户服务和本次变更过的登录项。首次安装前没有这些文件时会移除本次安装的入口。回退不会删除长期访客。

# 微雪 3.5inch RPi LCD (F) 与 GT911

[返回安装指南](../install.md) · [驱动参数](rdk-lcd35f.default) · [外壳装配](../../../hardware/001-panda-x5/)

**[微雪官方商城购买 3.5inch RPi LCD (F)](https://www.waveshare.net/shop/3.5inch-RPi-LCD-F.htm)** · 货号 **30896**。商品页标注的 320 × 480 是竖屏分辨率，本例横屏使用 480 × 320。

适用 RDK X5、Ubuntu 22.04、X11、原厂默认桌面账号 sunrise。驱动镜像本机桌面，使用 ST7796S 和 GT911。已有正常显示和触控时无需重新安装。

## 接线与前提

按[微雪 F 款资料](https://docs.waveshare.net/3.5inch_RPi_LCD_F/User-Guide-Raspberry-Pi/)核对 40 针排针方向，断电后插接。下表使用物理脚号。系统需已启用对应的 SPI、I²C 和 GPIO，设备映射见 [X5 SPI 显示示例](https://d-robotics.github.io/rdk-course-demos/beginner/x5/spi-display/)。

| 用途 | 物理脚 | 本例 |
| --- | --- | --- |
| GT911 | 3、5 | I²C5，优先 0x5d，兼容 0x14 |
| 背光、复位、命令选择 | 12、13、15 | 对应驱动中的 BL、RST、DC |
| SPI 数据、时钟、片选 | 19、23、24 | `/dev/spidev1.1` |

先确认 `ls -l /dev/spidev1.1 /dev/i2c-5 /dev/gpiochip*` 正常。显示用户需要 SPI 和 GPIO 权限。触摸服务打开 uinput 后降权到 sunrise，系统需有 i2c 用户组。非默认账号需同步适配两个 service 的用户和 HOME，以及 [rdk-touch35f.c](rdk-touch35f.c) 的降权用户。

## 首次安装

仅用于没有其他驱动占用该屏的系统。以下步骤写入系统服务，需要管理员权限。若已安装同名驱动，请先保存原服务和配置。Ubuntu 22.04 使用 libgpiod 1.x。

```sh
cd rdk-lcd35f
sudo apt install build-essential pkg-config libgpiod-dev libpixman-1-dev libx11-dev \
  x11proto-dev libxtst6 libxdamage1 libxfixes3 x11-xserver-utils
make && make check
```

两组触控检查都输出 PASS 后继续。测试仅向管道发送事件。

```sh
sudo install -d /opt/rdk-lcd35f
sudo install -m755 rdk-lcd35f rdk-touch35f rdk-screen35f /opt/rdk-lcd35f/
sudo install -m644 rdk-lcd35f.service rdk-touch35f.service /etc/systemd/system/
sudo install -m644 rdk-lcd35f.default /etc/default/rdk-lcd35f
sudo systemctl daemon-reload
sudo systemctl enable --now rdk-lcd35f rdk-touch35f
systemctl status rdk-lcd35f rdk-touch35f --no-pager
cd ..
```

未接外屏时桌面调整为 480 × 320。接入 HDMI 时保留原分辨率并等比缩放。请观察屏幕是否显示桌面，依次点四角和中间，确认方向和位置。

## 刷新与触摸排查

- 本例配置为 25 MHz、像素 16 位、检查间隔下限 15 ms。若出现花屏，在 `/etc/default/rdk-lcd35f` 中改用 `LCD_WORD_BITS=8` 与 `LCD_HZ=12000000`，再执行 `sudo systemctl restart rdk-lcd35f`。
- 触控单轴反向时检查 `TOUCH_FLIP_X`、`TOUCH_FLIP_Y`，横屏默认值依次是 0 和 1。调整后执行 `sudo systemctl restart rdk-touch35f`。
- 在名为 `RDK Stereo` 的演示窗口里按下时立即响应。桌面保留轻点、拖动和长按约 1 秒模拟右键。无触点时轮询等待 5 ms，有触点时为 3.5 ms，这两个值不代表端到端延迟。
- 强制重绘用 `sudo systemctl reload rdk-lcd35f`。检查日志用 `journalctl -u rdk-lcd35f -u rdk-touch35f -n 30`。停用本套驱动用 `sudo systemctl disable --now rdk-touch35f rdk-lcd35f`。

# 双目采集与本机标定

[安装指南](../install.md) · [深度滤波](depth_filter.py) · [采集服务](rdk-stereo-camera.service)

先在当前系统上跑通原厂双目样例，确认两幅画面朝向、左右眼顺序、同步和分辨率。参考 [TROS](https://developer.d-robotics.cc/tros_doc/tros?v=3.5.0&p=RDK+X5) 和 [StereoNet](https://developer.d-robotics.cc/rdk_doc/Robot_development/boxs/spatial/hobot_stereonet/)。已有可用的 `~/.local/share/rdk-stereo/stereo_local.yaml` 时跳过下面的读取步骤。

## 新模组先确认格式

[read_calibration.py](read_calibration.py) 仅适配本例验证过的 **SZSYHTLt** 格式、双 SC132GS、1088 × 1280 单眼校正画幅。该模组标定平移向量的模约 32 mm。外壳开孔的 30 mm 是机械尺寸，不能拿来替换外参。其他模组应使用厂商适配的标定文件。

验证用接法在 I²C6 总线地址 0x50。脚本通过 `i2ctransfer` 发送偏移地址，再分三次读取各 64 字节，不写 EEPROM 数据。先确认相机型号、总线和设备地址，停止其他占用相机的程序。需要 i2c-tools 和设备读写权限。在 SW-001 目录执行，先生成临时文件。

```sh
(
  set -eu
  umask 077
  d="$HOME/.local/share/rdk-stereo"
  mkdir -p "$d"
  test ! -e "$d/stereo_local.yaml"
  tmp=$(mktemp -d)
  python3 rdk-stereo/read_calibration.py --bus 6 "$tmp/stereo_local.yaml"
  printf '候选文件 %s\n' "$tmp/stereo_local.yaml"
)
```

核对脚本输出的基线、第一幅图对应的镜头、旋转方向、内参和校正尺寸。遇到校验错误或基线明显不符时停止。确认无误后将候选路径代入下方命令，仅在正式文件不存在时复制。

```sh
cp -n /替换为候选目录/stereo_local.yaml "$HOME/.local/share/rdk-stereo/stereo_local.yaml"
```

## 启动后怎么判断

两路相机共用本机 ROS 2 域 35。采集通道 2、0，启用 LPWM 和 GDC，输出 NV12。进入深度页后再启动 StereoNet。用另一终端检查话题，按 Ctrl+C 停止观测。

```sh
source /opt/tros/humble/setup.bash
export ROS_DOMAIN_ID=35 ROS_LOCALHOST_ONLY=1
ros2 topic list
ros2 topic hz /StereoNetNode/stereonet_depth
```

应有 `/image_left_raw`、`/image_right_raw` 和深度页的 `/StereoNetNode/stereonet_depth`。显示程序只配对时间差小于 4 ms 的帧，深度输入为 mono16 或 16UC1。确认左右眼中同一物体的对应点高度接近，再用有纹理的物体近远移动。反光、遮挡和无纹理区域可能出现空洞。

`depth_filter.py` 在显示端减少静止区域的抖动，保留原始 ROS 深度输出。可运行 `python3 rdk-stereo/test_depth_filter.py` 测试单帧毛刺、运动和无效像素。显示颜色只表示相对远近，未验证绝对测距精度。

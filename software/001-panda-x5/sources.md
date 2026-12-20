# 依赖、数据与验证记录

[案例首页](README.md) · [安装与回退](install.md) · [演示操作](demo.md)

## 模型来源

原始程序在 X5 系统 3.5.0、Ubuntu 22.04 和 TROS Humble 上验证。下面列的是验证环境和第三方来源。仓库不分发模型、设备镜像、访客文件或 EEPROM 镜像。上游模型和实现遵循各自许可，转发或商用前请查阅对应条款。

[验证环境清单](environment.json) 记录系统、TROS 包版本和板载模型路径。[外部模型清单](rdk-fair/models/SHA256SUMS.txt) 锁定另外下载的两份文件。没有留存厂商镜像内全部权重的校验值及 pydev_demo 的精确构建版本。安装检查核对这些板载文件是否存在，不能证明其内容与验证机逐字节相同。

| 功能 | 版本或来源 | 输入与用途 |
| --- | --- | --- |
| 采集与深度 | mipi_cam 2.5.2、hobot_stereonet 2.5.5，板载 `DStereoV2.5_int16_544_448_96.bin` | 双路 544 × 448 NV12，输出相对深度 |
| 检测与分割 | 板载 `/app/pydev_demo` 的 YOLO11n detect / seg 样例与 BPU 权重，参见 [Ultralytics](https://github.com/ultralytics/ultralytics) | 640 × 640 NV12 |
| 人体与手势 | [人体](https://developer.d-robotics.cc/tros_doc/boxs/body/mono2d_body_detection) 2.4.2、[手部](https://developer.d-robotics.cc/tros_doc/boxs/body/hand_lmk_detection) 与[手势](https://developer.d-robotics.cc/tros_doc/boxs/body/hand_gesture_detection) 2.4.1 | 左眼补边至 960 × 544，19 个人体点，21 个手部点 |
| 人脸定位 | [OpenCV Zoo · YuNet](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet)，`face_detection_yunet_2023mar.onnx` | 小图定位，原图取人脸 |
| 人脸特征 | [D-Robotics FaceID](https://github.com/D-Robotics/faceid/tree/1d2dee111b813cf6bf45373f6a9859e2c4e3fc02)，`config/x5/faceID.hbm` | 128 × 128 NV12，X5 上使用 hbDNNRoiInfer，输出 128 维特征 |

[下载器](fetch_models.py) 使用固定的上游提交，核对[模型校验值](rdk-fair/models/SHA256SUMS.txt)。其他模型路径见[安装检查](deploy.py)。板载样例或文件名随镜像变化时，请先核对兼容性。

- YuNet 的[模型目录许可](https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/LICENSE) 为 MIT。FaceID [上游仓库许可](https://github.com/D-Robotics/faceid/blob/1d2dee111b813cf6bf45373f6a9859e2c4e3fc02/LICENSE) 为 Apache-2.0。
- YOLO 系列请核对 [Ultralytics 的许可说明](https://www.ultralytics.com/license)及板载样例所附条款。厂商转换权重、TROS 包和 DNN 运行时的二次分发范围未逐项确认，本例仅引用本机安装路径，不对这些资产另行授权。

## 访客数据

- 本地单人匹配，三帧一致性阈值 0.68，余弦匹配阈值 0.76，候选分差小于 0.05 时等待重试。参数面向演示，没有测量真实环境中的误识率和拒识率。
- 临时记录仅保留在进程内存。本人主动勾选后，姓名和特征由 Python cryptography 的 Fernet 加密。数据在 `~/.local/share/rdk-fair-private/guests.enc`，密钥在 `~/.config/rdk-fair/guests.key`。创建文件时权限为 0600。两者都在板端，同一账号或系统管理员可以访问，请妥善保管设备。
- 长期库无法读取时会提示并保留原文件，仍可临时体验。密钥丢失无法恢复。请使用触屏访客库删除指定人员。不要将文件、访客姓名或现场照片附到 Issue。
- 不录制相机图像，不把人脸数据发送到网络。ROS 2 配置为仅本机通信，域 35。模型下载需单独联网或采用离线导入。

## 如何验证

在仓库根目录运行 `python3 tools/verify.py`。在已执行安装、具备板载样例的 X5 上，可从 SW-001 目录进一步验证。先停止现场演示以释放 BPU，离开展台时请留意临时访客会被清空。测试从源码目录读取人脸模型和动态库。

```sh
source /opt/tros/humble/setup.bash
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 rdk-stereo/test_depth_filter.py
cd rdk-fair
g++ -O2 -std=c++17 -fPIC -shared -Wall -o face_roi.so face_roi.cpp -ldnn
python3 -B test_controls.py
python3 -B test_samples.py
python3 -B test_face_workflow.py
python3 -B test_pose.py
```

人脸测试使用 TROS 自带的 `face_landmarks_detection/config/image.png` 和临时目录。姿态测试依赖 `hand_lmk_detection`、`mono2d_body_detection` 与 `gesture_control/images` 的样例，使用独立 ROS 域 87。预期各项输出 PASS，无需采集访客画面。

| 条件 | 预期与实测 | 范围 |
| --- | --- | --- |
| X5 实机运行展示版 | 五个入口、触屏、相机与手势服务正常，480 × 320 主页可见 | 已验证应用，未在新板上从零验收公开安装器 |
| X5 板载拇指裁剪图与镜像 | 四组方向均符合操作者视角，每次保持只触发一次 | 直接给定手部框，未覆盖真人遮挡与站位 |
| X5 样例连续送帧 | 第三帧完成入库，连续 23 帧显示姓名，移走后清除。重新加载长期库可再次匹配 | 独立测试库，非真人准确率或断电可靠性测试 |
| 电脑离线测试 | 五项循环、手势防抖、保存选项、权重校验、模拟安装回退及失败恢复 | 无真实 systemd 切换或 BPU |
| LCD 与触控 | Linux 下编译，管道测试轻点、长按、拖动、多指与坐标转换 | 真实刷新和触控响应受硬件与负载影响 |
| 机械与测距 | 请按每台设备复核 | A5.6 组合装配与绝对深度精度待实测 |

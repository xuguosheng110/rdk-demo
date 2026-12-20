# rdk-demo · RDK 开发案例库

收集可独立复现的 RDK 硬件设计、软件示例和软硬件组合方案。每个案例都注明适配范围、操作步骤、验证状态和已知限制。

## 从这里开始

| 编号 | 案例 | 平台 | 当前状态 | 资料 |
|---|---|---|---|---|
| HW-001 | [抱屏熊猫桌面外壳](hardware/001-panda-x5/) | RDK X5 · LCD (F) · 双目 | A5.6 试配版 | [五页装配手册](hardware/001-panda-x5/assembly-guide.pdf) · [下载发布包](https://github.com/xuguosheng110/rdk-demo/releases/tag/panda-a5.6-rc1) |

[![桌面外壳正面与拆盖示意](hardware/001-panda-x5/images/overview.png)](hardware/001-panda-x5/)

**第一次制作**可从案例页选整机 8 件工程。**已经有 A5.4 前壳**且承力台阶完好时，可单独更换 A5.6 后盖。此版本完成了几何检查和离线切片，整机实物验收仍待完成。

## 目录与维护

- [hardware](hardware/) 按案例收录结构源文件、打印件、物料和试装记录。
- [software](software/) 为后续软件案例预留，目前没有已发布的软件。
- 综合方案按主要交付物归档，在案例页互链硬件与软件版本。
- [贡献指南](CONTRIBUTING.md) · [案例模板](docs/case-template.md) · [版本记录](CHANGELOG.md)

在仓库根目录运行 `python3 tools/verify.py` 可离线校验案例文件、3MF 物件数量和检查记录，无需连接打印机。

本仓库为社区案例合集。原创设计文件、文档、代码统一采用 [MIT](LICENSE) 许可。外部链接指向的厂商资料及第三方产品不包含在本仓库的许可范围内。

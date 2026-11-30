# 第三方组件与许可声明（Third-Party Notices）

本软件基于若干开源项目构建。以下列出所用第三方组件及其许可证，分发时请保留相应版权与许可声明。

## 本项目自身代码

- **简播（JianBo）**：`player/`、`launcher.py`、`gen_icon.py`、`build.py` 等本仓库原创代码
- 许可证：**GPLv3**（见根目录 `LICENSE`）

## 第三方运行时与库

| 组件 | 用途 | 许可证 | 来源 |
|---|---|---|---|
| PySide6 (Qt for Python) | 界面框架、窗口与控件 | LGPLv3 | https://www.qt.io/licensing/ |
| libmpv（mpv 内核） | 视频解码、渲染、音视频同步、字幕 | mpv 库本体 LGPLv2.1+；随附的 Windows 构建链入 GPL 组件，整体按 GPLv3 分发 | https://mpv.io/ |
| FFmpeg | 截取动图 GIF 时的后台编码 | GPLv3（本构建启用 `--enable-gpl` 及 libx264/libx265 等 GPL 编码器） | https://ffmpeg.org/legal.html |
| python-mpv | libmpv 的 Python 绑定 | MIT | https://github.com/jaseg/python-mpv |

## 许可证要点说明

- **GPLv3**：本项目随附的 FFmpeg 与 libmpv 构建为 GPL 授权作品，因此整个可分发程序作为衍生作品按 **GPLv3** 发布；用户获得本程序即有权获取对应源码并按 GPLv3 条款再分发。
- **LGPLv3（PySide6）**：以动态链接方式使用，未修改 Qt 库本体；分发时保留许可证文本，用户可替换该库。
- **MIT（python-mpv）**：保留版权声明与许可声明即可。

## 二进制运行库不随源码仓库分发

为避免仓库体积过大并遵守各组件分发要求，`bin/` 目录下的 `libmpv-2.dll`、`ffmpeg.exe` 等预编译二进制**不纳入 Git 源码仓库**。自行构建时，请从对应项目的官方发行渠道获取匹配版本并放入 `bin/mpv`、`bin/ffmpeg` 目录：

- mpv / libmpv：https://mpv.io/installation/
- FFmpeg Windows 构建：https://www.gyan.dev/ffmpeg/builds/

> 注意：若更换为 **LGPL 版** FFmpeg / mpv 构建，需自行核对其许可与功能差异。

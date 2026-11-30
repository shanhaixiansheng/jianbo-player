# 简播（JianBo）

![License](https://img.shields.io/badge/License-GPL--3.0-blue)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Qt](https://img.shields.io/badge/Qt-PySide6-41CD52)
![mpv](https://img.shields.io/badge/mpv-libmpv-E64A19)
![Version](https://img.shields.io/badge/Version-1.0.0-orange)
[![Release](https://img.shields.io/badge/Download-v1.0.0-blue)](https://github.com/shanhaixiansheng/jianbo-player/releases/latest)

基于 **PySide6 + libmpv** 的 Windows 本地轻量视频播放器：mpv 内核进程内嵌入，硬件加速解码、启动快、关闭后无后台残留。支持播放列表、倍速、外挂/内嵌字幕、播放进度记忆、A-B 循环、逐帧步进、当前帧截图与动图 GIF 截取、画面比例/旋转、沉浸式自动隐藏界面与深浅主题切换。纯本地运行，不联网、不收集数据，可注册为系统默认播放器。

- **版本**：1.0.0
- **许可证**：[GPLv3](LICENSE)
- **更新日志**：[CHANGELOG.md](CHANGELOG.md)
- **性能测试**：[docs/性能测试.md](docs/性能测试.md)
- **预编译包**：Windows 免安装版见 [Releases](https://github.com/shanhaixiansheng/jianbo-player/releases/latest)
- **第三方组件**：见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
- **定位**：本地视频查看工具，纯本地运行，不联网、不收集数据。

## 界面预览

> 下图为简播主界面，包含菜单栏、播放列表、进度条、倍速、字幕与音量等控件。

![简播主界面](docs/screenshot-main.png)


## 一、目录结构
```
播放器开发/
├── launcher.py            # 打包入口
├── requirements.txt       # Python 依赖
├── build.py               # PyInstaller 打包脚本（含名称、图标）
├── gen_icon.py            # 图标生成脚本（蓝渐变圆角方 + 白色播放三角）
├── register-player.bat    # 注册到"打开方式"列表（含缩略图处理器）
├── 方案说明.md            # 完整技术方案与选型对比
├── THIRD_PARTY_NOTICES.md # 第三方组件与许可声明
├── CHANGELOG.md           # 版本更新日志
├── docs/
│   ├── screenshot-main.png # 主界面截图
│   └── 性能测试.md          # 多规格与长播放实测报告（素材脱敏）
├── assets/
│   ├── app.ico            # 多尺寸程序图标（16~256）
│   └── preview.png        # 图标 256 预览图
├── bin/
│   ├── mpv/               # libmpv 动态库（libmpv-2.dll + 运行依赖）
│   └── ffmpeg/            # ffmpeg.exe 静态构建（按需用于生成动图 GIF，不参与启动）
└── player/
    ├── __init__.py
    ├── main.py            # 程序入口 / 命令行参数解析
    ├── config.py          # 本地配置持久化（进度/音量/倍速/窗口/主题/最近）
    ├── mpv_player.py      # libmpv 内核封装（字幕/倍速/循环/轨道/画面/截图/资源释放）
    └── main_window.py     # 主窗口、菜单、控制栏、播放列表 UI
```

## 二、开发模式运行

> 源码仓库**不含** `bin/` 下的 mpv / FFmpeg 预编译二进制（体积大、受各自协议约束，已在 `.gitignore` 排除）。运行前需先从官方渠道获取下列运行库并放到对应目录：

| 组件 | 开发期放置目录 | 所需文件 | 官方获取渠道 |
|---|---|---|---|
| libmpv（mpv 内核） | `bin\mpv\` | `libmpv-2.dll`（连同 `d3dcompiler_43.dll`） | mpv 官方安装说明：https://mpv.io/installation/ ，取其 Windows 发行包中的动态库 |
| FFmpeg | `bin\ffmpeg\` | `ffmpeg.exe` | FFmpeg Windows GPL 构建：https://www.gyan.dev/ffmpeg/builds/ （essentials / full GPL 版），仅截取 GIF 时按需调用 |

> 上述运行库为 GPL 授权组件，整体程序按 GPLv3 分发；许可与来源对照见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。打包后二者位于 `_internal\bin\mpv\`、`_internal\bin\ffmpeg\`，目录结构需与 exe 保持完整。

```powershell
# 1. 安装依赖（当前 Python 3.10+）
pip install -r requirements.txt

# 2. 直接运行（可附带视频路径）
python launcher.py "D:\Videos\demo.mp4"
```

## 三、打包为独立软件
```powershell
python build.py
```
打包完成后产物在 `dist\简播\` 目录：
- `简播.exe`：主程序（已嵌入 `assets\app.ico` 图标）
- `register-player.bat`：双击运行即可把简播加入右键"打开方式"列表
- `_internal\bin\mpv\`：播放器内核，需与 exe 保持目录结构完整，不要单独移动 exe
- `_internal\bin\ffmpeg\`：动图生成用的 ffmpeg.exe，仅在截取 GIF 时按需调用

## 四、设置为系统默认播放器
### 方式一：Windows 设置界面（推荐，系统合规）
1. 打包完成后打开 `dist\简播\简播.exe` 一次；
2. 打开 **设置 → 应用 → 默认应用**；
3. 在搜索框输入视频格式（如 `.mp4`），逐项点击当前默认应用，选择"简播"；
4. 常见需关联格式：`.mp4 .mkv .mov .avi .flv .webm .m4v .ts .m2ts .wmv .rmvb`。

### 方式二：运行注册脚本 / 右键"打开方式"
1. 双击 `register-player.bat`（脚本位于 exe 同级目录），把简播加入"打开方式"列表，无需管理员权限；
2. 或右键任意视频文件 → **打开方式 → 选择另一个应用**，浏览选择 `简播.exe`，勾选"始终使用此应用打开 .xxx 文件"。

## 五、功能与快捷键说明
### 功能
- **播放列表**：右侧列表展示已加载视频；支持多选文件、打开/拖入文件夹（递归子目录）、拖拽文件到窗口；单击或双击即可切换，播完自动播放下一个，可手动上一个/下一个；重复文件自动去重；列表项显示时长与分辨率。
- **倍速播放**：控制栏下拉框选择 0.5 / 0.75 / 1.0 / 1.25 / 1.5 / 2.0 倍速，退出后记忆倍速。
- **外挂字幕**：点击"字幕"按钮加载 srt / ass / ssa / sub / vtt 外挂字幕；菜单可切换内嵌字幕轨、调整字幕大小与位置、显隐字幕。
- **记忆播放进度**：每个文件的播放位置自动保存到本地配置，下次打开同一视频续播；已播到结尾的文件不记忆。
- **循环模式**：不循环 / 列表循环 / 单个视频循环，控制栏按钮或"播放"菜单切换。
- **A-B 循环**：按 R 依次设 A 点、B 点，区间反复播放；再按一次清除。
- **逐帧步进**：Shift+→ / Shift+← 一帧前进 / 后退。
- **截图**：按 C 将当前帧保存到视频目录下的"简播截图"文件夹，文件名带视频名与时间戳。
- **截取动图 GIF**：按 G（或"播放 → 截取动图 GIF"），从当前位置起截取指定秒数生成 GIF，保存到视频目录下的"简播动图"文件夹；后台调用 ffmpeg，不阻塞播放。
- **画面调节**："画面"菜单切换比例（原始 / 16:9 / 4:3）与旋转（0/90/180/270°）。
- **沉浸式观看**：进入全屏/最大化且正在播放时，菜单栏、播放列表、状态栏与底部控制栏**立即隐藏**（控制栏以半透明浮层叠在画面底部，淡出淡入平滑过渡，不挤压视频画面）；暂停时界面常显。移动鼠标、单击画面或按任意按键即刻唤回，并重新计时 3 秒；单击画面播放/暂停，双击退出全屏，Esc 退出沉浸式。
- **播放列表侧栏把手**：列表左缘有一条三角把手，单击即可收起/展开列表，左右拖动可调整列表宽度（140–360px）。
- **控制栏与列表点击隔离**：底部控制栏、侧栏把手、播放列表内的点击/双击由各自控件直接拦截，不会冒泡到视频画面，因此点按钮、拖进度条、点列表项或把手都不会误触发画面暂停或双击全屏；只有点击视频画面区域才切换播放/暂停与全屏。控制栏按钮图标统一渲染为白色，在深色半透明浮层上清晰可见。
- **最近打开**："文件 → 最近打开"快速重开近期视频。
- **时间定位**："播放 → 输入时间定位"，支持 mm:ss 或秒数。
- **界面偏好**：音量、倍速、窗口大小位置、深浅主题、循环模式均自动记忆；"视图"菜单可切换深浅主题、显示/隐藏列表。

### 快捷键
| 按键 | 功能 |
|------|------|
| 空格 | 播放 / 暂停 |
| ← / → | 快退 / 快进 5 秒 |
| Shift+← / Shift+→ | 上一帧 / 下一帧 |
| ↑ / ↓ | 音量 + / - 10% |
| N / P | 下一个 / 上一个视频 |
| S | 字幕显示 / 隐藏 |
| R | 设置 / 清除 A-B 循环点 |
| C | 截图 |
| G | 截取动图 GIF |
| L | 循环模式轮换 |
| 1 – 9 | 跳转到 10% – 90% 进度 |
| Ctrl+O | 打开视频文件 |
| 单击画面 | 播放 / 暂停 |
| 双击画面 | 全屏 / 退出全屏 |
| F | 全屏 / 退出全屏 |
| Esc | 退出沉浸式（全屏 / 最大化还原） |

## 六、核心行为说明
1. **无后台残留**：libmpv 以动态库形式嵌入主进程，关闭主窗口时 `terminate` 释放解码与渲染资源，不驻留托盘、不开外部守护进程；任务管理器中关闭后无独立播放进程残留。
2. **硬件加速**：内核参数 `hwdec=auto-safe`，自动调用显卡硬解（NVIDIA NVDEC / DXVA2 / D3D11VA），失败自动回退软解。
3. **编码覆盖**：继承 mpv/FFmpeg 全量解码，支持 H.264、H.265(HEVC)、AV1、VP9、10bit、HDR 及常见封装格式。
4. **界面主题**：浅色 / 深色两套 Windows 风格，可在"视图"菜单切换，主题随配置记忆；视频画面区域保持黑色。
5. **本地配置**：进度、音量、倍速、窗口、最近打开等保存在程序目录 `data\config.json`，纯本地读写，不联网、不扫描媒体库，不影响启动速度。
6. **播放列表**：多文件/文件夹加载后，当前项高亮；单个视频循环由内核处理，其余模式播完按列表顺序连播，可手动上一个/下一个切换。

## 七、常见问题
### 1. 启动提示“找不到 libmpv-2.dll”
开发环境检查 `bin\mpv\libmpv-2.dll`；打包后确认 `_internal\bin\mpv\libmpv-2.dll` 目录完整，不要单独移动 exe。

### 2. 视频有画面无声音
- 检查系统音量与播放器音量滑块；
- 本播放器定位为本地查看工具，默认播放第一条音轨，不提供音轨切换。

### 3. 高码率 4K 视频卡顿
- 确认显卡驱动正常，硬解已生效；
- 可在 `mpv_player.py` 的 `MPV(...)` 选项中把 `vo` 改为 `gpu`，或 `hwdec` 改为 `d3d11va` 尝试。

### 4. 某编码仍无法播放
该编码属于 FFmpeg 未覆盖的私有编码（如部分专业监控封装），可更新 mpv 内核版本：替换 `bin\mpv` 目录为最新 Windows 构建即可。

### 5. 资源管理器里视频显示程序图标、看不到封面缩略图
- **成因**：Windows 资源管理器的视频封面由系统"缩略图处理器"（Thumbnail Handler）生成。文件被关联到新播放器后，若该播放器没有在注册表里挂缩略图处理器，资源管理器会回退显示默认程序图标。
- **本软件处理**：`register-player.bat` 在文件后缀与程序标识（ProgID）两层都挂上了系统自带的属性缩略图处理器（`{9DBD2C50-62AD-11D0-B806-00C04FD706EC}`，shell32.dll），关联后仍复用系统能力生成封面，不破坏原有缩略图。
- **刷新**：注册后按 F5 刷新资源管理器；若仍未显示，重启资源管理器（任务管理器 → 重启"Windows 资源管理器"）或清除缩略图缓存后重进目录。
- **边界说明**：本播放器基于 Python/PyInstaller，无法把自身打包成原生 COM 缩略图处理器 DLL 去自行抽取视频帧做封面；封面生成完全依赖系统解码器与缩略图缓存。个别文件显示图标，通常是该文件索引/缓存未生成、或编码缺少系统缩略图支持，与播放器本身解码能力无关。

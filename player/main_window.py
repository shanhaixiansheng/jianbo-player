"""
主窗口：浅色/深色 Windows 风格播放界面，含视频区、底部控制栏、右侧播放列表与顶部菜单。
"""
import os
from datetime import datetime

from PySide6.QtCore import Qt, QTimer, QProcess, QEvent, QPropertyAnimation, QPoint, QPointF, QRect, QSize
from PySide6.QtGui import QKeyEvent, QMouseEvent, QDragEnterEvent, QDropEvent, QAction, QPainter, QColor, QPolygonF, QIcon, QPixmap
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QSlider, QLabel, QStyle, QFileDialog, QListWidget, QListWidgetItem,
    QComboBox, QMenu, QInputDialog, QMessageBox, QGraphicsOpacityEffect,
)

from .mpv_player import MpvPlayer, resource_base_dir
from .config import Config

APP_NAME = "简播"
APP_VERSION = "1.0.0"

VIDEO_SUFFIXES = {
    ".mp4", ".mkv", ".mov", ".avi", ".flv", ".webm", ".m4v",
    ".ts", ".m2ts", ".wmv", ".mpg", ".mpeg", ".rmvb", ".rm", ".3gp",
}
SUBTITLE_SUFFIXES = {".srt", ".ass", ".ssa", ".sub", ".vtt"}
SPEED_OPTIONS = [0.5, 0.75, 1.0, 1.25, 1.5, 2.0]
LOOP_MODES = [("none", "不循环"), ("list", "列表循环"), ("single", "单个循环")]
SUB_SCALES = [("小", 0.7), ("中", 1.0), ("大", 1.4), ("特大", 1.8)]
SUB_POSITIONS = [("顶部", 20), ("中部", 50), ("底部", 90)]
ASPECT_OPTIONS = [("原始", "no"), ("16:9", "16:9"), ("4:3", "4:3")]
ROTATE_OPTIONS = [("0°", 0), ("90°", 90), ("180°", 180), ("270°", 270)]


def format_time(seconds: float) -> str:
    """秒数格式化为 mm:ss / hh:mm:ss。"""
    if seconds is None or seconds < 0:
        return "00:00"
    seconds = int(round(seconds))
    h = seconds // 3600
    m = (seconds % 3600) // 60
    s = seconds % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


class ListHandle(QWidget):
    """播放列表侧边把手：单击收起/展开列表，左右拖动调整列表宽度。"""

    MIN_WIDTH = 140
    MAX_WIDTH = 360

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(14)
        self.setMouseTracking(True)
        self.setCursor(Qt.SplitHCursor)
        self._toggle_cb = None
        self._resize_cb = None
        self._press_x = 0
        self._dragging = False
        self._collapsed = False

    def set_toggle_callback(self, cb):
        self._toggle_cb = cb

    def set_resize_callback(self, cb):
        self._resize_cb = cb

    def set_collapsed(self, collapsed: bool):
        self._collapsed = collapsed
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(224, 224, 229))
        p.setBrush(QColor(120, 120, 128))
        p.setPen(Qt.NoPen)
        cx = self.width() / 2
        cy = self.height() / 2
        if self._collapsed:
            poly = QPolygonF([QPointF(cx - 2, cy - 5), QPointF(cx + 4, cy), QPointF(cx - 2, cy + 5)])
        else:
            poly = QPolygonF([QPointF(cx + 2, cy - 5), QPointF(cx - 4, cy), QPointF(cx + 2, cy + 5)])
        p.drawPolygon(poly)

    def mousePressEvent(self, e: QMouseEvent):
        if e.button() == Qt.LeftButton:
            self._press_x = int(e.globalPosition().x())
            self._dragging = False
        e.accept()

    def mouseMoveEvent(self, e: QMouseEvent):
        if e.buttons() & Qt.LeftButton:
            dx = int(e.globalPosition().x()) - self._press_x
            if abs(dx) > 3:
                self._dragging = True
            if self._dragging and self._resize_cb:
                self._resize_cb(dx)
                self._press_x = int(e.globalPosition().x())
        super().mouseMoveEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent):
        if e.button() == Qt.LeftButton and not self._dragging and self._toggle_cb:
            self._toggle_cb()
        self._dragging = False
        super().mouseReleaseEvent(e)


class _ChromeWidget(QWidget):
    """控制栏悬浮容器：内部点击直接拦截，不向主窗口冒泡，避免误触发画面暂停 / 双击全屏。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._chrome_wake = None

    def set_wake(self, cb):
        self._chrome_wake = cb

    def mousePressEvent(self, e: QMouseEvent):
        if self._chrome_wake:
            self._chrome_wake()
        e.accept()

    def mouseDoubleClickEvent(self, e: QMouseEvent):
        e.accept()


class _ChromeList(QListWidget):
    """播放列表：点击条目 / 空白不向主窗口冒泡，避免误触画面暂停与全屏。"""

    def mousePressEvent(self, e: QMouseEvent):
        e.accept()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e: QMouseEvent):
        e.accept()
        super().mouseDoubleClickEvent(e)


class PlaylistItemWidget(QWidget):
    """播放列表双行项：主行文件名，副行灰色显示所属文件夹与媒体信息。"""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(2)
        self.name_label = QLabel()
        self.name_label.setObjectName("plName")
        self.name_label.setTextInteractionFlags(Qt.NoTextInteraction)
        self.name_label.setWordWrap(False)
        self.sub_label = QLabel()
        self.sub_label.setObjectName("plSub")
        self.sub_label.setTextInteractionFlags(Qt.NoTextInteraction)
        self.sub_label.setWordWrap(False)
        layout.addWidget(self.name_label)
        layout.addWidget(self.sub_label)

    def set_name(self, text: str):
        self.name_label.setText(text)

    def set_sub(self, text: str):
        self.sub_label.setText(text)


class MainWindow(QMainWindow):
    def __init__(self, start_file: str | None = None):
        super().__init__()
        self.config = Config()
        self.player: MpvPlayer | None = None
        self.duration = 0.0
        self.current_pos = 0.0
        self.slider_pressed = False
        self.is_fullscreen = False
        self._paused = False

        # 播放列表
        self.playlist: list[str] = []
        self.current_index = -1
        self.current_path: str | None = None

        # 功能状态
        self.loop_mode = self.config.get("loop_mode", "none")
        self.ab_state = 0            # 0 未设 / 1 已设 A / 2 已设 B
        self.theme = self.config.get("theme", "light")
        self._pending_seek: float | None = None   # 待文件加载完成后跳转的进度

        # 沉浸式自动隐藏控制栏
        self.control_bar: QWidget | None = None
        self._hide_timer: QTimer | None = None
        self._controls_visible = True
        self._bar_effect: QGraphicsOpacityEffect | None = None
        self._bar_anim: QPropertyAnimation | None = None
        # 单击 / 双击区分：单击延迟切换暂停，双击取消并退出全屏
        self._click_timer: QTimer | None = None

        # GIF 生成子进程
        self._gif_process: QProcess | None = None
        self._gif_out: str | None = None

        self._start_file = start_file if (start_file and os.path.isfile(start_file)) else None

        self._init_ui()
        self._apply_theme()
        self._restore_window()
        self._init_auto_hide()

    # ---------- UI 搭建 ----------
    def _init_ui(self):
        self.setWindowTitle(APP_NAME)
        self.resize(1180, 680)
        self.setAcceptDrops(True)
        # 开启鼠标追踪：无按键移动也能接收 mouseMoveEvent，用于唤回控制栏
        self.setMouseTracking(True)

        self._build_menus()

        central = QWidget()
        self.setCentralWidget(central)
        self._central = central
        root = QHBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # 左侧：视频区（控制栏作为悬浮层叠在视频区底部，不挤占布局）
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)

        self.video_container = QWidget()
        self.video_container.setStyleSheet("background-color: #000000;")
        self.video_container.setMouseTracking(True)
        self.video_container.installEventFilter(self)
        left_layout.addWidget(self.video_container, stretch=1)

        root.addWidget(left, stretch=1)

        # 列表侧把手：单击隐藏/显示，拖动调整列表宽度
        self.list_handle = ListHandle(self)
        self.list_handle.set_toggle_callback(self._toggle_list_visibility)
        self.list_handle.set_resize_callback(self._resize_list_by_handle)
        root.addWidget(self.list_handle)

        # 右侧：播放列表
        self.playlist_widget = _ChromeList()
        self.playlist_widget.setFixedWidth(220)
        self.playlist_widget.setFocusPolicy(Qt.NoFocus)
        self.playlist_widget.itemDoubleClicked.connect(self._on_list_activate)
        self.playlist_widget.itemClicked.connect(self._on_list_activate)
        root.addWidget(self.playlist_widget)

        # 控制栏挂到 central 层做悬浮层（不挂在 mpv 嵌入窗口上，避免被视频画面覆盖）
        self.control_bar = self._build_control_bar()
        self.control_bar.setParent(central)

        self.statusBar().showMessage("就绪")

    # ---------- 菜单 ----------
    def _build_menus(self):
        bar = self.menuBar()

        # 文件
        m_file = bar.addMenu("文件(&F)")
        act_open = QAction("打开文件…", self)
        act_open.setShortcut("Ctrl+O")
        act_open.triggered.connect(self.open_files_dialog)
        m_file.addAction(act_open)

        act_open_dir = QAction("打开文件夹…", self)
        act_open_dir.triggered.connect(self.open_folder_dialog)
        m_file.addAction(act_open_dir)

        self.recent_menu = m_file.addMenu("最近打开")
        m_file.addSeparator()
        act_quit = QAction("退出", self)
        act_quit.triggered.connect(self.close)
        m_file.addAction(act_quit)

        # 播放
        m_play = bar.addMenu("播放(&P)")
        self.loop_menu = m_play.addMenu("循环模式")
        self._loop_actions = []
        for mode, label in LOOP_MODES:
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda _=False, m=mode: self.set_loop_mode(m))
            self.loop_menu.addAction(act)
            self._loop_actions.append((mode, act))
        m_play.addSeparator()

        act_ab = QAction("设置 A-B 循环点 (R)", self)
        act_ab.setShortcut("R")
        act_ab.triggered.connect(self.toggle_ab_loop)
        m_play.addAction(act_ab)
        act_ab_clear = QAction("清除 A-B 循环", self)
        act_ab_clear.triggered.connect(self.clear_ab_loop)
        m_play.addSeparator()

        act_shot = QAction("截图 (C)", self)
        act_shot.setShortcut("C")
        act_shot.triggered.connect(self.take_screenshot)
        m_play.addAction(act_shot)

        act_gif = QAction("截取动图 GIF… (G)", self)
        act_gif.setShortcut("G")
        act_gif.triggered.connect(self.capture_gif_dialog)
        m_play.addAction(act_gif)
        m_play.addSeparator()
        act_fwd = QAction("下一帧 (Shift+→)", self)
        act_fwd.triggered.connect(lambda: self.player and self.player.frame_step(True))
        m_play.addAction(act_fwd)
        act_bwd = QAction("上一帧 (Shift+←)", self)
        act_bwd.triggered.connect(lambda: self.player and self.player.frame_step(False))
        m_play.addAction(act_bwd)
        act_jump = QAction("输入时间定位…", self)
        act_jump.triggered.connect(self.jump_to_time_dialog)
        m_play.addAction(act_jump)

        # 字幕
        m_sub = bar.addMenu("字幕(&S)")
        act_sub_open = QAction("加载外挂字幕…", self)
        act_sub_open.triggered.connect(self.open_subtitle_dialog)
        m_sub.addAction(act_sub_open)
        act_sub_toggle = QAction("显示 / 隐藏字幕", self)
        act_sub_toggle.setShortcut("S")
        act_sub_toggle.triggered.connect(self.toggle_subtitle)
        m_sub.addAction(act_sub_toggle)
        m_sub.addSeparator()

        self.sub_track_menu = m_sub.addMenu("字幕轨")
        scale_menu = m_sub.addMenu("字幕大小")
        self._sub_scale_actions = []
        for label, val in SUB_SCALES:
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda _=False, v=val: self.set_sub_scale(v))
            scale_menu.addAction(act)
            self._sub_scale_actions.append((val, act))
        pos_menu = m_sub.addMenu("字幕位置")
        self._sub_pos_actions = []
        for label, val in SUB_POSITIONS:
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda _=False, v=val: self.set_sub_pos(v))
            pos_menu.addAction(act)
            self._sub_pos_actions.append((val, act))

        # 画面
        m_video = bar.addMenu("画面(&V)")
        aspect_menu = m_video.addMenu("画面比例")
        self._aspect_actions = []
        for label, val in ASPECT_OPTIONS:
            act = QAction(label, self, checkable=True)
            act.triggered.connect(lambda _=False, v=val: self.set_aspect(v))
            aspect_menu.addAction(act)
            self._aspect_actions.append((val, act))
        rotate_menu = m_video.addMenu("旋转")
        self._rotate_actions = []
        for label, val in ROTATE_OPTIONS:
            act = QAction(label, checkable=True)
            act.triggered.connect(lambda _=False, v=val: self.set_rotate(v))
            rotate_menu.addAction(act)
            self._rotate_actions.append((val, act))

        # 视图
        m_view = bar.addMenu("视图(&W)")
        act_theme = QAction("切换深色 / 浅色主题", self)
        act_theme.triggered.connect(self.toggle_theme)
        m_view.addAction(act_theme)
        act_toggle_list = QAction("显示 / 隐藏播放列表", self)
        act_toggle_list.triggered.connect(self._toggle_list_visibility)
        m_view.addAction(act_toggle_list)

        m_help = bar.addMenu("帮助(&H)")
        act_about = QAction("关于", self)
        act_about.triggered.connect(self._show_about)
        m_help.addAction(act_about)

        self._refresh_recent_menu()

    def _white_icon(self, standard: QStyle.StandardPixmap) -> QIcon:
        """把系统标准图标着色为白色，适配深色半透明浮层。"""
        src = self.style().standardIcon(standard).pixmap(32, 32)
        out = QPixmap(src.size())
        out.fill(Qt.transparent)
        p = QPainter(out)
        p.drawPixmap(0, 0, src)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)
        p.fillRect(out.rect(), QColor(255, 255, 255))
        p.end()
        return QIcon(out)

    def _build_control_bar(self) -> QWidget:
        bar = _ChromeWidget()
        bar.set_wake(self._wake_controls)
        bar.setFixedHeight(56)
        bar.setMouseTracking(True)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(8)

        self.btn_open = QPushButton()
        self.btn_open.setIcon(self._white_icon(QStyle.SP_DirOpenIcon))
        self.btn_open.setFixedSize(34, 34)
        self.btn_open.setCursor(Qt.PointingHandCursor)
        self.btn_open.setToolTip("打开视频文件 (Ctrl+O)")
        self.btn_open.clicked.connect(self.open_files_dialog)
        layout.addWidget(self.btn_open)

        self.btn_prev = QPushButton()
        self.btn_prev.setIcon(self._white_icon(QStyle.SP_MediaSkipBackward))
        self.btn_prev.setFixedSize(34, 34)
        self.btn_prev.setCursor(Qt.PointingHandCursor)
        self.btn_prev.setToolTip("上一个 (P)")
        self.btn_prev.clicked.connect(self.play_prev)
        layout.addWidget(self.btn_prev)

        self.btn_play = QPushButton()
        self.btn_play.setIcon(self._white_icon(QStyle.SP_MediaPlay))
        self.btn_play.setFixedSize(36, 36)
        self.btn_play.setCursor(Qt.PointingHandCursor)
        self.btn_play.clicked.connect(self.toggle_pause)
        layout.addWidget(self.btn_play)

        self.btn_next = QPushButton()
        self.btn_next.setIcon(self._white_icon(QStyle.SP_MediaSkipForward))
        self.btn_next.setFixedSize(34, 34)
        self.btn_next.setCursor(Qt.PointingHandCursor)
        self.btn_next.setToolTip("下一个 (N)")
        self.btn_next.clicked.connect(self.play_next)
        layout.addWidget(self.btn_next)

        self.label_time = QLabel("00:00 / 00:00")
        self.label_time.setFixedWidth(128)
        self.label_time.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.label_time)

        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.sliderPressed.connect(self._on_slider_pressed)
        self.slider.sliderReleased.connect(self._on_slider_released)
        layout.addWidget(self.slider, stretch=1)

        # 循环模式按钮
        self.btn_loop = QPushButton("循环")
        self.btn_loop.setFixedHeight(32)
        self.btn_loop.setCursor(Qt.PointingHandCursor)
        self.btn_loop.setToolTip("循环模式：不循环 / 列表循环 / 单个循环 (L)")
        self.btn_loop.clicked.connect(self.cycle_loop_mode)
        layout.addWidget(self.btn_loop)

        # A-B 按钮
        self.btn_ab = QPushButton("A-B")
        self.btn_ab.setFixedHeight(32)
        self.btn_ab.setCursor(Qt.PointingHandCursor)
        self.btn_ab.setToolTip("设置 A-B 循环点 (R)")
        self.btn_ab.clicked.connect(self.toggle_ab_loop)
        layout.addWidget(self.btn_ab)

        # 截图
        self.btn_shot = QPushButton()
        self.btn_shot.setIcon(self._white_icon(QStyle.SP_DialogSaveButton))
        self.btn_shot.setFixedSize(32, 32)
        self.btn_shot.setCursor(Qt.PointingHandCursor)
        self.btn_shot.setToolTip("截图 (C)")
        self.btn_shot.clicked.connect(self.take_screenshot)
        layout.addWidget(self.btn_shot)

        # 倍速
        self.speed_combo = QComboBox()
        self.speed_combo.setFixedWidth(72)
        for rate in SPEED_OPTIONS:
            self.speed_combo.addItem(f"{rate:g}x", rate)
        self.speed_combo.setCurrentIndex(SPEED_OPTIONS.index(1.0))
        self.speed_combo.currentIndexChanged.connect(self._on_speed_changed)
        layout.addWidget(self.speed_combo)

        self.btn_sub = QPushButton("字幕")
        self.btn_sub.setFixedHeight(32)
        self.btn_sub.setCursor(Qt.PointingHandCursor)
        self.btn_sub.setToolTip("加载外挂字幕")
        self.btn_sub.clicked.connect(self.open_subtitle_dialog)
        layout.addWidget(self.btn_sub)

        self.btn_mute = QPushButton()
        self.btn_mute.setIcon(self._white_icon(QStyle.SP_MediaVolume))
        self.btn_mute.setFixedSize(32, 32)
        self.btn_mute.setCursor(Qt.PointingHandCursor)
        self.btn_mute.clicked.connect(self.toggle_mute)
        layout.addWidget(self.btn_mute)

        self.volume_slider = QSlider(Qt.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(100)
        self.volume_slider.setFixedWidth(90)
        self.volume_slider.valueChanged.connect(self.on_volume_changed)
        layout.addWidget(self.volume_slider)

        self.btn_fullscreen = QPushButton()
        self.btn_fullscreen.setIcon(self._white_icon(QStyle.SP_TitleBarMaxButton))
        self.btn_fullscreen.setFixedSize(32, 32)
        self.btn_fullscreen.setCursor(Qt.PointingHandCursor)
        self.btn_fullscreen.clicked.connect(self.toggle_fullscreen)
        layout.addWidget(self.btn_fullscreen)

        # 所有控制栏控件不抢焦点：避免空格/回车误触发聚焦按钮（如全屏/播放），
        # 键盘事件统一由主窗口 keyPressEvent 处理。
        for cls in (QPushButton, QComboBox, QSlider):
            for w in bar.findChildren(cls):
                w.setFocusPolicy(Qt.NoFocus)

        # 悬浮浮层：半透明深色底，叠在视频画面底部（腾讯/成熟播放器风格）
        bar.setStyleSheet("""
            QWidget { background: rgba(18,18,18,175); }
            QPushButton { color: #ffffff; }
            QPushButton:hover { background: rgba(255,255,255,28); }
            QLabel { color: #ffffff; }
            QComboBox { background: rgba(255,255,255,22); color: #ffffff; border: 1px solid rgba(255,255,255,45); }
            QComboBox QAbstractItemView { background: #2d2d30; color: #ffffff; }
        """)

        # 透明度渐变动画，替代生硬的直接显隐
        self._bar_effect = QGraphicsOpacityEffect(bar)
        self._bar_effect.setOpacity(1.0)
        bar.setGraphicsEffect(self._bar_effect)
        self._bar_anim = QPropertyAnimation(self._bar_effect, b"opacity", self)
        self._bar_anim.setDuration(180)

        return bar

    def _position_control_bar(self):
        """把悬浮控制栏贴到视频区底部，宽度跟随视频区；挂在 central 层，不被 mpv 画面覆盖。"""
        if self.control_bar and self.video_container and self._central:
            origin = self.video_container.mapTo(self._central, QPoint(0, 0))
            cw = self.video_container.width()
            ch = self.control_bar.height()
            self.control_bar.setGeometry(origin.x(), origin.y() + self.video_container.height() - ch, cw, ch)
            self.control_bar.raise_()

    def eventFilter(self, obj, event):
        if obj is self.video_container and event.type() == QEvent.Resize:
            self._position_control_bar()
        return super().eventFilter(obj, event)

    def resizeEvent(self, event):
        self._position_control_bar()
        super().resizeEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._position_control_bar()

    # ---------- 主题 ----------
    @staticmethod
    def _light_theme() -> str:
        return """
            QMainWindow, QWidget { background-color: #f5f5f7; color: #1b1b1b; }
            QMenuBar { background: #ffffff; }
            QMenuBar::item { padding: 6px 10px; background: transparent; }
            QMenuBar::item:selected { background: #ececec; border-radius: 6px; }
            QMenu { background: #ffffff; color: #1b1b1b; }
            QMenu::item:selected { background: #e5f1fb; }
            QPushButton { border: none; background: transparent; border-radius: 6px; font-size: 13px; }
            QPushButton:hover { background-color: #ececec; }
            QPushButton:pressed { background-color: #dcdcdc; }
            QComboBox { border: 1px solid #d6d6db; border-radius: 6px; padding: 4px 8px; background: #ffffff; }
            QComboBox:hover { border-color: #0078d4; }
            QLabel { color: #1b1b1b; }
            QListWidget { background: #ffffff; border: none; border-left: 1px solid #e2e2e6; }
            QListWidget::item { padding: 0; }
            QListWidget::item:selected { background: #e5f1fb; color: #0078d4; }
            QLabel#plName { color: #1b1b1b; font-size: 13px; background: transparent; }
            QLabel#plSub { color: #8a8a90; font-size: 11px; background: transparent; }
            QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: #d6d6db; }
            QSlider::sub-page:horizontal { height: 4px; border-radius: 2px; background: #0078d4; }
            QSlider::handle:horizontal { width: 14px; height: 14px; border-radius: 7px; background: #1b1b1b; margin: -5px 0; }
            QSlider::handle:horizontal:hover { background: #0078d4; }
        """

    @staticmethod
    def _dark_theme() -> str:
        return """
            QMainWindow, QWidget { background-color: #1f1f1f; color: #ececec; }
            QMenuBar { background: #2d2d30; }
            QMenuBar::item { padding: 6px 10px; background: transparent; }
            QMenuBar::item:selected { background: #3d3d42; border-radius: 6px; }
            QMenu { background: #2d2d30; color: #ececec; }
            QMenu::item:selected { background: #0078d4; }
            QPushButton { border: none; background: transparent; border-radius: 6px; font-size: 13px; color: #ececec; }
            QPushButton:hover { background-color: #3d3d42; }
            QPushButton:pressed { background-color: #4a4a50; }
            QComboBox { border: 1px solid #444448; border-radius: 6px; padding: 4px 8px; background: #2d2d30; color: #ececec; }
            QComboBox:hover { border-color: #0078d4; }
            QLabel { color: #ececec; }
            QListWidget { background: #262626; border: none; border-left: 1px solid #3a3a3e; }
            QListWidget::item { padding: 0; }
            QListWidget::item:selected { background: #0078d4; color: #ffffff; }
            QLabel#plName { color: #ececec; font-size: 13px; background: transparent; }
            QLabel#plSub { color: #9a9aa0; font-size: 11px; background: transparent; }
            QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: #444448; }
            QSlider::sub-page:horizontal { height: 4px; border-radius: 2px; background: #0078d4; }
            QSlider::handle:horizontal { width: 14px; height: 14px; border-radius: 7px; background: #ececec; margin: -5px 0; }
            QSlider::handle:horizontal:hover { background: #0078d4; }
        """

    def _apply_theme(self):
        self.setStyleSheet(self._dark_theme() if self.theme == "dark" else self._light_theme())

    def _show_about(self):
        text = (
            f"<h3>{APP_NAME} {APP_VERSION}</h3>"
            "<p>基于 PySide6 + libmpv 的 Windows 本地轻量视频播放器。</p>"
            "<p>本软件以 <b>GPLv3</b> 协议开源发布。</p>"
            "<p>致谢：<a href='https://mpv.io/'>mpv</a>、"
            "<a href='https://ffmpeg.org/'>FFmpeg</a>、"
            "<a href='https://www.qt.io/'>Qt / PySide6</a> 等开源项目。</p>"
            "<p>纯本地运行，不联网、不收集数据。</p>"
        )
        QMessageBox.about(self, f"关于 {APP_NAME}", text)

    def toggle_theme(self):
        self.theme = "dark" if self.theme == "light" else "light"
        self.config.set("theme", self.theme)
        self._apply_theme()

    def _toggle_list_visibility(self):
        self._list_user_visible = not self.playlist_widget.isVisible()
        self.playlist_widget.setVisible(self._list_user_visible)
        self.list_handle.set_collapsed(not self._list_user_visible)

    def _resize_list_by_handle(self, dx: int):
        """拖动把手调整列表宽度：dx>0（把手右移）收窄，dx<0 加宽。"""
        if not self.playlist_widget.isVisible():
            return
        new_w = self.playlist_widget.width() - dx
        new_w = max(ListHandle.MIN_WIDTH, min(ListHandle.MAX_WIDTH, new_w))
        self.playlist_widget.setFixedWidth(new_w)

    def _restore_window(self):
        w = self.config.get("window", {})
        if isinstance(w, dict) and w.get("w"):
            self.resize(int(w["w"]), int(w["h"]))
            self.move(int(w.get("x", 100)), int(w.get("y", 80)))

    # ---------- 沉浸式自动隐藏 ----------
    def _init_auto_hide(self):
        self._hide_timer = QTimer(self)
        self._hide_timer.setSingleShot(True)
        self._hide_timer.timeout.connect(self._hide_chrome)
        self._click_timer = QTimer(self)
        self._click_timer.setSingleShot(True)
        self._click_timer.timeout.connect(self._toggle_pause_on_click)
        self._list_user_visible = True
        if self._bar_anim:
            self._bar_anim.finished.connect(self._after_bar_hide)

    def _is_immersive(self) -> bool:
        """最大化或真正全屏时进入沉浸式。"""
        return self.is_fullscreen or self.isMaximized()

    def _should_auto_hide(self) -> bool:
        """沉浸式且正在播放时才自动隐藏；暂停时常显。"""
        return self._is_immersive() and not self._paused

    def _show_chrome(self, restart_timer: bool):
        self._controls_visible = True
        self.menuBar().setVisible(True)
        self.statusBar().setVisible(True)
        self.playlist_widget.setVisible(self._list_user_visible)
        if self.control_bar:
            self.control_bar.setVisible(True)
            if self._bar_anim:
                self._bar_anim.stop()
                self._bar_anim.setStartValue(self._bar_effect.opacity())
                self._bar_anim.setEndValue(1.0)
                self._bar_anim.start()
        if restart_timer and self._should_auto_hide() and self._hide_timer:
            self._hide_timer.start(3000)
        elif self._hide_timer:
            self._hide_timer.stop()

    def _hide_chrome(self):
        if not self._should_auto_hide():
            return
        self._controls_visible = False
        self.menuBar().setVisible(False)
        self.statusBar().setVisible(False)
        self.playlist_widget.setVisible(False)
        if self.control_bar:
            if self._bar_anim:
                self._bar_anim.stop()
                self._bar_anim.setStartValue(self._bar_effect.opacity())
                self._bar_anim.setEndValue(0.0)
                self._bar_anim.start()
            else:
                self.control_bar.setVisible(False)

    def _after_bar_hide(self):
        """淡出动画结束后，若仍处于隐藏状态则彻底隐藏控制栏。"""
        if not self._controls_visible and self.control_bar:
            self.control_bar.setVisible(False)

    def _wake_controls(self):
        """鼠标移动 / 点击 / 按键时唤回界面，并按是否播放重新计时隐藏。"""
        if not self._controls_visible:
            self._show_chrome(restart_timer=False)
        if self._should_auto_hide() and self._hide_timer:
            self._hide_timer.start(3000)

    def _refresh_hide_state(self):
        if not self._is_immersive() or self._paused:
            if self._hide_timer:
                self._hide_timer.stop()
            self._show_chrome(restart_timer=False)
        else:
            # 进入沉浸式且正在播放：立即隐藏，不等 3 秒
            self._hide_chrome()

    def _exit_immersive(self):
        """退出沉浸式：退出全屏，或把最大化窗口还原。"""
        if self.is_fullscreen:
            self.toggle_fullscreen()
        elif self.isMaximized():
            self.showNormal()
            self._refresh_hide_state()

    def changeEvent(self, event):
        if event.type() == QEvent.WindowStateChange:
            self._refresh_hide_state()
        super().changeEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent):
        self._wake_controls()
        super().mouseMoveEvent(event)

    def _is_on_chrome(self, pos: QPoint) -> bool:
        """判断点击是否落在控制栏 / 把手 / 列表 / 菜单栏等控件上（而非视频画面）。"""
        pad = 6
        for w in (self.control_bar, self.list_handle, self.playlist_widget):
            if w is not None and w.isVisible():
                top_left = w.mapTo(self, QPoint(0, 0))
                rect = QRect(top_left, w.size()).adjusted(-pad, -pad, pad, pad)
                if rect.contains(pos):
                    return True
        if self.menuBar().isVisible():
            if QRect(self.menuBar().mapTo(self, QPoint(0, 0)), self.menuBar().size()).contains(pos):
                return True
        # 控制栏下沿到窗口底边的边缘区域（悬浮栏下方白边）也视为 chrome，避免误触暂停
        if self.control_bar and self.control_bar.isVisible():
            tl = self.control_bar.mapTo(self, QPoint(0, 0))
            br = QRect(tl, self.control_bar.size())
            if br.left() <= pos.x() <= br.right() and br.top() <= pos.y() <= self.height():
                return True
        return False

    def mousePressEvent(self, event: QMouseEvent):
        self._wake_controls()
        if event.button() == Qt.LeftButton and self._click_timer and not self._is_on_chrome(event.position().toPoint()):
            # 单击延迟判定；若紧接着是双击，会在双击事件里取消
            self._click_timer.start(220)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if self._click_timer:
            self._click_timer.stop()
        if not self._is_on_chrome(event.position().toPoint()):
            self.toggle_fullscreen()

    def _toggle_pause_on_click(self):
        self.toggle_pause()

    # ---------- 播放器初始化 ----------
    def init_player(self):
        wid = int(self.video_container.winId())
        self.player = MpvPlayer(wid, parent=self)
        self.player.position_changed.connect(self._on_position)
        self.player.duration_changed.connect(self._on_duration)
        self.player.pause_changed.connect(self._on_pause_changed)
        self.player.volume_changed.connect(self._on_volume_changed)
        self.player.speed_changed.connect(self._on_speed_changed_external)
        self.player.eof.connect(self._on_eof)
        self.player.media_loaded.connect(self._on_media_loaded)
        self.player.error.connect(self._on_error)

        # 恢复上次音量 / 倍速 / 循环模式
        self.player.set_volume(int(self.config.get("volume", 100)))
        self.volume_slider.setValue(int(self.config.get("volume", 100)))
        speed = float(self.config.get("speed", 1.0))
        self.player.set_speed(speed)
        self._sync_speed_combo(speed)
        self.set_loop_mode(self.loop_mode)

        if self._start_file:
            self.add_files([self._start_file], autoplay=True)

    # ---------- 文件 / 播放列表 ----------
    def _is_video(self, path: str) -> bool:
        return os.path.splitext(path)[1].lower() in VIDEO_SUFFIXES

    # ---------- 列表条目数据（UI 与本地接口共用） ----------
    @staticmethod
    def _parent_dir(path: str) -> str:
        """返回文件所在目录的绝对路径；无目录时返回空串。"""
        return os.path.dirname(os.path.abspath(path))

    @classmethod
    def _folder_name(cls, path: str) -> str:
        """返回所属文件夹名（目录最后一段）；根目录回退为盘符/目录本身。"""
        d = cls._parent_dir(path)
        if not d:
            return ""
        return os.path.basename(d) or d

    def playlist_entries(self) -> list[dict]:
        """结构化播放列表：索引、路径、文件名、所属文件夹名与目录绝对路径。

        供后续本地 AI / 脚本接口直接读取，避免在接口层重复解析路径。
        """
        entries = []
        for i, p in enumerate(self.playlist):
            entries.append({
                "index": i,
                "path": p,
                "name": os.path.basename(p),
                "folder": self._folder_name(p),
                "dir": self._parent_dir(p),
            })
        return entries

    def add_files(self, paths: list[str], autoplay: bool = False):
        """把多个视频加入列表；autoplay 时立即播放新增的第一个。自动去重。"""
        existing = {os.path.abspath(p) for p in self.playlist}
        added = []
        for p in paths:
            if self._is_video(p) and os.path.isfile(p):
                ap = os.path.abspath(p)
                if ap not in existing:
                    existing.add(ap)
                    added.append(ap)
        if not added:
            return
        first_new = len(self.playlist)
        self.playlist.extend(added)
        for p in added:
            item = QListWidgetItem()
            item.setToolTip(p)
            item.setSizeHint(QSize(0, 46))
            entry = PlaylistItemWidget()
            entry.set_name(os.path.basename(p))
            entry.set_sub(self._folder_name(p))
            self.playlist_widget.addItem(item)
            self.playlist_widget.setItemWidget(item, entry)

        if self.current_index < 0:
            self._set_index(first_new, autoplay=True)
        elif autoplay:
            self._set_index(first_new, autoplay=True)

    def _set_index(self, index: int, autoplay: bool = True):
        if not self.playlist:
            return
        # 切歌前保存上一个文件的进度
        self._save_current_progress()
        index = max(0, min(index, len(self.playlist) - 1))
        self.current_index = index
        self.current_path = self.playlist[index]
        self.playlist_widget.setCurrentRow(index)
        self.ab_state = 0
        self.btn_ab.setStyleSheet("")
        if self.player:
            self.player.clear_ab_loop()
        if autoplay:
            self.load_path(self.current_path)

    def play_next(self):
        if self.current_index + 1 < len(self.playlist):
            self._set_index(self.current_index + 1)

    def play_prev(self):
        if self.current_index - 1 >= 0:
            self._set_index(self.current_index - 1)

    def _on_list_activate(self, _item=None):
        row = self.playlist_widget.currentRow()
        if row >= 0:
            self._set_index(row)

    def open_files_dialog(self):
        paths, _ = QFileDialog.getOpenFileNames(
            self, "选择视频文件", "",
            "视频文件 (*.mp4 *.mkv *.mov *.avi *.flv *.webm *.m4v *.ts *.m2ts *.wmv *.mpg *.mpeg *.rmvb *.3gp);;所有文件 (*.*)",
        )
        if paths:
            self.add_files(paths, autoplay=True)

    def open_folder_dialog(self):
        directory = QFileDialog.getExistingDirectory(self, "选择视频文件夹")
        if not directory:
            return
        collected = []
        for root, _dirs, names in os.walk(directory):
            for name in names:
                fp = os.path.join(root, name)
                if self._is_video(fp):
                    collected.append(fp)
        if collected:
            self.add_files(collected, autoplay=True)
        else:
            self.statusBar().showMessage("该文件夹下未找到视频文件", 4000)

    def open_subtitle_dialog(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "选择字幕文件", "",
            "字幕文件 (*.srt *.ass *.ssa *.sub *.vtt);;所有文件 (*.*)",
        )
        if path and self.player:
            self.player.add_subtitle(path)
            self.statusBar().showMessage(f"已加载字幕：{os.path.basename(path)}", 4000)

    # ---------- 播放控制 ----------
    def load_path(self, path: str):
        if not self.player:
            return
        # 读取记忆进度，待文件加载完成后跳转
        prog = self.config.get_progress(path)
        self._pending_seek = prog["pos"] if prog else None
        self.player.load_file(path)
        self.config.add_recent(path)
        self._refresh_recent_menu()
        self.setWindowTitle(f"{os.path.basename(path)} - {APP_NAME}")

    def toggle_pause(self):
        if self.player:
            self.player.toggle_pause()

    def toggle_mute(self):
        if self.player:
            self.player.toggle_mute()
            self._muted = not getattr(self, "_muted", False)
            icon = QStyle.SP_MediaVolumeMuted if self._muted else QStyle.SP_MediaVolume
            self.btn_mute.setIcon(self._white_icon(icon))

    def on_volume_changed(self, value: int):
        if self.player:
            self.player.set_volume(value)

    def _on_speed_changed(self, index: int):
        if self.player:
            self.player.set_speed(self.speed_combo.itemData(index))

    def _sync_speed_combo(self, rate: float):
        for i in range(self.speed_combo.count()):
            if abs(self.speed_combo.itemData(i) - rate) < 1e-3:
                self.speed_combo.blockSignals(True)
                self.speed_combo.setCurrentIndex(i)
                self.speed_combo.blockSignals(False)
                return
        # 不在预设档位时追加显示
        self.speed_combo.blockSignals(True)
        self.speed_combo.addItem(f"{rate:g}x", rate)
        self.speed_combo.setCurrentIndex(self.speed_combo.count() - 1)
        self.speed_combo.blockSignals(False)

    def _on_speed_changed_external(self, rate: float):
        self._sync_speed_combo(rate)

    def toggle_fullscreen(self):
        if self.is_fullscreen:
            self.showNormal()
            self.is_fullscreen = False
        else:
            self.showFullScreen()
            self.is_fullscreen = True
        self._refresh_hide_state()

    # ---------- 循环模式 ----------
    def set_loop_mode(self, mode: str):
        self.loop_mode = mode
        self.config.set("loop_mode", mode)
        if self.player:
            self.player.set_loop_mode(mode)
        label = dict(LOOP_MODES).get(mode, "不循环")
        self.btn_loop.setText({"none": "循环", "list": "列表循环", "single": "单个循环"}[mode])
        for m, act in self._loop_actions:
            act.setChecked(m == mode)

    def cycle_loop_mode(self):
        order = ["none", "list", "single"]
        nxt = order[(order.index(self.loop_mode) + 1) % len(order)]
        self.set_loop_mode(nxt)

    # ---------- A-B 循环 ----------
    def toggle_ab_loop(self):
        if not self.player:
            return
        if self.ab_state == 0:
            self.player.set_ab_loop_a(self.current_pos)
            self.ab_state = 1
            self.btn_ab.setStyleSheet("QPushButton { color: #0078d4; font-weight: bold; }")
            self.statusBar().showMessage(f"A 点已设：{format_time(self.current_pos)}，再按一次设 B 点", 3000)
        elif self.ab_state == 1:
            self.player.set_ab_loop_b(self.current_pos)
            self.ab_state = 2
            self.btn_ab.setStyleSheet("QPushButton { color: #0078d4; font-weight: bold; }")
            self.statusBar().showMessage(f"B 点已设：{format_time(self.current_pos)}，A-B 循环已启用", 3000)
        else:
            self.clear_ab_loop()

    def clear_ab_loop(self):
        if self.player:
            self.player.clear_ab_loop()
        self.ab_state = 0
        self.btn_ab.setStyleSheet("")
        self.statusBar().showMessage("已清除 A-B 循环", 3000)

    # ---------- 截图 ----------
    def take_screenshot(self):
        if not self.player or not self.current_path:
            self.statusBar().showMessage("暂无视频可截图", 3000)
            return
        folder = os.path.join(os.path.dirname(self.current_path), "简播截图")
        try:
            os.makedirs(folder, exist_ok=True)
            src = self.player.screenshot(folder)
            if not src:
                self.statusBar().showMessage("截图失败：未生成画面", 4000)
                return
            # mpv 模板不支持时间占位符，这里在 Python 侧重命名为 视频名_时间戳
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            base = os.path.splitext(os.path.basename(self.current_path))[0]
            dst = os.path.join(folder, f"{base}_{ts}.jpg")
            i = 1
            while os.path.exists(dst):
                dst = os.path.join(folder, f"{base}_{ts}_{i}.jpg")
                i += 1
            os.replace(src, dst)
            self.statusBar().showMessage(f"截图已保存：{os.path.basename(dst)}", 4000)
        except Exception as e:
            self.statusBar().showMessage(f"截图失败：{e}", 4000)

    # ---------- 动图 GIF ----------
    def _ffmpeg_path(self) -> str | None:
        p = resource_base_dir() / "bin" / "ffmpeg" / "ffmpeg.exe"
        return str(p) if p.exists() else None

    def capture_gif_dialog(self):
        if not self.player or not self.current_path:
            self.statusBar().showMessage("暂无视频可截取动图", 3000)
            return
        remain = self.duration - self.current_pos
        if remain <= 0.5:
            self.statusBar().showMessage("当前位置已接近结尾，无法截取", 3000)
            return
        max_sec = max(1, min(10, int(remain)))
        dur, ok = QInputDialog.getInt(
            self, "截取动图", "截取时长（秒）：", 3, 1, max_sec, 1
        )
        if not ok:
            return
        self._start_gif_capture(min(dur, remain))

    def _start_gif_capture(self, dur: float):
        ffmpeg = self._ffmpeg_path()
        if not ffmpeg:
            QMessageBox.warning(self, "缺少组件", "未找到 ffmpeg，无法生成动图。")
            return
        folder = os.path.join(os.path.dirname(self.current_path), "简播动图")
        os.makedirs(folder, exist_ok=True)
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        base = os.path.splitext(os.path.basename(self.current_path))[0]
        out = os.path.join(folder, f"{base}_{ts}.gif")
        start = max(0.0, self.current_pos)
        # 两段式调色板，保证 GIF 画质；fps 10、宽 480 控制体积
        vf = ("fps=10,scale=480:-1:flags=lanczos,"
              "split[s0][s1];[s0]palettegen[p];[s1][p]paletteuse")
        args = [
            "-ss", f"{start:.2f}", "-t", f"{dur:.2f}",
            "-i", self.current_path,
            "-vf", vf, "-loop", "0", "-y", out,
        ]
        self._gif_out = out
        self._gif_process = QProcess(self)
        self._gif_process.finished.connect(self._on_gif_finished)
        self.statusBar().showMessage("正在生成动图…", 0)
        self._gif_process.start(ffmpeg, args)

    def _on_gif_finished(self, code: int, status):
        if status == QProcess.NormalExit and code == 0 and self._gif_out \
                and os.path.exists(self._gif_out):
            self.statusBar().showMessage(f"动图已保存：{os.path.basename(self._gif_out)}", 5000)
        else:
            self.statusBar().showMessage("动图生成失败", 5000)

    # ---------- 画面 / 字幕 / 轨道 ----------
    def set_aspect(self, ratio: str):
        if self.player:
            self.player.set_aspect(ratio)
        for val, act in self._aspect_actions:
            act.setChecked(val == ratio)

    def set_rotate(self, deg: int):
        if self.player:
            self.player.rotate_video(deg)
        for val, act in self._rotate_actions:
            act.setChecked(val == deg)

    def set_sub_scale(self, scale: float):
        if self.player:
            self.player.set_sub_scale(scale)
        for val, act in self._sub_scale_actions:
            act.setChecked(abs(val - scale) < 1e-3)

    def set_sub_pos(self, pos: int):
        if self.player:
            self.player.set_sub_pos(pos)
        for val, act in self._sub_pos_actions:
            act.setChecked(val == pos)

    def toggle_subtitle(self):
        if self.player:
            self.player.toggle_subtitle()

    def _rebuild_track_menus(self):
        if not self.player:
            return
        # 字幕轨
        self.sub_track_menu.clear()
        act_off = QAction("关闭字幕", self, checkable=True)
        act_off.triggered.connect(lambda: self.player and self.player.disable_track("sub"))
        self.sub_track_menu.addAction(act_off)
        for t in self.player.list_tracks("sub"):
            label = t.get("title") or t.get("lang") or f"字幕 {t.get('id')}"
            act = QAction(label, self, checkable=True)
            act.setChecked(bool(t.get("selected")))
            act.triggered.connect(lambda _=False, tid=t.get("id"): self.player.select_track(tid))
            self.sub_track_menu.addAction(act)

    # ---------- 进度条 ----------
    def _on_slider_pressed(self):
        self.slider_pressed = True

    def _on_slider_released(self):
        self.slider_pressed = False
        if self.player and self.duration > 0:
            pos = self.slider.value() / 1000 * self.duration
            self.player.seek(pos, "absolute")

    def _on_position(self, pos: float):
        self.current_pos = pos
        if self.slider_pressed:
            return
        if self.duration > 0:
            self.slider.setValue(int(pos / self.duration * 1000))
        self.label_time.setText(f"{format_time(pos)} / {format_time(self.duration)}")

    def _on_duration(self, dur: float):
        self.duration = dur
        self.label_time.setText(f"{format_time(0)} / {format_time(dur)}")
        # 应用记忆进度
        if self._pending_seek is not None and dur > 1:
            target = min(self._pending_seek, dur - 1)
            if target > 1:
                self.player.seek(target, "absolute")
            self._pending_seek = None

    def _on_pause_changed(self, paused: bool):
        self._paused = bool(paused)
        icon = QStyle.SP_MediaPlay if paused else QStyle.SP_MediaPause
        self.btn_play.setIcon(self._white_icon(icon))
        # 暂停时常显界面；恢复播放后按沉浸式规则重新计时隐藏
        self._refresh_hide_state()

    def _on_volume_changed(self, vol: int):
        self.volume_slider.blockSignals(True)
        self.volume_slider.setValue(vol)
        self.volume_slider.blockSignals(False)

    def _on_media_loaded(self):
        """新文件加载完成：刷新轨道、列表项信息。"""
        self._rebuild_track_menus()
        self._update_list_item_info()

    def _update_list_item_info(self):
        if self.current_index < 0 or not self.player:
            return
        item = self.playlist_widget.item(self.current_index)
        if not item:
            return
        entry = self.playlist_widget.itemWidget(item)
        vw, vh = self.player.video_size()
        info = format_time(self.duration)
        if vw and vh:
            info += f"  {vw}×{vh}"
        folder = self._folder_name(self.current_path)
        sub = f"{folder}  ·  {info}" if folder else info
        if isinstance(entry, PlaylistItemWidget):
            entry.set_name(os.path.basename(self.current_path))
            entry.set_sub(sub)
        item.setToolTip(self.current_path)

    def _on_eof(self):
        # 忽略过期结束事件：若当前文件已被手动切换到别的曲目，则不自动连播
        if self.player and self.current_path:
            cur = self.player.current_filename
            if cur and os.path.abspath(cur) != os.path.abspath(self.current_path):
                return
        self.config.clear_progress(self.current_path)
        self.slider.setValue(0)
        # 单个视频循环由 mpv 内核处理；列表循环 / 不循环时按列表顺序连播
        if self.loop_mode != "single" and self.current_index + 1 < len(self.playlist):
            self.play_next()

    def _on_error(self, msg: str):
        self.statusBar().showMessage(msg, 5000)

    # ---------- 进度 / 最近记录 ----------
    def _save_current_progress(self):
        if self.player and self.current_path and self.duration > 1:
            self.config.save_progress(self.current_path, self.current_pos, self.duration)

    def _refresh_recent_menu(self):
        self.recent_menu.clear()
        recent = [p for p in self.config.recent_list() if os.path.isfile(p)]
        if not recent:
            act = QAction("（无）", self)
            act.setEnabled(False)
            self.recent_menu.addAction(act)
            return
        for p in recent:
            act = QAction(os.path.basename(p), self)
            act.setToolTip(p)
            act.triggered.connect(lambda _=False, fp=p: self._open_from_recent(fp))
            self.recent_menu.addAction(act)

    def _open_from_recent(self, path: str):
        ap = os.path.abspath(path)
        if ap not in self.playlist:
            self.add_files([ap], autoplay=True)
        else:
            self._set_index(self.playlist.index(ap))

    def jump_to_time_dialog(self):
        if not self.player or self.duration <= 0:
            self.statusBar().showMessage("当前无可定位的视频", 3000)
            return
        text, ok = QInputDialog.getText(self, "跳转到时间", "输入时间（mm:ss 或 秒）：")
        if not ok or not text.strip():
            return
        target = self._parse_time(text.strip())
        if target is None:
            QMessageBox.warning(self, "格式错误", "请输入 mm:ss（如 03:25）或秒数（如 205）。")
            return
        self.player.seek(min(max(target, 0), self.duration), "absolute")

    @staticmethod
    def _parse_time(text: str):
        try:
            if ":" in text:
                parts = text.split(":")
                parts = [float(x) for x in parts]
                if len(parts) == 2:
                    return parts[0] * 60 + parts[1]
                if len(parts) == 3:
                    return parts[0] * 3600 + parts[1] * 60 + parts[2]
                return None
            return float(text)
        except ValueError:
            return None

    # ---------- 拖拽 ----------
    def dragEnterEvent(self, event: QDragEnterEvent):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event: QDropEvent):
        urls = event.mimeData().urls()
        if not urls:
            return
        paths = [u.toLocalFile() for u in urls if u.toLocalFile()]
        expanded: list[str] = []
        for p in paths:
            if os.path.isdir(p):
                for root, _dirs, names in os.walk(p):
                    for name in names:
                        fp = os.path.join(root, name)
                        if self._is_video(fp):
                            expanded.append(fp)
            elif os.path.isfile(p):
                expanded.append(p)
        if expanded:
            self.add_files(expanded, autoplay=True)

    # ---------- 快捷键 ----------
    def keyPressEvent(self, event: QKeyEvent):
        if not self.player:
            super().keyPressEvent(event)
            return
        key = event.key()
        modifiers = event.modifiers()
        handled = True
        if key == Qt.Key_Space:
            self.toggle_pause()
        elif key == Qt.Key_Left and modifiers & Qt.ShiftModifier:
            self.player.frame_step(False)
        elif key == Qt.Key_Right and modifiers & Qt.ShiftModifier:
            self.player.frame_step(True)
        elif key == Qt.Key_Left:
            self.player.seek(-5, "relative")
        elif key == Qt.Key_Right:
            self.player.seek(5, "relative")
        elif key == Qt.Key_Up:
            self.volume_slider.setValue(min(100, self.volume_slider.value() + 10))
        elif key == Qt.Key_Down:
            self.volume_slider.setValue(max(0, self.volume_slider.value() - 10))
        elif key == Qt.Key_N:
            self.play_next()
        elif key == Qt.Key_P:
            self.play_prev()
        elif key == Qt.Key_S:
            self.toggle_subtitle()
        elif key == Qt.Key_R:
            self.toggle_ab_loop()
        elif key == Qt.Key_C:
            self.take_screenshot()
        elif key == Qt.Key_G:
            self.capture_gif_dialog()
        elif key == Qt.Key_L:
            self.cycle_loop_mode()
        elif key == Qt.Key_F:
            self.toggle_fullscreen()
        elif Qt.Key_1 <= key <= Qt.Key_9:
            ratio = (key - Qt.Key_1 + 1) / 10.0
            if self.duration > 0:
                self.player.seek(ratio * self.duration, "absolute")
        elif key == Qt.Key_Escape and self._is_immersive():
            self._exit_immersive()
        else:
            handled = False

        if handled:
            event.accept()
            self._wake_controls()
        else:
            super().keyPressEvent(event)

    # ---------- 关闭 ----------
    def closeEvent(self, event):
        # 保存进度、音量、倍速、窗口状态
        self._save_current_progress()
        self.config.set("volume", self.volume_slider.value())
        try:
            if self.player and self.player.player is not None:
                self.config.set("speed", float(self.player.player.speed))
        except Exception:
            pass
        if not self.is_fullscreen:
            g = self.geometry()
            self.config.save_window(g.x(), g.y(), g.width(), g.height())
        if self.player:
            self.player.quit()
            self.player = None
        super().closeEvent(event)

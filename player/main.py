"""
程序入口：解析命令行视频路径，启动主窗口。
"""
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from .main_window import MainWindow, APP_NAME, APP_VERSION
from .mpv_player import resource_base_dir


def main():
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)

    # 应用图标（窗口标题栏 / 任务栏）
    icon_path = resource_base_dir() / "assets" / "app.ico"
    if icon_path.exists():
        app.setWindowIcon(QIcon(str(icon_path)))

    # 命令行第一个非选项参数视为视频文件路径
    start_file = None
    for arg in sys.argv[1:]:
        if not arg.startswith("-"):
            start_file = arg
            break

    window = MainWindow(start_file=start_file)
    if icon_path.exists():
        window.setWindowIcon(QIcon(str(icon_path)))
    window.show()
    # 窗口句柄创建完成后再初始化 mpv 内核并嵌入
    window.init_player()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()

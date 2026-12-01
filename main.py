"""STM32 上位机的程序入口。"""
import json
import sys
from pathlib import Path

from PySide6.QtCore import QFile, QIODevice
from PySide6.QtUiTools import QUiLoader
from PySide6.QtWidgets import QApplication, QComboBox, QLabel, QPushButton, QStackedWidget

from widgets.waveform import WaveformWidget

# 从项目目录查找资源，方便在 PyCharm 或其他工作目录中启动。
ROOT = Path(__file__).resolve().parent


def create_window():
    settings = json.loads((ROOT / "config/settings.json").read_text(encoding="utf-8"))
    loader = QUiLoader()
    loader.registerCustomWidget(WaveformWidget)
    ui_file = QFile(str(ROOT / "ui/main_window.ui"))
    if not ui_file.open(QIODevice.OpenModeFlag.ReadOnly):
        raise OSError(ui_file.errorString())
    try:
        window = loader.load(ui_file)
    finally:
        ui_file.close()

    # 信号只切换界面显示，设备操作留给后续的通信模块。
    mode = window.findChild(QComboBox, "modeCombo")
    pages = window.findChild(QStackedWidget, "connectionPages")
    mode.currentIndexChanged.connect(pages.setCurrentIndex)
    mode.setCurrentText(settings["mode"])
    pages.setCurrentIndex(mode.currentIndex())
    window.findChild(QComboBox, "baudCombo").setCurrentText(settings["baud_rate"])
    window.findChild(QComboBox, "canRateCombo").setCurrentText(settings["can_rate"])

    plot = window.findChild(WaveformWidget, "waveform")
    window.findChild(QPushButton, "zoomInButton").clicked.connect(lambda: plot.zoom_view(0.8))
    window.findChild(QPushButton, "zoomOutButton").clicked.connect(lambda: plot.zoom_view(1.25))
    follow = window.findChild(QPushButton, "followButton")
    follow.toggled.connect(plot.set_following)
    plot.follow_changed.connect(follow.setChecked)

    labels = [window.findChild(QLabel, name) for name in ("vinValue", "voutValue", "ioutValue", "poutValue")]

    def update_readings(*values):
        for label, value, unit in zip(labels, values, ("V", "V", "A", "W")):
            label.setText(f"{value:.5g} {unit}")

    plot.latest_values.connect(update_readings)
    return window


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = create_window()
    window.show()
    sys.exit(app.exec())

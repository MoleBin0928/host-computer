
import sys
from PySide6.QtWidgets import (
    QApplication,
    QWidget,
    QLabel,
    QPushButton,
    QVBoxLayout
)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()

        self.setWindowTitle("STM32 上位机 V1.0")
        self.resize(800, 500)

        self.label = QLabel("设备未连接")
        self.button = QPushButton("连接设备")

        self.button.clicked.connect(self.connect_device)

        layout = QVBoxLayout()
        layout.addWidget(self.label)
        layout.addWidget(self.button)

        self.setLayout(layout)

    def connect_device(self):
        self.label.setText("按钮测试成功")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())

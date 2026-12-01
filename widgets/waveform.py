"""多通道实时波形。横坐标以第一条有效样本的接收时刻为零点。"""
import math
from collections import deque
from time import monotonic

from PySide6.QtCharts import QChart, QChartView, QLineSeries, QValueAxis
from PySide6.QtCore import QMargins, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen


class WaveformWidget(QChartView):
    follow_changed = Signal(bool)
    latest_values = Signal(float, float, float, float)

    CHANNELS = (
        ("输入电压 (V)", "#1d64be"),
        ("输出电压 (V)", "#008263"),
        ("输出电流 (A)", "#c15b10"),
        ("输出功率 (W)", "#8b49aa"),
    )
    LIVE_SECONDS = 10
    HISTORY_LIMIT = 20000

    def __init__(self, parent=None):
        chart = QChart()
        super().__init__(chart, parent)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        chart.setMargins(QMargins(0, 0, 0, 0))
        chart.legend().setAlignment(Qt.AlignmentFlag.AlignTop)
        chart.setPlotAreaBackgroundBrush(QColor("#f9fbfd"))
        chart.setPlotAreaBackgroundVisible(True)
        self.time_axis = self._axis("接收时间 (s)", Qt.AlignmentFlag.AlignBottom)
        self.value_axis = self._axis("实测值 (V / A / W)", Qt.AlignmentFlag.AlignLeft)
        self.lines = []
        for name, color in self.CHANNELS:
            line = QLineSeries()
            line.setName(name)
            line.setPen(QPen(QColor(color), 2))
            chart.addSeries(line)
            line.attachAxis(self.time_axis)
            line.attachAxis(self.value_axis)
            self.lines.append(line)

        self.history = deque(maxlen=self.HISTORY_LIMIT)
        self.origin = None
        self.following = True
        self.drag_position = None
        self.time_axis.setRange(0, self.LIVE_SECONDS)
        self.value_axis.setRange(0, 1)
        chart.setTitle("等待采样数据")
        # 数据逐条记录，坐标轴和读数最多每 50 ms 刷新一次。
        self.refresh_timer = QTimer(self, singleShot=True, interval=50)
        self.refresh_timer.timeout.connect(self._refresh)

    def _axis(self, title, alignment):
        axis = QValueAxis()
        axis.setTitleText(title)
        axis.setLabelFormat("%.5g")
        axis.setTickCount(5)
        axis.setGridLineColor(QColor("#dce6ed"))
        self.chart().addAxis(axis, alignment)
        return axis

    def add_sample(self, vin, vout, iout, pout, *, received_at=None):
        """在 GUI 线程追加 V、V、A、W 样本；可传入接收端记录的单调时钟秒数。"""
        stamp = monotonic() if received_at is None else received_at
        values = (vin, vout, iout, pout)
        if not all(math.isfinite(v) for v in (stamp, *values)):
            raise ValueError("样本和时间必须是有限数值")
        if self.origin is None:
            self.origin = stamp
            self.chart().setTitle("")
        elapsed = stamp - self.origin
        if self.history and elapsed < self.history[-1][0]:
            raise ValueError("接收时间不能倒退")
        self.history.append((elapsed, values))
        for line, value in zip(self.lines, values):
            line.append(elapsed, value)
            if line.count() > self.HISTORY_LIMIT:
                line.removePoints(0, line.count() - self.HISTORY_LIMIT)
            if len(self.history) <= 2:
                line.setPointsVisible(len(self.history) == 1)
        if not self.refresh_timer.isActive():
            self.refresh_timer.start()

    def _refresh(self):
        if self.history:
            if self.following:
                self._fit_recent()
            self.latest_values.emit(*self.history[-1][1])

    def _fit_recent(self):
        end = max(self.LIVE_SECONDS, self.history[-1][0])
        start = end - self.LIVE_SECONDS
        self.time_axis.setRange(start, end)
        low, high = math.inf, -math.inf
        for stamp, values in reversed(self.history):
            if stamp < start:
                break
            low = min(low, *values)
            high = max(high, *values)
        padding = max((high - low) * 0.08, abs(high) * 0.001, 0.01)
        self.value_axis.setRange(low - padding, high + padding)

    def set_following(self, enabled):
        if self.following != enabled:
            self.following = enabled
            self.follow_changed.emit(enabled)
        if enabled and self.history:
            self._fit_recent()
        elif enabled:
            self.time_axis.setRange(0, self.LIVE_SECONDS)
            self.value_axis.setRange(0, 1)

    def zoom_view(self, factor, x_fraction=0.5, y_fraction=0.5):
        """以鼠标所在点为中心同时缩放时间轴和数值轴。"""
        self.set_following(False)
        for axis, fraction in ((self.time_axis, x_fraction), (self.value_axis, y_fraction)):
            span = axis.max() - axis.min()
            new_span = max(1e-6, min(1e12, span * factor))
            low = axis.min() + fraction * (span - new_span)
            if axis is self.time_axis:
                low = max(0.0, low)
            axis.setRange(low, low + new_span)

    def wheelEvent(self, event):
        area = self.chart().plotArea()
        pos = event.position()
        delta = event.angleDelta().y()
        if area.contains(pos) and delta:
            self.zoom_view(0.8 ** (delta / 120), (pos.x() - area.left()) / area.width(),
                           (area.bottom() - pos.y()) / area.height())
            event.accept()
        else:
            super().wheelEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.chart().plotArea().contains(event.position()):
            self.drag_position = event.position()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if self.drag_position is None:
            super().mouseMoveEvent(event)
            return
        self.set_following(False)
        delta = event.position() - self.drag_position
        self.drag_position = event.position()
        area = self.chart().plotArea()
        x, y = self.time_axis, self.value_axis
        width, height = x.max() - x.min(), y.max() - y.min()
        start = max(0.0, x.min() - delta.x() * width / max(1, area.width()))
        bottom = y.min() + delta.y() * height / max(1, area.height())
        x.setRange(start, start + width)
        y.setRange(bottom, bottom + height)

    def mouseReleaseEvent(self, event):
        if self.drag_position is not None and event.button() == Qt.MouseButton.LeftButton:
            self.drag_position = None
            self.unsetCursor()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

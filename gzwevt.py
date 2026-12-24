#!/usr/bin/env python3
"""GZW Xmas 2026 community event tracker (Qt widget, Linux + Windows)."""

import json
from collections import deque
import re
import sys
import time
import urllib.request

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

URL = (
    "https://www.grayzonewarfare.com/api/community-events/xmas-2026"
    "?environment=HeroicCloudProduction"
)
REFRESH_MS = 10_000
RATE_WINDOW_S = 300  # window used for the points/minute average

FACTION_COLORS = {
    "Faction.Player.Alpha": "#4aa3df",
    "Faction.Player.Beta": "#e0a030",
    "Faction.Player.Gamma": "#d9453d",
}
TIER_COLORS = ["#3fae5a", "#3a8fd9", "#b265e0", "#e0a030", "#d9453d"]
GRAY = "#5a5d63"


def fetch():
    req = urllib.request.Request(URL, headers={"User-Agent": "gzwevt/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.load(r)


class Signals(QObject):
    done = Signal(dict)
    failed = Signal(str)


class Job(QRunnable):
    def __init__(self, signals):
        super().__init__()
        self.signals = signals

    def run(self):
        try:
            self.signals.done.emit(fetch())
        except Exception as e:  # network, JSON, ...
            self.signals.failed.emit(str(e))


class Bar(QWidget):
    """Flat progress bar with a custom color."""

    def __init__(self, fraction, color, height=14):
        super().__init__()
        self.fraction, self.color = max(0.0, min(1.0, fraction)), QColor(color)
        self.setFixedHeight(height)
        self.setMinimumWidth(100)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        r = self.rect()
        p.setBrush(QColor("#2a2c31"))
        p.drawRoundedRect(r, 5, 5)
        if self.fraction > 0:
            r.setWidth(max(10, int(r.width() * self.fraction)))
            p.setBrush(self.color)
            p.drawRoundedRect(r, 5, 5)


def fmt(n):
    return f"{int(n):,}".replace(",", "'")


def tier_label(t):
    m = re.search(r"Tier_(\d+)", t.get("name", ""))
    return f"Tier {m.group(1) if m else t.get('id', '?')}"


class TierCard(QFrame):
    def __init__(self, tier, total, color, collapsed=False, on_toggle=None):
        super().__init__()
        reached = tier["reached"] or total >= tier["threshold"]
        accent = color if reached else GRAY
        text = "#f0f0f0" if reached else "#8a8d93"
        self.setStyleSheet(
            f"TierCard{{background:#1f2125;border:2px solid {accent};border-radius:8px;}}"
            f"QLabel{{color:{text};background:transparent;}}"
        )
        lay = QVBoxLayout(self)
        head = QHBoxLayout()
        arrow = QPushButton("▶" if collapsed else "▼")
        arrow.setFlat(True)
        arrow.setCursor(Qt.PointingHandCursor)
        arrow.setFixedWidth(24)
        arrow.setStyleSheet(f"color:{accent};border:none;")
        head.addWidget(arrow)
        title = QLabel(f"<b>{tier_label(tier)}</b>")
        title.setStyleSheet(f"font-size:15px;color:{accent};")
        state = QLabel("UNLOCKED" if reached else "LOCKED")
        state.setStyleSheet(f"color:{accent};font-weight:bold;")
        head.addWidget(title)
        head.addStretch()
        head.addWidget(state)
        lay.addLayout(head)
        details = QWidget()
        dl = QVBoxLayout(details)
        dl.setContentsMargins(0, 0, 0, 0)
        details.setVisible(not collapsed)

        def toggle():
            hide = not details.isHidden()
            details.setVisible(not hide)
            arrow.setText("▶" if hide else "▼")
            if on_toggle:
                on_toggle(hide)

        arrow.clicked.connect(toggle)
        frac = total / tier["threshold"] if tier["threshold"] else 1
        if frac > 1.0:
            frac = 1.0
        dl.addWidget(Bar(frac, accent))
        dl.addWidget(
            QLabel(
                f"{fmt(min(total, tier['threshold']))} / {fmt(tier['threshold'])}"
                f"  ({frac * 100:.2f}%)"
            )
        )
        rewards = ", ".join(
            (f"{r['count']}× " if r["count"] > 1 else "") + r["name"]
            for r in tier.get("rewards", [])
        )
        rl = QLabel(rewards)
        rl.setWordWrap(True)
        rl.setStyleSheet(f"color:{text};font-size:11px;")
        dl.addWidget(rl)
        lay.addWidget(details)


class Window(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("GZW Xmas 2026")
        self.resize(460, 720)
        self.setStyleSheet(
            "QWidget{background:#16181b;color:#e6e6e6;}"
            "QPushButton{background:#2a2c31;border:1px solid #3a3d44;"
            "padding:4px 10px;border-radius:4px;}"
            "QScrollArea{border:none;}"
        )
        self.busy = False  # a request is in flight
        self.pool = QThreadPool.globalInstance()
        self.signals = Signals()
        self.signals.done.connect(self.render)
        self.signals.failed.connect(self.error)

        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.status = QLabel("Loading…")
        self.status.setStyleSheet("color:#8a8d93;")
        btn = QPushButton("Refresh")
        btn.clicked.connect(self.refresh)
        pin = QCheckBox("On top")
        pin.toggled.connect(self.set_on_top)
        top.addWidget(self.status, 1)
        top.addWidget(pin)
        top.addWidget(btn)
        root.addLayout(top)

        self.total = QLabel()
        self.total.setAlignment(Qt.AlignCenter)
        self.total.setStyleSheet("font-size:26px;font-weight:bold;")
        root.addWidget(self.total)

        self.rate = QLabel("– pts/min")
        self.rate.setAlignment(Qt.AlignCenter)
        self.rate.setStyleSheet("font-size:14px;color:#8a8d93;")
        root.addWidget(self.rate)
        self.samples = deque()  # (monotonic time, total points)

        self.body = QVBoxLayout()
        self.body.setAlignment(Qt.AlignTop)
        holder = QWidget()
        holder.setLayout(self.body)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(holder)
        root.addWidget(scroll, 1)

        self.timer = QTimer(self, interval=REFRESH_MS)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def set_on_top(self, on):
        self.setWindowFlag(Qt.WindowStaysOnTopHint, on)
        self.show()

    def refresh(self):
        if self.busy:
            return
        self.busy = True
        self.status.setText("Updating…")
        self.pool.start(Job(self.signals))

    def error(self, msg):
        self.busy = False
        self.status.setText(f"Error: {msg}")

    def clear(self):
        while self.body.count():
            w = self.body.takeAt(0).widget()
            if w:
                w.deleteLater()

    def update_rate(self, total):
        now = time.monotonic()
        if self.samples and total < self.samples[-1][1]:
            # Lower total: likely a transient glitch. Keep the last rate shown,
            # and only treat it as a real counter reset if it persists.
            self.dips = getattr(self, "dips", 0) + 1
            if self.dips < 3:
                return
            self.samples.clear()
        self.dips = 0
        self.samples.append((now, total))
        while len(self.samples) > 2 and now - self.samples[1][0] >= RATE_WINDOW_S:
            self.samples.popleft()
        t0, p0 = self.samples[0]
        span = int(now - t0)
        if now - t0 < 1 and not self.rate.text().startswith("–"):
            return  # keep the previous rate rather than flashing 0.0
        r = max(0.0, (total - p0) / (now - t0) * 60) if now - t0 >= 1 else 0.0
        self.rate.setText(f"{r:,.1f} pts/min  (avg over {span // 60}m{span % 60:02d}s)")

    def render(self, d):
        from datetime import datetime

        self.busy = False

        self.status.setText("Updated " + datetime.now().strftime("%H:%M:%S"))
        total = d["totalPoints"]
        self.total.setText(f"{fmt(total)} pts")
        self.update_rate(total)
        self.clear()
        tiers = sorted(d["tiers"], key=lambda t: t["threshold"])
        if not hasattr(self, "folds"):
            self.folds = {}  # manual fold choices, kept across refreshes
        tier1_done = bool(tiers) and (
            tiers[0]["reached"] or total >= tiers[0]["threshold"]
        )
        for i, t in enumerate(tiers):
            # Default: tier 1 open; tier 2 open once tier 1 is complete; rest folded.
            default = i >= 2 or (i == 1 and not tier1_done)
            key = t.get("id", i)
            collapsed = self.folds.get(key, default)
            self.body.addWidget(
                TierCard(
                    t,
                    total,
                    TIER_COLORS[i % len(TIER_COLORS)],
                    collapsed,
                    lambda c, key=key: self.folds.__setitem__(key, c),
                )
            )

        box = QFrame()
        box.setStyleSheet(
            "QFrame{background:#1f2125;border-radius:8px;}"
            "QLabel{background:transparent;}"
        )
        lay = QVBoxLayout(box)
        lay.addWidget(QLabel("<b>Contributions per faction</b>"))
        for f in sorted(d["factions"], key=lambda f: -f["percentage"]):
            color = FACTION_COLORS.get(f["id"], "#999")
            pts = total * f["percentage"] / 100
            row = QHBoxLayout()
            name = QLabel(f"<b>{f['name']}</b>")
            name.setStyleSheet(f"color:{color};")
            val = QLabel(f"{f['percentage']:.2f}%  ·  ≈{fmt(pts)}")
            val.setAlignment(Qt.AlignRight)
            row.addWidget(name)
            row.addWidget(val)
            lay.addLayout(row)
            lay.addWidget(Bar(f["percentage"] / 100, color, 10))
        self.body.addWidget(box)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    w = Window()
    w.show()
    sys.exit(app.exec())

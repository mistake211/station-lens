import json
import sys
from datetime import datetime
from pathlib import Path
from PyQt6.QtCore import Qt, QProcess, QTimer, QUrl, QLockFile, QStandardPaths
from PyQt6.QtGui import QColor, QDesktopServices
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QCheckBox, QLineEdit, QDoubleSpinBox, QFormLayout,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QMessageBox, QScrollArea
)

fields = {
    "pressure": [
        "Competition %",
        100
    ],
    "reserve": [
        "Relist reserve %",
        0
    ],
    "cap": [
        "Max per item %",
        20
    ],
    "share": [
        "Daily share %",
        1
    ],
    "horizon": [
        "Max days (0 = off)",
        0
    ],
    "minOrders": [
        "Min orders / side",
        1
    ],
    "broker": [
        "Broker each side %",
        3
    ],
    "tax": [
        "Sales tax %",
        7.5
    ],
    "roi": [
        "Min profit %",
        0
    ],
    "volume": [
        "Min units/day",
        1
    ]
}
columns = {
    "rank": "Rank",
    "name": "Item",
    "rating": "Score",
    "cost": "Recommended ISK",
    "qty": "Units",
    "profit": "Net profit",
    "roi": "Profit %",
    "outbidRate": "Outbids/h",
    "recentBids": "Busy bids · 1h",
    "warning": "Risk flags",
    "maxBid": "Break-even bid",
    "newRate": "New buys/h",
    "undercuts": "Ask drops/h",
    "minutes": "Observed min",
    "queue": "Units at bid",
    "recentAsks": "Busy asks · 1h",
    "allocation": "Budget %",
    "daysToSell": "Est. days",
    "margin": "Margin %",
    "vol": "Volume/day",
    "recent": "7d units/day",
    "trend": "7d change %",
    "premium": "Ask vs 7d %",
    "bidDepth": "Bid depth ±2%",
    "askDepth": "Ask depth ±2%",
    "bid": "Bid",
    "ask": "Ask",
    "spread": "Spread",
    "days": "Active days",
    "risk": "Variation %",
    "buyers": "Buy orders",
    "sellers": "Sell orders"
}


def number(x):
    return f"{x:,.2f}".rstrip("0").rstrip(".")


class Cell(QTableWidgetItem):
    def __lt__(self, other):
        a, b = self.value, other.value
        if a is None or b is None:
            ascending = self.tableWidget().horizontalHeader().sortIndicatorOrder() == Qt.SortOrder.AscendingOrder
            return (b is None if ascending else a is None) and a != b
        return a < b


class Window(QWidget):
    def __init__(self, node):
        super().__init__()
        self.setWindowTitle("Station Lens")
        self.resize(1250, 780)
        self.busy = False
        self.data = self.pilot = None
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(12)

        def row(*widgets):
            layout = QHBoxLayout()
            for widget in widgets:
                if widget is None:
                    layout.addStretch()
                else:
                    layout.addWidget(widget)
            root.addLayout(layout)

        self.hub = QComboBox()
        self.hub.addItems("Jita Amarr Dodixie Hek Rens Demo".split())
        self.limit = QComboBox()
        for n in (25, 60, 120, 250):
            self.limit.addItem(f"{n} items", n)
        self.limit.setCurrentIndex(1)
        self.monitor = QCheckBox("Monitor every 6 min")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.start)
        self.monitor.toggled.connect(self.monitoring)
        self.scan = QPushButton("Scan market")
        self.scan.setObjectName("primary")
        self.scan.clicked.connect(self.toggle_scan)
        self.account = QPushButton("Link EVE character")
        self.account.setCheckable(True)
        row(QLabel("<b>◈　STATION LENS</b>"), None, self.account, self.hub,
            self.limit, self.monitor, self.scan)

        panel = QWidget()
        bar = QHBoxLayout(panel)
        self.client = QLineEdit()
        self.client.setPlaceholderText("Public client ID only")
        link = QPushButton("Sign in on CCP’s site")
        link.clicked.connect(lambda: self.send("link", id=self.client.text().strip()))
        self.unlink = QPushButton("Unlink")
        self.unlink.clicked.connect(lambda: self.send("unlink"))
        self.rates = QLabel()
        for widget in (self.client, link, self.unlink, self.rates):
            bar.addWidget(widget)
        root.addWidget(panel)
        panel.hide()
        self.account.toggled.connect(panel.setVisible)
        self.title = QLabel("Choose a station or try Demo")
        self.title.setObjectName("title")
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        self.status.setStyleSheet("color:#ffcf89")
        root.addWidget(self.title)
        root.addWidget(self.status)

        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.calculate)
        self.inputs = {}
        def spin(key, value, maximum):
            box = QDoubleSpinBox()
            box.setDecimals(4 if key != "budget" else 2)
            box.setRange(1 if key == "budget" else 0, maximum)
            box.setGroupSeparatorShown(True)
            box.setValue(value)
            box.valueChanged.connect(lambda: self.debounce.start(100))
            self.inputs[key] = box
            return box

        budget = spin("budget", 100000000, 9e15)
        budget.setSingleStep(1000000)
        self.metrics = [QLabel("—") for _ in range(4)]
        row(QLabel("Budget · ISK"), budget, None, *self.metrics)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        sidebar = QScrollArea()
        sidebar.setWidgetResizable(True)
        sidebar.setMinimumWidth(244)
        container = QWidget()
        form = QFormLayout(container)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        for key, (label, default) in fields.items():
            maximum = 1e12 if key in ("volume", "roi", "horizon", "minOrders", "pressure") else 100
            form.addRow(label, spin(key, default, maximum))
        sidebar.setWidget(container)
        body.addWidget(sidebar)
        right = QVBoxLayout()
        body.addLayout(right, 1)
        toolbar = QHBoxLayout()
        right.addLayout(toolbar)
        self.count = QLabel("Opportunities")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search items")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self.filter)
        self.funded = QCheckBox("Recommended only")
        self.funded.toggled.connect(self.filter)
        self.show_flagged = QCheckBox("Show flagged items")
        self.show_flagged.setChecked(True)
        self.show_flagged.setToolTip("Hide or show items with risk flags without changing the plan.")
        self.show_flagged.toggled.connect(self.filter)
        best = QPushButton("Best first")
        best.clicked.connect(self.rank)
        for widget in (self.count, self.search, self.funded, self.show_flagged, best):
            toolbar.addWidget(widget)
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(list(columns.values()))
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setSortingEnabled(True)
        self.rank()
        right.addWidget(self.table)
        self.note = QLabel()
        self.note.setWordWrap(True)
        root.addWidget(self.note)
        self.worker = QProcess(self)
        self.worker.readyReadStandardOutput.connect(self.receive)
        self.worker.errorOccurred.connect(lambda: self.status.setText(self.worker.errorString()))
        self.worker.finished.connect(self.stopped)
        self.worker.start(node, [str(Path(__file__).with_name("worker.mjs"))])

    def stopped(self):
        self.scan.setEnabled(False)
        self.timer.stop()
        self.status.setText("Scanner stopped. " + bytes(self.worker.readAllStandardError()).decode()[:300])

    def closeEvent(self, event):
        self.worker.closeWriteChannel()
        if not self.worker.waitForFinished(1000):
            self.worker.kill()
            self.worker.waitForFinished()
        event.accept()

    def send(self, action, **params):
        self.worker.write((json.dumps(dict(action=action, **params)) + "\n").encode())

    def calculate(self):
        if self.data:
            self.send("plan", options={k: w.value() for k, w in self.inputs.items()})

    def monitoring(self, on):
        if on:
            self.timer.start(360000)
            self.start()
        else:
            self.timer.stop()

    def toggle_scan(self):
        if self.busy:
            self.monitor.setChecked(False)
            self.send("cancel")
        else:
            self.start()

    def start(self):
        if self.busy:
            return
        self.set_busy(True)
        self.status.setText("Requesting market orders…")
        self.send("scan", hub=self.hub.currentText().lower(), limit=self.limit.currentData())

    def set_busy(self, busy):
        self.busy = busy
        self.scan.setText("Cancel" if busy else "Scan market")
        self.hub.setDisabled(busy)
        self.limit.setDisabled(busy)

    def receive(self):
        while self.worker.canReadLine():
            msg = json.loads(bytes(self.worker.readLine()))
            if "status" in msg:
                self.status.setText(msg["status"])
            if "url" in msg:
                if not QDesktopServices.openUrl(QUrl(msg["url"])):
                    self.status.setText("Could not open CCP sign-in.")
            if msg.get("done"):
                self.set_busy(False)
            if "pilot" in msg:
                self.pilot = msg["pilot"]
                self.unlink.setVisible(bool(self.pilot))
                self.account.setText(self.pilot["name"] if self.pilot else "Link EVE character")
                self.client.setText(self.pilot["client_id"] if self.pilot else "")
            if msg.get("data"):
                self.data = d = msg["data"]
                self.table.setRowCount(0)
                self.count.setText("Calculating…")
                self.hub.setCurrentText(d["hub"].title())
                label = "Demo · Fictional prices" if d["hub"] == "demo" else d["hub"].title()
                stamp = datetime.fromisoformat(d["time"]).astimezone()
                measured = sum((r.get("minutes") or 0) > 0 for r in d["rows"])
                self.title.setText(f"{label}   ·   {stamp:%b %d, %H:%M}   ·   {len(d['rows'])} of {d['total']} markets")
                self.note.setText(f"{measured} items with measured competition. Scan 4–30 minutes apart to update rates. Volume is regional. Profit estimates assume both orders fill.")
                self.rank()
            if "pilot" in msg or "data" in msg:
                hub = self.data["hub"] if self.data else self.hub.currentText().lower()
                rates = (self.pilot or {}).get("rates", {}).get(hub, {})
                self.inputs["broker"].setValue(rates.get("broker", 3))
                self.inputs["tax"].setValue(rates.get("tax", 7.5))
                self.rates.setText(f"Accounting {rates['accounting']} · Broker Relations {rates['relations']}" if rates else "Base rates")
                self.calculate()
            if "items" in msg:
                self.populate(msg["items"], msg["budget"])

    def rank(self):
        self.table.sortItems(0, Qt.SortOrder.AscendingOrder)

    def populate(self, items, budget):
        cost = sum(i["cost"] for i in items)
        profit = sum(i["profit"] for i in items)
        roi = number(100 * profit / cost) + "%" if cost else "—"
        for widget, label, value in zip(self.metrics, ("Recommended", "Potential profit", "ROI", "Unallocated"),
                                        (number(cost), number(profit), roi, number(budget-cost))):
            widget.setText(f"<small>{label}</small><br><b>{value}</b>")
        slow = [i for i in items if i["daysToSell"] is not None and i["daysToSell"] > 30]
        note = self.note.text().split("  ⚠")[0]
        if slow:
            note += f"  ⚠ {number(sum(i['cost'] for i in slow))} ISK may take over 30 days to sell."
        self.note.setText(note)
        table = self.table
        table.setSortingEnabled(False)
        table.setRowCount(len(items))
        for row, item in enumerate(items):
            for col, key in enumerate(columns):
                v = item.get(key)
                text = "—" if v is None else v if isinstance(v, str) else number(v)
                if v is not None and key in ("roi", "margin", "risk", "trend", "premium", "allocation"):
                    text += "%"
                if key == "daysToSell" and v is not None and v < .01:
                    text = "<0.01"
                cell = Cell(text)
                cell.value = v
                if key == "name":
                    cell.flagged = bool(item["flags"])
                if not isinstance(v, str):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if key in ("profit", "roi"):
                    cell.setForeground(QColor("#59e4c6"))
                table.setItem(row, col, cell)
        table.setSortingEnabled(True)
        table.resizeColumnsToContents()
        self.filter()

    def filter(self):
        query = self.search.text().strip().casefold()
        shown = funded = 0
        for row in range(self.table.rowCount()):
            qty = self.table.item(row, 4).value
            funded += bool(qty)
            name = self.table.item(row, 1)
            visible = (query in name.text().casefold()
                       and (qty or not self.funded.isChecked())
                       and (self.show_flagged.isChecked() or not name.flagged))
            self.table.setRowHidden(row, not visible)
            shown += bool(visible)
        self.count.setText(f"{shown} shown · {funded} funded")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Station Lens")
    app.setDesktopFileName("station-lens")
    lock = QLockFile(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation) + "/station-lens.lock")
    if not lock.tryLock():
        QMessageBox.information(None, "Station Lens", "Station Lens is already running.")
        sys.exit()
    app.setStyle("Fusion")
    app.setStyleSheet("""
        QWidget {background:#0c141f;color:#e2ebf5;font-size:14px}
        QLabel#title {font-size:21px;font-weight:bold}
        QLineEdit,QDoubleSpinBox,QComboBox,QPushButton,QHeaderView::section {
            background:#172638;border:1px solid #30445b;border-radius:5px;padding:7px}
        QPushButton:hover,QPushButton:checked {border-color:#59e4c6}
        QPushButton#primary {background:#59e4c6;color:#062722;font-weight:bold}
        QTableWidget,QScrollArea {border:1px solid #28394c;alternate-background-color:#111e2d;
            gridline-color:#203043;selection-background-color:#205263}
        QTableWidget::item {padding:5px}
    """)
    window = Window(sys.argv[1])
    window.show()
    sys.exit(app.exec())

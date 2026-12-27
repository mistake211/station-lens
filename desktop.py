import json
import sys
from datetime import datetime
from pathlib import Path
from PyQt6.QtCore import Qt, QProcess, QTimer, QUrl, QSettings, QLockFile, QStandardPaths
from PyQt6.QtGui import QColor, QDesktopServices, QPalette
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QCheckBox, QLineEdit, QDoubleSpinBox, QFormLayout,
    QTableWidget, QTableWidgetItem, QAbstractItemView, QMessageBox, QScrollArea,
    QDialog, QDialogButtonBox, QGridLayout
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
        root.setContentsMargins(14, 12, 14, 10)
        root.setSpacing(9)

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
        row(QLabel("<b>Station Lens</b>"), None, self.account, self.hub,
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
        self.status.setStyleSheet("color:#ffbd81")
        root.addWidget(self.title)
        self.status.hide()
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
        for metric in self.metrics:
            metric.setMinimumWidth(145)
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
        chooser = QPushButton("Columns…")
        chooser.clicked.connect(self.choose_columns)
        for widget in (self.count, self.search, self.funded, self.show_flagged, best, chooser):
            toolbar.addWidget(widget)
        self.table = QTableWidget(0, len(columns))
        self.table.setHorizontalHeaderLabels(list(columns.values()))
        self.settings = QSettings("Station Lens", "Station Lens")
        self.apply_columns(self.settings.value("hiddenColumns", [], type=list))
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setDefaultSectionSize(27)
        self.table.verticalHeader().setMinimumSectionSize(22)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setSortingEnabled(True)
        self.rank()
        right.addWidget(self.table)
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setObjectName("note")
        root.addWidget(self.note)
        self.restore_preferences()
        self.worker = QProcess(self)
        self.worker.readyReadStandardOutput.connect(self.receive)
        self.worker.errorOccurred.connect(lambda: self.set_status(self.worker.errorString()))
        self.worker.finished.connect(self.stopped)
        self.worker.start(node, [str(Path(__file__).with_name("worker.mjs"))])

    def restore_preferences(self):
        prefs = self.settings
        if prefs.contains("geometry"):
            self.restoreGeometry(prefs.value("geometry"))
        self.hub.setCurrentText(prefs.value("hub", self.hub.currentText()))
        self.limit.setCurrentText(prefs.value("limit", self.limit.currentText()))
        self.search.setText(prefs.value("search", "", type=str))
        self.funded.setChecked(prefs.value("funded", False, type=bool))
        self.show_flagged.setChecked(prefs.value("showFlagged", True, type=bool))
        self.account.setChecked(prefs.value("accountExpanded", False, type=bool))
        sort = prefs.value("sort", "rank")
        if sort in columns:
            order = Qt.SortOrder.DescendingOrder if prefs.value("descending", False, type=bool) else Qt.SortOrder.AscendingOrder
            self.table.sortItems(list(columns).index(sort), order)
        self.manual_fees = set()
        for key, box in self.inputs.items():
            path = "inputs/" + key
            if prefs.contains(path):
                box.setValue(prefs.value(path, type=float))
            if key in ("broker", "tax"):
                if prefs.contains(path):
                    self.manual_fees.add(key)
                box.valueChanged.connect(lambda _, k=key: self.mark_manual(k))

    def mark_manual(self, key):
        self.manual_fees.add(key)
        self.rates.setText("Manual fee settings")

    def save_preferences(self):
        prefs = self.settings
        prefs.setValue("geometry", self.saveGeometry())
        prefs.setValue("hub", self.hub.currentText())
        prefs.setValue("limit", self.limit.currentText())
        prefs.setValue("monitor", self.monitor.isChecked())
        prefs.setValue("search", self.search.text())
        prefs.setValue("funded", self.funded.isChecked())
        prefs.setValue("showFlagged", self.show_flagged.isChecked())
        prefs.setValue("accountExpanded", self.account.isChecked())
        header = self.table.horizontalHeader()
        prefs.setValue("sort", list(columns)[header.sortIndicatorSection()])
        prefs.setValue("descending", header.sortIndicatorOrder() == Qt.SortOrder.DescendingOrder)
        for key, box in self.inputs.items():
            box.interpretText()
            if key in ("broker", "tax") and key not in self.manual_fees:
                prefs.remove("inputs/" + key)
            else:
                prefs.setValue("inputs/" + key, box.value())
        prefs.sync()

    def apply_columns(self, hidden):
        for index, key in enumerate(columns):
            self.table.setColumnHidden(index, key != "name" and key in hidden)

    def choose_columns(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Visible statistics")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Choose the statistics to display. Item names stay visible."))
        grid = QGridLayout()
        layout.addLayout(grid)
        checks = {}
        for index, (key, label) in enumerate(columns.items()):
            if key == "name":
                continue
            check = QCheckBox(label)
            check.setChecked(not self.table.isColumnHidden(index))
            grid.addWidget(check, len(checks) % 11, len(checks) // 11)
            checks[key] = check

        def select_all(checked):
            for check in checks.values():
                check.setChecked(checked)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        role = QDialogButtonBox.ButtonRole.ActionRole
        buttons.addButton("Show all", role).clicked.connect(lambda: select_all(True))
        buttons.addButton("Clear all", role).clicked.connect(lambda: select_all(False))
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            hidden = [key for key, check in checks.items() if not check.isChecked()]
            self.apply_columns(hidden)
            self.table.resizeColumnsToContents()
            self.settings.setValue("hiddenColumns", hidden)
            self.settings.sync()

    def set_status(self, message):
        self.status.setText(message)
        self.status.setVisible(bool(message))

    def stopped(self):
        self.scan.setEnabled(False)
        self.timer.stop()
        self.set_status("Scanner stopped. " + bytes(self.worker.readAllStandardError()).decode()[:300])

    def closeEvent(self, event):
        self.save_preferences()
        self.timer.stop()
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
        self.set_status("Requesting market orders…")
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
                self.set_status(msg["status"])
            if "url" in msg:
                if not QDesktopServices.openUrl(QUrl(msg["url"])):
                    self.set_status("Could not open CCP sign-in.")
            if msg.get("done"):
                self.set_busy(False)
            initial = "pilot" in msg and "data" in msg
            if "pilot" in msg:
                if not initial:
                    self.manual_fees.clear()
                self.pilot = msg["pilot"]
                self.unlink.setVisible(bool(self.pilot))
                self.account.setText(self.pilot["name"] if self.pilot else "Link EVE character")
                self.client.setText(self.pilot["client_id"] if self.pilot else "")
            if msg.get("data"):
                self.data = d = msg["data"]
                self.table.setRowCount(0)
                self.count.setText("Calculating…")
                if not initial or not self.settings.contains("hub"):
                    self.hub.setCurrentText(d["hub"].title())
                label = "Demo · Fictional prices" if d["hub"] == "demo" else d["hub"].title()
                stamp = datetime.fromisoformat(d["time"]).astimezone()
                measured = sum((r.get("minutes") or 0) > 0 for r in d["rows"])
                self.title.setText(f"{label}   ·   {stamp:%b %d, %H:%M}   ·   {len(d['rows'])} of {d['total']} markets")
                self.note.setText(f"{measured} items with measured competition. Scan 4–30 minutes apart to update rates. Volume is regional. Profit estimates assume both orders fill.")
            if "pilot" in msg or "data" in msg:
                hub = self.data["hub"] if self.data else self.hub.currentText().lower()
                rates = (self.pilot or {}).get("rates", {}).get(hub, {})
                for key, base in (("broker", 3), ("tax", 7.5)):
                    if key not in self.manual_fees:
                        box = self.inputs[key]
                        box.blockSignals(True)
                        box.setValue(rates.get(key, base))
                        box.blockSignals(False)
                self.rates.setText(f"Accounting {rates['accounting']} · Broker Relations {rates['relations']}" if rates else "Base rates")
                if self.manual_fees:
                    self.rates.setText("Manual fee settings")
                self.calculate()
            if initial and self.settings.value("monitor", False, type=bool):
                self.monitor.setChecked(True)
            if "items" in msg:
                self.populate(msg["items"], msg["budget"])

    def rank(self):
        self.table.sortItems(0, Qt.SortOrder.AscendingOrder)

    def populate(self, items, budget):
        cost = sum(i["cost"] for i in items)
        profit = sum(i["profit"] for i in items)
        roi = number(100 * profit / cost) + "%" if cost else "—"
        for widget, color, label, value in zip(self.metrics, ("#8ac5ff", "#74ddb2", "#c6a4ff", "#edc57e"), ("Recommended", "Potential profit", "ROI", "Unallocated"),
                                        (number(cost), number(profit), roi, number(budget-cost))):
            widget.setText(f'<small>{label}</small><br><b style="color:{color}">{value}</b>')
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
                if v is None or text == "—":
                    cell.setForeground(QColor("#89909b"))
                elif key == "warning":
                    cell.setForeground(QColor("#ffab91"))
                elif key in accents:
                    cell.setForeground(QColor(accents[key]))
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


accents = {
    "cost": "#8ac5ff", "profit": "#74ddb2", "roi": "#c6a4ff",
    "bid": "#8ac5ff", "ask": "#edc57e", "rank": "#a2a9b4",
}


def apply_theme(app):
    app.setStyle("Fusion")
    palette = app.palette()
    for role, color in {
        "Window": "#191a1e", "WindowText": "#e2e3e8", "Base": "#26282e",
        "Text": "#e2e3e8", "Button": "#41444c", "ButtonText": "#e2e3e8",
        "Highlight": "#486da0", "HighlightedText": "#ffffff", "Mid": "#747985",
    }.items():
        palette.setColor(getattr(QPalette.ColorRole, role), QColor(color))
    app.setPalette(palette)
    app.setStyleSheet("""
        QWidget {background:#191a1e;color:#e2e3e8;font-size:13px}
        QLabel#title {font-size:16px;font-weight:600}
        QLabel#note {color:#a9adb8;font-size:12px}
        QLineEdit,QDoubleSpinBox,QComboBox,QPushButton {
            background:#26282e;border:1px solid #41444c;border-radius:2px;padding:5px 8px}
        QLineEdit,QDoubleSpinBox {background:#202126}
        QPushButton:hover,QPushButton:checked,QComboBox:hover {background:#343740}
        QPushButton:pressed {background:#414652}
        QLineEdit:focus,QDoubleSpinBox:focus,QComboBox:focus,QPushButton:focus {border-color:#8ac5ff}
        QPushButton#primary {background:#94bfff;color:#111a29;border-color:#94bfff;font-weight:bold}
        QPushButton#primary:hover {background:#b2d2ff}
        QWidget:disabled {color:#9398a3}
        QScrollArea {border:0;border-right:1px solid #393b42}
        QTableWidget {border:0;background:#1c1d22;alternate-background-color:#222329;
            selection-background-color:#394964;selection-color:white}
        QTableWidget::item {padding:2px 6px}
        QHeaderView::section {background:#2c2e35;color:#c9cdd6;border:0;
            border-bottom:1px solid #484b56;padding:6px;font-weight:600}
        QHeaderView::section:hover {background:#3a3e48}
        QScrollBar {background:#191a1e;border:0}
        QScrollBar:vertical {width:10px}
        QScrollBar:horizontal {height:10px}
        QScrollBar::handle {background:#555965;border-radius:3px;min-width:24px;min-height:24px}
        QScrollBar::handle:hover {background:#808594}
        QScrollBar::add-line,QScrollBar::sub-line {width:0;height:0}
        QScrollBar::add-page,QScrollBar::sub-page {background:transparent}
        QCheckBox::indicator:unchecked {background:#26282e;border:1px solid #858a96;border-radius:2px;width:12px;height:12px}
        QToolTip {background:#32343b;color:white;border:1px solid #555964;padding:4px}
    """)


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setApplicationName("Station Lens")
    app.setDesktopFileName("station-lens")
    lock = QLockFile(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.RuntimeLocation) + "/station-lens.lock")
    if not lock.tryLock():
        QMessageBox.information(None, "Station Lens", "Station Lens is already running.")
        sys.exit()
    apply_theme(app)
    window = Window(sys.argv[1])
    window.show()
    sys.exit(app.exec())

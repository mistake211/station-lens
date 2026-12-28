import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from PyQt6.QtCore import QAbstractTableModel, QModelIndex, Qt, QProcess, QTimer, QUrl, QSettings, QLockFile, QStandardPaths
from PyQt6.QtGui import QColor, QDesktopServices, QPalette
from PyQt6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QComboBox, QCheckBox, QLineEdit, QDoubleSpinBox, QFormLayout,
    QTableView, QTableWidget, QTableWidgetItem, QAbstractItemView, QMessageBox, QScrollArea,
    QDialog, QDialogButtonBox, QGridLayout, QTabWidget
)

risk_rules = {
    "volatile": ("Volatile", "30-day variation > %", 15),
    "premium": ("High ask", "Ask above 7-day average > %", 20),
    "falling": ("Falling", "Weekly price decline > %", 10),
    "outbid": ("Frequent outbids", "Outbids per hour ≥", 2),
    "busy": ("Busy bids", "Recent bids in one hour ≥", 4),
    "asks": ("Falling asks", "Ask drops per hour ≥", 2),
    "queue": ("Large queue", "Queue > daily volume ×", 1),
    "orders": ("Few orders", "Orders on either side <", 5),
    "depth": ("Thin depth", "Depth < daily share in units ×", 1),
    "days": ("Slow sales", "Estimated days to sell >", 30),
}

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


class BookModel(QAbstractTableModel):
    headers = ("Item", "Bid", "Ask", "Spread", "Spread %", "Units at bid",
               "Units at ask", "Buy orders", "Sell orders", "Type ID")

    def __init__(self, parent):
        super().__init__(parent)
        self.source = self.rows = []
        self.column = 0
        self.order = Qt.SortOrder.AscendingOrder

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent=QModelIndex()):
        return len(self.headers)

    def headerData(self, section, orientation, role):
        if orientation == Qt.Orientation.Horizontal and role == Qt.ItemDataRole.DisplayRole:
            return self.headers[section]

    def data(self, index, role):
        if not index.isValid():
            return None
        col = index.column()
        value = self.rows[index.row()][col]
        if role == Qt.ItemDataRole.DisplayRole:
            if value is None:
                return "—"
            return str(value) if col in (0, 9) else number(value) + ("%" if col == 4 else "")
        if role == Qt.ItemDataRole.TextAlignmentRole and col:
            return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        if role == Qt.ItemDataRole.ForegroundRole:
            if value is None:
                return QColor("#89909b")
            if col in (1, 2):
                return QColor("#8ac5ff" if col == 1 else "#edc57e")
            if col in (3, 4):
                return QColor("#74ddb2" if value > 0 else "#ffab91")

    def sort(self, column, order):
        self.column, self.order = column, order
        self.beginResetModel()
        present = [r for r in self.rows if r[column] is not None]
        present.sort(key=lambda r: r[column] if column else r[0].casefold(),
                     reverse=order == Qt.SortOrder.DescendingOrder)
        self.rows = present + [r for r in self.rows if r[column] is None]
        self.endResetModel()

    def filter(self, query, mode):
        query = query.strip().casefold()
        self.rows = [r for r in self.source
                     if (query in r[0].casefold() or query in str(r[9]))
                     and (mode == 0 or (mode == 1 and (r[3] or 0) > 0)
                          or (mode == 2 and r[2] is None) or (mode == 3 and r[1] is None))]
        self.sort(self.column, self.order)


class OverviewTab(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 10)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.query = QLineEdit()
        self.query.setPlaceholderText("Search all listed items by name or type ID")
        self.mode = QComboBox()
        self.mode.addItems(["All listings", "Positive spread", "Buy orders only", "Sell orders only"])
        self.hub = QComboBox()
        self.hub.addItems("Jita Amarr Dodixie Hek Rens Demo".split())
        self.hub.setCurrentText(owner.hub.currentText())
        self.hub.currentTextChanged.connect(owner.hub.setCurrentText)
        owner.hub.currentTextChanged.connect(self.hub.setCurrentText)
        self.refresh = QPushButton("Refresh order book")
        self.refresh.setObjectName("primary")
        self.refresh.clicked.connect(self.request)
        for widget in (self.query, self.mode, self.hub, self.refresh):
            bar.addWidget(widget)
        self.summary = QLabel("Refresh the order book or start a Station Trading scan to see all listings.")
        layout.addWidget(self.summary)
        self.progress = QLabel()
        self.progress.setTextFormat(Qt.TextFormat.PlainText)
        layout.addWidget(self.progress)
        self.model = BookModel(self)
        table = QTableView()
        table.setModel(self.model)
        table.setSortingEnabled(True)
        table.sortByColumn(0, Qt.SortOrder.AscendingOrder)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(27)
        table.setShowGrid(False)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setColumnWidth(0, 310)
        table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(table, 1)
        layout.addWidget(QLabel("Spread % = (ask − bid) / bid, before fees. This view ignores the trading budget, risk and history filters."))
        self.query.textChanged.connect(self.filter)
        self.mode.currentIndexChanged.connect(self.filter)

    def request(self):
        if self.owner.busy:
            self.owner.toggle_scan()
        else:
            self.owner.start(overview=True)

    def load(self, book):
        self.model.source = book["rows"]
        stamp = datetime.fromtimestamp(book["observed"] / 1000)
        self.label = (f"{book['hub'].title()} · {stamp:%b %d, %H:%M} · {len(book['rows']):,} listed items"
                      f" · {book['total']:,} positive spreads")
        self.filter()

    def filter(self):
        if hasattr(self, "label"):
            self.model.filter(self.query.text(), self.mode.currentIndex())
            self.summary.setText(f"{self.label} · {self.model.rowCount():,} shown")


class OrdersTab(QWidget):
    def __init__(self, owner):
        super().__init__()
        self.owner = owner
        self.rows = []
        self.connected = False
        self.pilot_name = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 10)
        bar = QHBoxLayout()
        layout.addLayout(bar)
        self.title = QLabel("My orders")
        self.title.setObjectName("title")
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.side = QComboBox()
        self.side.addItems(["All orders", "Buy", "Sell"])
        self.search = QLineEdit()
        self.search.setClearButtonEnabled(True)
        self.search.setPlaceholderText("Search items, locations or order IDs")
        self.login = QPushButton("Log in with EVE Online")
        self.login.clicked.connect(owner.sign_in)
        self.login.setEnabled(False)
        self.refresh = QPushButton("Refresh orders")
        self.refresh.setObjectName("primary")
        self.refresh.clicked.connect(self.request)
        self.refresh.setEnabled(False)
        for widget in (self.title, self.side, self.search, self.login, self.refresh):
            bar.addWidget(widget)
        self.status = QLabel()
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.summary = QLabel()
        layout.addWidget(self.summary)
        headers = ["Side", "Item", "Price · ISK", "Remaining", "Original", "Value left · ISK",
                   "Location", "Expires · local", "Range", "Account", "Order ID"]
        self.table = QTableWidget(0, len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(28)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setSortingEnabled(True)
        self.table.sortItems(5, Qt.SortOrder.DescendingOrder)
        layout.addWidget(self.table, 1)
        note = QLabel("All locations · Remaining value is price × units left, before fees. EVE may cache recent changes.")
        note.setObjectName("note")
        layout.addWidget(note)
        self.side.currentIndexChanged.connect(self.render)
        self.search.textChanged.connect(self.render)

    def reset(self, pilot, connected):
        self.connected = connected
        self.pilot_name = pilot["name"] if pilot else ""
        self.title.setText(self.pilot_name or "My orders")
        self.rows = []
        self.search.clear()
        self.side.setCurrentIndex(0)
        self.render()
        self.summary.clear()
        self.login.setEnabled(True)
        self.login.setText("Switch character" if connected else "Log in with EVE Online")
        self.refresh.setEnabled(False)
        self.status.setText("Loading active orders…" if connected else
                            "Log in to read active orders. ESI setup must include esi-markets.read_character_orders.v1.")

    def request(self):
        self.refresh.setEnabled(False)
        self.status.setText("Refreshing active orders…")
        self.owner.send("orders")

    def receive(self, msg):
        if not self.connected:
            return
        if "orderError" in msg:
            self.refresh.setEnabled(True)
            self.status.setText("Could not update orders. " + msg["orderError"] +
                                (" Showing the previous snapshot." if self.rows else ""))
        if "orders" in msg:
            snapshot = msg["orders"]
            self.rows = snapshot["rows"]
            self.refresh.setEnabled(True)
            stamp = datetime.fromtimestamp(snapshot["time"] / 1000)
            self.status.setText(f"Retrieved {stamp:%b %d, %H:%M:%S} · " +
                                (f"{len(self.rows)} active orders" if self.rows else "No active orders"))
            self.render()

    def render(self):
        query = self.search.text().strip().casefold()
        orders = [o for o in self.rows if (not self.side.currentIndex() or o["side"] == self.side.currentText())
                  and query in f"{o['name']} {o['location']} {o['id']}".casefold()]
        table = self.table
        table.setSortingEnabled(False)
        table.setRowCount(len(orders))
        amounts = {"Buy": 0, "Sell": 0}
        for row, order in enumerate(orders):
            value = order["price"] * order["left"]
            amounts[order["side"]] += value
            values = (order["side"], order["name"], order["price"], order["left"], order["total"],
                      value, order["location"], order["expires"], order["range"],
                      "Corporation" if order["corporation"] else "Personal", order["id"])
            for col, v in enumerate(values):
                text = str(v) if isinstance(v, str) else number(v)
                if col == 7:
                    text = datetime.fromtimestamp(v / 1000).strftime("%Y-%m-%d %H:%M")
                cell = Cell(text)
                cell.value = v
                if col in (0, 5):
                    cell.setForeground(QColor("#8ac5ff" if order["side"] == "Buy" else "#edc57e"))
                if col in (2, 3, 4, 5):
                    cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                table.setItem(row, col, cell)
        table.setSortingEnabled(True)
        table.resizeColumnsToContents()
        self.summary.setText(f"{len(orders)} shown   ·   Buy {number(amounts['Buy'])} ISK   ·   Sell {number(amounts['Sell'])} ISK")


class Window(QWidget):
    def __init__(self, node):
        super().__init__()
        self.setWindowTitle("Station Lens")
        self.resize(1250, 780)
        self.busy = False
        self.data = self.pilot = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget()
        outer.addWidget(self.tabs)
        trading = QWidget()
        self.tabs.addTab(trading, "Station Trading")
        root = QVBoxLayout(trading)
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
        for n in (25, 60, 120, 250, 500, 1000, 2500):
            self.limit.addItem(f"{n} items", n)
        self.limit.addItem("All spreads", "all")
        self.limit.setCurrentIndex(4)
        self.limit.setToolTip("Detailed histories for positive spreads. About 11 minutes per 1,000 uncached items. Market Overview shows all listings first.")
        self.monitor = QCheckBox("Monitor every 6 min")
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.start)
        self.monitor.toggled.connect(self.monitoring)
        self.scan = QPushButton("Scan market")
        self.scan.setObjectName("primary")
        self.scan.clicked.connect(self.toggle_scan)
        self.account = QPushButton("Log in with EVE Online")
        self.account.setEnabled(False)
        self.account.clicked.connect(self.sign_in)
        self.setup = QPushButton("ESI setup…")
        self.setup.setEnabled(False)
        self.setup.clicked.connect(self.configure_esi)
        self.unlink = QPushButton("Unlink")
        self.unlink.clicked.connect(lambda: self.send("unlink"))
        self.unlink.hide()
        self.character = QLabel("No character linked")
        self.character.setTextFormat(Qt.TextFormat.PlainText)
        self.rates = QLabel()
        self.auth_status = QLabel()
        self.auth_status.setTextFormat(Qt.TextFormat.PlainText)
        self.auth_status.setWordWrap(True)
        self.auth_status.hide()
        row(QLabel("<b>Station Lens</b>"), None, self.hub, self.limit, self.monitor, self.scan)
        row(self.account, self.setup, self.unlink, None, self.character, self.rates)
        root.addWidget(self.auth_status)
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
        self.use_budget = QCheckBox("Use budget · ISK")
        self.use_budget.setChecked(True)
        self.browse_note = QLabel("Budget off · Returns assume percentage fees unless Max days limits the batch.")
        row(self.use_budget, budget, None, self.browse_note, *self.metrics)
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
        risk_button = QPushButton("Risk filters…")
        risk_button.clicked.connect(self.choose_risks)
        form.insertRow(0, risk_button)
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
        self.show_flagged.setToolTip("Uncheck to hide items matching any exclusion selected in Risk filters.")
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
        self.overview = OverviewTab(self)
        self.tabs.addTab(self.overview, "Market Overview")
        self.orders = OrdersTab(self)
        self.tabs.addTab(self.orders, "My Orders")
        previous = self.settings.value("activeTab", 0, type=int)
        default_tab = "overview" if previous == 2 else "trading"
        self.views = ["trading", "overview", "orders"]
        view = self.settings.value("view", default_tab)
        self.tabs.setCurrentIndex(self.views.index(view) if view in self.views else 0)
        self.budget_mode(self.use_budget.isChecked())
        self.use_budget.toggled.connect(self.budget_mode)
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
        saved_limit = prefs.value("limit", "500 items")
        if saved_limit == "250 items" and not prefs.contains("coverageVersion"):
            saved_limit = "500 items"
        if saved_limit != "60 items" or prefs.contains("risk/version"):
            self.limit.setCurrentText(saved_limit)
        self.thresholds = {key: prefs.value("risk/" + key, rule[2], type=float)
                           for key, rule in risk_rules.items()}
        self.exclusions = set(prefs.value("risk/exclusions", list(risk_rules), type=list))
        self.search.setText(prefs.value("search", "", type=str))
        self.use_budget.setChecked(prefs.value("useBudget", True, type=bool))
        self.funded.setChecked(prefs.value("funded", False, type=bool))
        self.show_flagged.setChecked(prefs.value("showFlagged", True, type=bool))
        self.client_id = prefs.value("esi/clientID", os.getenv("EVE_CLIENT_ID", ""), type=str).strip()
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

    def auth_message(self, text):
        self.auth_status.setText(text)
        self.orders.status.setText(text)
        self.auth_status.setVisible(bool(text))

    def open_login(self, url):
        target = QUrl(url)
        if target.scheme() != "https" or target.host() != "login.eveonline.com":
            self.auth_message("Unexpected EVE sign-in URL. Please try again.")
            self.send("cancelLogin")
        elif not QDesktopServices.openUrl(target):
            self.auth_message("Could not open CCP sign-in. Check your default browser and try again.")
            self.send("cancelLogin")
        else:
            self.auth_message("Select a character in your browser. Keep Station Lens open until the import finishes.")

    def sign_in(self):
        if not self.client_id:
            self.configure_esi()
            return
        self.auth_message("Opening EVE Online sign-in…")
        self.send("link", id=self.client_id)

    def configure_esi(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("EVE Online · ESI setup")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Register a native application with CCP using PKCE, or use an existing client ID."))
        portal = QPushButton("Open EVE Developers in browser")
        portal.clicked.connect(lambda: QDesktopServices.openUrl(QUrl("https://developers.eveonline.com/")))
        layout.addWidget(portal)
        for label, value in (("Callback URL", "http://127.0.0.1:48171/callback"),
                             ("Skills and standings", "esi-skills.read_skills.v1  esi-characters.read_standings.v1"),
                             ("Read active market orders", "esi-markets.read_character_orders.v1")):
            layout.addWidget(QLabel(label))
            field = QLineEdit(value)
            field.setReadOnly(True)
            layout.addWidget(field)
        layout.addWidget(QLabel("Public client ID · Never enter a secret, password or token here."))
        client = QLineEdit(self.client_id)
        client.setPlaceholderText("Public client ID")
        layout.addWidget(client)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        login = buttons.addButton("Save and log in", QDialogButtonBox.ButtonRole.AcceptRole)
        login.setDefault(True)
        def validate():
            login.setEnabled(bool(re.fullmatch(r"[A-Za-z0-9_-]{8,100}", client.text().strip())))
        client.textChanged.connect(validate)
        validate()
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        client.setFocus()
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.client_id = client.text().strip()
            self.settings.setValue("esi/clientID", self.client_id)
            self.settings.sync()
            self.sign_in()

    def mark_manual(self, key):
        self.manual_fees.add(key)
        self.rates.setText("Manual fee settings")

    def save_preferences(self):
        prefs = self.settings
        prefs.setValue("geometry", self.saveGeometry())
        prefs.setValue("hub", self.hub.currentText())
        prefs.setValue("risk/version", 1)
        prefs.setValue("coverageVersion", 1)
        prefs.setValue("limit", self.limit.currentText())
        prefs.setValue("monitor", self.monitor.isChecked())
        prefs.setValue("search", self.search.text())
        prefs.setValue("useBudget", self.use_budget.isChecked())
        prefs.setValue("funded", self.funded.isChecked())
        prefs.setValue("showFlagged", self.show_flagged.isChecked())
        prefs.setValue("view", self.views[self.tabs.currentIndex()])
        for obsolete in ("contracts", "activeTab", "accountExpanded"):
            prefs.remove(obsolete)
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

    def choose_risks(self):
        dialog = QDialog(self)
        dialog.setWindowTitle("Risk filters")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Uncheck Show flagged items to hide rows matching any selected rule."))
        layout.addWidget(QLabel("All triggered warnings stay in the Risk flags column."))
        grid = QGridLayout()
        layout.addLayout(grid)
        for col, label in enumerate(("Exclude", "Flag when", "Threshold")):
            grid.addWidget(QLabel(f"<b>{label}</b>"), 0, col)
        controls = {}
        for row, (key, (name, label, default)) in enumerate(risk_rules.items(), 1):
            check = QCheckBox(name)
            check.setChecked(key in self.exclusions)
            value = QDoubleSpinBox()
            value.setDecimals(0 if key in ("busy", "orders") else 2)
            value.setRange(0, 1000000)
            value.setValue(self.thresholds[key])
            controls[key] = (check, value)
            grid.addWidget(check, row, 0)
            grid.addWidget(QLabel(label), row, 1)
            grid.addWidget(value, row, 2)

        def reset():
            for key, (check, value) in controls.items():
                check.setChecked(True)
                value.setValue(risk_rules[key][2])

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok |
                                   QDialogButtonBox.StandardButton.Cancel)
        buttons.addButton("Restore defaults", QDialogButtonBox.ButtonRole.ResetRole).clicked.connect(reset)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            self.exclusions = [key for key, (check, _) in controls.items() if check.isChecked()]
            self.settings.setValue("risk/exclusions", self.exclusions)
            self.exclusions = set(self.exclusions)
            for key, (_, value) in controls.items():
                self.thresholds[key] = value.value()
                self.settings.setValue("risk/" + key, value.value())
            self.settings.sync()
            self.calculate()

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
        self.overview.refresh.setEnabled(False)
        self.orders.login.setEnabled(False)
        self.orders.refresh.setEnabled(False)
        self.account.setEnabled(False)
        self.setup.setEnabled(False)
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

    def budget_mode(self, enabled):
        for widget in (self.inputs["budget"], self.inputs["cap"], self.funded):
            widget.setEnabled(enabled)
        for metric in self.metrics:
            metric.setVisible(enabled)
        self.browse_note.setVisible(not enabled)
        self.debounce.start(0)

    def calculate(self):
        if self.data:
            options = {k: w.value() for k, w in self.inputs.items()}
            options["thresholds"] = self.thresholds
            options["useBudget"] = self.use_budget.isChecked()
            self.send("plan", options=options)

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

    def start(self, overview=False):
        if self.busy:
            return
        self.set_busy(True)
        self.set_status("Requesting market orders…")
        self.overview.progress.setText("Requesting market orders…")
        self.send("scan", hub=self.hub.currentText().lower(), limit="overview" if overview else self.limit.currentData())

    def set_busy(self, busy):
        self.busy = busy
        self.scan.setText("Cancel" if busy else "Scan market")
        self.overview.hub.setDisabled(busy)
        self.overview.refresh.setText("Cancel scan" if busy else "Refresh order book")
        self.hub.setDisabled(busy)
        self.limit.setDisabled(busy)

    def receive(self):
        while self.worker.canReadLine():
            msg = json.loads(bytes(self.worker.readLine()))
            self.orders.receive(msg)
            if "overview" in msg:
                self.overview.load(msg["overview"])
            if "status" in msg:
                self.overview.progress.setText(msg["status"])
                self.set_status(msg["status"])
            if "authStatus" in msg:
                self.auth_message(msg["authStatus"])
            if "url" in msg:
                self.open_login(msg["url"])
            if msg.get("done"):
                self.set_busy(False)
            initial = "pilot" in msg and "data" in msg
            if "pilot" in msg:
                self.account.setEnabled(True)
                self.setup.setEnabled(True)
                if not initial:
                    self.manual_fees.clear()
                self.pilot = msg["pilot"]
                self.orders.reset(self.pilot, msg.get("connected", False))
                self.unlink.setVisible(bool(self.pilot))
                self.character.setText(self.pilot["name"] if self.pilot else "No character linked")
                self.account.setText("Refresh or switch character" if self.pilot else "Log in with EVE Online")
                if self.pilot and not self.client_id:
                    self.client_id = self.pilot["client_id"]
                    self.settings.setValue("esi/clientID", self.client_id)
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
        cost = sum(i["cost"] or 0 for i in items)
        profit = sum(i["profit"] or 0 for i in items)
        roi = number(100 * profit / cost) + "%" if cost else "—"
        for widget, color, label, value in zip(self.metrics, ("#8ac5ff", "#74ddb2", "#c6a4ff", "#edc57e"), ("Recommended", "Potential profit", "ROI", "Unallocated"),
                                        (number(cost), number(profit), roi, number(budget-cost))):
            widget.setText(f'<small>{label}</small><br><b style="color:{color}">{value}</b>')
        slow = [i for i in items if "days" in i["flagKeys"]]
        note = self.note.text().split("  ⚠")[0]
        if slow:
            note += f"  ⚠ {number(sum(i['cost'] for i in slow))} ISK may take over {self.thresholds['days']:g} days to sell."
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
                    cell.flagged = not self.exclusions.isdisjoint(item["flagKeys"])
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
                       and (not self.use_budget.isChecked() or qty or not self.funded.isChecked())
                       and (self.show_flagged.isChecked() or not name.flagged))
            self.table.setRowHidden(row, not visible)
            shown += bool(visible)
        self.count.setText(f"{shown} shown" + (f" · {funded} funded" if self.use_budget.isChecked() else ""))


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
        QTabWidget::pane {border:0;border-top:1px solid #393b42}
        QTabBar::tab {padding:9px 18px;color:#b7bdc9;border-bottom:2px solid transparent}
        QTabBar::tab:selected {color:#92c8ff;background:#222329;border-bottom-color:#92c8ff}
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
        QTableView {border:0;background:#1c1d22;alternate-background-color:#222329;
            selection-background-color:#394964;selection-color:white}
        QTableView::item {padding:2px 6px}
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

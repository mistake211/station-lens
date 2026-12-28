import os
import shutil
import tempfile
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QCheckBox, QPushButton, QDoubleSpinBox, QLineEdit
from unittest.mock import patch

config = tempfile.TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"] = config.name
from time import monotonic
from desktop import QApplication, Window, Qt, apply_theme

app = QApplication([])
apply_theme(app)
window = Window(shutil.which("node"))
window.show()
assert window.limit.currentData() == 500


def wait(condition):
    end = monotonic() + 5
    while not condition():
        app.processEvents()
        assert monotonic() < end, window.status.text()


wait(lambda: window.account.isEnabled())


def enter_client():
    dialog = app.activeModalWidget()
    client = next(field for field in dialog.findChildren(QLineEdit) if not field.isReadOnly())
    button = next(b for b in dialog.findChildren(QPushButton) if b.text() == "Save and log in")
    assert not button.isEnabled()
    client.setText("testclient")
    button.click()


window.client_id = ""
with patch.object(window, "send") as send:
    QTimer.singleShot(0, enter_client)
    window.account.click()
    send.assert_called_once_with("link", id="testclient")
    window.account.click()
    assert send.call_count == 2
    with patch("desktop.QDesktopServices.openUrl", return_value=True) as browser:
        window.open_login("https://login.eveonline.com/v2/oauth/authorize?state=test")
        assert browser.call_args.args[0].host() == "login.eveonline.com"
        window.open_login("https://example.com/")
        assert browser.call_count == 1
        send.assert_called_with("cancelLogin")
print("ESI setup and browser handoff passed")
if window.data:
    wait(lambda: window.table.rowCount())
    print(window.title.text())
window.hub.setCurrentText("Demo")
window.scan.click()
wait(lambda: not window.busy and window.data and window.data["hub"] == "demo" and window.table.rowCount())
print(window.title.text(), window.count.text())
trading_rows = window.table.rowCount()
assert window.tabs.count() == 3
window.tabs.setCurrentIndex(2)
orders = window.orders
orders.reset({"name": "Pilot"}, True)
sample = dict(id="1", side="Buy", name="Tritanium", location="Jita IV", price=4, left=15,
              total=30, expires=1800000000000, range="station", corporation=False)
orders.receive({"orders": {"time": 1790000000000, "rows": [sample, dict(sample, side="Sell", id="2", price=5)]}})
assert orders.table.rowCount() == 2 and orders.table.item(0, 5).value == 75
orders.side.setCurrentText("Buy")
assert orders.table.rowCount() == 1 and orders.table.item(0, 5).value == 60
orders.search.setText("amarr")
assert orders.table.rowCount() == 0
orders.search.clear()
orders.side.setCurrentText("Sell")
assert orders.table.item(0, 0).text() == "Sell"
orders.reset(None, False)
assert orders.table.rowCount() == 0 and not orders.refresh.isEnabled()
print("Character order filters, totals and unlink passed")
window.tabs.setCurrentIndex(1)
overview = window.overview
assert overview.model.rowCount() == 12
overview.query.setText("tritanium")
assert overview.model.rowCount() == 1
overview.query.clear()
overview.mode.setCurrentIndex(2)
assert overview.model.rowCount() == 0
overview.mode.setCurrentIndex(0)
original = window.data
overview.refresh.click()
wait(lambda: not window.busy)
assert window.data is original
assert overview.model.rowCount() == 12
window.limit.setCurrentIndex(window.limit.findData("all"))
window.scan.click()
wait(lambda: not window.busy and window.table.rowCount() > 0)
assert window.data is not original
assert window.table.rowCount() == trading_rows
print("Overview search, independent refresh and full scan passed")
window.tabs.setCurrentIndex(1)
window.table.sortItems(5, Qt.SortOrder.DescendingOrder)
window.search.setText("no matches here")
assert window.count.text().startswith("0 shown")
window.search.clear()
assert window.show_flagged.isChecked()
metrics = [w.text() for w in window.metrics]
window.show_flagged.click()
for row in range(window.table.rowCount()):
    assert window.table.isRowHidden(row) == (window.table.item(row, 9).text() != "—")
assert metrics == [w.text() for w in window.metrics]
window.show_flagged.click()
assert all(not window.table.isRowHidden(r) for r in range(window.table.rowCount()))
def adjust_risks():
    dialog = app.activeModalWidget()
    for check in dialog.findChildren(QCheckBox):
        check.setChecked(False)
    dialog.findChildren(QDoubleSpinBox)[0].setValue(42)
    dialog.accept()


QTimer.singleShot(0, adjust_risks)
window.choose_risks()
window.show_flagged.setChecked(False)
wait(lambda: all(not window.table.isRowHidden(r) for r in range(window.table.rowCount())))
assert any(window.table.item(r, 9).text() != "—" for r in range(window.table.rowCount()))
window.show_flagged.setChecked(True)
window.inputs["budget"].setValue(1)
wait(lambda: window.count.text().endswith("· 0 funded"))

window.funded.setChecked(True)
window.use_budget.click()
wait(lambda: window.table.rowCount() > 0 and window.count.text().endswith(" shown"))
assert not window.table.isRowHidden(0)
assert not window.inputs["cap"].isEnabled()
window.use_budget.click()
wait(lambda: window.table.rowCount() == 0)
window.use_budget.click()


def choose_profit():
    dialog = app.activeModalWidget()
    next(b for b in dialog.findChildren(QPushButton) if b.text() == "Clear all").click()
    next(c for c in dialog.findChildren(QCheckBox) if c.text() == "Net profit").click()
    dialog.accept()


QTimer.singleShot(0, choose_profit)
window.choose_columns()


def visible_columns():
    return [i for i in range(window.table.columnCount()) if not window.table.isColumnHidden(i)]


assert visible_columns() == [1, 5]
window.inputs["tax"].setValue(4.25)
window.inputs["pressure"].setValue(45)
window.limit.setCurrentIndex(2)
window.search.setText("test")
window.funded.setChecked(True)
window.show_flagged.setChecked(False)
window.monitor.setChecked(True)
wait(lambda: not window.busy)
window.close()
assert not window.worker.processId()
window = Window(shutil.which("node"))
assert visible_columns() == [1, 5]
assert window.client_id == "testclient"
wait(lambda: window.monitor.isChecked() and not window.busy)
assert window.data["hub"] == "demo"
assert window.limit.currentData() == 120
assert window.tabs.currentIndex() == 1
assert not window.exclusions and window.thresholds["volatile"] == 42
assert window.inputs["tax"].value() == 4.25
assert window.inputs["pressure"].value() == 45
assert window.inputs["budget"].value() == 1
assert not window.use_budget.isChecked()
assert window.search.text() == "test"
assert window.funded.isChecked() and not window.show_flagged.isChecked()
assert window.table.horizontalHeader().sortIndicatorSection() == 5
assert window.table.horizontalHeader().sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
window.close()
print("Session preferences restored after restart and rescan")

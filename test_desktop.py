import os
import shutil
import tempfile
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QCheckBox, QPushButton, QDoubleSpinBox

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


wait(lambda: window.unlink.isHidden())
if window.data:
    wait(lambda: window.table.rowCount())
    print(window.title.text())
window.hub.setCurrentText("Demo")
window.scan.click()
wait(lambda: not window.busy and window.data and window.data["hub"] == "demo" and window.table.rowCount())
print(window.title.text(), window.count.text())
trading_rows = window.table.rowCount()
window.tabs.setCurrentIndex(2)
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
tab = window.contracts
tab.limit.setCurrentIndex(tab.limit.findData("all"))
tab.hub.setCurrentText("Demo")
tab.tax.setValue(7.5)
tab.scan.click()
wait(lambda: not tab.busy)
assert tab.table.rowCount() == 2
assert tab.table.item(0, 3).value == 16625
tab.table.selectRow(0)
tab.copy.click()
assert app.clipboard().text() == "2"
tab.profitable.click()
assert tab.table.rowCount() == 3
tab.query.setText("Pyerite")
assert tab.table.rowCount() == 1
tab.tax.setValue(10)
assert tab.table.item(0, 3).value == 14500
window.tabs.setCurrentIndex(0)
assert window.table.rowCount() == trading_rows
window.tabs.setCurrentIndex(1)
assert tab.table.rowCount() == 1
print("Contract tab, taxes, filters and switching passed")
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
wait(lambda: window.monitor.isChecked() and not window.busy)
assert window.data["hub"] == "demo"
assert window.limit.currentData() == 120
assert window.tabs.currentIndex() == 1 and window.contracts.tax.value() == 10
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

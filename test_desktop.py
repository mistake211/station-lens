import os
import shutil
import tempfile
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QCheckBox, QPushButton

config = tempfile.TemporaryDirectory()
os.environ["XDG_CONFIG_HOME"] = config.name
from time import monotonic
from desktop import QApplication, Window, Qt, apply_theme

app = QApplication([])
apply_theme(app)
window = Window(shutil.which("node"))
window.show()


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
window.inputs["budget"].setValue(1)
wait(lambda: window.count.text().endswith("· 0 funded"))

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
assert window.inputs["tax"].value() == 4.25
assert window.inputs["pressure"].value() == 45
assert window.inputs["budget"].value() == 1
assert window.search.text() == "test"
assert window.funded.isChecked() and not window.show_flagged.isChecked()
assert window.table.horizontalHeader().sortIndicatorSection() == 5
assert window.table.horizontalHeader().sortIndicatorOrder() == Qt.SortOrder.DescendingOrder
window.close()
print("Session preferences restored after restart and rescan")

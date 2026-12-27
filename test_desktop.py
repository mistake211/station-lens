import shutil
from time import monotonic
from desktop import QApplication, Window, Qt

app = QApplication([])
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
window.close()
assert not window.worker.processId()

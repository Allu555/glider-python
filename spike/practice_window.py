import sys
from PySide6.QtWidgets import *
from PySide6.QtCore import QTimer
a = QApplication(sys.argv); w = QWidget(); w.setWindowTitle("Glide practice"); w.resize(500, 260); l = QVBoxLayout(w)
label = QLabel("waiting"); l.addWidget(label); n = [0]
def hit(): n[0] += 1; label.setText(f"hit {n[0]}")
b = QPushButton("Working thing"); b.clicked.connect(hit); l.addWidget(b)
c = QListWidget(); c.addItem("Quiet corner"); c.setFocusPolicy(__import__("PySide6.QtCore").QtCore.Qt.NoFocus); c.setSelectionMode(QListWidget.NoSelection); l.addWidget(c)
QTimer.singleShot(40000, a.quit); w.show(); w.raise_(); w.activateWindow(); a.exec()

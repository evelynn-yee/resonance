"""Optional Plasma tray, launched in the user session with PyQt6 installed."""

import subprocess
import sys

from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .worker import HOME, MODES, read


def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    tray = QSystemTrayIcon(
        QIcon.fromTheme("applications-engineering", QIcon.fromTheme("computer"))
    )
    menu = QMenu()
    label = menu.addAction("Forge")
    label.setEnabled(False)
    menu.addSeparator()

    def setmode(m):
        subprocess.run([sys.executable, "-m", "forge.worker", "mode", m], check=True)

    for m, t in zip(
        MODES,
        [
            "Accept one job",
            "Available",
            "Only when idle",
            "Scheduled",
            "Hibernate & disable",
        ],
    ):
        menu.addAction(t).triggered.connect(lambda _, m=m: setmode(m))
    menu.addSeparator()
    menu.addAction("Exit tray only").triggered.connect(app.quit)
    last = None

    def refresh():
        nonlocal last
        s = read(HOME / "status.json", {}).get("status", "offline")
        text = (
            "Forge · "
            + read(HOME / "config.json", {}).get("mode", "unpaired")
            + " · "
            + s
        )
        label.setText(text)
        tray.setToolTip(text)
        if last != s and s in ("sleeping", "failed", "done"):
            tray.showMessage("Forge", s)
        last = s

    tray.setContextMenu(menu)
    tray.show()
    refresh()
    timer = QTimer()
    timer.timeout.connect(refresh)
    timer.start(1500)
    app.exec()


if __name__ == "__main__":
    main()

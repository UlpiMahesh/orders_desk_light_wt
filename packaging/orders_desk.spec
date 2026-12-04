# PyInstaller spec: one folder containing the windowed app and console worker.
# Playwright's Python driver is bundled; browser binaries are NOT bundled.
# The application must launch installed Microsoft Edge (channel="msedge").
from pathlib import Path
from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
SRC = ROOT / "src"

pkg_datas = [
    (str(SRC / "orders_desk" / "qml"), "orders_desk/qml"),
    (str(SRC / "orders_desk" / "resources"), "orders_desk/resources"),
]

# collect_all includes Playwright's Node driver and package files. Filter out
# browser caches defensively, in case a previous build left them in the venv.
pw_datas, pw_bins, pw_hidden = collect_all("playwright")

def is_browser_cache(item):
    source = str(item[0]).replace("\\", "/").lower()
    return "/.local-browsers/" in source or "/ms-playwright/" in source

pw_datas = [item for item in pw_datas if not is_browser_cache(item)]
pw_bins = [item for item in pw_bins if not is_browser_cache(item)]

hidden = pw_hidden + [
    "orders_desk.engine.converters.standard_converter",
    "orders_desk.engine.converters.dallas_converter",
    "orders_desk.engine.placement.place_orders",
    "openpyxl",
]

common = dict(
    pathex=[str(SRC)],
    datas=pkg_datas + pw_datas,
    binaries=pw_bins,
    hiddenimports=hidden,
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.Qt3DCore"],
    noarchive=False,
)

gui = Analysis([str(ROOT / "packaging" / "launch_gui.py")], **common)
worker = Analysis([str(ROOT / "packaging" / "launch_worker.py")], **common)
MERGE((gui, "launch_gui", "OrdersDesk"), (worker, "launch_worker", "OrdersDeskWorker"))

icon = str(ROOT / "packaging" / "app.ico")
icon = icon if Path(icon).exists() else None

gui_exe = EXE(PYZ(gui.pure), gui.scripts, [], exclude_binaries=True, name="OrdersDesk",
              console=False, icon=icon)
worker_exe = EXE(PYZ(worker.pure), worker.scripts, [], exclude_binaries=True, name="OrdersDeskWorker",
                 console=True, icon=icon)
COLLECT(gui_exe, gui.binaries, gui.datas, worker_exe, worker.binaries, worker.datas,
        strip=False, upx=False, name="OrdersDesk")

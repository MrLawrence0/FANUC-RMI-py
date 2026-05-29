"""遥操作弧焊机器人 — 图形界面入口。

启动:
    python run_ui.py
"""

import tkinter as tk
from ui.app import WeldingApp


def main() -> None:
    root = tk.Tk()
    app = WeldingApp(root)

    # 窗口关闭时清理
    def _on_close():
        app.shutdown()
        root.destroy()
    root.protocol("WM_DELETE_WINDOW", _on_close)

    root.mainloop()


if __name__ == "__main__":
    main()

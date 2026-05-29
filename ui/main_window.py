"""主窗口布局 — 左右分栏, 组装所有面板。"""

import tkinter as tk
from tkinter import ttk
from typing import Callable, Optional

from .widgets import (
    ConnectionPanel, WeldParamsPanel, PathFilePanel,
    RobotStatusPanel, ControlPanel, LogPanel,
)


class MainWindow:
    """主窗口, 包含左右分栏布局和状态栏。"""

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        root.title("遥操作弧焊机器人控制器")
        root.geometry("960x680")
        root.minsize(800, 600)

        # ttk 主题
        style = ttk.Style()
        style.theme_use("clam")

        self._build()
        self._setup_menu()

    def _build(self) -> None:
        # 主容器
        main = ttk.Frame(self._root, padding=8)
        main.pack(fill="both", expand=True)

        # 左侧面板
        left = ttk.Frame(main, width=280)
        left.pack(side="left", fill="y", padx=(0, 4))
        left.pack_propagate(False)

        self.connection = ConnectionPanel(left)
        self.connection.pack(fill="x", pady=(0, 6))

        self.weld_params = WeldParamsPanel(left)
        self.weld_params.pack(fill="x", pady=(0, 6))

        self.path_file = PathFilePanel(left)
        self.path_file.pack(fill="x", pady=(0, 6))

        # 右侧面板
        right = ttk.Frame(main)
        right.pack(side="right", fill="both", expand=True, padx=(4, 0))

        self.status = RobotStatusPanel(right)
        self.status.pack(fill="x", pady=(0, 6))

        self.control = ControlPanel(right)
        self.control.pack(fill="x", pady=(0, 6))

        self.log = LogPanel(right)
        self.log.pack(fill="both", expand=True)

        # 状态栏
        self._statusbar = ttk.Label(
            self._root, text="就绪", relief="sunken", anchor="w", padding=(8, 2)
        )
        self._statusbar.pack(side="bottom", fill="x")

    def _setup_menu(self) -> None:
        menubar = tk.Menu(self._root)
        self._root.configure(menu=menubar)

        file_menu = tk.Menu(menubar, tearoff=0)
        file_menu.add_command(label="退出", command=self._root.quit)
        menubar.add_cascade(label="文件", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=0)
        help_menu.add_command(label="关于", command=self._show_about)
        menubar.add_cascade(label="帮助", menu=help_menu)

    def _show_about(self) -> None:
        from tkinter import messagebox
        messagebox.showinfo(
            "关于",
            "遥操作弧焊机器人控制器 v1.0\n\n"
            "基于 FANUC RMI (Remote Motion Interface)\n"
            "B-84184EN/02 操作手册",
        )

    def set_status(self, text: str) -> None:
        self._statusbar.configure(text=text)

    def bind_callbacks(
        self,
        on_connect: Callable,
        on_disconnect: Callable,
        on_initialize: Callable,
        on_start: Callable,
        on_pause: Callable,
        on_resume: Callable,
        on_stop: Callable,
    ) -> None:
        """将 UI 按钮信号连接到回调函数。"""
        self.connection._on_connect = on_connect
        self.connection._on_disconnect = on_disconnect
        self.control._on_initialize = on_initialize
        self.control._on_start = on_start
        self.control._on_pause = on_pause
        self.control._on_resume = on_resume
        self.control._on_stop = on_stop

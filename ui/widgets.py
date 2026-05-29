"""自定义 UI 组件。

包含: ConnectionPanel, WeldParamsPanel, PathFilePanel, RobotStatusPanel, ControlPanel, LogPanel
"""

import csv
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from dataclasses import dataclass
from typing import Callable, Optional
from datetime import datetime

from rmi_robot.trajectory import CartesianPoint, WeldParams, Config, WeldSeam


@dataclass
class SeamData:
    """从 CSV 解析出的一道焊缝数据。"""
    approach_point: Optional[CartesianPoint] = None   # J 逼近点
    arc_start_point: Optional[CartesianPoint] = None  # L 起弧点
    weld_points: list[CartesianPoint] = None          # WELD 路径点
    retreat_point: Optional[CartesianPoint] = None    # RETREAT 退枪点

    def __post_init__(self):
        if self.weld_points is None:
            self.weld_points = []

    @property
    def is_valid(self) -> bool:
        return (
            self.approach_point is not None
            and self.arc_start_point is not None
            and len(self.weld_points) > 0
            and self.retreat_point is not None
        )

    @property
    def total_points(self) -> int:
        return (1 if self.approach_point else 0
                + 1 if self.arc_start_point else 0
                + len(self.weld_points)
                + 1 if self.retreat_point else 0)


# ============================================================
#  连接设置面板
# ============================================================

class ConnectionPanel(ttk.LabelFrame):
    def __init__(self, parent, on_connect=None, on_disconnect=None) -> None:
        super().__init__(parent, text="连接设置", padding=8)
        self._on_connect = on_connect
        self._on_disconnect = on_disconnect
        self._connected = False
        self._build()

    def _build(self) -> None:
        f = ttk.Frame(self)
        f.pack(fill="x")

        ttk.Label(f, text="IP 地址:").grid(row=0, column=0, sticky="w", pady=2)
        self._ip = ttk.Entry(f, width=18)
        self._ip.insert(0, "127.0.0.1")
        self._ip.grid(row=0, column=1, pady=2, padx=(4, 0))

        ttk.Label(f, text="端口:").grid(row=1, column=0, sticky="w", pady=2)
        self._port = ttk.Entry(f, width=8)
        self._port.insert(0, "16001")
        self._port.grid(row=1, column=1, sticky="w", pady=2, padx=(4, 0))

        btn_frame = ttk.Frame(f)
        btn_frame.grid(row=2, column=0, columnspan=2, pady=(8, 0))
        self._connect_btn = ttk.Button(btn_frame, text="连接", command=self._do_connect)
        self._connect_btn.pack(side="left", padx=(0, 4))
        self._disconnect_btn = ttk.Button(btn_frame, text="断开", command=self._do_disconnect, state="disabled")
        self._disconnect_btn.pack(side="left")

    def _do_connect(self) -> None:
        host = self._ip.get().strip()
        port_str = self._port.get().strip()
        if not host:
            messagebox.showwarning("输入错误", "请输入机器人 IP 地址")
            return
        try:
            port = int(port_str)
        except ValueError:
            port = 16001
        if self._on_connect:
            self._on_connect(host, port)

    def _do_disconnect(self) -> None:
        if self._on_disconnect:
            self._on_disconnect()

    def set_connected(self, connected: bool) -> None:
        self._connected = connected
        if connected is True:
            self._connect_btn.configure(state="disabled")
            self._disconnect_btn.configure(state="normal")
            self._ip.configure(state="readonly")
            self._port.configure(state="readonly")
        elif connected is False:
            self._connect_btn.configure(state="normal")
            self._disconnect_btn.configure(state="disabled")
            self._ip.configure(state="normal")
            self._port.configure(state="normal")
        else:
            # None = 连接中, 全部禁用
            self._connect_btn.configure(state="disabled")
            self._disconnect_btn.configure(state="disabled")
            self._ip.configure(state="readonly")
            self._port.configure(state="readonly")

    @property
    def host(self) -> str:
        return self._ip.get().strip()

    @property
    def port(self) -> int:
        try:
            return int(self._port.get().strip())
        except ValueError:
            return 16001


# ============================================================
#  焊接参数面板
# ============================================================

class WeldParamsPanel(ttk.LabelFrame):
    def __init__(self, parent) -> None:
        super().__init__(parent, text="焊接工艺参数", padding=8)
        self._build()

    def _build(self) -> None:
        f = ttk.Frame(self)
        f.pack(fill="x")

        self._fields: dict[str, tk.Widget] = {}
        params = [
            ("Schedule:", "schedule", 1, 1, 99),
            ("焊接速度 (mm/s):", "weld_speed", 6, 1, 200),
            ("空走速度 (mm/s):", "approach_speed", 50, 1, 2000),
            ("退枪速度 (mm/s):", "retreat_speed", 50, 1, 2000),
            ("J 运动速度 (%):", "joint_speed", 30, 1, 100),
            ("CNT 融合值:", "cn_blend", 100, 1, 100),
            ("UFrame 编号:", "uframe", 1, 1, 99),
            ("UTool 编号:", "utool", 1, 1, 99),
        ]
        for i, (label, key, default, vmin, vmax) in enumerate(params):
            ttk.Label(f, text=label).grid(row=i, column=0, sticky="w", pady=1)
            sb = ttk.Spinbox(f, from_=vmin, to=vmax, width=8)
            sb.set(str(default))
            sb.grid(row=i, column=1, sticky="w", pady=1, padx=(4, 0))
            self._fields[key] = sb

    def get_params(self) -> WeldParams:
        return WeldParams(
            schedule=int(_get_spinbox(self._fields["schedule"])),
            weld_speed=int(_get_spinbox(self._fields["weld_speed"])),
            approach_speed=int(_get_spinbox(self._fields["approach_speed"])),
            retreat_speed=int(_get_spinbox(self._fields["retreat_speed"])),
            joint_speed=int(_get_spinbox(self._fields["joint_speed"])),
            cn_blend=int(_get_spinbox(self._fields["cn_blend"])),
        )

    def get_config(self) -> Config:
        return Config(
            utool=int(_get_spinbox(self._fields["utool"])),
            uframe=int(_get_spinbox(self._fields["uframe"])),
        )


def _get_spinbox(w: tk.Widget) -> str:
    # Spinbox.get() 可能返回空串
    val = w.get()
    return val if val else "0"


# ============================================================
#  路径文件面板
# ============================================================

class PathFilePanel(ttk.LabelFrame):
    def __init__(self, parent, on_load=None) -> None:
        super().__init__(parent, text="路径文件", padding=8)
        self._on_load = on_load
        self._seam: Optional[SeamData] = None
        self._filepath: str = ""
        self._build()

    def _build(self) -> None:
        btn_frame = ttk.Frame(self)
        btn_frame.pack(fill="x")

        ttk.Button(btn_frame, text="浏览...", command=self._do_browse).pack(side="left", padx=(0, 6))
        self._file_label = ttk.Label(btn_frame, text="未加载文件", foreground="gray")
        self._file_label.pack(side="left")

        self._info_label = ttk.Label(self, text="", foreground="gray")
        self._info_label.pack(fill="x", pady=(4, 0))

    def _do_browse(self) -> None:
        path = filedialog.askopenfilename(
            title="选择轨迹文件",
            filetypes=[("CSV 文件", "*.csv"), ("所有文件", "*.*")],
        )
        if not path:
            return

        try:
            seam = _load_seam_csv(path)
        except Exception as e:
            messagebox.showerror("加载失败", f"无法解析文件:\n{e}")
            return

        errors = []
        if seam.approach_point is None:
            errors.append('缺少 J 行 (空走近点)')
        if seam.arc_start_point is None:
            errors.append('缺少 L 行 (起弧点)')
        if len(seam.weld_points) == 0:
            errors.append('缺少 WELD 行 (焊接路径)')
        if seam.retreat_point is None:
            errors.append('缺少 RETREAT 行 (退枪点)')
        if errors:
            messagebox.showwarning("数据不完整", "轨迹文件缺少必要行:\n" + "\n".join(f"  - {e}" for e in errors))
            return

        self._seam = seam
        self._filepath = path

        import os
        ap = seam.arc_start_point
        ep = seam.weld_points[-1]
        self._file_label.configure(text=os.path.basename(path), foreground="black")
        self._info_label.configure(
            text=(f"J(逼近): {seam.approach_point.x:.0f},{seam.approach_point.y:.0f},{seam.approach_point.z:.0f}\n"
                  f"L(起弧): {ap.x:.0f},{ap.y:.0f},{ap.z:.0f}\n"
                  f"WELD 路径: {len(seam.weld_points)} 个点\n"
                  f"  起点: {seam.weld_points[0].x:.0f},{seam.weld_points[0].y:.0f},{seam.weld_points[0].z:.0f}\n"
                  f"  终点: {ep.x:.0f},{ep.y:.0f},{ep.z:.0f}\n"
                  f"RETREAT(退枪): {seam.retreat_point.x:.0f},{seam.retreat_point.y:.0f},{seam.retreat_point.z:.0f}"),
            foreground="black",
        )

        if self._on_load:
            self._on_load(seam)

    def get_seam(self) -> Optional[SeamData]:
        return self._seam

    @property
    def filepath(self) -> str:
        return self._filepath


def _load_seam_csv(filepath: str) -> SeamData:
    """从 CSV 加载带类型标识的焊缝数据。

    CSV 格式 (第 1 列为类型):
        J, x, y, z, w, p, r       — 空走近点 (关节运动)
        L, x, y, z, w, p, r       — 起弧点 (线性精确定位)
        WELD, x, y, z, w, p, r    — 焊接路径点 (CNT100)
        RETREAT, x, y, z, w, p, r — 收弧后退枪点
    """
    seam = SeamData()
    with open(filepath, "r", encoding="utf-8") as f:
        reader = csv.reader(f)
        for line_no, row in enumerate(reader, 1):
            if not row or row[0].strip().startswith("#"):
                continue

            ptype = row[0].strip().upper()
            if ptype not in ("J", "L", "WELD", "RETREAT"):
                continue  # 跳过无法识别的行

            try:
                vals = [float(v.strip()) for v in row[1:]]
            except ValueError:
                raise ValueError(f"第 {line_no} 行: 坐标值格式错误")

            while len(vals) < 6:
                vals.append(0.0)
            pt = CartesianPoint(x=vals[0], y=vals[1], z=vals[2], w=vals[3], p=vals[4], r=vals[5])

            if ptype == "J":
                if seam.approach_point is not None:
                    raise ValueError(f"第 {line_no} 行: 文件只能有 1 个 J 行")
                seam.approach_point = pt
            elif ptype == "L":
                if seam.arc_start_point is not None:
                    raise ValueError(f"第 {line_no} 行: 文件只能有 1 个 L 行")
                seam.arc_start_point = pt
            elif ptype == "WELD":
                seam.weld_points.append(pt)
            elif ptype == "RETREAT":
                if seam.retreat_point is not None:
                    raise ValueError(f"第 {line_no} 行: 文件只能有 1 个 RETREAT 行")
                seam.retreat_point = pt

    return seam


# ============================================================
#  机器人状态面板
# ============================================================

class RobotStatusPanel(ttk.LabelFrame):
    def __init__(self, parent) -> None:
        super().__init__(parent, text="机器人状态", padding=8)
        self._build()

    def _build(self) -> None:
        f = ttk.Frame(self)
        f.pack(fill="x")

        items = [
            ("连接:", "connected", "● 未连接", "gray"),
            ("伺服:", "servo", "● 未知", "gray"),
            ("RMI:", "rmi", "● 未知", "gray"),
            ("程序:", "program", "● 未知", "gray"),
        ]
        self._labels: dict[str, ttk.Label] = {}
        for i, (text, key, default, _) in enumerate(items):
            ttk.Label(f, text=text).grid(row=i, column=0, sticky="w", pady=2)
            lbl = ttk.Label(f, text=default)
            lbl.grid(row=i, column=1, sticky="w", pady=2, padx=(8, 0))
            self._labels[key] = lbl

        # UF / UT
        info_frame = ttk.Frame(f)
        info_frame.grid(row=len(items), column=0, columnspan=2, sticky="w", pady=(4, 0))
        self._uf_label = ttk.Label(info_frame, text="UF: --", foreground="gray")
        self._uf_label.pack(side="left", padx=(0, 12))
        self._ut_label = ttk.Label(info_frame, text="UT: --", foreground="gray")
        self._ut_label.pack(side="left")

    def update(self, connected: bool, status: Optional[dict] = None) -> None:
        """更新状态显示。status 来自 RmiSession.get_status() 返回的 RobotStatus。"""
        if connected:
            self._labels["connected"].configure(text="● 已连接", foreground="green")
        else:
            self._labels["connected"].configure(text="● 未连接", foreground="red")
            self._labels["servo"].configure(text="● --", foreground="gray")
            self._labels["rmi"].configure(text="● --", foreground="gray")
            self._labels["program"].configure(text="● --", foreground="gray")
            self._uf_label.configure(text="UF: --")
            self._ut_label.configure(text="UT: --")
            return

        if status is None:
            return

        def _indicator(ok: bool) -> tuple[str, str]:
            return ("● 就绪", "green") if ok else ("● 异常", "red")

        text, color = _indicator(status.servo_ready)
        self._labels["servo"].configure(text=text, foreground=color)

        text, color = ("● 运行中", "green") if status.rmi_running else ("● 未运行", "gray")
        self._labels["rmi"].configure(text=text, foreground=color)

        text, color = ("● 已停止", "gray") if status.program_aborted else ("● 运行中", "green")
        self._labels["program"].configure(text=text, foreground=color)

        self._uf_label.configure(text=f"UF: {status.num_uframe}")
        self._ut_label.configure(text=f"UT: {status.num_utool}")


# ============================================================
#  控制面板
# ============================================================

class ControlPanel(ttk.LabelFrame):
    def __init__(
        self, parent,
        on_load=None, on_initialize=None, on_start=None,
        on_pause=None, on_resume=None, on_stop=None,
    ) -> None:
        super().__init__(parent, text="控制", padding=8)
        self._on_load = on_load
        self._on_initialize = on_initialize
        self._on_start = on_start
        self._on_pause = on_pause
        self._on_resume = on_resume
        self._on_stop = on_stop
        self._build()
        self.set_state("disconnected")

    def _build(self) -> None:
        f = ttk.Frame(self)
        f.pack(fill="x")

        self._init_btn = ttk.Button(f, text="初始化 RMI", command=self._do_initialize)
        self._init_btn.grid(row=0, column=0, pady=2, padx=(0, 4))

        self._start_btn = ttk.Button(f, text="开始焊接", command=self._do_start)
        self._start_btn.grid(row=0, column=1, pady=2, padx=4)

        self._pause_btn = ttk.Button(f, text="暂停", command=self._do_pause)
        self._pause_btn.grid(row=1, column=0, pady=2, padx=(0, 4))

        self._resume_btn = ttk.Button(f, text="继续", command=self._do_resume)
        self._resume_btn.grid(row=1, column=1, pady=2, padx=4)

        self._stop_btn = ttk.Button(f, text="急停", command=self._do_stop)
        self._stop_btn.grid(row=2, column=0, columnspan=2, pady=(8, 2), sticky="ew")

        # 进度条
        self._progress = ttk.Progressbar(self, mode="determinate", length=200)
        self._progress.pack(fill="x", pady=(6, 2))

    def _do_initialize(self) -> None:
        if self._on_initialize:
            self._on_initialize()

    def _do_start(self) -> None:
        if self._on_start:
            self._on_start()

    def _do_pause(self) -> None:
        if self._on_pause:
            self._on_pause()

    def _do_resume(self) -> None:
        if self._on_resume:
            self._on_resume()

    def _do_stop(self) -> None:
        if self._on_stop:
            self._on_stop()

    def set_state(self, state: str) -> None:
        """根据状态启用/禁用按钮。

        state: "disconnected" | "connected" | "initialized" | "running" | "paused"
        """
        disabled = "disabled"
        normal = "normal"
        s = {
            "disconnected": [disabled, disabled, disabled, disabled, disabled],
            "connected":    [normal,   disabled, disabled, disabled, disabled],
            "initialized":  [disabled, normal,   disabled, disabled, disabled],
            "running":      [disabled, disabled, normal,   disabled, normal],
            "paused":       [disabled, disabled, disabled, normal,   normal],
        }.get(state, [disabled]*5)

        self._init_btn.configure(state=s[0])
        self._start_btn.configure(state=s[1])
        self._pause_btn.configure(state=s[2])
        self._resume_btn.configure(state=s[3])
        self._stop_btn.configure(state=s[4])

    def set_progress(self, current: int, total: int) -> None:
        if total > 0:
            self._progress.configure(value=(current / total) * 100)
        else:
            self._progress.configure(value=0)


# ============================================================
#  日志面板
# ============================================================

class LogPanel(ttk.LabelFrame):
    def __init__(self, parent, max_lines: int = 500) -> None:
        super().__init__(parent, text="日志", padding=4)
        self._max_lines = max_lines
        self._build()

    def _build(self) -> None:
        self._text = tk.Text(self, wrap="word", state="disabled",
                             font=("Consolas", 9), height=10)
        self._text.pack(fill="both", expand=True)

        scrollbar = ttk.Scrollbar(self._text, command=self._text.yview)
        scrollbar.pack(side="right", fill="y")
        self._text.configure(yscrollcommand=scrollbar.set)

        # 颜色 tag
        self._text.tag_configure("warn", foreground="#CC6600")
        self._text.tag_configure("error", foreground="#CC0000")
        self._text.tag_configure("success", foreground="#006600")

    def log(self, message: str, level: str = "info") -> None:
        """追加日志行。level: info | warn | error | success"""
        timestamp = datetime.now().strftime("%H:%M:%S")
        line = f"[{timestamp}] {message}\n"
        self._text.configure(state="normal")
        self._text.insert("end", line, level if level in ("warn", "error", "success") else ())
        self._text.see("end")

        # 控制最大行数
        total_lines = int(self._text.index("end-1c").split(".")[0])
        if total_lines > self._max_lines:
            self._text.delete("1.0", f"{total_lines - self._max_lines}.0")

        self._text.configure(state="disabled")

    def clear(self) -> None:
        self._text.configure(state="normal")
        self._text.delete("1.0", "end")
        self._text.configure(state="disabled")

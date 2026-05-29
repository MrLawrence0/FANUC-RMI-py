"""应用控制器 — 桥接 UI 与 RMI 会话。

管理:
- 连接生命周期
- 焊接流程编排
- UI 状态同步
- 错误处理
"""

import asyncio
import tkinter as tk
from tkinter import messagebox
from typing import Optional

from rmi_robot import (
    RmiSession, RmiConnectionError,
    TrajectoryBuilder, WeldSeam, CartesianPoint, Config, WeldParams,
)
from .async_bridge import AsyncBridge
from .main_window import MainWindow


class WeldingApp:
    """应用主控器。"""

    def __init__(self, root: tk.Tk) -> None:
        self._root = root
        self._session = RmiSession()
        self._bridge = AsyncBridge()
        self._bridge.start()

        # 周期性轮询 bridge 完成回调
        self._root.after(50, self._poll_bridge)

        # 为状态刷新预留
        self._status_timer: Optional[str] = None

        # 构建 UI
        self._ui = MainWindow(root)
        self._ui.bind_callbacks(
            on_connect=self.on_connect,
            on_disconnect=self.on_disconnect,
            on_initialize=self.on_initialize,
            on_start=self.on_start,
            on_pause=self.on_pause,
            on_resume=self.on_resume,
            on_stop=self.on_stop,
        )

        # 焊接运行标记
        self._welding = False
        self._paused = False

        # 将 session 日志桥接到 UI 日志面板
        self._session.on_log(lambda msg, level: self._root.after(0, self._ui.log.log, msg, level))

        self._ui.set_status("就绪 — 请输入机器人 IP 并连接")
        self._ui.log.log("应用已启动", "success")
        self._ui.control.set_state("disconnected")

    # ---- Bridge ----

    def _poll_bridge(self) -> None:
        """主线程定时器: 处理 AsyncBridge 已完成的任务回调。"""
        self._bridge.poll()
        self._root.after(50, self._poll_bridge)

    def _run_async(self, coro, on_done=None, on_error=None) -> None:
        """在后台 asyncio 线程运行协程, 完成后主线程回调。"""
        self._bridge.run_async(coro,
            on_done=lambda r: self._root.after(0, on_done, r) if on_done else None,
            on_error=lambda e: self._root.after(0, on_error, e) if on_error else None,
        )

    # ---- 连接 ----

    def on_connect(self, host: str, port: int) -> None:
        self._ui.set_status(f"正在连接 {host}...")
        self._ui.log.log(f"连接 {host}:{port} ...")
        self._ui.connection.set_connected(None)  # 中间态, 按钮不可用

        async def _connect():
            await self._session.connect(host, port)
            status = await self._session.get_status()
            return status

        self._run_async(
            _connect(),
            on_done=self._on_connected,
            on_error=self._on_connect_error,
        )

    def _on_connected(self, status) -> None:
        self._ui.connection.set_connected(True)
        self._ui.status.update(True, status)
        self._ui.control.set_state("connected")
        self._ui.set_status(f"已连接 — 伺服{'就绪' if status.servo_ready else '未就绪'}")
        self._ui.log.log("连接成功", "success")

        if status.tp_enabled:
            self._ui.log.log("警告: 示教器已启用, RMI 需要 AUTO 模式", "warn")
            messagebox.showwarning("模式错误", "示教器已启用。请将控制器切换到 AUTO 模式并禁用示教器。")

        if not status.servo_ready:
            self._ui.log.log("警告: 伺服未就绪, 请检查控制器", "warn")

        # 启动状态定时刷新 (3 秒)
        self._start_status_refresh()

    def _on_connect_error(self, error: Exception) -> None:
        self._ui.connection.set_connected(False)
        self._ui.set_status(f"连接失败: {error}")
        self._ui.log.log(f"连接失败: {error}", "error")
        self._ui.control.set_state("disconnected")
        messagebox.showerror("连接失败", str(error))

    def on_disconnect(self) -> None:
        self._stop_status_refresh()
        self._ui.set_status("正在断开...")

        async def _disconnect():
            try:
                await self._session.disconnect()
            except Exception:
                pass

        self._run_async(
            _disconnect(),
            on_done=lambda _: self._on_disconnected(),
            on_error=lambda e: self._on_disconnected(),
        )

    def _on_disconnected(self) -> None:
        self._ui.connection.set_connected(False)
        self._ui.status.update(False)
        self._ui.control.set_state("disconnected")
        self._ui.set_status("已断开")
        self._ui.log.log("已断开连接")

    # ---- 状态刷新 ----

    def _start_status_refresh(self) -> None:
        if self._status_timer is not None:
            return

        async def _refresh():
            return await self._session.get_status()

        def _update(status):
            self._ui.status.update(True, status)

        def _loop():
            if self._session._client is None or not self._session._client.connected:
                self._stop_status_refresh()
                return
            # 焊接进行中不刷新状态, 避免 FRC_GetStatus 抢走指令返回包
            if not self._welding:
                self._run_async(_refresh(), on_done=_update)
            self._status_timer = self._root.after(3000, _loop)

        _loop()

    def _stop_status_refresh(self) -> None:
        if self._status_timer is not None:
            self._root.after_cancel(self._status_timer)
            self._status_timer = None

    # ---- 初始化 RMI ----

    def on_initialize(self) -> None:
        params = self._ui.weld_params.get_params()
        config = self._ui.weld_params.get_config()

        self._ui.set_status("正在初始化 RMI...")

        async def _init():
            await self._session.initialize(
                application="Arc", equipment=params.schedule,
            )
            return True

        self._run_async(
            _init(),
            on_done=lambda _: self._on_initialized(params, config),
            on_error=self._on_init_error,
        )

    def _on_initialized(self, params: WeldParams, config: Config) -> None:
        self._ui.control.set_state("initialized")
        self._ui.set_status("RMI 已初始化 — 请加载路径文件并开始焊接")
        self._ui.log.log("RMI 初始化成功, RMI_MOVE 程序已启动", "success")

    def _on_init_error(self, error: Exception) -> None:
        self._ui.set_status(f"初始化失败: {error}")
        self._ui.log.log(f"RMI 初始化失败: {error}", "error")
        self._ui.control.set_state("connected")
        messagebox.showerror("初始化失败", str(error))

    # ---- 焊接执行 ----

    def on_start(self) -> None:
        seam_data = self._ui.path_file.get_seam()
        if seam_data is None or not seam_data.is_valid:
            messagebox.showwarning("路径未加载", "请先加载完整的轨迹文件 (需包含 J/L/WELD/RETREAT 行)")
            return

        params = self._ui.weld_params.get_params()
        config = self._ui.weld_params.get_config()

        seam = WeldSeam(
            approach_point=seam_data.approach_point,
            arc_start_point=seam_data.arc_start_point,
            weld_points=seam_data.weld_points,
            retreat_point=seam_data.retreat_point,
            config=config,
            params=params,
        )

        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(seam)
        self._ui.log.log(f"轨迹已生成: {len(instructions)} 条指令")

        self._welding = True
        self._paused = False
        self._ui.control.set_state("running")
        self._ui.control.set_progress(0, len(instructions))
        self._ui.set_status("焊接中...")

        async def _weld():
            return await self._session.execute_trajectory(
                instructions,
                progress_cb=self._on_weld_progress,
            )

        self._run_async(
            _weld(),
            on_done=self._on_weld_done,
            on_error=self._on_weld_error,
        )

    def _on_weld_progress(self, returned: int, total: int) -> None:
        """注意: 此回调在 asyncio 线程中调用, 需要调度到主线程。"""
        self._root.after(0, lambda: self._ui.control.set_progress(returned, total))
        self._root.after(0, lambda: self._ui.set_status(f"焊接中... {returned}/{total}"))

    def _on_weld_done(self, success: bool) -> None:
        self._welding = False
        if success:
            self._ui.log.log("焊缝执行完成!", "success")
            self._ui.set_status("焊接完成 — 正在终止 RMI_MOVE...")
            # 自动 Abort RMI_MOVE 程序, 保持连接以便下一道焊缝
            self._run_async(
                self._session.abort(),
                on_done=lambda _: (
                    self._ui.set_status("焊接完成 — 就绪"),
                    self._ui.log.log("RMI_MOVE 已自动终止, 可加载下一道焊缝", "success"),
                ),
                on_error=lambda e: self._ui.log.log(f"自动 Abort 失败: {e}", "warn"),
            )
        else:
            err = self._session.last_error
            if err:
                self._ui.log.log(f"焊接失败: {err}", "error")
            self._ui.set_status(f"焊接异常终止 — {err}" if err else "焊接异常终止")
        self._ui.control.set_state("initialized")
        self._ui.control.set_progress(0, 1)

    def _on_weld_error(self, error: Exception) -> None:
        self._welding = False
        self._ui.log.log(f"焊接执行异常: {error}", "error")
        self._ui.set_status(f"焊接异常: {error}")
        self._ui.control.set_state("initialized")
        messagebox.showerror("焊接错误", str(error))

    # ---- 暂停 / 继续 ----

    def on_pause(self) -> None:
        if not self._welding or self._paused:
            return
        self._ui.control.set_state("paused")

        self._run_async(
            self._session.pause(),
            on_done=lambda _: (
                setattr(self, '_paused', True),
                self._ui.log.log("已暂停"),
            ),
            on_error=lambda e: (
                self._ui.log.log(f"暂停失败: {e}", "error"),
                self._ui.control.set_state("running"),
            ),
        )

    def on_resume(self) -> None:
        if not self._paused:
            return
        self._ui.control.set_state("running")

        self._run_async(
            self._session.resume(),
            on_done=lambda _: (
                setattr(self, '_paused', False),
                self._ui.log.log("已继续"),
            ),
            on_error=lambda e: (
                self._ui.log.log(f"继续失败: {e}", "error"),
                self._ui.control.set_state("paused"),
            ),
        )

    def on_stop(self) -> None:
        """急停: Abort RMI_MOVE + 断开连接。"""
        self._welding = False
        self._paused = False
        self._stop_status_refresh()

        self._ui.set_status("正在急停...")
        self._ui.control.set_state("disconnected")

        async def _stop():
            try:
                await self._session.abort()
            except Exception:
                pass
            try:
                await self._session.disconnect()
            except Exception:
                pass

        self._run_async(
            _stop(),
            on_done=lambda _: self._on_stopped(),
            on_error=lambda e: self._on_stopped(),
        )

    def _on_stopped(self) -> None:
        self._ui.connection.set_connected(False)
        self._ui.status.update(False)
        self._ui.control.set_state("disconnected")
        self._ui.control.set_progress(0, 1)
        self._ui.set_status("已急停 — 可重新连接")
        self._ui.log.log("已急停 — RMI 会话已终止, 可重新连接", "warn")

    # ---- 退出 ----

    def shutdown(self) -> None:
        self._stop_status_refresh()
        self._bridge.stop()
        # 尝试清理
        async def _cleanup():
            try:
                await self._session.disconnect()
            except Exception:
                pass
        try:
            asyncio.get_event_loop().run_until_complete(_cleanup())
        except Exception:
            pass

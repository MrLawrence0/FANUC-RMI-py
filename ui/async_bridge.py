"""Async/Tkinter 桥接 — 在后台线程运行 asyncio, 通过队列与 tkinter 主线程通信。"""

import asyncio
import queue
import threading
from typing import Any, Callable, Optional


class AsyncBridge:
    """将 asyncio 协程桥接到 tkinter 同步主线程。

    用法:
        bridge = AsyncBridge()
        bridge.start()

        # 在 tkinter 回调中调用:
        def on_button_click():
            bridge.run_async(some_coroutine(), on_done=handle_result)
    """

    def __init__(self) -> None:
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._thread: Optional[threading.Thread] = None
        self._running = False
        self._pending: queue.Queue = queue.Queue()

    def start(self) -> None:
        """启动后台 asyncio 事件循环线程。"""
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """停止后台线程。"""
        self._running = False
        if self._loop is not None:
            self._loop.call_soon_threadsafe(self._loop.stop)

    def run_async(
        self,
        coro,
        on_done: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
    ) -> None:
        """在后台 asyncio 循环中运行协程, 完成后在主线程回调。

        Args:
            coro: 要运行的协程
            on_done: 成功时在主线程回调, 参数为协程返回值
            on_error: 失败时在主线程回调, 参数为异常对象
        """
        if self._loop is None:
            raise RuntimeError("AsyncBridge 未启动")

        def _runner() -> None:
            try:
                # 在后台事件循环中创建任务
                future = asyncio.ensure_future(coro, loop=self._loop)

                def _done_callback(fut: asyncio.Future) -> None:
                    try:
                        result = fut.result()
                        self._pending.put(("done", result, on_done))
                    except Exception as e:
                        self._pending.put(("error", e, on_error))

                future.add_done_callback(_done_callback)
            except Exception as e:
                self._pending.put(("error", e, on_error))

        self._loop.call_soon_threadsafe(_runner)

    def poll(self) -> None:
        """在主线程 tkinter 定时器中调用, 处理已完成的任务回调。"""
        try:
            while True:
                status, data, callback = self._pending.get_nowait()
                if callback is not None:
                    if status == "done":
                        callback(data)
                    else:
                        callback(data)
        except queue.Empty:
            pass

    def _run_loop(self) -> None:
        """后台线程: 运行 asyncio 事件循环。"""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_forever()
        finally:
            self._loop.close()

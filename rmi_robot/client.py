"""RMI TCP 异步客户端。

基于 asyncio，处理：
- 端口 16001 初始握手, 获取动态端口
- \r\n 分隔的 JSON 行协议
- FRC_AsbnReady 和返回包合并到同一 TCP 帧
- 异步接收队列
"""

import asyncio
import json
import logging
from typing import Optional

from . import packets

logger = logging.getLogger(__name__)

RECV_TIMEOUT = 10.0        # 常规接收超时(秒)
CONNECT_TIMEOUT = 5.0      # 连接超时
MOTION_TIMEOUT = 60.0      # 运动指令执行超时


class RmiClient:
    """RMI TCP 客户端。

    用法:
        client = await RmiClient.connect("192.168.1.100")
        await client.send(packets.frc_initialize())
        response = await client.receive()
        ...
        await client.close()
    """

    def __init__(self) -> None:
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._queue: asyncio.Queue[dict] = asyncio.Queue()
        self._reader_task: Optional[asyncio.Task] = None
        self._host: str = ""
        self._dynamic_port: int = 0
        self._major_version: int = 0
        self._minor_version: int = 0
        self._connected: bool = False
        self._buf: bytes = b""

    # ---- properties ----

    @property
    def connected(self) -> bool:
        return self._connected

    @property
    def dynamic_port(self) -> int:
        return self._dynamic_port

    @property
    def major_version(self) -> int:
        return self._major_version

    @property
    def minor_version(self) -> int:
        return self._minor_version

    @property
    def host(self) -> str:
        return self._host

    # ---- connection lifecycle ----

    @classmethod
    async def connect(cls, host: str, initial_port: int = 16001) -> "RmiClient":
        """完整连接握手: 端口 16001 → 获取动态端口 → 切换连接。"""
        client = cls()
        client._host = host

        # Phase 1: 连接 16001, 发送 FRC_Connect
        logger.info(f"连接到 {host}:{initial_port} ...")
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, initial_port),
            timeout=CONNECT_TIMEOUT,
        )
        writer.write(packets.frc_connect())
        await writer.drain()

        # 读取返回
        raw = await asyncio.wait_for(
            reader.readuntil(b"\r\n"),
            timeout=CONNECT_TIMEOUT,
        )
        resp = json.loads(raw.decode("ascii"))
        error_id = resp.get("ErrorID", -1)
        if error_id != 0:
            writer.close()
            raise RmiConnectionError(
                f"FRC_Connect 被拒绝, ErrorID={error_id}", error_id
            )

        client._dynamic_port = resp.get("PortNumber", 0)
        client._major_version = resp.get("MajorVersion", 0)
        client._minor_version = resp.get("MinorVersion", 0)
        logger.info(
            f"FRC_Connect 成功, 动态端口={client._dynamic_port}, "
            f"版本={client._major_version}.{client._minor_version}"
        )

        # 断开 16001
        writer.close()

        # Phase 2: 连接动态端口
        logger.info(f"切换到动态端口 {host}:{client._dynamic_port} ...")
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, client._dynamic_port),
            timeout=CONNECT_TIMEOUT,
        )

        client._reader = reader
        client._writer = writer
        client._connected = True

        # 启动后台读取任务
        client._reader_task = asyncio.create_task(client._read_loop())

        return client

    # ---- send / receive ----

    async def send(self, data: bytes) -> None:
        """发送原始 RMI 数据包(bytes, 已包含 \\r\\n)。"""
        if not self._connected or self._writer is None:
            raise RmiConnectionError("未连接", 0)
        self._writer.write(data)
        await self._writer.drain()

    async def receive(self, timeout: float = RECV_TIMEOUT) -> dict:
        """从接收队列中获取下一个解析后的 JSON 包。"""
        try:
            return await asyncio.wait_for(self._queue.get(), timeout=timeout)
        except asyncio.TimeoutError:
            raise RmiTimeoutError(f"接收超时 ({timeout}s)")

    async def close(self) -> None:
        """关闭连接。"""
        self._connected = False
        if self._reader_task is not None:
            self._reader_task.cancel()
            try:
                await self._reader_task
            except asyncio.CancelledError:
                pass
            self._reader_task = None
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except Exception:
                pass
            self._writer = None
        self._reader = None
        logger.info("连接已关闭")

    # ---- internal ----

    async def _read_loop(self) -> None:
        """后台任务: 持续从 TCP 流按 \r\n 读取并解析 JSON, 放入队列。

        自动处理:
        - 多个 RMI 包合并到同一 TCP 帧 (逐行拆分)
        - 单个 RMI 包跨两个 TCP 帧 (readuntil 自动处理)
        """
        assert self._reader is not None
        while self._connected:
            try:
                line = await asyncio.wait_for(
                    self._reader.readuntil(b"\r\n"),
                    timeout=None,  # 无超时，等待控制器推送
                )
            except asyncio.IncompleteReadError:
                logger.error("TCP 连接已断开")
                self._connected = False
                break
            except Exception as e:
                logger.error(f"读取异常: {e}")
                self._connected = False
                break

            try:
                packet = json.loads(line.decode("ascii"))
                logger.debug(f"收到: {packet}")
                await self._queue.put(packet)
            except json.JSONDecodeError as e:
                logger.warning(f"JSON 解析失败: {line!r}, 错误: {e}")


# ============================================================
#  异常
# ============================================================

class RmiError(Exception):
    """RMI 基础异常。"""
    def __init__(self, message: str, error_id: int = 0) -> None:
        super().__init__(message)
        self.error_id = error_id


class RmiConnectionError(RmiError):
    """连接错误。"""
    pass


class RmiTimeoutError(RmiError):
    """超时错误。"""
    pass


class RmiProtocolError(RmiError):
    """协议错误(无效响应等)。"""
    pass


class RmiMotionError(RmiError):
    """运动执行错误。"""
    pass

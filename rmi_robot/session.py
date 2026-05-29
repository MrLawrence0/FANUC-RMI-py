"""RMI 会话管理器。

编排完整的焊接流程:
- 连接生命周期 (Connect → Initialize → Execute → Abort)
- 指令缓冲水位维持 (预填 8 条, 维持 ≤8 条未执行)
- 错误处理 (HOLD 自动恢复, SystemFault 处理, 不可恢复错处理)
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional, Callable, Awaitable

from .client import RmiClient, RmiConnectionError, RmiTimeoutError, RmiMotionError
from .errors import get_error_info
from . import packets

logger = logging.getLogger(__name__)

SEND_GAP = 0.002        # 指令间最小间隔(秒) = 2ms
BUFFER_MAX = 8          # RMI 指令缓冲上限
BUFFER_TARGET = 5       # 目标水位
MOTION_TIMEOUT = 120.0  # 运动指令执行超时(秒)
CMD_TIMEOUT = 10.0      # 命令返回超时(秒)


@dataclass
class RobotStatus:
    servo_ready: bool = False
    tp_enabled: bool = False
    rmi_running: bool = False
    program_aborted: bool = False
    single_step: bool = False
    num_utool: int = 0
    num_uframe: int = 0
    next_sequence_id: int = 0


class RmiSession:
    """RMI 会话, 管理一次与 FANUC 控制器的完整交互。

    用法:
        session = RmiSession()
        await session.connect("192.168.1.100")
        await session.initialize()
        await session.execute_trajectory(points)
        await session.abort()
        # 下一道焊缝:
        await session.initialize()
        await session.execute_trajectory(points2)
        ...
        await session.disconnect()
    """

    def __init__(self) -> None:
        self._client: Optional[RmiClient] = None
        self._seq: int = 0
        self._sent_count: int = 0
        self._returned_count: int = 0
        self._initialized: bool = False
        self._last_error: str = ""
        self._on_fault: Optional[Callable[[dict], Awaitable[None]]] = None
        self._on_progress: Optional[Callable[[int, int], None]] = None
        self._on_log: Optional[Callable[[str, str], None]] = None

    # ---- callbacks ----

    def on_fault(self, cb: Callable[[dict], Awaitable[None]]) -> None:
        """注册 SystemFault 回调。"""
        self._on_fault = cb

    def on_progress(self, cb: Callable[[int, int], None]) -> None:
        """注册进度回调 (returned, total)。"""
        self._on_progress = cb

    def on_log(self, cb: Callable[[str, str], None]) -> None:
        """注册日志回调 (message, level)。level: info/warn/error/success"""
        self._on_log = cb

    @property
    def last_error(self) -> str:
        return self._last_error

    def _log(self, message: str, level: str = "info") -> None:
        if self._on_log:
            self._on_log(message, level)
        # "warn" → "warning" 适配 Python logger
        py_level = "warning" if level == "warn" else level
        getattr(logger, py_level if py_level in ("info", "warning", "error", "debug") else "info")(message)

    def _set_error(self, message: str) -> None:
        self._last_error = message
        self._log(message, "error")

    # ---- lifecycle ----

    async def connect(self, host: str, initial_port: int = 16001) -> None:
        """建立 RMI 连接 (端口 16001 握手, 切换动态端口)。"""
        self._client = await RmiClient.connect(host, initial_port)
        logger.info(f"已连接到 {host}:{self._client.dynamic_port}")

    async def disconnect(self) -> None:
        """断开 RMI 会话。"""
        if self._client is None:
            return
        try:
            await self._client.send(packets.frc_disconnect())
            resp = await self._client.receive(timeout=CMD_TIMEOUT)
        except Exception:
            pass
        await self._client.close()
        self._initialized = False
        self._seq = 0

    async def initialize(
        self,
        application: str = "Arc",
        equipment: int = 1,
        group_mask: int = 1,
    ) -> None:
        """发送 FRC_Initialize, 启动 RMI_MOVE TP 程序。"""
        assert self._client is not None, "未连接"

        await self._client.send(packets.frc_initialize(
            group_mask=group_mask,
            application=application,
            equipment=equipment,
        ))
        resp = await self._client.receive(timeout=CMD_TIMEOUT)
        error_id = resp.get("ErrorID", -1)
        if error_id == 7015:
            raise RmiConnectionError(
                "RMI_MOVE 程序当前被选中, 请在示教器上切换到其他程序后重试", error_id
            )
        if error_id != 0:
            raise RmiConnectionError(f"FRC_Initialize 失败, ErrorID={error_id}", error_id)

        self._initialized = True
        self._seq = 0
        self._sent_count = 0
        self._returned_count = 0
        self._log("RMI 初始化成功, RMI_MOVE 程序已启动", "success")

    async def abort(self) -> None:
        """终止当前 RMI_MOVE TP 程序, 保持连接。"""
        if self._client is None or not self._initialized:
            return
        await self._client.send(packets.frc_abort())
        resp = await self._client.receive(timeout=CMD_TIMEOUT)
        error_id = resp.get("ErrorID", -1)
        if error_id != 0:
            self._log(f"FRC_Abort 返回 ErrorID={error_id}", "warn")
        self._initialized = False
        self._log("RMI_MOVE 程序已终止")

    async def pause(self) -> None:
        """暂停 RMI_MOVE 程序执行 (仅发送, 返回包由 execute_trajectory 主循环消费)。"""
        assert self._client is not None
        await self._client.send(packets.frc_pause())

    async def resume(self) -> None:
        """继续 RMI_MOVE 程序执行。

        CNT 暂停时 blending 预计算轨迹可能已失效, 先 Reset 清状态再 Continue。
        两包之间留 100ms 确保控制器处理完 Reset。
        """
        assert self._client is not None
        await self._client.send(packets.frc_reset())
        await asyncio.sleep(0.1)
        await self._client.send(packets.frc_continue())

    async def get_status(self) -> RobotStatus:
        """获取控制器状态。"""
        assert self._client is not None
        await self._client.send(packets.frc_get_status())
        resp = await self._client.receive(timeout=CMD_TIMEOUT)
        return RobotStatus(
            servo_ready=resp.get("ServoReady", 0) == 1,
            tp_enabled=resp.get("TPMode", 0) == 1,
            rmi_running=resp.get("RMIMotionStatus", 0) == 1,
            program_aborted=resp.get("ProgramStatus", 0) == 1,
            single_step=resp.get("SingleStepMode", 0) == 1,
            num_utool=resp.get("NumberUTool", 0),
            num_uframe=resp.get("NumberUFrame", 0),
            next_sequence_id=resp.get("NextSequenceID", 0),
        )

    async def read_cartesian_position(self, group: int = 1) -> dict:
        """读取当前笛卡尔位置。"""
        assert self._client is not None
        await self._client.send(packets.frc_read_cartesian_position(group))
        return await self._client.receive(timeout=CMD_TIMEOUT)

    # ---- 核心: 轨迹执行 ----

    async def execute_trajectory(
        self,
        instructions: list[bytes],
        progress_cb: Optional[Callable[[int, int], None]] = None,
    ) -> bool:
        """发送完整轨迹指令序列并等待全部执行完毕。

        Args:
            instructions: 预生成的 RMI 指令包列表 (每个都是 bytes, 已含 \\r\\n)
            progress_cb: 可选进度回调 (已返回数, 总数)

        Returns:
            True = 全部成功, False = 有错误但已尽可能处理

        自动管理缓冲区水位 (≤8), 处理 AsbnReady, 错误恢复。
        """
        assert self._client is not None, "未连接"
        assert self._initialized, "未初始化, 请先调用 initialize()"

        total = len(instructions)
        idx = 0          # 下一条待发送的索引
        returned = 0     # 已返回(执行完毕)的指令数
        error_count = 0  # 累计错误数
        self._sent_count = 0
        self._returned_count = 0

        self._log(f"开始执行轨迹, 共 {total} 条指令")

        while returned < total:
            # ---- 发送 ----
            inflight = idx - returned
            if idx < total and inflight < BUFFER_MAX:
                data = instructions[idx]
                await self._client.send(data)
                idx += 1
                self._sent_count = idx
                if inflight < BUFFER_MAX - 1:
                    await asyncio.sleep(SEND_GAP)

            # ---- 接收 ----
            try:
                resp = await self._client.receive(timeout=MOTION_TIMEOUT)
            except RmiTimeoutError:
                self._set_error(f"等待指令返回超时 (已发送={idx}, 已返回={returned}, 等待中={list(range(returned+1, total+1))})")
                return False

            ptype = self._packet_type(resp)

            if ptype == "asbn_ready":
                pass  # AsbnReady 不需要额外处理

            elif ptype == "instruction_return":
                returned += 1
                self._returned_count = returned
                error_id = resp.get("ErrorID", 0)
                seq_id = resp.get("SequenceID", 0)

                if error_id != 0:
                    self._log(
                        f"指令 #{seq_id}/{total} 执行错误: {get_error_info(error_id)}",
                        "warn",
                    )
                    error_count += 1
                    if not await self._handle_instruction_error(resp):
                        return False
                else:
                    self._log(f"指令 #{seq_id}/{total} 执行完毕", "debug")

                if progress_cb:
                    progress_cb(returned, total)
                if self._on_progress:
                    self._on_progress(returned, total)

            elif ptype == "system_fault":
                self._set_error(f"控制器故障: SequenceID={resp.get('SequenceID', '?')}")
                if self._on_fault:
                    await self._on_fault(resp)
                return False

            elif ptype == "terminate":
                self._set_error("控制器已断开连接 (空闲超时)")
                return False

            elif ptype == "hold":
                self._log("控制器进入 HOLD 状态, 尝试恢复...", "warn")
                if not await self._handle_hold():
                    self._set_error("HOLD 状态恢复失败")
                    return False

            elif ptype == "unknown":
                self._log(f"无法识别的响应包: {resp}", "warn")

            elif ptype == "command_return":
                self._log(f"命令返回: ErrorID={resp.get('ErrorID', 0)}", "debug")

        if error_count > 0:
            self._log(f"轨迹执行完毕: {returned}/{total}, {error_count} 个错误", "warn")
        else:
            self._log(f"轨迹执行完毕: {returned}/{total}, 全部成功", "success")
        return error_count == 0

    # ---- internal ----

    @staticmethod
    def _packet_type(resp: dict) -> str:
        """识别 RMI 包类型。"""
        if "Communication" in resp:
            comm = resp["Communication"]
            if comm == "FRC_AsbnReady":
                return "asbn_ready"
            if comm == "FRC_SystemFault":
                return "system_fault"
            if comm == "FRC_Terminate":
                return "terminate"
        if "ASCII" in resp or "Instruction" in resp:
            if resp.get("ErrorID", 0) in _HOLD_ERROR_IDS:
                return "hold"
            return "instruction_return"
        if "Command" in resp:
            return "command_return"
        # 部分控制器版本的返回包可能不含 ASCII/Instruction 键,
        # 但只要有 SequenceID 就是指令返回
        if "SequenceID" in resp:
            if resp.get("ErrorID", 0) in _HOLD_ERROR_IDS:
                return "hold"
            return "instruction_return"
        return "unknown"

    async def _handle_instruction_error(self, resp: dict) -> bool:
        """处理指令执行错误。返回 False 表示不可恢复。"""
        error_id = resp.get("ErrorID", 0)
        seq_id = resp.get("SequenceID", 0)

        if error_id == 2556956:  # RMIT-028 缓冲满
            self._log(f"{get_error_info(error_id)} (不应出现), SequenceID={seq_id}", "error")
            return True

        if _is_recoverable(error_id):
            self._log(f"{get_error_info(error_id)}, 尝试自动 Reset", "warn")
            return await self._attempt_reset()

        self._set_error(f"{get_error_info(error_id)}, SequenceID={seq_id}")
        return False

    async def _handle_hold(self) -> bool:
        self._log("HOLD 状态, 尝试自动恢复...", "warn")
        return await self._attempt_reset()

    async def _attempt_reset(self) -> bool:
        assert self._client is not None
        await self._client.send(packets.frc_reset())
        try:
            resp = await self._client.receive(timeout=CMD_TIMEOUT)
        except RmiTimeoutError:
            self._set_error("FRC_Reset 超时")
            return False

        if resp.get("ErrorID", -1) != 0:
            self._set_error(f"FRC_Reset 失败: ErrorID={resp.get('ErrorID')}")
            return False

        self._log("Reset 成功", "success")
        await self._client.send(packets.frc_continue())
        try:
            resp = await self._client.receive(timeout=CMD_TIMEOUT)
        except RmiTimeoutError:
            self._set_error("FRC_Continue 超时")
            return False

        if resp.get("ErrorID", -1) != 0:
            self._set_error(f"FRC_Continue 失败: ErrorID={resp.get('ErrorID')}")
            return False

        return True

    def next_seq(self) -> int:
        """获取下一个 SequenceID (单调递增, 从 1 开始)。"""
        self._seq += 1
        return self._seq


# ============================================================
#  错误码判断辅助
# ============================================================

# 进入 HOLD 状态的 ErrorID
_HOLD_ERROR_IDS = {
    2556954,  # RMIT-026  Robot is Already Connected
    2556957,  # RMIT-029  Invalid sequence ID number (triggers HOLD)
    2556962,  # RMIT-034  Invalid LCB Port Type
    2556963,  # RMIT-035  Invalid ACC Value
    2556966,  # RMIT-038  Invalid Port Number
}

# 可恢复的 ErrorID (Reset 后可继续)
_RECOVERABLE_IDS = {
    2556954,  # RMIT-026
    2556957,  # RMIT-029
    2556962,  # RMIT-034
    2556963,  # RMIT-035
    2556966,  # RMIT-038
}


def _is_recoverable(error_id: int) -> bool:
    """判断错误是否可恢复 (走 Reset + Continue)。"""
    if error_id == 0:
        return True
    # HOLD 相关错误可恢复
    if error_id in _RECOVERABLE_IDS:
        return True
    # 大部分 RMIT 错误是数据格式问题, 不可恢复
    return False

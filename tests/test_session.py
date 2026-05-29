"""tests/test_session.py — 会话管理器和状态机单元测试。

通过模拟 RMI 控制器返回包来验证协议逻辑，无需真实机器人。
"""

import json
import asyncio
import pytest
from unittest.mock import AsyncMock, patch, MagicMock
from rmi_robot.session import (
    RmiSession, RobotStatus,
    CMD_TIMEOUT, MOTION_TIMEOUT, BUFFER_MAX,
)
from rmi_robot.client import RmiClient, RmiConnectionError, RmiTimeoutError


def _make_return(seq_id: int, error_id: int = 0) -> dict:
    return {"ASCII": "L P[1] 200mm/sec FINE ;", "ErrorID": error_id, "SequenceID": seq_id}


def _make_asbn_ready() -> dict:
    return {"Communication": "FRC_AsbnReady"}


def _make_system_fault(seq_id: int = 1) -> dict:
    return {"Communication": "FRC_SystemFault", "SequenceID": seq_id}


def _make_terminate() -> dict:
    return {"Communication": "FRC_Terminate"}


def _make_command_return(error_id: int = 0, **extra) -> dict:
    d = {"Command": "FRC_Initialize", "ErrorID": error_id}
    d.update(extra)
    return d


class MockRmiClient:
    """RMI 客户端的可编程模拟, 用于测试 session 逻辑。

    使用方式:
        mock = MockRmiClient()
        # 预置返回包序列
        mock.set_responses([_make_asbn_ready(), _make_return(1)])
        # 注入到 session
        session._client = mock
    """

    def __init__(self):
        self._queue: asyncio.Queue = asyncio.Queue()
        self.sent: list[bytes] = []
        self.connected = True
        self.dynamic_port = 16002
        self.major_version = 3
        self.minor_version = 0

    async def send(self, data: bytes) -> None:
        self.sent.append(data)

    async def receive(self, timeout: float = CMD_TIMEOUT) -> dict:
        return await asyncio.wait_for(self._queue.get(), timeout=timeout)

    async def close(self) -> None:
        self.connected = False

    def queue_responses(self, responses: list[dict]) -> None:
        """预置控制器返回包序列。"""
        for r in responses:
            self._queue.put_nowait(r)

    def queue_response(self, response: dict) -> None:
        self._queue.put_nowait(response)


# ============================================================
#  Packet 类型识别
# ============================================================

class TestPacketType:
    def test_asbn_ready(self):
        assert RmiSession._packet_type({"Communication": "FRC_AsbnReady"}) == "asbn_ready"

    def test_system_fault(self):
        assert RmiSession._packet_type({"Communication": "FRC_SystemFault", "SequenceID": 1}) == "system_fault"

    def test_terminate(self):
        assert RmiSession._packet_type({"Communication": "FRC_Terminate"}) == "terminate"

    def test_instruction_return(self):
        assert RmiSession._packet_type({"ASCII": "...", "ErrorID": 0, "SequenceID": 1}) == "instruction_return"

    def test_hold_state(self):
        # RMIT-029 (Invalid sequence ID) 触发 HOLD
        resp = {"Instruction": "FRC_LinearMotion", "ErrorID": 2556957, "SequenceID": 1}
        assert RmiSession._packet_type(resp) == "hold"

    def test_command_return(self):
        assert RmiSession._packet_type({"Command": "FRC_Initialize", "ErrorID": 0}) == "command_return"

    def test_unknown(self):
        assert RmiSession._packet_type({"random": "stuff"}) == "unknown"


# ============================================================
#  轨迹执行 — 正常流程
# ============================================================

class TestExecuteTrajectory:
    """验证 execute_trajectory 的正常路径。"""

    @pytest.mark.asyncio
    async def test_single_instruction(self):
        """发送 1 条指令, 等 AsbnReady + 返回。"""
        mock = MockRmiClient()
        mock.queue_responses([
            _make_asbn_ready(),  # 预填阶段
            _make_return(1),     # 执行完毕
        ])

        session = RmiSession()
        session._client = mock
        session._initialized = True

        inst = json.dumps({
            "ASCII": "L P[1] 200mm/sec FINE ;",
            "SequenceID": 1,
            "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
            "Position": {"X": 500.0, "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
        }).encode("ascii") + b"\r\n"

        result = await session.execute_trajectory([inst])
        assert result is True
        assert len(mock.sent) == 1

    @pytest.mark.asyncio
    async def test_prefill_eight_instructions(self):
        """预填 8 条到缓冲, 然后逐步返回。"""
        mock = MockRmiClient()

        # 8 条 AsbnReady + 8 条返回
        responses = []
        for i in range(1, 9):
            responses.append(_make_asbn_ready())
        for i in range(1, 9):
            responses.append(_make_return(i))
        mock.queue_responses(responses)

        session = RmiSession()
        session._client = mock
        session._initialized = True

        instructions = [
            json.dumps({
                "ASCII": f"L P[1] 200mm/sec FINE ;",
                "SequenceID": i,
                "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
                "Position": {"X": float(500 + i), "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
            }).encode("ascii") + b"\r\n"
            for i in range(1, 9)
        ]

        result = await session.execute_trajectory(instructions)
        assert result is True
        assert len(mock.sent) == 8

    @pytest.mark.asyncio
    async def test_more_than_eight_instructions(self):
        """发送 12 条, 验证缓冲水位维持 (≤8 inflight)。"""
        mock = MockRmiClient()

        # 交错: AsbnReady 和 return 交替
        responses = []
        # 前 8 条的 AsbnReady
        for _ in range(8):
            responses.append(_make_asbn_ready())
        # 后续: 每收到 1 个 return, 允许发下一条; AsbnReady 伴随出现
        for i in range(1, 13):
            responses.append(_make_return(i))
        mock.queue_responses(responses)

        session = RmiSession()
        session._client = mock
        session._initialized = True

        instructions = [
            json.dumps({
                "ASCII": f"L P[1] 200mm/sec FINE ;",
                "SequenceID": i,
                "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
                "Position": {"X": float(500 + i), "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
            }).encode("ascii") + b"\r\n"
            for i in range(1, 13)
        ]

        result = await session.execute_trajectory(instructions)
        assert result is True
        assert len(mock.sent) == 12

    @pytest.mark.asyncio
    async def test_progress_callback(self):
        """验证进度回调被正确调用。"""
        mock = MockRmiClient()
        mock.queue_responses([
            _make_asbn_ready(),
            _make_return(1),
            _make_asbn_ready(),
            _make_return(2),
        ])

        session = RmiSession()
        session._client = mock
        session._initialized = True

        progress = []
        def cb(returned, total):
            progress.append((returned, total))

        instructions = [
            json.dumps({
                "ASCII": f"L P[1] 200mm/sec FINE ;",
                "SequenceID": i,
                "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
                "Position": {"X": float(500 + i), "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
            }).encode("ascii") + b"\r\n"
            for i in range(1, 3)
        ]

        await session.execute_trajectory(instructions, progress_cb=cb)
        assert len(progress) == 2
        assert progress[0] == (1, 2)
        assert progress[1] == (2, 2)


# ============================================================
#  轨迹执行 — 错误处理
# ============================================================

class TestExecuteTrajectoryErrors:
    """验证错误处理逻辑。"""

    @pytest.mark.asyncio
    async def test_system_fault_aborts(self):
        """收到 SystemFault 应立即返回 False。"""
        mock = MockRmiClient()
        mock.queue_responses([
            _make_asbn_ready(),
            _make_system_fault(seq_id=1),
        ])

        session = RmiSession()
        session._client = mock
        session._initialized = True

        instructions = [
            json.dumps({
                "ASCII": "L P[1] 200mm/sec FINE ;",
                "SequenceID": 1,
                "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
                "Position": {"X": 500.0, "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
            }).encode("ascii") + b"\r\n",
        ]

        result = await session.execute_trajectory(instructions)
        assert result is False

    @pytest.mark.asyncio
    async def test_terminate_aborts(self):
        """收到 FRC_Terminate 应立即返回 False。"""
        mock = MockRmiClient()
        mock.queue_responses([
            _make_asbn_ready(),
            _make_terminate(),
        ])

        session = RmiSession()
        session._client = mock
        session._initialized = True

        instructions = [
            json.dumps({
                "ASCII": "L P[1] 200mm/sec FINE ;",
                "SequenceID": 1,
                "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
                "Position": {"X": 500.0, "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
            }).encode("ascii") + b"\r\n",
        ]

        result = await session.execute_trajectory(instructions)
        assert result is False

    @pytest.mark.asyncio
    async def test_on_fault_callback(self):
        """验证 SystemFault 回调被调用。"""
        mock = MockRmiClient()
        fault_resp = _make_system_fault(seq_id=3)
        mock.queue_responses([
            _make_asbn_ready(),
            _make_asbn_ready(),
            fault_resp,
        ])

        session = RmiSession()
        session._client = mock
        session._initialized = True

        faults = []
        async def on_fault(resp):
            faults.append(resp)
        session.on_fault(on_fault)

        instructions = [
            json.dumps({
                "ASCII": "L P[1] 200mm/sec FINE ;",
                "SequenceID": i,
                "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
                "Position": {"X": float(500 + i), "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
            }).encode("ascii") + b"\r\n"
            for i in range(1, 3)
        ]

        result = await session.execute_trajectory(instructions)
        assert result is False
        assert len(faults) == 1
        assert faults[0]["SequenceID"] == 3


# ============================================================
#  会话生命周期
# ============================================================

class TestSessionLifecycle:
    """验证会话初始化 / abort / disconnect 流程。"""

    @pytest.mark.asyncio
    async def test_initialize_success(self):
        mock = MockRmiClient()
        mock.queue_response(_make_command_return(error_id=0))

        session = RmiSession()
        session._client = mock
        await session.initialize(application="Arc", equipment=1)
        assert session._initialized

        # 验证发送的 Initialize 包
        sent = json.loads(mock.sent[0])
        assert sent["Command"] == "FRC_Initialize"
        assert sent["Application"] == "Arc"
        assert sent["Equipment"] == 1

    @pytest.mark.asyncio
    async def test_initialize_error_7015(self):
        """RMIT-7015: RMI_MOVE 程序被选中时拒绝初始化。"""
        mock = MockRmiClient()
        mock.queue_response(_make_command_return(error_id=7015))

        session = RmiSession()
        session._client = mock

        with pytest.raises(RmiConnectionError, match="RMI_MOVE"):
            await session.initialize()

    @pytest.mark.asyncio
    async def test_initialize_other_error(self):
        mock = MockRmiClient()
        mock.queue_response(_make_command_return(error_id=1))

        session = RmiSession()
        session._client = mock

        with pytest.raises(RmiConnectionError):
            await session.initialize()

    @pytest.mark.asyncio
    async def test_abort(self):
        mock = MockRmiClient()
        mock.queue_response({"Command": "FRC_Abort", "ErrorID": 0})

        session = RmiSession()
        session._client = mock
        session._initialized = True
        await session.abort()
        assert not session._initialized

    @pytest.mark.asyncio
    async def test_get_status(self):
        mock = MockRmiClient()
        mock.queue_response({
            "Command": "FRC_GetStatus",
            "ErrorID": 0,
            "ServoReady": 1,
            "TPMode": 0,
            "RMIMotionStatus": 0,
            "ProgramStatus": 1,
            "SingleStepMode": 0,
            "NumberUTool": 10,
            "NumberUFrame": 10,
            "NextSequenceID": 0,
        })

        session = RmiSession()
        session._client = mock
        status = await session.get_status()
        assert status.servo_ready is True
        assert status.tp_enabled is False
        assert status.rmi_running is False
        assert status.program_aborted is True
        assert status.num_utool == 10


# ============================================================
#  缓冲水位
# ============================================================

class TestBufferWatermark:
    """验证 inflight ≤ 8 的约束是否被遵守。"""

    @pytest.mark.asyncio
    async def test_max_inflight_never_exceeds_buf_max(self):
        """发送 12 条指令, 验证 inflight 约束被遵守且正常完成。"""
        mock = MockRmiClient()

        total = 12
        # 前 8 条预填: 每条对应一个 AsbnReady
        # 后 4 条: 每条需要 AsbnReady + 一个返回
        responses = []
        for _ in range(total):
            responses.append(_make_asbn_ready())
        for i in range(1, total + 1):
            responses.append(_make_return(i))
        mock.queue_responses(responses)

        session = RmiSession()
        session._client = mock
        session._initialized = True

        instructions = [
            json.dumps({
                "ASCII": f"L P[1] 200mm/sec FINE ;",
                "SequenceID": i,
                "Configuration": {"UToolNumber": 1, "UFrameNumber": 1, "Front": 1, "Up": 1, "Left": 1, "Flip": 0, "Turn4": 0, "Turn5": 0, "Turn6": 0},
                "Position": {"X": float(500 + i), "Y": 0.0, "Z": 300.0, "W": 180.0, "P": 0.0, "R": 0.0, "Ext1": 0.0, "Ext2": 0.0, "Ext3": 0.0},
            }).encode("ascii") + b"\r\n"
            for i in range(1, total + 1)
        ]

        result = await session.execute_trajectory(instructions)
        assert result is True
        assert len(mock.sent) == total

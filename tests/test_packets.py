"""tests/test_packets.py — RMI 数据包构建器单元测试。"""
import json
import pytest
from rmi_robot import packets


class TestCommunicationPackets:
    def test_frc_connect(self):
        raw = packets.frc_connect()
        pkt = json.loads(raw)
        assert pkt == {"Communication": "FRC_Connect"}
        assert raw.endswith(b"\r\n")

    def test_frc_disconnect(self):
        raw = packets.frc_disconnect()
        pkt = json.loads(raw)
        assert pkt == {"Communication": "FRC_Disconnect"}
        assert raw.endswith(b"\r\n")


class TestCommandPackets:
    def test_frc_initialize_basic(self):
        raw = packets.frc_initialize(group_mask=1)
        pkt = json.loads(raw)
        assert pkt["Command"] == "FRC_Initialize"
        assert pkt["GroupMask"] == 1

    def test_frc_initialize_full(self):
        raw = packets.frc_initialize(group_mask=1, application="Arc", equipment=1)
        pkt = json.loads(raw)
        assert pkt["Command"] == "FRC_Initialize"
        assert pkt["GroupMask"] == 1
        assert pkt["Application"] == "Arc"
        assert pkt["Equipment"] == 1

    def test_frc_initialize_no_application(self):
        raw = packets.frc_initialize(group_mask=1)
        pkt = json.loads(raw)
        assert "Application" not in pkt
        assert "Equipment" not in pkt

    def test_frc_abort(self):
        raw = packets.frc_abort()
        pkt = json.loads(raw)
        assert pkt == {"Command": "FRC_Abort"}

    def test_frc_pause(self):
        pkt = json.loads(packets.frc_pause())
        assert pkt["Command"] == "FRC_Pause"

    def test_frc_continue(self):
        pkt = json.loads(packets.frc_continue())
        assert pkt["Command"] == "FRC_Continue"

    def test_frc_reset(self):
        pkt = json.loads(packets.frc_reset())
        assert pkt["Command"] == "FRC_Reset"

    def test_frc_get_status(self):
        pkt = json.loads(packets.frc_get_status())
        assert pkt["Command"] == "FRC_GetStatus"

    def test_frc_get_status_with_group(self):
        pkt = json.loads(packets.frc_get_status(group=2))
        assert pkt["Group"] == 2

    def test_frc_set_override(self):
        pkt = json.loads(packets.frc_set_override(80))
        assert pkt["Command"] == "FRC_SetOverRide"
        assert pkt["Value"] == 80

    def test_frc_set_uframe_utool(self):
        pkt = json.loads(packets.frc_set_uframe_utool(1, 2))
        assert pkt["Command"] == "FRC_SetUFrameUTool"
        assert pkt["UFrameNumber"] == 1
        assert pkt["UToolNumber"] == 2

    def test_frc_read_cartesian_position(self):
        pkt = json.loads(packets.frc_read_cartesian_position(group=1))
        assert pkt["Command"] == "FRC_ReadCartesianPosition"

    def test_frc_read_joint_angles(self):
        pkt = json.loads(packets.frc_read_joint_angles())
        assert pkt["Command"] == "FRC_ReadJointAngles"

    def test_frc_write_dout(self):
        pkt = json.loads(packets.frc_write_dout(20, "ON"))
        assert pkt["Command"] == "FRC_WriteDOUT"
        assert pkt["PortNumber"] == 20
        assert pkt["PortValue"] == "ON"


class TestAsciiNonMotion:
    def test_weld_start(self):
        raw = packets.ascii_weld_start(schedule=1, sequence_id=5)
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "Weld Start[1,1] ;"
        assert pkt["SequenceID"] == 5
        assert "Position" not in pkt
        assert "Configuration" not in pkt

    def test_weld_end(self):
        raw = packets.ascii_weld_end(schedule=2, sequence_id=10)
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "Weld End[2,1] ;"
        assert pkt["SequenceID"] == 10

    def test_wait_time(self):
        raw = packets.ascii_wait_time(seconds=0.5, sequence_id=1)
        pkt = json.loads(raw)
        assert "WAIT 0.50(sec)" in pkt["ASCII"]

    def test_set_uframe(self):
        raw = packets.ascii_set_uframe(num=3, sequence_id=1)
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "UFRAME_NUM = 3 ;"

    def test_set_utool(self):
        raw = packets.ascii_set_utool(num=4, sequence_id=1)
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "UTOOL_NUM = 4 ;"

    def test_set_payload(self):
        raw = packets.ascii_set_payload(schedule=2, sequence_id=1)
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "PAYLOAD[2] ;"

    def test_wait_din(self):
        raw = packets.ascii_wait_din(port=10, value="ON", sequence_id=1)
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "WAIT DI[10] = ON ;"

    def test_call_program(self):
        raw = packets.ascii_call_program(name="Do_IO_Check", sequence_id=1)
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "CALL Do_IO_Check ;"


class TestAsciiMotionLinear:
    def test_basic_fine(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="FINE",
        )
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "L P[1] 200mm/sec FINE ;"
        assert pkt["SequenceID"] == 1
        assert pkt["Position"]["X"] == 500.0
        assert pkt["Position"]["Y"] == 0.0
        assert pkt["Position"]["Z"] == 300.0
        assert pkt["Position"]["W"] == 180.0
        assert pkt["Position"]["P"] == 0.0
        assert pkt["Position"]["R"] == 0.0
        assert pkt["Configuration"]["UToolNumber"] == 1
        assert pkt["Configuration"]["UFrameNumber"] == 1
        assert pkt["Configuration"]["Front"] == 1
        assert pkt["Configuration"]["Up"] == 1
        assert pkt["Configuration"]["Left"] == 1
        assert pkt["Configuration"]["Flip"] == 0
        assert pkt["Configuration"]["Turn4"] == 0
        assert pkt["Configuration"]["Turn5"] == 0
        assert pkt["Configuration"]["Turn6"] == 0

    def test_cnt100(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=10, term_type="CNT", term_value=100,
        )
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "L P[1] 10mm/sec CNT100 ;"

    def test_with_acc(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="FINE", acc=80,
        )
        pkt = json.loads(raw)
        assert pkt["ACC"] == 80

    def test_with_offset(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="FINE", offset_pr_number=2,
        )
        pkt = json.loads(raw)
        assert pkt["OffsetPRNumber"] == 2

    def test_with_wrist_joint(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="FINE", wrist_joint=True,
        )
        pkt = json.loads(raw)
        assert pkt["WristJoint"] == "ON"

    def test_with_mrot(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="FINE", mrot=True,
        )
        pkt = json.loads(raw)
        assert pkt["MROT"] == "ON"

    def test_with_no_blend(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="CNT", term_value=100, no_blend=True,
        )
        pkt = json.loads(raw)
        assert pkt["NoBlend"] == "ON"

    def test_ext_axes(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="FINE",
            ext1=100.0, ext2=200.0, ext3=300.0,
        )
        pkt = json.loads(raw)
        assert pkt["Position"]["Ext1"] == 100.0
        assert pkt["Position"]["Ext2"] == 200.0
        assert pkt["Position"]["Ext3"] == 300.0

    def test_all_terminates_with_crlf(self):
        """每条 RMI 包必须以 \\r\\n 结尾。"""
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=500.0, y=0.0, z=300.0,
            w=180.0, p=0.0, r=0.0,
            speed=200, term_type="FINE",
        )
        assert raw.endswith(b"\r\n")
        # 确保只有一个 \r\n
        assert raw.count(b"\r\n") == 1


class TestAsciiMotionJoint:
    def test_basic(self):
        raw = packets.ascii_motion_joint(
            sequence_id=1,
            x=400.0, y=0.0, z=350.0,
            w=180.0, p=0.0, r=0.0,
            speed=50, term_type="FINE", speed_type="%",
        )
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "J P[1] 50% FINE ;"
        assert pkt["SequenceID"] == 1
        assert "Configuration" in pkt
        assert "Position" in pkt

    def test_with_acc(self):
        raw = packets.ascii_motion_joint(
            sequence_id=1,
            x=400.0, y=0.0, z=350.0,
            w=180.0, p=0.0, r=0.0,
            speed=50, term_type="FINE", speed_type="%", acc=80,
        )
        pkt = json.loads(raw)
        assert pkt["ACC"] == 80

    def test_with_no_blend(self):
        raw = packets.ascii_motion_joint(
            sequence_id=1,
            x=400.0, y=0.0, z=350.0,
            w=180.0, p=0.0, r=0.0,
            speed=50, term_type="FINE", speed_type="%", no_blend=True,
        )
        pkt = json.loads(raw)
        assert pkt["NoBlend"] == "ON"


class TestAsciiMotionJointJRep:
    def test_basic(self):
        raw = packets.ascii_motion_joint_jrep(
            sequence_id=1,
            j1=10.0, j2=20.0, j3=30.0,
            j4=40.0, j5=50.0, j6=60.0,
            speed=50, term_type="FINE", speed_type="%",
        )
        pkt = json.loads(raw)
        assert pkt["ASCII"] == "J P[1] 50% FINE ;"
        assert pkt["JointAngle"]["J1"] == 10.0
        assert pkt["JointAngle"]["J6"] == 60.0
        # J7-J9 不应出现在只给了 6 轴的情况
        assert "J7" not in pkt["JointAngle"]

    def test_with_extended_axes(self):
        raw = packets.ascii_motion_joint_jrep(
            sequence_id=1,
            j1=0, j2=0, j3=0,
            j4=0, j5=0, j6=0,
            speed=50, term_type="FINE", speed_type="%",
            j7=10.0, j8=20.0, j9=30.0,
        )
        pkt = json.loads(raw)
        assert pkt["JointAngle"]["J7"] == 10.0
        assert pkt["JointAngle"]["J8"] == 20.0
        assert pkt["JointAngle"]["J9"] == 30.0


class TestSpeedFormatting:
    """验证 ASCII 字符串中的速度格式符合 LS 文件规范。"""

    def test_mm_sec_format(self):
        raw = packets.ascii_motion_linear(
            sequence_id=1,
            x=0, y=0, z=0, w=0, p=0, r=0,
            speed=200, term_type="FINE", speed_type="mmSec",
        )
        pkt = json.loads(raw)
        assert "200mm/sec" in pkt["ASCII"]

    def test_percent_format(self):
        raw = packets.ascii_motion_joint(
            sequence_id=1,
            x=0, y=0, z=0, w=0, p=0, r=0,
            speed=75, term_type="FINE", speed_type="%",
        )
        pkt = json.loads(raw)
        assert "75%" in pkt["ASCII"]

    def test_time_format(self):
        raw = packets.ascii_motion_joint(
            sequence_id=1,
            x=0, y=0, z=0, w=0, p=0, r=0,
            speed=25, term_type="FINE", speed_type="Time",
        )
        pkt = json.loads(raw)
        # Time 单位: speed/10 秒
        assert "2.5sec" in pkt["ASCII"]


class TestAllPacketsEndWithCrlf:
    """回归: 所有包构建器都必须输出 \\r\\n 结尾。"""

    def _check(self, data: bytes):
        assert data.endswith(b"\r\n"), f"缺少 \\r\\n: {data[:80]!r}"
        assert data.count(b"\r\n") == 1, f"多余的 \\r\\n: {data[:80]!r}"

    def test_all_packets_have_crlf(self):
        self._check(packets.frc_connect())
        self._check(packets.frc_disconnect())
        self._check(packets.frc_initialize())
        self._check(packets.frc_abort())
        self._check(packets.frc_pause())
        self._check(packets.frc_continue())
        self._check(packets.frc_reset())
        self._check(packets.frc_get_status())
        self._check(packets.frc_set_override(50))
        self._check(packets.frc_read_cartesian_position())
        self._check(packets.ascii_weld_start(1, 1))
        self._check(packets.ascii_weld_end(1, 1))
        self._check(packets.ascii_wait_time(0.5, 1))
        self._check(packets.ascii_instruction_no_position(1, "TEST ;"))

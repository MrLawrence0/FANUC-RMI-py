"""RMI 数据包构建器。

参考: FANUC B-84184EN/02 Remote Motion Interface Operator's Manual
"""

import json
from typing import Optional

# ---- 常量 ----
DEFAULT_PORT = 16001


def _dump(obj: dict) -> bytes:
    """将 dict 序列化为 JSON 并追加 \\r\\n。"""
    return json.dumps(obj, separators=(",", ":")).encode("ascii") + b"\r\n"


# ============================================================
#  Communication 包
# ============================================================

def frc_connect() -> bytes:
    return _dump({"Communication": "FRC_Connect"})


def frc_disconnect() -> bytes:
    return _dump({"Communication": "FRC_Disconnect"})


# ============================================================
#  Command 包
# ============================================================

def frc_initialize(
    group_mask: int = 1,
    application: Optional[str] = None,
    equipment: Optional[int] = None,
) -> bytes:
    d: dict = {"Command": "FRC_Initialize", "GroupMask": group_mask}
    if application is not None:
        d["Application"] = application
    if equipment is not None:
        d["Equipment"] = equipment
    return _dump(d)


def frc_abort() -> bytes:
    return _dump({"Command": "FRC_Abort"})


def frc_pause() -> bytes:
    return _dump({"Command": "FRC_Pause"})


def frc_continue() -> bytes:
    return _dump({"Command": "FRC_Continue"})


def frc_reset() -> bytes:
    return _dump({"Command": "FRC_Reset"})


def frc_get_status(group: Optional[int] = None) -> bytes:
    d: dict = {"Command": "FRC_GetStatus"}
    if group is not None:
        d["Group"] = group
    return _dump(d)


def frc_set_override(value: int) -> bytes:
    """
    value: 1–100
    """
    return _dump({"Command": "FRC_SetOverRide", "Value": value})


def frc_set_uframe_utool(
    uframe_number: int, utool_number: int, group: Optional[int] = None
) -> bytes:
    d: dict = {
        "Command": "FRC_SetUFrameUTool",
        "UFrameNumber": uframe_number,
        "UToolNumber": utool_number,
    }
    if group is not None:
        d["Group"] = group
    return _dump(d)


def frc_read_uframe_data(frame_number: int, group: Optional[int] = None) -> bytes:
    d: dict = {"Command": "FRC_ReadUFrameData", "FrameNumber": frame_number}
    if group is not None:
        d["Group"] = group
    return _dump(d)


def frc_read_utool_data(tool_number: int, group: Optional[int] = None) -> bytes:
    d: dict = {"Command": "FRC_ReadUToolData", "ToolNumber": tool_number}
    if group is not None:
        d["Group"] = group
    return _dump(d)


def frc_read_cartesian_position(group: Optional[int] = None) -> bytes:
    d: dict = {"Command": "FRC_ReadCartesianPosition"}
    if group is not None:
        d["Group"] = group
    return _dump(d)


def frc_read_joint_angles(group: Optional[int] = None) -> bytes:
    d: dict = {"Command": "FRC_ReadJointAngles"}
    if group is not None:
        d["Group"] = group
    return _dump(d)


def frc_read_tcp_speed() -> bytes:
    return _dump({"Command": "FRC_ReadTCPSpeed"})


def frc_read_error(count: int = 1) -> bytes:
    return _dump({"Command": "FRC_ReadError", "Count": count})


def frc_read_din(port_number: int) -> bytes:
    return _dump({"Command": "FRC_ReadDIN", "PortNumber": port_number})


def frc_write_dout(port_number: int, value: str) -> bytes:
    """value: "ON" or "OFF" """
    return _dump({
        "Command": "FRC_WriteDOUT",
        "PortNumber": port_number,
        "PortValue": value,
    })


def frc_get_uframe_utool(group: Optional[int] = None) -> bytes:
    d: dict = {"Command": "FRC_GetUFrameUTool"}
    if group is not None:
        d["Group"] = group
    return _dump(d)


# ============================================================
#  ASCII Instruction 包 (ASCII 模式, $rmi_cfg.$asbn_enb = TRUE)
# ============================================================

def _make_config(
    utool: int = 1,
    uframe: int = 1,
    front: int = 1,
    up: int = 1,
    left: int = 1,
    flip: int = 0,
    turn4: int = 0,
    turn5: int = 0,
    turn6: int = 0,
) -> dict:
    return {
        "UToolNumber": utool,
        "UFrameNumber": uframe,
        "Front": front,
        "Up": up,
        "Left": left,
        "Flip": flip,
        "Turn4": turn4,
        "Turn5": turn5,
        "Turn6": turn6,
    }


def _make_position(
    x: float, y: float, z: float,
    w: float, p: float, r: float,
    ext1: float = 0.0, ext2: float = 0.0, ext3: float = 0.0,
) -> dict:
    return {
        "X": x, "Y": y, "Z": z,
        "W": w, "P": p, "R": r,
        "Ext1": ext1, "Ext2": ext2, "Ext3": ext3,
    }


def _fmt_speed(speed: int, speed_type: str) -> str:
    """将速度参数格式化为 LS 文件 /MN 段合法字符串。

    FANUC LS 文件标准格式 (无空格):
      mmSec  → "200mm/sec"   (L 运动线速度)
      InchMin → "200inch/min"
      Time   → "5.0sec"      (持续时间)
      %      → "50%"         (J 运动关节速度百分比)
      mSec   → "500msec"
    """
    mapping = {
        "mmSec": f"{speed}mm/sec",
        "%": f"{speed}%",
        "Time": f"{speed / 10:.1f}sec",
        "mSec": f"{speed}msec",
    }
    if speed_type in mapping:
        return mapping[speed_type]
    return f"{speed}{speed_type}"


def ascii_instruction_no_position(
    sequence_id: int,
    ascii_string: str,
) -> bytes:
    """非运动 ASCII 指令（Option 1: 无位置数据）。

    例: Weld Start, Weld End, PAYLOAD, WAIT, UFRAME_NUM=, UTOOL_NUM= 等
    """
    return _dump({
        "ASCII": ascii_string,
        "SequenceID": sequence_id,
    })


def ascii_motion_linear(
    sequence_id: int,
    x: float, y: float, z: float,
    w: float, p: float, r: float,
    speed: int,
    term_type: str,       # "FINE" or "CNT"
    term_value: int = 0,  # 1-100 for CNT, 0 for FINE
    speed_type: str = "mmSec",
    utool: int = 1,
    uframe: int = 1,
    front: int = 1,
    up: int = 1,
    left: int = 1,
    flip: int = 0,
    turn4: int = 0,
    turn5: int = 0,
    turn6: int = 0,
    acc: Optional[int] = None,
    offset_pr_number: Optional[int] = None,
    wrist_joint: bool = False,
    mrot: bool = False,
    no_blend: bool = False,
    ext1: float = 0.0,
    ext2: float = 0.0,
    ext3: float = 0.0,
) -> bytes:
    """线性运动 ASCII 指令（Option 2: 笛卡尔位置数据）。"""
    term_str = f"{term_type}{term_value}" if term_type == "CNT" else "FINE"
    ascii_str = f"L P[1] {_fmt_speed(speed, speed_type)} {term_str} ;"

    d: dict = {
        "ASCII": ascii_str,
        "SequenceID": sequence_id,
        "Configuration": _make_config(utool, uframe, front, up, left, flip, turn4, turn5, turn6),
        "Position": _make_position(x, y, z, w, p, r, ext1, ext2, ext3),
    }
    if acc is not None:
        d["ACC"] = acc
    if offset_pr_number is not None:
        d["OffsetPRNumber"] = offset_pr_number
    if wrist_joint:
        d["WristJoint"] = "ON"
    if mrot:
        d["MROT"] = "ON"
    if no_blend:
        d["NoBlend"] = "ON"
    return _dump(d)


def ascii_motion_joint(
    sequence_id: int,
    x: float, y: float, z: float,
    w: float, p: float, r: float,
    speed: int,
    term_type: str,       # "FINE" or "CNT"
    term_value: int = 0,
    speed_type: str = "%",
    utool: int = 1,
    uframe: int = 1,
    front: int = 1,
    up: int = 1,
    left: int = 1,
    flip: int = 0,
    turn4: int = 0,
    turn5: int = 0,
    turn6: int = 0,
    acc: Optional[int] = None,
    offset_pr_number: Optional[int] = None,
    no_blend: bool = False,
) -> bytes:
    """关节运动 ASCII 指令（Option 2: 笛卡尔位置数据，关节运动类型）。

    speed_type 仅支持 "%", "Time", "mSec"。
    """
    term_str = f"{term_type}{term_value}" if term_type == "CNT" else "FINE"
    ascii_str = f"J P[1] {_fmt_speed(speed, speed_type)} {term_str} ;"

    d: dict = {
        "ASCII": ascii_str,
        "SequenceID": sequence_id,
        "Configuration": _make_config(utool, uframe, front, up, left, flip, turn4, turn5, turn6),
        "Position": _make_position(x, y, z, w, p, r),
    }
    if acc is not None:
        d["ACC"] = acc
    if offset_pr_number is not None:
        d["OffsetPRNumber"] = offset_pr_number
    if no_blend:
        d["NoBlend"] = "ON"
    return _dump(d)


def ascii_motion_joint_jrep(
    sequence_id: int,
    j1: float, j2: float, j3: float,
    j4: float, j5: float, j6: float,
    speed: int,
    term_type: str,
    term_value: int = 0,
    speed_type: str = "%",
    j7: float = 0.0, j8: float = 0.0, j9: float = 0.0,
    acc: Optional[int] = None,
    no_blend: bool = False,
) -> bytes:
    """关节运动 ASCII 指令（Option 4: 关节角度表示）。"""
    term_str = f"{term_type}{term_value}" if term_type == "CNT" else "FINE"
    ascii_str = f"J P[1] {_fmt_speed(speed, speed_type)} {term_str} ;"

    joint_angles: dict = {"J1": j1, "J2": j2, "J3": j3, "J4": j4, "J5": j5, "J6": j6}
    if j7 != 0.0 or j8 != 0.0 or j9 != 0.0:
        joint_angles.update({"J7": j7, "J8": j8, "J9": j9})

    d: dict = {
        "ASCII": ascii_str,
        "SequenceID": sequence_id,
        "JointAngle": joint_angles,
    }
    if acc is not None:
        d["ACC"] = acc
    if no_blend:
        d["NoBlend"] = "ON"
    return _dump(d)


# ---- 便捷方法: 常用 TP 指令 ----

def ascii_weld_start(schedule: int, sequence_id: int) -> bytes:
    return ascii_instruction_no_position(
        sequence_id, f"Weld Start[{schedule},1] ;"
    )


def ascii_weld_end(schedule: int, sequence_id: int) -> bytes:
    return ascii_instruction_no_position(
        sequence_id, f"Weld End[{schedule},1] ;"
    )


def ascii_wait_time(seconds: float, sequence_id: int) -> bytes:
    return ascii_instruction_no_position(
        sequence_id, f"WAIT {seconds:.2f}(sec) ;"
    )


def ascii_set_uframe(num: int, sequence_id: int) -> bytes:
    return ascii_instruction_no_position(
        sequence_id, f"UFRAME_NUM = {num} ;"
    )


def ascii_set_utool(num: int, sequence_id: int) -> bytes:
    return ascii_instruction_no_position(
        sequence_id, f"UTOOL_NUM = {num} ;"
    )


def ascii_set_payload(schedule: int, sequence_id: int) -> bytes:
    return ascii_instruction_no_position(
        sequence_id, f"PAYLOAD[{schedule}] ;"
    )


def ascii_wait_din(port: int, value: str, sequence_id: int) -> bytes:
    """value: "ON" or "OFF" """
    return ascii_instruction_no_position(
        sequence_id, f"WAIT DI[{port}] = {value} ;"
    )


def ascii_call_program(name: str, sequence_id: int) -> bytes:
    return ascii_instruction_no_position(
        sequence_id, f"CALL {name} ;"
    )

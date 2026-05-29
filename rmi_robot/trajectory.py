"""轨迹数据模型与指令序列构建器。"""

from dataclasses import dataclass, field
from . import packets


@dataclass
class CartesianPoint:
    """笛卡尔空间位姿点。"""
    x: float
    y: float
    z: float
    w: float = 0.0
    p: float = 0.0
    r: float = 0.0
    ext1: float = 0.0
    ext2: float = 0.0
    ext3: float = 0.0


@dataclass
class Config:
    """机器人姿态配置 (Front/Up/Left/Flip/Turn)。"""
    utool: int = 1
    uframe: int = 1
    front: int = 1
    up: int = 1
    left: int = 1
    flip: int = 0
    turn4: int = 0
    turn5: int = 0
    turn6: int = 0


@dataclass
class WeldParams:
    """焊接工艺参数。"""
    schedule: int = 1           # 焊接条件编号
    weld_speed: int = 10        # 焊接速度 mm/sec
    approach_speed: int = 500   # 空走近点速度 mm/sec
    retreat_speed: int = 500    # 空走退出速度 mm/sec
    joint_speed: int = 50       # J 运动速度 %
    cn_blend: int = 100         # CNT 融合值 1-100


@dataclass
class WeldSeam:
    """一道焊缝的完整定义。

    approach_point: J 运动逼近的最后目标点
    arc_start_point: 起弧点 (L 直线精确定位到达)
    weld_points: 焊接路径点列表
    arc_end_point: 收弧点 (路径最后一个点)
    retreat_point: 退枪点 (收弧后空走退出)

    注意:
    - arc_start_point 通常等于 weld_points[0] (起弧点即焊接起点)
    - arc_end_point 通常等于 weld_points[-1] (收弧点即焊接终点)
    - retreat_point 用于收弧后安全退枪
    """
    approach_point: CartesianPoint    # J 逼近点
    arc_start_point: CartesianPoint   # 起弧位置
    weld_points: list[CartesianPoint] # 焊接路径
    retreat_point: CartesianPoint     # 退枪点
    config: Config = field(default_factory=Config)
    params: WeldParams = field(default_factory=WeldParams)


class TrajectoryBuilder:
    """将 WeldSeam 数据转换为 RMI ASCII 指令序列。

    生成的指令序列:
      J (关节) → L (精定位) → Weld Start → L CNT ×N → L FINE → Weld End → L (退枪)

    用法:
        builder = TrajectoryBuilder(start_sequence_id=1)
        seam = WeldSeam(...)
        instructions = builder.build(seam)
        # instructions 是 list[bytes], 可直接传给 RmiSession.execute_trajectory()
    """

    def __init__(self, start_sequence_id: int = 1) -> None:
        self._seq = start_sequence_id

    def build(self, seam: WeldSeam) -> list[bytes]:
        """构建一道焊缝的完整指令序列。"""
        result: list[bytes] = []
        cfg = seam.config
        wp = seam.params
        sid = self._seq  # 用本地计数器, 调用方也可以自行管理

        # 阶段 1: 空走近点 — J 关节运动快速逼近
        pt = seam.approach_point
        result.append(packets.ascii_motion_joint(
            sequence_id=sid, x=pt.x, y=pt.y, z=pt.z, w=pt.w, p=pt.p, r=pt.r,
            speed=wp.joint_speed, term_type="FINE",
            utool=cfg.utool, uframe=cfg.uframe,
            front=cfg.front, up=cfg.up, left=cfg.left, flip=cfg.flip,
            turn4=cfg.turn4, turn5=cfg.turn5, turn6=cfg.turn6,
        ))
        sid += 1

        # 阶段 2: 空走精定位 — L 线性运动精确到达起弧点
        pt = seam.arc_start_point
        result.append(packets.ascii_motion_linear(
            sequence_id=sid, x=pt.x, y=pt.y, z=pt.z, w=pt.w, p=pt.p, r=pt.r,
            speed=wp.approach_speed, term_type="FINE",
            utool=cfg.utool, uframe=cfg.uframe,
            front=cfg.front, up=cfg.up, left=cfg.left, flip=cfg.flip,
            turn4=cfg.turn4, turn5=cfg.turn5, turn6=cfg.turn6,
        ))
        sid += 1

        # 阶段 3: 起弧
        result.append(packets.ascii_weld_start(wp.schedule, sid))
        sid += 1

        # 阶段 4: 焊接路径 — L CNT100 连续路径
        for i, pt in enumerate(seam.weld_points):
            is_last = (i == len(seam.weld_points) - 1)
            term = "FINE" if is_last else "CNT"
            term_val = 0 if is_last else wp.cn_blend
            result.append(packets.ascii_motion_linear(
                sequence_id=sid, x=pt.x, y=pt.y, z=pt.z, w=pt.w, p=pt.p, r=pt.r,
                speed=wp.weld_speed, term_type=term, term_value=term_val,
                utool=cfg.utool, uframe=cfg.uframe,
                front=cfg.front, up=cfg.up, left=cfg.left, flip=cfg.flip,
                turn4=cfg.turn4, turn5=cfg.turn5, turn6=cfg.turn6,
            ))
            sid += 1

        # 阶段 5: 收弧
        result.append(packets.ascii_weld_end(wp.schedule, sid))
        sid += 1

        # 阶段 6: 空走退出 — L 线性退枪
        pt = seam.retreat_point
        result.append(packets.ascii_motion_linear(
            sequence_id=sid, x=pt.x, y=pt.y, z=pt.z, w=pt.w, p=pt.p, r=pt.r,
            speed=wp.retreat_speed, term_type="FINE",
            utool=cfg.utool, uframe=cfg.uframe,
            front=cfg.front, up=cfg.up, left=cfg.left, flip=cfg.flip,
            turn4=cfg.turn4, turn5=cfg.turn5, turn6=cfg.turn6,
        ))
        sid += 1

        # 阶段 7: 占位 — 防止 Weld End 和退枪成为 RMI_MOVE 最后一行
        # RMI 中当指令是 TP 程序的最后一行时, 返回包会延迟到新指令到达后才发送
        # (手册 2.4.6 FRC_Call 行为)。加一条 WAIT 0.01s 确保前面所有指令都能正常返回。
        result.append(packets.ascii_wait_time(0.01, sid))

        self._seq = sid
        return result

    def reset_sequence(self, start: int = 1) -> None:
        """重置 SequenceID 计数器。每次 FRC_Initialize 后需重置。"""
        self._seq = start

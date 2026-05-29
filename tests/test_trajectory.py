"""tests/test_trajectory.py — 轨迹构建器单元测试。"""
import json
import pytest
from rmi_robot.trajectory import (
    CartesianPoint, Config, WeldParams, WeldSeam, TrajectoryBuilder,
)


class TestCartesianPoint:
    def test_defaults(self):
        p = CartesianPoint(x=100, y=200, z=300)
        assert p.x == 100
        assert p.y == 200
        assert p.z == 300
        assert p.w == 0.0
        assert p.p == 0.0
        assert p.r == 0.0
        assert p.ext1 == 0.0

    def test_full(self):
        p = CartesianPoint(x=1, y=2, z=3, w=4, p=5, r=6, ext1=7, ext2=8, ext3=9)
        assert p.ext3 == 9


class TestConfig:
    def test_defaults(self):
        cfg = Config()
        assert cfg.utool == 1
        assert cfg.uframe == 1
        assert cfg.flip == 0


class TestWeldParams:
    def test_defaults(self):
        wp = WeldParams()
        assert wp.schedule == 1
        assert wp.weld_speed == 10
        assert wp.cn_blend == 100


class TestTrajectoryBuilder:
    def test_build_empty_weld_points(self, default_config, weld_params):
        """只有起弧点和退枪点，无焊接路径。"""
        seam = WeldSeam(
            approach_point=CartesianPoint(x=400, y=0, z=350, w=180, p=0, r=0),
            arc_start_point=CartesianPoint(x=500, y=0, z=300, w=180, p=0, r=0),
            weld_points=[],
            retreat_point=CartesianPoint(x=510, y=0, z=400, w=180, p=0, r=0),
            config=default_config,
            params=weld_params,
        )
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(seam)

        # 应有: J + L + Weld Start + Weld End + L(retreat) + WAIT = 6 条
        assert len(instructions) == 6

        pkt0 = json.loads(instructions[0])
        assert "J P[1]" in pkt0["ASCII"]
        assert pkt0["SequenceID"] == 1

        pkt1 = json.loads(instructions[1])
        assert "L P[1]" in pkt1["ASCII"]
        assert "FINE" in pkt1["ASCII"]
        assert pkt1["SequenceID"] == 2

        pkt2 = json.loads(instructions[2])
        assert "Weld Start" in pkt2["ASCII"]
        assert pkt2["SequenceID"] == 3

        pkt3 = json.loads(instructions[3])
        assert "Weld End" in pkt3["ASCII"]
        assert pkt3["SequenceID"] == 4

        pkt4 = json.loads(instructions[4])
        assert "L P[1]" in pkt4["ASCII"]
        assert pkt4["SequenceID"] == 5

    def test_build_with_weld_points(self, demo_seam):
        """5 个焊接路径点。"""
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(demo_seam)

        # J(1) + L(1) + Weld Start(1) + 5 path(5) + Weld End(1) + L retreat(1) + WAIT(1) = 11
        assert len(instructions) == 11

    def test_weld_path_last_is_fine(self, demo_seam):
        """焊接路径最后一个点是 FINE, 前面的全部是 CNT。"""
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(demo_seam)

        # 焊接路径从 index 3 开始 (跳过 J, L approach, Weld Start)
        # weld_points 有 5 个, 所以 index 3-7 是焊接路径
        n_weld = len(demo_seam.weld_points)  # 5
        path_start = 3  # 第 4 条指令 = index 3

        for i in range(path_start, path_start + n_weld - 1):
            pkt = json.loads(instructions[i])
            assert "CNT100" in pkt["ASCII"], f"路径点 {i - path_start} 应为 CNT100, 实际: {pkt['ASCII']}"

        # 最后一个焊接点
        pkt_last = json.loads(instructions[path_start + n_weld - 1])
        assert "FINE" in pkt_last["ASCII"] and "CNT" not in pkt_last["ASCII"], \
            f"最后一个路径点应为 FINE, 实际: {pkt_last['ASCII']}"

    def test_sequence_id_increments(self, demo_seam):
        """SequenceID 是否严格递增。"""
        builder = TrajectoryBuilder(start_sequence_id=10)
        instructions = builder.build(demo_seam)
        ids = [json.loads(inst)["SequenceID"] for inst in instructions]
        expected = list(range(10, 10 + len(instructions)))
        assert ids == expected

    def test_reset_sequence(self):
        """reset_sequence 是否正确重置计数器。"""
        builder = TrajectoryBuilder(start_sequence_id=100)
        builder.reset_sequence(1)
        assert builder._seq == 1

    def test_all_instructions_end_with_crlf(self, demo_seam):
        """每条生成的指令必须以 \\r\\n 结尾。"""
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(demo_seam)
        for i, inst in enumerate(instructions):
            assert inst.endswith(b"\r\n"), f"指令 [{i}] 缺少 \\r\\n: {inst[:80]!r}"

    def test_approach_speed_in_ascii(self, demo_seam):
        """空走近点速度反映在生成的 ASCII 中。"""
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(demo_seam)

        # 第一条是 J 运动 (关节)
        pkt0 = json.loads(instructions[0])
        assert f"{demo_seam.params.joint_speed}%" in pkt0["ASCII"]

        # 第二条是 L 精定位到起弧点
        pkt1 = json.loads(instructions[1])
        assert f"{demo_seam.params.approach_speed}mm/sec" in pkt1["ASCII"]

    def test_weld_speed_in_ascii(self, demo_seam):
        """焊接速度反映在焊接路径点的 ASCII 中。"""
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(demo_seam)
        # 第一个焊接路径点 = index 3
        pkt = json.loads(instructions[3])
        assert f"{demo_seam.params.weld_speed}mm/sec" in pkt["ASCII"]

    def test_position_data_in_points(self, demo_seam):
        """每个运动指令包含正确的坐标数据。"""
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(demo_seam)
        # 检查第一个焊接点 (index 3)
        pkt = json.loads(instructions[3])
        first_pt = demo_seam.weld_points[0]
        assert pkt["Position"]["X"] == first_pt.x
        assert pkt["Position"]["Y"] == first_pt.y
        assert pkt["Position"]["Z"] == first_pt.z

    def test_configuration_present_in_all_motions(self, demo_seam):
        """每条运动指令都包含 Configuration 字段。"""
        builder = TrajectoryBuilder(start_sequence_id=1)
        instructions = builder.build(demo_seam)
        # Instructions: [0] J, [1] L, [2] Weld Start(no config), [3-7] weld, [8] Weld End(no config), [9] L
        motion_indices = [0, 1] + list(range(3, 3 + len(demo_seam.weld_points))) + [9]
        for idx in motion_indices:
            pkt = json.loads(instructions[idx])
            assert "Configuration" in pkt, f"指令 [{idx}] 缺少 Configuration"

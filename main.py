"""遥操作弧焊机器人 — 上位机主入口示例。

演示: 通过 RMI ASCII 模式控制 FANUC 机器人执行弧焊作业。

使用前:
  1. 控制器加载 R912 (Remote Motion Interface) + Arc Tool
  2. 设置 $rmi_cfg.$asbn_enb = TRUE, 重启控制器
  3. 控制器处于 AUTO 模式, 示教器禁用
  4. 确保 RMI_MOVE 程序未被选中
  5. 修改下方 ROBOT_HOST 为实际 IP
"""

import asyncio
import logging
import sys

from rmi_robot import (
    RmiSession,
    CartesianPoint,
    Config,
    WeldParams,
    WeldSeam,
    TrajectoryBuilder,
    RmiConnectionError,
)

ROBOT_HOST = "127.0.0.1"  # ← 修改为 FANUC 控制器 IP


def build_demo_seam() -> WeldSeam:
    """构建演示焊缝 (直线, 10 个焊接路径点)。"""
    config = Config(utool=1, uframe=1)
    params = WeldParams(
        schedule=1,
        weld_speed=5,       # 10 mm/sec
        approach_speed=15,  # 500 mm/sec 空走
        retreat_speed=15,
        joint_speed=20,      # 50% J 运动速度
        cn_blend=100,
    )

    # 起弧点
    arc_start = CartesianPoint(x=500.0, y=0.0, z=300.0, w=180.0, p=0.0, r=0.0)

    # 焊接路径 (10mm/s, 点间距 1mm, 总长 9mm 的直线焊缝 — 演示用)
    weld_points = []
    for i in range(10):
        weld_points.append(
            CartesianPoint(x=500.0 + i, y=0.0, z=300.0, w=180.0, p=0.0, r=0.0)
        )

    # 退枪到安全高度
    retreat = CartesianPoint(x=510.0, y=0.0, z=400.0, w=180.0, p=0.0, r=0.0)

    return WeldSeam(
        approach_point=CartesianPoint(x=400.0, y=0.0, z=350.0, w=180.0, p=0.0, r=0.0),
        arc_start_point=arc_start,
        weld_points=weld_points,
        retreat_point=retreat,
        config=config,
        params=params,
    )


async def main() -> None:
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    # ---- 构建轨迹 ----
    seam = build_demo_seam()
    builder = TrajectoryBuilder(start_sequence_id=1)
    instructions = builder.build(seam)
    print(f"生成 {len(instructions)} 条 RMI 指令")

    # ---- 创建会话 ----
    session = RmiSession()

    # 注册回调
    async def on_fault(resp: dict) -> None:
        print(f"!! 控制器故障: {resp}")

    def on_progress(returned: int, total: int) -> None:
        print(f"进度: {returned}/{total} ({100 * returned // total}%)")

    session.on_fault(on_fault)
    session.on_progress(on_progress)

    try:
        # ---- 连接 ----
        print(f"连接 {ROBOT_HOST} ...")
        await session.connect(ROBOT_HOST)

        # ---- 检查控制器状态 ----
        status = await session.get_status()
        print(f"控制器状态: servo_ready={status.servo_ready}, "
              f"tp_enabled={status.tp_enabled}, rmi_running={status.rmi_running}")

        if status.tp_enabled:
            print("错误: 示教器已启用, 请禁用到 AUTO 模式")
            return

        if not status.servo_ready:
            print("错误: 伺服未就绪, 请检查控制器")
            return

        # ---- 初始化 RMI ----
        print("初始化 RMI ...")
        await session.initialize(application="Arc", equipment=1)

        # ---- 执行轨迹 ----
        print("发送轨迹指令 ...")
        success = await session.execute_trajectory(instructions)

        if success:
            print("焊缝执行完成!")
        else:
            print("焊缝执行有错误, 检查日志")

        # ---- 终止 RMI_MOVE ----
        await session.abort()

        # ---- 下一道焊缝 (演示) ----
        # builder.reset_sequence(1)
        # instructions2 = builder.build(seam2)
        # await session.initialize()
        # await session.execute_trajectory(instructions2)
        # await session.abort()

    except RmiConnectionError as e:
        print(f"连接错误: {e} (ErrorID={e.error_id})")
    except Exception as e:
        print(f"未预期错误: {e}")
    finally:
        await session.disconnect()
        print("会话已关闭")


if __name__ == "__main__":
    asyncio.run(main())

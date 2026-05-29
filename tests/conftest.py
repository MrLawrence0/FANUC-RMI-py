"""测试公共 fixtures。"""
import pytest
from rmi_robot.trajectory import CartesianPoint, Config, WeldParams, WeldSeam


@pytest.fixture
def default_config() -> Config:
    return Config(utool=1, uframe=1)


@pytest.fixture
def weld_params() -> WeldParams:
    return WeldParams(
        schedule=1,
        weld_speed=10,
        approach_speed=500,
        retreat_speed=500,
        joint_speed=50,
        cn_blend=100,
    )


@pytest.fixture
def approach_point() -> CartesianPoint:
    return CartesianPoint(x=400.0, y=0.0, z=350.0, w=180.0, p=0.0, r=0.0)


@pytest.fixture
def arc_start_point() -> CartesianPoint:
    return CartesianPoint(x=500.0, y=0.0, z=300.0, w=180.0, p=0.0, r=0.0)


@pytest.fixture
def weld_points() -> list[CartesianPoint]:
    return [
        CartesianPoint(x=500.0 + i, y=0.0, z=300.0, w=180.0, p=0.0, r=0.0)
        for i in range(5)
    ]


@pytest.fixture
def retreat_point() -> CartesianPoint:
    return CartesianPoint(x=510.0, y=0.0, z=400.0, w=180.0, p=0.0, r=0.0)


@pytest.fixture
def demo_seam(
    approach_point, arc_start_point, weld_points, retreat_point,
    default_config, weld_params,
) -> WeldSeam:
    return WeldSeam(
        approach_point=approach_point,
        arc_start_point=arc_start_point,
        weld_points=weld_points,
        retreat_point=retreat_point,
        config=default_config,
        params=weld_params,
    )

"""rmi_robot — FANUC RMI 遥操作弧焊机器人上位机 SDK。"""

from .client import RmiClient, RmiConnectionError, RmiTimeoutError, RmiMotionError
from .session import RmiSession, RobotStatus
from .trajectory import (
    CartesianPoint,
    Config,
    WeldParams,
    WeldSeam,
    TrajectoryBuilder,
)
from .errors import RMI_ERRORS, get_error_info, get_error_name
from . import packets

__all__ = [
    "RmiClient",
    "RmiSession",
    "RmiConnectionError",
    "RmiTimeoutError",
    "RmiMotionError",
    "RobotStatus",
    "CartesianPoint",
    "Config",
    "WeldParams",
    "WeldSeam",
    "TrajectoryBuilder",
    "RMI_ERRORS",
    "get_error_info",
    "get_error_name",
    "packets",
]

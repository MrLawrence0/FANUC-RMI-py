# 遥操作弧焊机器人 — RMI 上位机设计决策总结

## 1. 系统定位
- **场景**: 工业远程操控（局域网，延迟 <10ms）
- **应用**: 弧焊（Arc Welding）
- **控制器**: FANUC R-30iB Plus，加载 RMI (R912) + Arc Tool
- **上位机语言**: Python（asyncio）

## 2. 通信协议
- **接口**: FANUC Remote Motion Interface (RMI) via TCP/IP
- **Packet 格式**: ASCII String 模式（`$rmi_cfg.$asbn_enb = TRUE`）
- **指令类型**: 全部 ASCII 内联，焊接指令（Weld Start/End）和运动指令统一用 `{"ASCII": "...", "SequenceID": N, ...}` 发送
- **终止符**: 每条 `\r\n`
- **连接端口**: 初始 16001 → 获取动态端口 → 切换

## 3. 坐标与控制
- **坐标空间**: 笛卡尔空间（XYZ + WPR），FANUC 处理逆运动学
- **位置传递**: ASCII String 内联坐标（Option 2），不经 Position Register
- **Configuration**: 固定值（先跑通）
- **坐标系**: User Frame / User Tool 由示教器标定，上位机读取（FRC_ReadUFrameData / FRC_ReadUToolData）

## 4. 运动控制策略
- **空走近点**: J (关节运动)，最后一段用 L (线性运动) 精确定位到起弧点
- **J 运动速度**: 百分比 (%)，不支持 mm/sec
- **终止类型**: 空走/起弧/收弧 = FINE，焊接路径 = CNT100
- **NoBlend**: 作为兜底手段，暂无需求不启用
- **速度管理**: 纯指令级（每条指令自带速度），不使用 FRC_SetOverRide
- **焊接速度**: 从上位机工艺参数设置界面获取

## 5. 缓冲与发送
- **缓冲水位**: 维持 5~6 条未执行指令
- **预填**: 初始化后快速发 ≤8 条（每条间隔 ≥2ms）
- **维持循环**: 收到 FRC_AsbnReady + 返回包 → 发下一条
- **环形缓冲**: RMI_MOVE 200 条指令，旧指令执行完自动覆盖，上万点焊缝无需分段

## 6. 轨迹生成模式
- **离线生成 → 完整发送**: 先算完整轨迹，再按水位节奏发送

## 7. 生命周期
- **在线模式**: 长在线（Connect 一次，每道焊缝 Abort → re-Initialize）
- **心跳**: 暂不实现，60 分钟空闲超时对其场景不构成威胁

## 8. 错误处理
- **HOLD 状态**: 自动 FRC_Reset + Continue + 日志
- **不可恢复错**: 先尝试 Reset 一次，失败再 Abort + 通知操作员
- **焊接中出错**: Abort + 安全退枪
- **SystemFault**: 上位机自动分类处理
- **断线**: 重新 Connect + Initialize + 从头开始发送

## 9. I/O 策略
- **焊接相关 I/O**: 依赖 Arc Tool 在 Weld Start/End 中自动处理（保护气、送丝、起弧/收弧）
- **额外外围**: 用 FRC_WriteDOUT / FRC_WaitDIN

## 10. 机器人组
- **当前**: 单机器人（GroupMask = 1）
- **预留**: 架构支持双组扩展（变位机/外部轴）

## 11. SequenceID
- **严格递增**（`$RMI_CFG.$chk_seqID = TRUE`），从 1 开始
- **上位机职责**: 维护递增计数器，匹配返回包追踪执行进度

## 12. TCP 实现要点
- **接收**: asyncio `readuntil(b'\r\n')` 处理粘包/拆包
- **发送**: 每条指令间隔 ≥2ms
- **接收缓冲**: 维护剩余未完整行，支持 FRC_AsbnReady 和返回包合并到一个 TCP 帧的情况

## 13. 单道焊缝指令序列（示例）
```
阶段0: FRC_Connect (port 16001)
阶段1: FRC_GetStatus (检查控制器状态)
阶段2: FRC_Initialize (Application: "Arc", Equipment: 1, GroupMask: 1)
阶段3: J P[1] 50% FINE           → 空走近点（关节运动，起弧点前最后一段J逼近）
        L P[2] 200mm/sec FINE      → 空走精定位（直线运动到起弧点，起弧点由操作员在软件中选定）
        Weld Start[1,1] ;          → 起弧（无预通气延时，Arc Tool 内部处理）
        L P[3] 10mm/sec CNT100     → 焊接路径点1（起点为起弧点位置，无需额外L运动）
        L P[4] 10mm/sec CNT100     → 焊接路径点2
        ...                        → 焊接路径点N
        L P[N] 10mm/sec CNT100     → 焊接路径点
        Weld End[1,1] ;            → 收弧
        L P[N+1] 200mm/sec FINE    → 空走退出
阶段4: FRC_Abort
阶段5: (下一道焊缝回到阶段2)
```

---

## 状态机（待实现）
```
IDLE → TCP_Connect(16001) → RECV_DYNAMIC_PORT
      → DISCONNECT_16001 → CONNECT_DYNAMIC_PORT
      → FRC_GetStatus → FRC_Initialize
      → FILL_BUFFER(≤8) → MAINTAIN_WATERMARK
      → ALL_SENT → WAIT_ALL_RETURN → FRC_Abort
      → (下一道) → FRC_GetStatus → ...
```

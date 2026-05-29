# Handoff: 遥操作弧焊机器人上位机

## 会话摘要

基于 FANUC B-84184EN/02 Remote Motion Interface 手册，开发了一套完整的弧焊机器人上位机系统（Python + tkinter + asyncio）。包含 RMI 通信 SDK、图形界面、单元测试。

## 参考文档

- `F:\AI项目\遥操作机器人\DESIGN_SUMMARY.md` — 22 项设计决策总结
- `F:\AI项目\遥操作机器人\B-84184EN_02.PDF` — FANUC RMI 手册
- `C:\Users\wangyunhao\.claude\plans\purrfect-herding-canyon.md` — UI 开发计划

## 代码结构

```
F:\AI项目\遥操作机器人\
├── rmi_robot/          # RMI 通信 SDK
│   ├── packets.py      # 数据包构建 (397行) — 所有 RMI 包类型
│   ├── client.py       # TCP 异步客户端 (223行) — asyncio, \r\n 拆包
│   ├── session.py      # 会话管理+状态机 (385行) — 缓冲水位, 错误恢复
│   ├── trajectory.py   # 轨迹模型+指令构建 (158行) — CSV→RMI指令序列
│   └── errors.py       # 错误码→错误信息映射 (56行) — 53个RMIT错误
├── ui/                 # 图形界面 (tkinter)
│   ├── async_bridge.py # asyncio/tkinter 桥接 (75行)
│   ├── widgets.py      # 6个自定义面板 (380行) — Connection/WeldParams/PathFile/Status/Control/Log
│   ├── main_window.py  # 主窗口布局 (90行)
│   └── app.py          # 应用控制器 (340行) — MVC Controller
├── tests/              # 76个单元测试 (pytest)
│   ├── test_packets.py # 42 tests — 包构建、速度格式
│   ├── test_session.py # 18 tests — 会话逻辑、错误处理、缓冲水位
│   └── test_trajectory.py # 16 tests — 轨迹构建、序列ID、终止类型
├── main.py             # 命令行入口 (旧)
├── run_ui.py           # UI 启动入口
└── sample_trajectory.csv # 示例轨迹文件
```

## 关键决策

- **ASCII 模式**: `$rmi_cfg.$asbn_enb = TRUE`（非 JSON 模式），支持 Weld Start/End 等 TP 专有指令
- **坐标空间**: 笛卡尔 XYZ+WPR，Configuration 字段固定值
- **终止类型**: 空走=J(FINE)→L(FINE), 起弧=L(FINE), 焊接=L(CNT100), 最后一个焊点=L(FINE), 收弧=Weld End, 退枪=L(FINE)
- **缓冲管理**: inflight≤8, 预填首8条后维持水位
- **CSV 格式**: 第1列为类型标识 `J/L/WELD/RETREAT`, 第2-7列为 x,y,z,w,p,r
- **速度格式**: FANUC LS 标准（无空格）— `200mm/sec`, `50%`, `2.5sec`
- **错误恢复**: HOLD→自动Reset+Continue, SystemFault→Abort, 不可恢复→通知操作员

## 本会话修复的 Bug

1. **#15 指令返回包丢失** — `_packet_type` 对不含 `"ASCII"` 键的返回包返回 `"unknown"`。修复: 加兜底规则 `"SequenceID" in resp → instruction_return`

2. **轨迹完成后RMI未自动停止** — `_on_weld_done` 成功后没调 `abort()`。修复: 自动 abort 保持连接

3. **急停后无法重连** — `ConnectionPanel.set_connected(None)` 行为与 False 相同。修复: True/False/None 三态分离

4. **Weld End 卡住（13/15）** — RMI_MOVE 最后一行不返回（同 FRC_Call 行为）。修复: 退枪后加 `WAIT 0.01(sec)` 占位

5. **暂停后无法恢复（CNT blending 失效）** — FRC_Pause 中断 CNT 预计算轨迹。修复: `resume()` 先发 FRC_Reset 再发 FRC_Continue

6. **pause/resume 与 execute_trajectory 抢 receive** — 两个协程共用同一 TCP socket。修复: pause/resume 只发不收

7. **状态刷新定时器抢指令返回包** — `FRC_GetStatus` 返回包被 `execute_trajectory` 误消费。修复: 焊接期间跳过状态刷新

8. **缺少 `await`** — session 中 7 处 send() 忘加 await

9. **错误信息不可见** — session logger 未桥接到 UI。修复: `on_log` 回调 + `last_error` 属性

10. **pause/resume 用 `__import__` hack** — 修复: 加 `session.pause()`/`session.resume()` 公开方法

## 当前状态

- 全部 76 个单元测试通过
- UI 可正常启动: `python run_ui.py`
- 已在真实 FANUC 控制器上验证通过（基本焊接流程）

## 建议下一会话使用的 Skill

- **skill-creator** 或 **write-a-skill** — 将此项目封装为可复用的 skill
- **loop** — 如需自动轮询任务
- **verify** — 验证代码修改后功能正常

## 可能的后续工作

1. **双组支持**（变位机/外部轴）— 目前 GroupMask=1
2. **轨迹生成算法** — 目前 CSV 手动编辑，可接入自动轨迹规划
3. **焊接工艺数据库** — 持久化 WeldParams 配置
4. **实时视觉反馈** — 手册说 RMI 不适合实时传感器，但可考虑独立通道
5. **多语言 UI** / 操作员权限管理
6. **日志持久化** — 目前仅 UI 内存日志

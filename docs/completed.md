# erAL 已完成功能与模块

## 当前基线

- 核对日期：2026-12-19。代码基线：`fae884f`（2026-09-11）。
- 项目仍处于 Alpha 阶段，拥有 115 名角色的 JSON 配置。
- 自动化测试：`eral` Conda 环境下全量 466 项通过。
- 口上契约：46 个 action，已有 8 名角色各覆盖 46/46，契约与代码无漂移。
- 本地模型：已验证 `local-strata/qwen4-35b-strata` 非交互式调用和单工具实际读取、编辑文件；临时探针已移除。

## 已有功能

| 模块 | 已实现内容 | 主要位置 |
| --- | --- | --- |
| 客户端 | pywebview 桌面程序、Web 调试服务、前端状态和交互 API、开局设置 | `main.py`、`api.py`、`dev_server.py`、`frontend/` |
| 世界与角色 | 玩家及 NPC 实体、角色 JSON 配置、时间推进、作息、休息、困倦及体力气力恢复与消耗 | `world.py`、`game_engine/models/`、`data/characters/`、`TimeManager.py`、`NpcManager.py` |
| 指令与会话 | 分组指令、条件和结果判定、指令冷却、会话积累、持续指令、主导权、旁人在场判定及会话状态处理 | `game_engine/commands/`、`CommandManager.py`、`TrainManager.py` |
| 数值与关系 | source/palam、好感、信赖、心情、经验、评级、刻印、珠子和已存在的 talent 判定 | `game_engine/data_pipeline/`、`config/` |
| 日常关系 | 会话、亲昵互动、告白、誓约、约会及结束事件、邀请和取消同行、秘书舰选择与跟随 | `game_engine/commands/interact/`、`game_engine/events/`、`frontend/js/ui/` |
| 地图与移动 | 区域和房间数据、地图图结构、出入口、地图界面、步进移动、跨区离开、沿途遇人选择、移动会话恢复 | `data/maps/`、`MapManager.py`、`MovementManager.py`、`frontend/js/ui/map_panel.js` |
| NPC 活动 | 自由活动和放松；按权重抽取、目标地点标签匹配、活动推进及状态重置；同室活动描述、玩家一起放松指令 | `game_engine/models/activity.py`、`game_engine/activities/`、`activity_manager.py`、`NpcManager.py` |
| 事件 | 事件注册、触发、优先级、选择分支、历史记录、约会结束和移动遭遇事件 | `game_engine/events/`、`EventManager.py` |
| 工作与经济 | 工作、一同工作、日终按完成工作量奖励资金及未完成扣减、商品消费 | `WorkManager.py`、`world.py`、`ItemManager.py`、`SkinManager.py` |
| 道具与商业 | 库存、基础道具（皇家红茶、冰可乐、咖啡）、日常商店、皮肤与皮肤商店 | `data/items.json`、`game_engine/items/`、`ItemManager.py`、`SkinManager.py` |
| 啾信 | 已相识角色通讯录、联系方式详情、角色定位及导航 | `JuusManager.py`、`frontend/js/ui/juus.js` |
| 口上 | JSON 数据层、条件 resolver、Python 回退、指令成败分支、action 契约及覆盖检查工具 | `data/dialogue/`、`game_engine/dialogue/`、`config/dialogue_config.py`、`tools/check_dialogue_coverage.py` |
| 存档 | 10 槽位、保存时间、覆盖确认、版本兼容、关键运行时状态恢复 | `SaveManager.py`、`tests/test_save_integrity_v3.py` |
| 体验与调试 | 语义化彩色文本、首次遇人提示、角色移动目的地、崩溃日志与前端异常上报、自动化测试、PyInstaller 打包配置 | `game_engine/utils/`、`game_engine/logging_config.py`、`tests/`、`erAL.spec` |

模块路径中单列的 Manager 文件均位于 `game_engine/managers/`。尚未完成的模块扩展见 `requirements.md`。

## 近期已完成工作

- 2026-09：口上三层结构迁移，标枪、拉菲、Z23、绫波、光辉、企业、赤城、独角兽实现全 action 覆盖，接入成功/失败分支和契约漂移检测。
- 2026-09：放松活动及自由移动概率调整，补充互动指令，完成心情标签和誓约亲密度门槛的测试对齐。
- 2026-12：恢复开发基线，确认 466 项测试通过，清理旧内部文档，确定项目所有者、Codex 和本地模型的协作流程。
- 2026-12：全屏结算支持鼠标点击与 Enter 逐段推进。统一指令、事件、日终、道具等信息的分区数据和渲染入口，保留完整信息及分区内的口上位置，跳过空分区。根据试玩反馈，分区之间仅以分隔线区分，取消小标题。全量 476 项自动化测试通过，展示逻辑已获试玩确认。

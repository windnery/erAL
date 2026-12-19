# erAL 项目开发规范

本文件适用于整个仓库，供 Codex、本地 Qwen 以及其他参与开发的代理使用。项目所有者在当前对话中明确提出的新要求优先。

## 项目定位

- erAL 是个人开发的 ERA 风格港区生活沙盒游戏，目前处于 Alpha 阶段。
- 保持纯开放沙盒设计，玩家自由安排港区生活，优先丰富日常行动、角色行为、口上和场景内容。
- 保留 ERA 的文字指令、完整数值信息、角色头像、独立全屏立绘和字符画地图。当前重点围绕实际试玩问题迭代 UI。
- 游戏内容、UI、口上、立绘、工具和工程维护均属于需求收集范围。

## 分工与开发节奏

- 项目所有者提供需求、确认游戏设计决策并负责试玩验收。
- Codex 担任项目经理，负责需求分析、任务拆分、技术规划、模型调度、代码审查、集成测试和疑难问题。
- 本地 Qwen 承担绝大部分编程工作，充分利用其推理速度与长上下文能力。
- 平时收集需求及 Bug，记录到 `docs/requirements.md`。项目所有者明确启动开发批次后，由 Codex 自主选择和安排任务。独立任务可以并行，存在依赖的任务按顺序实现。
- 待办需求的记录顺序不代表开发优先级。每批启动时先审视完整待办，根据前置依赖、当前项目状态、体验收益和实现成本自主确定范围及顺序。
- 当全部剩余待办暂时不适合开发（例如缺少必要前置条件）时，主动使用 `grill-me` skill 与项目所有者共同探索和补充新需求。
- Codex 自主决定技术架构、重构、依赖与实现方式。涉及游戏规则、存档兼容性或明显体验变化时，与项目所有者讨论决定。需求存在重要歧义时，先核对代码和已有记录，再逐项讨论。
- 需要共同探索后续需求时，使用可用的 `grill-me` skill 逐项梳理需求和验收标准，讨论范围包含项目的完整体验与工程需求。
- Codex 首先安排 Qwen 实现，审查实际成果并指导修正；Qwen 难以完成的部分由 Codex 接手。仍无法解决时，向项目所有者说明具体问题并请求决策或补充信息。

## 本地 Qwen 协作

- 使用已配置隧道的 `pi-harness`，模型为 `local-strata/qwen4-35b-strata`，上下文约 256K。
- 根据前两轮开发表现，优先委托独立功能、数据配置、常规指令、前端修改和可独立验证的模块。跨模块集成与测试由 Codex 提供明确接口和重点审查，复杂状态管理与疑难修复按实际能力分配。
- 每个任务明确目标、修改范围、有关文件、已有接口、行为约束和验收条件。较大任务拆成若干可以独立检查的步骤。并行任务避免修改同一文件或共享运行状态。
- 非交互调用示例（PowerShell，在仓库根目录执行）：

  ```powershell
  pi --model local-strata/qwen4-35b-strata --offline --no-approve --no-context-files --no-skills --no-mcp --tools edit --no-session --thinking off --mode json -p '@game_engine/models/activity.py' '明确的任务目标、范围、现有接口和验收条件；注释使用中文；使用 edit 工具执行修改。'
  ```

- 按任务需要选择 `read`、`write`、`edit` 等工具及上下文文件。使用 `--no-context-files` 时，在任务提示中传达本文件适用规范。
- 检查工具执行事件、工作区文件和 `git diff`，确认模型实际完成了修改。模型的文本完成声明只能作为过程反馈。
- 重点检查虚构 API、错误字段归属、无效测试数据、错误调用参数、越界修改和重复工具调用。发现问题时，补充准确的接口信息、缩小任务范围后重试；考虑进度与复杂度决定是否由 Codex 接手。
- 每个模型任务应有清晰的结束条件。Qwen 已经完成修改但继续重复执行时，结束该次调用并审查成果。Codex 对最终代码及测试结果负责。

## 主要代码入口

| 路径 | 职责 |
| --- | --- |
| `main.py`、`dev_server.py` | pywebview 桌面入口及 Flask Web 调试服务 |
| `api.py`、`world.py` | 前端 API 调用、游戏世界、状态汇总、时间推进与日终结算 |
| `game_engine/commands/` | 指令注册、执行条件和结果，`_context.py` 管理指令结算 |
| `game_engine/models/`、`game_engine/managers/` | 角色和游戏状态、各功能模块的管理器 |
| `game_engine/activities/`、`game_engine/models/schedule.py` | 舰娘活动及固定日程规则 |
| `game_engine/events/` | 事件注册、触发及选择分支 |
| `game_engine/data_pipeline/`、`config/` | 数值处理流程和集中配置 |
| `game_engine/dialogue/`、`data/dialogue/` | 口上解析、数据及回退机制 |
| `data/characters/`、`data/maps/`、`data/time/` | 角色配置、区域图结构和时间配置 |
| `frontend/js/`、`frontend/css/` | 原生 Web 前端逻辑与 ERA 风格样式 |
| `android/` | 安卓原生 WebView 与 Python 桥接、横屏客户端构建；复用共享的 Python、前端及游戏数据 |
| `tests/`、`tools/` | 自动化回归测试、数据检查及开发工具 |

## 代码与模块约定

- 新增及修改的代码注释、文档字符串统一使用中文。沿用已有代码的标识符命名和格式风格，保持代码及 JSON 数据使用 UTF-8。
- 优先复用现有注册机制、Manager、数据结构和通用处理流程，保持修改范围明确、实现简洁、易于验证。
- 指令以 `register_cmd` 注册，复用 `CommandContext` 和已有数值管线处理时间、数值及消息。新增或修改口上 action 时遵守 `config/dialogue_config.py` 的 `ACTION_CONTRACT`。
- 全屏消息通过 `game_engine/models/presentation.py`、API 序列化以及 `frontend/js/ui/presentation.js` 的统一机制展示。组织顺序通常为场景与口上、数值变化、时间和其他结算信息；结果触发的口上放在相应结果处。保留完整数值信息，跳过空分区，分区间使用分隔线，省略分区小标题，支持鼠标点击与 Enter 逐段推进。
- 舰娘活动区分自由活动与日程安排，固定日程优先于自由活动。复用 `ScheduleEntry`、`ActivityManager` 和活动注册机制。角色在途路径属于舰娘对象（`ShipGirl.move_steps`），活动实例负责活动生命周期。兼容的普通会话允许活动持续。
- 日常活动须有明确动机、持续时间和实际效果，持续效果按实际推进时长逐段结算，完成效果在正常结束时结算；排队等衔接行为通过后续活动发挥作用。多人活动使用真实参与者与共享生命周期，处理加入、退出、日程打断和存档恢复。同一闲聊组仅展示一条描述。舰娘当前活动可以提供对应的情境指令。
- 体力、气力恢复信息展示按规则计算的原始恢复量，即使数值已满也展示，实际恢复受最大值限制。日常活动结束文案省略心情增减的具体数值，内部效果正常结算。饥饿具体数值仅用于内部模拟及存档，舰娘状态栏省略饥饿标记；指挥官达到单独或共同用餐的统一饥饿阈值时，状态栏显示 `[可吃饭]`，未达到时省略标记。
- 新增地图区域时同步维护 `data/maps/_regions.json`、区域节点的 `links` 与 `tags`、`data/time/leave_time.json`，通过现有 MapManager 和 MovementManager 完成寻路与移动。活动地点标签使用现有地图标签索引。
- 新增运行时状态时评估 `SaveManager` 的序列化与恢复需求，检查缺省字段和旧存档兼容。需要改变存档兼容策略时先与项目所有者讨论。
- 口上试写重视自然语气、角色辨识度、随机差分与情境响应；优先建立经过试玩的质量样例，再扩大覆盖范围。玩家数值成长节奏、批量执行和重大 UI 变化依据既有需求及试玩反馈决定。

## 开发与验证环境

在 Windows PowerShell 中，优先使用项目已经验证的 Conda 环境 `D:\Miniconda\envs\eral\python.exe`。若环境路径变更，使用实际可用的 eral Python。

```powershell
# 桌面客户端
& 'D:\Miniconda\envs\eral\python.exe' main.py

# Web 调试服务（默认 http://127.0.0.1:5000）
& 'D:\Miniconda\envs\eral\python.exe' dev_server.py

# 全量回归测试；临时目录放在已忽略的 build 目录内
& 'D:\Miniconda\envs\eral\python.exe' -m pytest -q -p no:cacheprovider --basetemp 'build/pytest-run'

# 口上契约及覆盖检查（口上或指令变动时）
& 'D:\Miniconda\envs\eral\python.exe' tools/check_dialogue_coverage.py

# 安卓调试 APK（JDK 17、Gradle 8.9、Android SDK 平台 35；可使用 build/android-tools 中的便携环境）
& .\android\build.ps1
```

- 开发时先运行相关回归测试；收尾时按批次变更范围运行适当的完整回归。新增行为和具体缺陷需要相应验证，测试应经过正常接口，使用项目真实数据。UI 行为在条件允许时通过实际界面检查。
- 首次接触模块时，确认已有行为、调用关系和测试约定。测试失败时定位原因，验证修复；保留现有测试的有效断言。
- 运行测试、调试场景时使用临时状态或专用存档，保护项目所有者的正常游戏存档。`sav/`、`logs/`、`build/`、`dist/` 等本地目录遵循现有 Git 忽略规则。

## 文档、验收与 Git

- `docs/requirements.md` 是待办需求与批次状态的记录。需求保持简短明确，历史未完成内容经核实、去重后纳入待办。
- `docs/completed.md` 是已验收功能与模块的记录。维护两份文档，并随需求与代码纳入 Git。
- 常规技术任务在代码审查及相关测试通过后完成。重要体验项还需项目所有者试玩确认，等待验收期间保留在待办并记录实现状态；确认后转入完成文档。
- Git 操作前查看工作区，尊重用户已有的修改。Codex 可以自主创建分支与本地提交，按批次提交相关代码、数据、测试和文档。远程推送与正式发布由项目所有者决定。
- 批次交付时告知项目所有者已实现的功能、实际测试结果、必要试玩范围及本地提交。涉及自主确定的体验参数或未解决问题时，明确告知以便核验。

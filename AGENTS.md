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
- 项目所有者转达外部玩家反馈时，由 Codex 先核对现有实现，结合项目定位、实际体验收益、实现成本及前置依赖判断其合理性。合理的反馈去重后纳入待办，并注明来自玩家反馈；不合理的反馈向项目所有者说明具体原因，无需纳入待办。反馈包含合理问题但解决方案尚不成熟时，先记录问题，后续讨论具体方案。
- 待办需求的记录顺序不代表开发优先级。每批启动时先审视完整待办，根据前置依赖、当前项目状态、体验收益和实现成本自主确定范围及顺序。
- 当全部剩余待办暂时不适合开发（例如缺少必要前置条件）时，主动使用 `grill-me` skill 与项目所有者共同探索和补充新需求。
- Codex 自主决定技术架构、重构、依赖与实现方式。涉及游戏规则、存档兼容性或明显体验变化时，与项目所有者讨论决定。需求存在重要歧义时，先核对代码和已有记录，再逐项讨论。
- 需要共同探索后续需求时，使用可用的 `grill-me` skill 逐项梳理需求和验收标准，讨论范围包含项目的完整体验与工程需求。
- Codex 首先安排 Qwen 实现，审查实际成果并指导修正；Qwen 难以完成的部分由 Codex 接手。仍无法解决时，向项目所有者说明具体问题并请求决策或补充信息。

## 本地 Qwen 协作

- 使用已配置隧道的 `pi-harness`，模型为 `local-strata/qwen4-35b-strata`，上下文约 256K。
- 根据前两轮开发表现，优先委托独立功能、数据配置、常规指令、前端修改和可独立验证的模块。跨模块集成与测试由 Codex 提供明确接口和重点审查，复杂状态管理与疑难修复按实际能力分配。
- 每个任务明确目标、修改范围、有关文件、已有接口、行为约束和验收条件。较大任务拆成若干可以独立检查的步骤。并行任务避免修改同一文件或共享运行状态。
- 常规开发优先使用 `tools/pi_rpc.py` 调度本地 Qwen。运行任务时使用唯一任务名，独立任务可在不同进程并行启动；以 `status` 查看状态，用 `send` 进行中途纠正或取消。以下为 PowerShell 示例，在仓库根目录执行：

  ```powershell
  & 'D:\Miniconda\envs\eral\python.exe' tools/pi_rpc.py run activity-fix --tools 'read,edit' --prompt '明确任务目标、修改范围、接口和验收条件。注释使用中文。' --keep-open
  # 在另一个终端监控及干预同一会话
  & 'D:\Miniconda\envs\eral\python.exe' tools/pi_rpc.py status activity-fix
  & 'D:\Miniconda\envs\eral\python.exe' tools/pi_rpc.py send activity-fix steer '补充纠正信息'
  & 'D:\Miniconda\envs\eral\python.exe' tools/pi_rpc.py send activity-fix prompt '审查后需要进一步修改的内容'
  & 'D:\Miniconda\envs\eral\python.exe' tools/pi_rpc.py send activity-fix stop
  ```

- 较长任务提示使用 `--prompt-file`，指定相关文件作为上下文时可重复使用 `--context`。任务日志、RPC 命令、确认结果及状态统一记录于 `build/pi-rpc/<任务名>/`。默认每轮任务结算后退出；需要保留上下文进行复审、纠正时使用 `--keep-open`，空闲会话审查完毕后主动 `stop`。运行中用 `steer` 纠正当前任务、`follow_up` 安排后续工作，`abort` 清除队列并取消当前轮次，已经结算的保留会话可以使用 `prompt` 开启下一轮。`completed` 表示 Pi 已完成本轮执行，实际代码仍须审查。
- 需要排查 RPC 或插件兼容性时，仍可使用 Pi 原生非交互模式，例如 `pi --model local-strata/qwen4-35b-strata --offline --no-approve --no-context-files --no-skills --no-mcp --tools 'read,edit' --no-session --thinking off --mode json -p '任务提示'`。
- 按任务需要选择 `read`、`write`、`edit` 等工具及上下文文件。使用 `--no-context-files` 时，在任务提示中传达本文件适用规范。
- 本机当前使用 `@tyanyin/pi-loop-guard` 与 `pi-hashline-readmap` 增强重复调用检测和锚点编辑。PowerShell 中将多个工具名整体引用（如 `--tools 'read,edit'`），编辑现有文件先读取锚点，创建独立新文件时可提供明确上下文并仅开放 `write`。
- 检查工具执行事件、工作区文件和 `git diff`，确认模型实际完成了修改。模型的文本完成声明只能作为过程反馈。
- 重点检查虚构 API、错误字段归属、无效测试数据、错误调用参数、越界修改和重复工具调用。发现问题时，补充准确的接口信息、缩小任务范围后重试；考虑进度与复杂度决定是否由 Codex 接手。
- 每个模型任务应有清晰的结束条件。Qwen 已经完成修改但继续重复执行时，结束该次调用并审查成果。Codex 对最终代码及测试结果负责。
- Codex 在使用 Pi Harness 时持续观察工具调用可靠性、任务效率和可控性，发现有价值的插件、配置或调度方式改进时及时向项目所有者提出，并根据实际使用效果迭代。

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
- 前端交互沿用 ERA 风格。全游戏可点击元素统一使用默认鼠标箭头（`cursor: default`），文字在悬浮时不出现下划线；点击提示优先沿用已有的悬浮颜色变化，保留键盘焦点及禁用状态。
- 优先复用现有注册机制、Manager、数据结构和通用处理流程，保持修改范围明确、实现简洁、易于验证。
- 指令以 `register_cmd` 注册，复用 `CommandContext` 和已有数值管线处理时间、数值及消息。新增或修改口上 action 时遵守 `config/dialogue_config.py` 的 `ACTION_CONTRACT`。
- 指令根据实际行为确定体力和气力的消耗或恢复，允许仅影响其中一项。
- 全屏消息通过 `game_engine/models/presentation.py`、API 序列化以及 `frontend/js/ui/presentation.js` 的统一机制展示。组织顺序通常为场景与口上、数值变化、时间和其他结算信息；结果触发的口上放在相应结果处。保留完整数值信息，跳过空分区，分区间使用分隔线，省略分区小标题，支持鼠标点击与 Enter 逐段推进。
- 舰娘活动区分自由活动与日程安排，固定日程优先于自由活动。复用 `ScheduleEntry`、`ActivityManager` 和活动注册机制。角色在途路径属于舰娘对象（`ShipGirl.move_steps`），活动实例负责活动生命周期。兼容的普通会话允许活动持续。
- 个性化自由活动基础权重统一配置于 `data/activity_preferences.json`，以舰娘真实 ID 和活动注册 ID 索引，经 `get_base_weight` 查询；缺少条目时使用活动默认值。保留时段、状态、地点、冷却及生理需求约束，固定日程优先。角色偏好批量配置前查证人设，配置后检查真实 ID、数值与模拟活动分布。
- 日常活动须有明确动机、持续时间和实际效果，持续效果按实际推进时长逐段结算，完成效果在正常结束时结算；排队等衔接行为通过后续活动发挥作用。多人活动使用真实参与者与共享生命周期，处理加入、退出、日程打断和存档恢复。同一闲聊组仅展示一条描述。舰娘当前活动可以提供对应的情境指令。
- 体力、气力恢复信息展示按规则计算的原始恢复量，即使数值已满也展示，实际恢复受最大值限制。日常活动结束文案省略心情增减的具体数值，内部效果正常结算。饥饿具体数值仅用于内部模拟及存档，舰娘状态栏省略饥饿标记；指挥官达到单独或共同用餐的统一饥饿阈值时，状态栏显示 `[可吃饭]`，未达到时省略标记。
- 含心情效果的日常活动正常完成后，通过 `apply_activity_completion_mood` 统一判定，45%心情+1、45%不变、10%心情-1；多人活动各参与者独立判定，提前中断不发放完成效果。
- 新增地图区域时同步维护 `data/maps/_regions.json`、区域节点的 `links` 与 `tags`、`data/time/leave_time.json`，通过现有 MapManager 和 MovementManager 完成寻路与移动。活动地点标签使用现有地图标签索引。
- 可视化地图沿用等宽字体及统一整数格网：房间四边、交点、门洞使用格坐标，共用墙砖去重，墙体在独立图层逐格绘制；家具及文字可单独定位。墙砖只表示真正的墙体：建筑照常画墙与门洞；露天地点标记 `open`，不画墙和地面，由 `terrain` 地形层铺出草地、水面、铺装等地面，露天地点之间以相邻表示通行关系，建筑以门洞接入相邻的露天地点。可用 `paths` 画示意小径、面板级 `decor` 放成片树林等景物、`labelAt` 挪动地点标记；室内地面为水面的建筑用 `ground` 取地形层作地面。景物不出所属地点、不压住地点标记与出口标记，面板景物不压住建筑；布局用到的每种景物与地形须有对应样式。扩充布局后运行 `node --test tests/visual_map_layout.test.mjs`，并检查实际界面。
- 各区域地图在统一格网和交互的基础上，根据实际用途设计独特的空间布局、低饱和主题配色或设施装饰，保证玩家能辨认不同区域。保持信息清晰、地图与实际通行关系一致。
- 新增运行时状态时评估 `SaveManager` 的序列化与恢复需求，检查缺省字段和旧存档兼容。需要改变存档兼容策略时先与项目所有者讨论。
- 口上试写重视自然语气、角色辨识度、随机差分与情境响应；优先建立经过试玩的质量样例，再扩大覆盖范围。玩家数值成长节奏、批量执行和重大 UI 变化依据既有需求及试玩反馈决定。
- 角色专属口上中实际说出的对白使用说话角色专属色，旁白、动作、心理和环境描写采用正文默认色。使用 `「……」` 标记实际对白，同一行中的对白与叙述分别处理，指令、事件及初次相遇通过 `c_dialogue` 遵循统一着色规则。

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
- 日常开发批次以 Windows 端及共享游戏核心的验证为主。安卓测试 APK 在项目所有者需要集中试玩、发布新测试包或专门开展安卓端开发时构建。
- 首次接触模块时，确认已有行为、调用关系和测试约定。测试失败时定位原因，验证修复；保留现有测试的有效断言。
- 运行测试、调试场景时使用临时状态或专用存档，保护项目所有者的正常游戏存档。`sav/`、`logs/`、`build/`、`dist/` 等本地目录遵循现有 Git 忽略规则。

## 文档、验收与 Git

- `docs/requirements.md` 是待办需求与批次状态的记录。需求保持简短明确，历史未完成内容经核实、去重后纳入待办。
- `docs/completed.md` 是已验收功能与模块的记录。维护两份文档，并随需求与代码纳入 Git。
- 每个开发批次收尾及后续需求梳理时，将已经实现并通过代码审查、相关测试的需求及实现记录从 `docs/requirements.md` 迁入 `docs/completed.md`。重要体验项在完成文档标注待试玩，待办中仅保留独立、简短的验收事项；项目所有者确认后更新完成文档的验收状态，并删除对应验收待办。部分实现的需求仅迁移已完成的部分，未完成范围继续留在待办。
- Git 操作前查看工作区，尊重用户已有的修改。Codex 可以自主创建分支与本地提交，按批次提交相关代码、数据、测试和文档。远程推送与正式发布由项目所有者决定。
- 批次交付时告知项目所有者已实现的功能、实际测试结果、必要试玩范围及本地提交。涉及自主确定的体验参数或未解决问题时，明确告知以便核验。

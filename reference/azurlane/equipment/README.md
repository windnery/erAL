# 装备参考资料

从项目根目录执行 `python tools/wiki_equipment_browser.py`，双击 `build/wiki-equipment/装备资料.html` 即可离线查询。可以按装备、舰种、稀有度和具体舰娘查找。该页只查资料，游戏内武器研发的两步配方另见[科研区说明](../../../docs/port_life.md#四科研区)。

[索引](index.json)共 1214 件，每个型号和 T 档单独建档。普通装备 941 件，通用特殊兵装 24 件，专属特殊兵装 249 件。普通装备和特殊兵装有 61 个数字编号重叠，关联时使用完整的 `key`，例如 [equipment_11000](items/equipment_11000.json) 与 [augment_11000](items/augment_11000.json)。T 档与强化等级分别记录，T1 兵装突破成 T2 后要查另一件档案。

## 来源和边界

- [装备图鉴](https://wiki.biligame.com/blhx/装备图鉴)的可检索条目共 1179 件，含 906 件普通装备与全部 273 件特殊兵装。[装备数据模块](https://wiki.biligame.com/blhx/模块:装备数据)另有 35 个未列入图鉴的档次，标为 `in_catalog=false`，仅作资料留存，不能据此判定可获得。没有单独图鉴条目时回链到模块。
- [特殊兵装图鉴](https://wiki.biligame.com/blhx/特殊兵装图鉴)给出专属舰娘、初始属性、强化值与额外改装值。改装加成单列，没有把它加进固定满强化值。专属只按原角色身份归档。
- [国服参数表固定版本](https://github.com/AzurLaneTools/AzurLaneLuaScripts/tree/3723e0fd72b670d21844351f9adfebbcf05af524/CN/sharecfgdata)用于交叉核对编号、档次、稀有度，并提取装备属性、强化链、武器、弹药与机载挂载。只解析所需的事实字段。没有执行 Lua，也不收录图片、技能原文、语音、射角或散布角。
- 413 件直接攻击武器均有三甲修正。404 件从弹药表核对，另 9 件由各自 Wiki 单页补足并标有 `armor_wiki_revision`。防空和飞机不共用一套对舰倍率。182 件航空装备按首组出击配置分别列出飞机参数和能核对的挂载伤害。内部装填参数没有直接换算成秒数。

## 怎样读取

| 字段 | 含义 |
| --- | --- |
| `id`、`group_id`、`tech` | 具体编号、型号组编号和 T 档。少数同名不同类装备应按具体编号区分。 |
| `category`、`type_id` | 图鉴分类和装备栏使用的类型编号。普通装备的类型编号对应[逐舰装备栏](../ship_slots.json)。 |
| `stats.base`、`stats.max`、`stats.max_level` | 未强化、最高强化时的属性和强化上限。没有增加某项角色属性时，仍可能有独立的武器数据。 |
| `weapon.base`、`weapon.max` | 武器的初始与最高强化数据。舰载机的各组挂载独立显示，未按一轮攻击总计。 |
| `weapon.armor_modifiers` | 依次为对轻甲、中甲、重甲的百分比，100 表示 100%。与武器本身的伤害补正分开。 |
| `wiki_ship_types`、`forbidden_ship_types` | 原图鉴适用舰种和配置明确禁用的舰种。禁用表还保留未收录舰种的数字编号。 |
| `ship_types`、`eligible_ships` | 按本地 915 名舰娘的实际形态和五个普通装备栏核对的可匹配类型和舰娘。特殊兵装另看专属身份或通用舰种。 |
| `retrofit_only_ships` | 只有改造后的某一形态具备相应装备栏的舰娘。具体是否能装仍要检查当前形态、突破阶段、目标槽位和同类互斥规则。 |

按[装备栏位与装备禁用舰种详解](https://wiki.biligame.com/blhx/装备栏位与装备禁用舰种详解)分别考虑「装备栏能放什么」和「这件装备禁止谁使用」。舰种总览对满破与改造形态的普通装备栏取交集和差集。相同舰娘、相同舰种和相同槽位只算一次。单件装备则检查初始、突破、改造及导驱先锋与主力等形态。举例：

- [127mm 单装炮 T3](items/equipment_11140.json)的原始伤害为 4 × 3，满强化为 15 × 3，对三甲分别为 120%、60%、60%。
- [双联装 134mm 高炮 T0](items/equipment_26640.json)的图鉴筛选给出同名驱逐炮的组编号 21500，按其实际分类和 T 档取 26640。两边编号均保留。
- [絮库夫炮](items/equipment_7340.json)只匹配絮库夫。[上游-1](items/equipment_96000.json)只匹配改造后的鞍山、抚顺、长春、太原。

## 维护

游戏当前可装的 594 款舰装另有[逐级强化表](../../../data/research/gear_enhancement.json)。按固定版本的 `equip_data_template` 从当前型号逐步读取资金、部件和下一级编号，再从目标级记录还原属性和武器数据。共 5,038 次升级，保留同一稀有度下的不同上限。用 [BWIKI 装备强化](https://wiki.biligame.com/blhx/装备强化)核对部件种类、阶段和消耗。关卡投放数量、6-4 每日首胜高阶部件及整舰齐射换算属于 [erAL 规则](../../../docs/port_life.md#舰装管理与装备强化)。

本地查询只需运行上面的浏览器生成命令。要更新数据再按下列顺序执行。首次导出时需要联网获取公开汇总表和固定版本的参数文件。已有 BWIKI 缓存默认复用，明确更新时给第一条加 `--refresh`。若新条目和固定版参数发生冲突，先统一来源版本，再更新测试与档案。

```powershell
python tools/wiki_equipment_catalog.py
python tools/wiki_ship_slots.py
python tools/export_wiki_equipment.py
python tools/wiki_equipment_browser.py
python -m pytest -q tests/test_wiki_equipment.py
```

更新游戏内 `ship_gear.json` 后，保留上述工具使用的同版参数缓存，运行 `python tools/build_gear_enhancement.py` 生成逐级表，再运行 `python -m pytest -q tests/test_gear_enhancement_data.py tests/test_gear_upgrades.py` 核对上限、消耗、属性、战斗与存档。玩家运行游戏无需下载参数文件。

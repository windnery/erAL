# 舰装设计图合成费用

本港收录的 594 件舰装中，238 件能查到单件合成所需的图纸和资金。[合成费用表](../../../data/research/blueprint_costs.json)只回答「凑齐同一型号的图纸后，做一件要花多少」。[前六章普通关卡](../../../data/sea/blueprints.json)共列出 100 种设计图，包含 31 种蓝装、61 种紫装和 8 种金装，全部能查到对应费用。其余 138 种保留费用资料，不因此自动加入掉落。

## 本港收录范围

| 成品稀有度 | 每件图纸 | 每件资金 | 本港装备种数 | 成品举例 |
| --- | ---: | ---: | ---: | --- |
| 稀有（蓝） | 5 | 60 | 58 | 五联装533mm鱼雷T1 |
| 精锐（紫） | 10 | 120 | 95 | 五联装533mm鱼雷T2 |
| 超稀有（金） | 15 | 200 | 37 | 五联装533mm鱼雷T3、双联37mm高射炮Mle1936T0 |
| 超稀有（金） | 15 | 500 | 2 | 试作型四联装30mm机炮T0、九六式25mm三连装暴风避盾机炮T0 |
| 超稀有（金） | 25 | 500 | 38 | 五联装533mm鱼雷Mk17T0 |
| 海上传奇（彩） | 50 | 1500 | 8 | 五联装533mm磁性鱼雷T3 |

装备名称末尾的 T 表示该型号的技术等级。即使同为 T0 金装，图纸数量和资金也有三种组合。比如[双联37mm高射炮](https://github.com/AzurLaneTools/AzurLaneLuaScripts/blob/3723e0fd72b670d21844351f9adfebbcf05af524/CN/sharecfg/compose_data_template.lua#L2340-L2346)和[试作型四联装30mm机炮](https://github.com/AzurLaneTools/AzurLaneLuaScripts/blob/3723e0fd72b670d21844351f9adfebbcf05af524/CN/sharecfg/compose_data_template.lua#L2468-L2474)都需要 15 张，前者花 200，后者花 500。合成时按具体成品编号取值，不能按 T 或颜色自动补价。

## 出处和边界

2026-12-26 核对 [AzurLaneTools 整理的国服合成参数表](https://github.com/AzurLaneTools/AzurLaneLuaScripts/blob/3723e0fd72b670d21844351f9adfebbcf05af524/CN/sharecfg/compose_data_template.lua)，与[本项目装备资料导出工具](../../../tools/export_wiki_equipment.py)使用同一个固定版本。这是社区公开资料，未逐件登录国服客户端核价。

从原表 330 条记录中，将 `equip_id` 加上 `equip_` 前缀，与[本港舰装目录](../../../data/research/ship_gear.json)的 `items` 逐项匹配。只保留匹配成品的 `material_num`（每件张数，写入 `count`）和 `gold_num`（每件资金，写入 `money`）。其余 92 条不导入，包括需要 11 张和 1000 资金的治愈系猫爪T0。本港已有的三联装406mm主炮Mk7T0 可沿研发路线取得，原表没有它的专属设计图合成费用。

按 [BWIKI 设计图](https://wiki.biligame.com/blhx/设计图)说明，海域打捞、科研任务、限时活动和兑换都可能提供成品设计图。[装备研发](https://wiki.biligame.com/blhx/装备研发)另有前置装备和材料要求，其中分类研发图纸、实验计划等主要来自[大型作战及相关商店](https://wiki.biligame.com/blhx/资源获取)。这里的成品设计图与研发材料分开核对。关卡的掉落概率、数量及本港的研发材料产量都无法从这张费用表推断。

## 复查和更新

在仓库根目录运行以下命令。第一条从固定版本在线核对，第二条只用本地资料检查合成表和导出工具。

```powershell
python tools/build_blueprint_costs.py --check
python -m pytest -q -p no:cacheprovider --basetemp build/pytest-blueprint-costs tests/test_blueprint_costs.py
```

需要更新时，运行 `python tools/build_blueprint_costs.py` 重建表，再核对装备目录、费用分布和关卡引用。已有同版文件时可加 `--source 文件路径` 离线运行。工具仅读取索引及数值字段，遇到缺行、重复编号或无效费用会在写入前停止。游戏运行时只读取项目内的数据文件。

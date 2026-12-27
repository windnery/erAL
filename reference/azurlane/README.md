# 舰娘资料库

普通海域、战斗等级差、委托和商店刷新资料另见[海域资料与查证范围](sea/README.md)。

本地可双击 `build/wiki-roster/舰娘资料.html` 搜索舰名、别名与编号，按阵营、舰种、稀有度或实装状态筛选。新拉取仓库后，到项目根目录运行下面的命令即可生成，查询全程离线。点「原始 Wiki」才会访问外部站点。

```powershell
python tools/wiki_roster_browser.py
```

[总索引](index.json)列出 915 人，每名舰娘一份 UTF-8 JSON，见 [Z23](ships/Z23.json)、[企业](ships/企业.json)、[山城](ships/山城.json)、[腓特烈大帝](ships/腓特烈大帝.json)。这批是查表用的角色档案，放在游戏资源目录之外，不会生成 NPC、加入建造池或改写存档。未收录立绘、台词、技能原文或剧情。

查询页按实装状态可筛出全部 915 名舰娘、erAL 已实装 149 名（常规 114 名、科研 35 名）或尚未实装 766 名。常规舰娘直接关联 `eral_id`。网页生成时按[科研项目](../../data/research_projects.json)的舰名匹配 `wiki_title` 并核对阵营，另加可检索的 `research_id`。例如海王星的图鉴编号为 `Plan001`，游戏编号为 `research_001`。原资料索引和单人 JSON 保留原字段。装备与舰种适配另见[装备资料](equipment/README.md)。

## 本次快照的范围

- [国服舰船图鉴](https://wiki.biligame.com/blhx/舰船图鉴)共 1018 张卡，原生 908 人，另 110 张是改造形态。原生档案内保存改造结果。不同舰种的同名船、另有编号的版本、科研舰和 META 独立建档。额外 7 名历史联动角色来自[舰娘数据模块](https://wiki.biligame.com/blhx/模块:舰娘数据)的注释和[属性计算器数值表](https://wiki.biligame.com/blhx/MediaWiki:PN.js)，未列在上述图鉴里，已单独标记。
- [建造时间表](https://wiki.biligame.com/blhx/建造时间)版本 427897 收录 486 人，其中常驻 314、限定 172。按原生标题和页面链接交叉核对。61 条含非零秒数，保留总秒数。未列名的 429 人不推测时长或能否建造。限定记录不代表当前可建造。
- 装甲、英文名和初始星级已覆盖 915 人。859 人从[国服属性表固定版本](https://github.com/AzurLaneTools/AzurLaneData/blob/4cca5c2437007b62d30a6235fcfc0c0203231378/CN/sharecfgdata/ship_data_statistics.json)补充，使用原生编号、姓名和舰种复核。其余 56 人按各自 Wiki 页补齐，其中星数按页面显示的实星记录，未与同版本客户端独立比对。轻甲 517、中甲 256、重甲 142。建造消耗和科研、改造的本地方案另见[讨论稿](../../docs/port_life.md#造船与港区建设讨论稿)。

## 读取单人档案

| 字段 | 怎么用 |
| --- | --- |
| `wiki_title` / `wiki_url` | Wiki 的完整标题和对应页面。不可仅用显示名或别名合并同名舰。 |
| `catalog_id` / `ship_id` | 图鉴编号用字符串保留前导零和分类前缀。后者保留 Wiki 模块中的原值。 |
| `eral_id` / `in_catalog` | 前者为直接关联的常规舰娘编号，科研舰和未关联记录均为 null。后者表示当前 Wiki 图鉴是否列出该舰，与项目是否实装无关。 |
| `name` / `aliases` / `tags` | 显示名、图鉴别名及筛选标签。图鉴标签不能直接当成游戏内素质。 |
| `faction` / `faction_filters` / `formation` | 主阵营、Wiki 可筛选阵营、编队位置。历史联动资料未注明编队时留空。 |
| `ship_type` / `rarity` / `retrofit` | 原生舰种与稀有度，另列改造后的资料。没有改造条目时为 null。科研舰沿用「最高方案」「决战方案」。 |
| `details.hull` | 装甲、英文名和初始星数。国服属性表保留来源编号 `source_id`，单页补充保留 `source_url`。 |
| `details.construction` | 有记录才写入。记录来源、时长、常驻或限定、池别、联动及解锁备注。空池别表示原表未注明。 |
| `stats` | 原始计算参数。基础值还没有累加等级、好感、装备等效果，不可当作 125 级成品数值。 |

编号有五处差异。金色暗影与梦梦·贝莉雅·戴比路克、科隆·META 与雷根斯堡·META 在两份来源中的编号成对互换。普林斯顿·META 在模块为 970603，在属性表为 9706031。两边编号分别保留。项目内 `crescent_jp` 仍按原配置对应皇家[新月 089](ships/新月.json)，与重樱[新月 295](ships/新月JP.json)分开。

### 面板参数

1. 从零破的 `base`、`growth_per_1000`、`extra_growth_after_100_per_1000`、`enhancement`、`oil`、`retrofit_bonus` 或 `meta_bonus` 开始。两个成长字段是千分制，第二个为 100 级后额外成长。
2. 取一个目标阶段 `stats.stage_overrides`，按组、按属性用该阶段给出的绝对值覆盖零破字段。没有列出的项目继承零破，不能累加前一阶段。例如 Z23 的耐久基础是 345，三破为 851。
3. 一、二、三破各有 912 行，三名布里只有零破。36 人另有改造面板 `g3`，四名导驱还可切换主力模式 `g3m`。是否可改造以 `retrofit` 为准，74 名可改造者没有单独的 `g3`。共 3691 行，每行 56 个数值。

## 维护与核对

在项目根目录执行。主导出器首次运行会读取三个公开汇总页，缓存留在 `build/wiki-roster-cache`。复跑优先读缓存，显式加 `--refresh` 才更新已有缓存。建造表的 `--oldid` 可核对版本，如果版本有变先人工检查。刷新前建议先用 `--output build/...` 产生独立副本对照。

```powershell
python tools/wiki_build_times.py --refresh --oldid 427897
python tools/export_wiki_ships.py --build-times build/wiki-construction/ship_times.json
python tools/wiki_roster_browser.py
python -m pytest -q tests/test_wiki_roster.py
```

已有单人文件中的补充字段默认保留。需要重建时，`--hulls` 可传国服属性表文件，`--details` 接收以 Wiki 完整标题为键、以补充字段为值的 JSON。示例结构如下。手工复核的 56 条已保存在单人档案的 `details.hull` 中，清空输出目录重建前要先导出保留。仅靠三份 Wiki 汇总表无法还原这些补充字段。

```json
{
  "高梁": {
    "hull": {
      "armor": "轻甲",
      "english_name": "IJN Takahashi",
      "stars": 3,
      "source_url": "https://wiki.biligame.com/blhx/高梁"
    }
  }
}
```

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""新舰娘快速脚手架脚本。

根据离线官方资料库 reference/azurlane/（及可选的 opensoure/碧蓝航线_世界书.json）
快速生成新舰娘角色框架，并可一键串联：
  1. data/characters/<舰名>.json（按官方装甲/稀有度/阵营/舰种与生活数值基准生成）
  2. data/maps/<阵营宿舍>.json（自动挂入对应分走廊并建立双向链接）
  3. config/map_config.py（自动追加到 HAVE_BED_LOC）
  4. reference/azurlane/ships/<舰名>.json 与 index.json（绑定 eral_id 并更新计数）
  5. game_engine/managers/PortManager.py（若有建造时间，写入 MINUTES）
  6. data/research/retrofits.json（若有改造形态，写入改造条目）
  7. 可选：重建 ship_gear.json / ship_panels.json，以及下载立绘与 116×116 头像

示例：
  # 预览为“逸仙”生成的角色框架与世界书参考（不改任何文件）
  python tools/scaffold_shipgirl.py --ships 逸仙

  # 正式写入角色、地图、引用、建造时间与改造表，并重建装备/面板表
  python tools/scaffold_shipgirl.py --ships 逸仙 --id yat_sen --apply --rebuild-tables

  # 一条命令连同图像与皮肤配置一并拉取落地
  python tools/scaffold_shipgirl.py --ships 逸仙 --id yat_sen --apply --rebuild-tables --download-art
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
import unicodedata
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
REF_DIR = PROJECT_ROOT / 'reference' / 'azurlane'
INDEX_PATH = REF_DIR / 'index.json'
ATTR_DEFS_PATH = PROJECT_ROOT / 'data' / 'attr_defs.json'
CHARA_DIR = PROJECT_ROOT / 'data' / 'characters'
MAP_DIR = PROJECT_ROOT / 'data' / 'maps'
MAP_CONFIG_PATH = PROJECT_ROOT / 'config' / 'map_config.py'
PORT_MANAGER_PATH = PROJECT_ROOT / 'game_engine' / 'managers' / 'PortManager.py'
RETROFITS_PATH = PROJECT_ROOT / 'data' / 'research' / 'retrofits.json'
WORLDBOOK_PATH = PROJECT_ROOT / 'opensoure' / '碧蓝航线_世界书.json'

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

ARMOR_MAP = {'轻甲': 'light', '中甲': 'medium', '重甲': 'heavy'}
RARITY_MAP = {'普通': 'N', '稀有': 'R', '精锐': 'SR', '超稀有': 'SSR', '海上传奇': 'UR'}

FACTION_DORM = {
    '白鹰': 'eagle_union_dorm',
    '皇家': 'royal_dorm',
    '重樱': 'sakura_dorm',
    '铁血': 'ironblood_dorm',
    '东煌': 'dragon_empiry_dorm',
    '北方联合': 'northern_parliament_dorm',
}

# 阵营默认对白色（仅作占位初值，建议按角色发色/瞳色在角色 JSON 中精调）
FACTION_DEFAULT_COLOR = {
    '白鹰': '#8EC5FF',
    '皇家': '#E0B0FF',
    '重樱': '#F2A2B0',
    '铁血': '#B8C4D4',
    '东煌': '#C8B8E8',
    '北方联合': '#AEE3EE',
    '自由鸢尾': '#F2D08A',
    '维希教廷': '#E08A9A',
    '撒丁帝国': '#9AD4A8',
    '郁金王国': '#F4B880',
    'META': '#C4A0E8',
    '飓风': '#E6B87A',
}

# 现有 115 名舰娘按舰种统计的体力/气力典型初值（保底 >= 1500）
SHIP_TYPE_BASE = {
    '驱逐': (1600, 1600),
    '轻巡': (1800, 1750),
    '重巡': (1900, 1800),
    '超巡': (2000, 1850),
    '战巡': (2050, 1800),
    '战列': (2150, 1900),
    '航战': (2100, 1850),
    '轻航': (1800, 1850),
    '航母': (1950, 1850),
    '维修': (1650, 1800),
    '重炮': (1750, 1700),
    '潜艇': (1550, 1650),
    '运输': (1700, 1700),
}

# 常见中文阵营名 -> attr_defs alignment 显示名（仅不同项映射）
FACTION_TO_ALIGNMENT = {
    '自由鸢尾': '鸢尾',
}

# 含子走廊的大型宿舍按舰种自动归类
SUB_CORRIDOR_RULES: dict[str, dict[str, str]] = {
    'eagle_union_dorm': {
        '驱逐': 'destroyer_b_corridor',
        '轻巡': 'light_cruiser_corridor',
        '重巡': 'heavy_cruiser_corridor',
        '超巡': 'heavy_cruiser_corridor',
        '战列': 'battleship_corridor',
        '战巡': 'battleship_corridor',
        '航战': 'battleship_corridor',
        '航母': 'aviation_support_corridor',
        '轻航': 'aviation_support_corridor',
        '维修': 'aviation_support_corridor',
        '潜艇': 'aviation_support_corridor',
        '运输': 'aviation_support_corridor',
    },
    'royal_dorm': {
        '驱逐': 'destroyer_corridor',
        '轻巡': 'light_cruiser_corridor',
        '重巡': 'heavy_cruiser_corridor',
        '超巡': 'heavy_cruiser_corridor',
        '战列': 'battleship_corridor',
        '战巡': 'battleship_corridor',
        '航战': 'battleship_corridor',
        '重炮': 'battleship_corridor',
        '航母': 'aviation_corridor',
        '轻航': 'aviation_corridor',
        '维修': 'aviation_corridor',
    },
    'sakura_dorm': {
        '驱逐': 'destroyer_corridor',
        '轻巡': 'surface_support_corridor',
        '重巡': 'surface_support_corridor',
        '超巡': 'surface_support_corridor',
        '战列': 'surface_support_corridor',
        '战巡': 'surface_support_corridor',
        '航战': 'surface_support_corridor',
        '维修': 'surface_support_corridor',
        '运输': 'surface_support_corridor',
        '航母': 'aviation_corridor',
        '轻航': 'aviation_corridor',
    },
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path: Path, data: Any) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def slugify_ship_id(english_name: str, fallback: str) -> str:
    """从官方英文舰名推导蛇形小写英文 ID（自动去除 USS/HMS/IJN/KMS/ROC/SN 等前缀）。"""
    text = re.sub(r'^(?:USS|HMS|IJN|KMS|ROC|SN|FFNF|MNF|RN|PRAN|HNLMS)\s+', '', english_name.strip(), flags=re.I)
    normalized = unicodedata.normalize('NFKD', text)
    ascii_text = ''.join(c for c in normalized if not unicodedata.combining(c))
    ascii_text = ascii_text.replace('ß', 'ss').lower()
    cleaned = re.sub(r"[^\w\s-]", '', ascii_text)
    cleaned = re.sub(r'[\s-]+', '_', cleaned).strip('_')
    return cleaned or fallback


def lookup_worldbook(name: str) -> dict[str, Any] | None:
    """若本机存在世界书，提取该角色的身高、三围、标签与性格摘要，便于配置素质。"""
    if not WORLDBOOK_PATH.is_file():
        return None
    data = read_json(WORLDBOOK_PATH)
    entries = data.get('entries', {})
    chosen = None
    for entry in entries.values():
        comment = str(entry.get('comment') or '')
        keys = entry.get('key') or []
        if comment.startswith(name + '-高清重製版') or comment == name:
            chosen = entry
            break
        if chosen is None and name in keys and '高清' in comment:
            chosen = entry
    if chosen is None:
        return None

    content = str(chosen.get('content') or '')
    info: dict[str, Any] = {'comment': chosen.get('comment', '')}
    for label, field in [
        ('年龄', 'age'),
        ('身高', 'height'),
        ('三围', 'measurements'),
        ('标签', 'tags'),
        ('核心特征', 'personality'),
        ('说话风格', 'speech_style'),
        ('习惯或怪癖', 'quirks'),
    ]:
        m = re.search(rf'^\s*{label}:\s*(.+)$', content, re.M)
        if m:
            info[field] = m.group(1).strip()
    return info


def guess_body_talents(wb: dict[str, Any] | None, ship_type: str) -> dict[str, str]:
    """根据世界书外观摘要或舰种给出保守的体型/胸围/臀围初稿，供人工复核。"""
    result = {'female_body': '0', 'bra_size': '0', 'hip_size': '0'}
    if not wb:
        if ship_type == '驱逐':
            return {'female_body': '-1', 'bra_size': '-1', 'hip_size': '-1'}
        if ship_type in ('战列', '战巡', '航母'):
            return {'female_body': '1', 'bra_size': '1', 'hip_size': '1'}
        return result

    age_text = wb.get('age', '')
    m_age = re.search(r'(\d{2})', age_text)
    age = int(m_age.group(1)) if m_age else 17
    if age <= 14:
        result['female_body'] = '-1'
    elif age >= 21:
        result['female_body'] = '1'
    else:
        result['female_body'] = '0'

    meas = wb.get('measurements', '')
    m_cup = re.search(r'\(([A-Z])\)', meas)
    m_bust = re.search(r'B(\d{2,3})', meas)
    if m_cup:
        cup = m_cup.group(1)
        if cup in ('A', 'B'):
            result['bra_size'] = '-1'
        elif cup in ('C', 'D'):
            result['bra_size'] = '0'
        elif cup in ('E', 'F'):
            result['bra_size'] = '1'
        else:
            result['bra_size'] = '2'
    elif m_bust:
        bust = int(m_bust.group(1))
        result['bra_size'] = '-1' if bust < 80 else '0' if bust < 88 else '1' if bust < 96 else '2'

    m_hip = re.search(r'H(\d{2,3})', meas)
    if m_hip:
        hip = int(m_hip.group(1))
        result['hip_size'] = '-1' if hip < 83 else '0' if hip < 90 else '1'
    return result


def pick_corridor(dorm_region: str, ship_type: str, dorm_map: dict[str, Any]) -> str:
    """确定新房间应挂在哪个走廊节点。"""
    rules = SUB_CORRIDOR_RULES.get(dorm_region)
    if rules:
        candidate = rules.get(ship_type)
        if candidate and candidate in dorm_map:
            return candidate
    return 'corridor'


def build_character_dict(
    ship: dict[str, Any],
    detail: dict[str, Any],
    ship_id: str,
    attr_defs: dict[str, Any],
    wb: dict[str, Any] | None,
    *,
    color: str | None = None,
) -> dict[str, Any]:
    """按 erAL 角色 JSON 规范构造完整初稿。"""
    faction = ship['faction']
    align_label = FACTION_TO_ALIGNMENT.get(faction, faction)
    align_inv = {v: k for k, v in attr_defs['talent']['alignment']['value'].items()}
    type_inv = {v: k for k, v in attr_defs['talent']['ship_type']['value'].items()}

    if align_label not in align_inv:
        raise ValueError(f'阵营 {faction} 尚未在 data/attr_defs.json 的 alignment 中定义')
    if ship['ship_type'] not in type_inv:
        raise ValueError(f'舰种 {ship["ship_type"]} 尚未在 data/attr_defs.json 的 ship_type 中定义')

    hull = (detail.get('details') or {}).get('hull') or {}
    armor = ARMOR_MAP.get(hull.get('armor', ''), 'light')
    rarity = RARITY_MAP.get(ship['rarity'])
    if rarity is None:
        raise ValueError(f'稀有度 {ship["rarity"]} 不属于常规角色档位（N/R/SR/SSR/UR）')

    dorm_region = FACTION_DORM.get(faction, f'{clean_region_slug(faction)}_dorm')
    room_node = f'{ship_id}_room'
    stamina, energy = SHIP_TYPE_BASE.get(ship['ship_type'], (1750, 1750))
    body = guess_body_talents(wb, ship['ship_type'])

    talent: dict[str, str] = {
        'alignment': align_inv[align_label],
        'ship_type': type_inv[ship['ship_type']],
        'virgin': '1',
        'no_kiss_exp': '1',
        'sex': '0',
        'relationship': '0',
        'courage': '1',
        'self_respect': '1',
        **body,
        'wine_tolerance': '0',
    }

    return {
        'id': ship_id,
        'name': ship['wiki_title'],
        'armor_type': armor,
        'rarity': rarity,
        'color': color or FACTION_DEFAULT_COLOR.get(faction, '#D0E0F0'),
        'location': {
            'region': dorm_region,
            'node': room_node,
        },
        'base': {
            'max_stamina': stamina,
            'max_energy': energy,
            'stamina': stamina,
            'energy': energy,
        },
        'talent': talent,
        'schedule': {
            'sleep': {
                'start': [23, 0],
                'end': [7, 0],
            },
            'works': [],
        },
    }


def clean_region_slug(faction: str) -> str:
    return {
        '自由鸢尾': 'iris_libre',
        '维希教廷': 'vichya_dominion',
        '撒丁帝国': 'sardegna_empire',
        '郁金王国': 'tulipa',
        'META': 'meta',
        '飓风': 'tempesta',
    }.get(faction, 'custom')


def add_dorm_room(region: str, room_node: str, ship_name: str, ship_type: str) -> tuple[bool, str]:
    """在现有阵营宿舍地图 JSON 中添加房间并双向连接到对应走廊。"""
    map_path = MAP_DIR / f'{region}.json'
    if not map_path.is_file():
        return False, f'缺少宿舍地图 {map_path.relative_to(PROJECT_ROOT)}（需先为该阵营建立宿舍地图）'

    dorm = read_json(map_path)
    if room_node in dorm:
        return True, f'{map_path.name} 中已存在节点 {room_node}（保留原样）'

    parent_corridor = pick_corridor(region, ship_type, dorm)
    dorm[parent_corridor]['links'][room_node] = 1
    dorm[room_node] = {
        'name': f'{ship_name}的房间',
        'actions': {},
        'links': {parent_corridor: 1},
        'tags': ['can_sit'],
    }
    write_json(map_path, dorm)
    return True, f'已写入 {map_path.relative_to(PROJECT_ROOT)}：{room_node} <-> {parent_corridor}'


def add_have_bed_loc(region: str, room_node: str) -> tuple[bool, str]:
    """在 config/map_config.py 的 HAVE_BED_LOC[region] 中登记新房间。"""
    text = MAP_CONFIG_PATH.read_text(encoding='utf-8')
    if f'"{room_node}"' in text or f"'{room_node}'" in text:
        return True, f'config/map_config.py 已包含 {room_node}'

    # 定位 HAVE_BED_LOC 块内该阵营列表行
    bed_start = text.find('HAVE_BED_LOC')
    if bed_start < 0:
        return False, '未找到 HAVE_BED_LOC 定义'
    pattern = re.compile(rf"('{re.escape(region)}':\s*\[)([^\]]*)(\])")
    m = pattern.search(text, bed_start)
    if not m:
        return False, f'HAVE_BED_LOC 中未找到区域 {region}，请手动添加'

    inner = m.group(2).rstrip()
    sep = ', ' if inner else ''
    updated = text[:m.start()] + f'{m.group(1)}{inner}{sep}"{room_node}"{m.group(3)}' + text[m.end():]
    MAP_CONFIG_PATH.write_text(updated, encoding='utf-8', newline='\n')
    return True, f'已追加 {room_node} 到 config/map_config.py 的 HAVE_BED_LOC[{region}]'


def add_build_minutes(ship_id: str, duration_seconds: int | None) -> tuple[bool, str]:
    """若有官方建造时长，按余秒向上取整写入 PortManager.py 的 MINUTES。"""
    if not duration_seconds or duration_seconds <= 0:
        return True, '无常驻/建造表时长记录（跳过 PortManager.MINUTES，造船时将按池默认时长）'
    minutes = math.ceil(duration_seconds / 60)
    text = PORT_MANAGER_PATH.read_text(encoding='utf-8')
    if f"'{ship_id}':" in text or f'"{ship_id}":' in text:
        return True, f'PortManager.MINUTES 已包含 {ship_id}'

    m = re.search(r'(MINUTES\s*=\s*\{.*?)(\n\})', text, re.S)
    if not m:
        return False, '未定位到 PortManager.py 的 MINUTES 字典'
    block = m.group(1).rstrip()
    if not block.endswith(','):
        block += ','
    updated = text[:m.start()] + f"{block}\n    '{ship_id}': {minutes},{m.group(2)}" + text[m.end():]
    PORT_MANAGER_PATH.write_text(updated, encoding='utf-8', newline='\n')
    return True, f"已写入 PortManager.MINUTES['{ship_id}'] = {minutes}"


def update_reference_eral_id(wiki_title: str, ship_id: str) -> tuple[bool, str]:
    """更新 reference/azurlane/ships/<舰名>.json 与 index.json 的 eral_id 及计数。"""
    index = read_json(INDEX_PATH)
    row = next((s for s in index['ships'] if s['wiki_title'] == wiki_title), None)
    if row is None:
        return False, f'reference/azurlane/index.json 未找到 {wiki_title}'
    row['eral_id'] = ship_id
    index['counts']['eral_matched'] = sum(bool(s['eral_id']) for s in index['ships'])
    write_json(INDEX_PATH, index)

    ship_file = REF_DIR / row['file']
    detail = read_json(ship_file)
    detail['eral_id'] = ship_id
    write_json(ship_file, detail)
    return True, f'已绑定 reference/azurlane eral_id={ship_id}（当前常规总数 {index["counts"]["eral_matched"]}）'


def update_retrofit_entry(ship: dict[str, Any], ship_id: str) -> tuple[bool, str]:
    """若角色在官方资料中存在改造形态，自动写入 data/research/retrofits.json。"""
    retro = ship.get('retrofit')
    if not retro:
        return True, '无改造形态（无需修改 retrofits.json）'
    retro_rarity = RARITY_MAP.get(retro['rarity'])
    if retro_rarity is None:
        return False, f'未识别的改造稀有度：{retro["rarity"]}'
    retrofits = read_json(RETROFITS_PATH)
    if ship_id in retrofits:
        return True, f'retrofits.json 已包含 {ship_id}'
    retrofits[ship_id] = {
        'name': ship['wiki_title'],
        'faction': ship['faction'],
        'ship_type': retro['ship_type'],
        'rarity': retro_rarity,
    }
    write_json(RETROFITS_PATH, retrofits)
    return True, f'已写入 data/research/retrofits.json[{ship_id}] ({retro["ship_type"]} / {retro_rarity})'


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='从离线官方资料库一键构造新舰娘角色框架并联动地图、建造表与改造配置。'
    )
    parser.add_argument('--ships', required=True, help='Wiki 完整舰名，多个用逗号分隔，如 逸仙,鞍山')
    parser.add_argument('--id', dest='ship_id', default='',
                        help='自定义英文角色 ID（仅处理单名舰娘时可用；留空则按英文舰名自动生成）')
    parser.add_argument('--color', default='', help='自定义对白色（十六进制如 #E8A8C0，仅单舰生效）')
    parser.add_argument('--apply', action='store_true', help='实际写入文件（默认仅预览生成结果）')
    parser.add_argument('--overwrite', action='store_true', help='允许覆盖已存在的角色 JSON 文件')
    parser.add_argument('--rebuild-tables', action='store_true',
                        help='写入后自动重建 ship_gear.json 与 ship_panels.json')
    parser.add_argument('--download-art', action='store_true',
                        help='写入后自动调用 batch_download_ship_art.py 下载立绘、头像和皮肤 JSON')
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    names = [s.strip() for s in args.ships.split(',') if s.strip()]
    if not names:
        print('[!] 请通过 --ships 指定至少一名舰娘的 Wiki 完整名称。')
        return 1
    if (args.ship_id or args.color) and len(names) > 1:
        print('[!] --id 与 --color 仅在指定单名舰娘时生效，批量生成请留空自动推导。')
        return 1

    index = read_json(INDEX_PATH)
    by_title = {s['wiki_title']: s for s in index['ships']}
    attr_defs = read_json(ATTR_DEFS_PATH)

    existing_ids = set()
    for p in CHARA_DIR.glob('*.json'):
        if not p.name.startswith('_'):
            existing_ids.add(read_json(p)['id'])

    applied_names: list[str] = []
    for title in names:
        ship = by_title.get(title)
        if ship is None:
            print(f'[✗] 在 reference/azurlane/index.json 中未找到「{title}」，请核对 Wiki 完整标题。')
            return 1

        detail = read_json(REF_DIR / ship['file'])
        hull = (detail.get('details') or {}).get('hull') or {}
        con = (detail.get('details') or {}).get('construction') or {}
        ship_id = args.ship_id.strip() or ship.get('eral_id') or slugify_ship_id(
            hull.get('english_name', ''), f'ship_{ship["ship_id"]}'
        )
        if not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]*', ship_id):
            print(f'[✗] 角色 ID "{ship_id}" 不合法（须为字母开头的字母/数字/下划线）。')
            return 1
        if ship_id in existing_ids and not args.overwrite and ship.get('eral_id') != ship_id:
            print(f'[✗] 角色 ID "{ship_id}" 已被现有舰娘占用，请用 --id 手动指定不重复 ID。')
            return 1

        wb = lookup_worldbook(title)
        chara = build_character_dict(ship, detail, ship_id, attr_defs, wb, color=args.color or None)
        chara_path = CHARA_DIR / f'{title}.json'
        dorm_region = chara['location']['region']
        room_node = chara['location']['node']

        print('=' * 72)
        print(f'舰娘：{title}  |  ID：{ship_id}  |  {ship["faction"]} · {ship["ship_type"]} · {chara["rarity"]} · {chara["armor_type"]}')
        if con.get('duration_hms'):
            print(f'建造：{con["duration_hms"]} ({math.ceil(con["duration_seconds"] / 60)} 分钟) · {con.get("availability", "")} · {con.get("pools", [])}')
        if ship.get('retrofit'):
            r = ship['retrofit']
            print(f'改造：{r["name"]} ({r["ship_type"]} / {r["rarity"]})')
        if wb:
            print(f'世界书参考 ({wb.get("comment", "")})：')
            for k, label in [('age', '外观年龄'), ('height', '身高'), ('measurements', '三围'),
                             ('tags', '标签'), ('personality', '性格'), ('speech_style', '说话风格')]:
                if wb.get(k):
                    print(f'  - {label}：{wb[k]}')
        print('\n角色 JSON 草案：')
        print(json.dumps(chara, ensure_ascii=False, indent=2))

        if not args.apply:
            print(f'\n[Dry-Run] 将写入：{chara_path.relative_to(PROJECT_ROOT)} + 宿舍节点 {dorm_region}/{room_node}')
            continue

        if chara_path.is_file() and not args.overwrite:
            print(f'[!] {chara_path.relative_to(PROJECT_ROOT)} 已存在（跳过覆盖；如需重写请加 --overwrite）')
        else:
            write_json(chara_path, chara)
            print(f'[+] 已生成 {chara_path.relative_to(PROJECT_ROOT)}')

        for ok, msg in [
            add_dorm_room(dorm_region, room_node, title, ship['ship_type']),
            add_have_bed_loc(dorm_region, room_node),
            update_reference_eral_id(title, ship_id),
            add_build_minutes(ship_id, con.get('duration_seconds')),
            update_retrofit_entry(ship, ship_id),
        ]:
            print(f'[{"+" if ok else "!"}] {msg}')

        existing_ids.add(ship_id)
        applied_names.append(title)

    if not args.apply:
        print('\n确认无误后，追加 --apply 执行正式写入（可叠加 --rebuild-tables --download-art）。')
        return 0

    if args.rebuild_tables:
        print('\n[-] 正在重建 ship_gear.json 与 ship_panels.json...')
        for script in ('tools/build_ship_gear.py', 'tools/build_ship_panels.py'):
            subprocess.run([sys.executable, str(PROJECT_ROOT / script)], check=True)

    if args.download_art and applied_names:
        print('\n[-] 正在下载立绘、116×116 头像与皮肤配置...')
        subprocess.run(
            [
                sys.executable,
                str(PROJECT_ROOT / 'tools' / 'batch_download_ship_art.py'),
                '--ships', ','.join(applied_names),
                '--probe-oath',
                '--apply',
            ],
            check=True,
        )

    print('\n[√] 脚手架完成！后续请按 docs/add_shipgirl_guide.md 复核以下人工微调项：')
    print('  1. 复核 data/characters/<舰名>.json 中的 color、base 体力/气力、talent 性格素质与作息；')
    print('  2. 可选补充 data/activity_preferences.json、location_preferences.json、gift_preferences.json；')
    print('  3. 同步更新固定人数断言测试并运行 pytest 与 node --test tests/visual_map_layout.test.mjs。')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

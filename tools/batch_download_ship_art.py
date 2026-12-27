#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""批量从 ALDB (azurlane.mrlar.dev / als.mrlar.dev) 下载舰娘立绘与头像资源。

结合离线资料库 reference/azurlane/index.json（915 位舰娘）与国服解包表
ship_skin_template.json，按 ship_group 精准对齐立绘（full）与 116×116 方形头像（compact），
支持按阵营、实装状态、指定舰名筛选、仅下默认形象、断点续传、预览模式与写入项目目录。

示例：
  # 预览东煌全部未实装舰娘的匹配清单（不下载图片）
  python tools/batch_download_ship_art.py --faction 东煌 --scope unimplemented --dry-run

  # 先把所有常规阵营（排除联动）舰娘的默认立绘与头像下载到 build/ship-art/
  python tools/batch_download_ship_art.py --exclude-collab --only-default

  # 仅下载指定舰娘的全部换装（含改造与誓约）到 build/ship-art/
  python tools/batch_download_ship_art.py --ships 镇海,逸仙,鞍山

  # 补齐 35 名科研舰并直接写入 frontend/assets/ 与 data/skins/
  python tools/batch_download_ship_art.py --scope research --only-default --apply
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image


PROJECT_ROOT = Path(__file__).resolve().parent.parent
REFERENCE_DIR = PROJECT_ROOT / 'reference' / 'azurlane'
INDEX_PATH = REFERENCE_DIR / 'index.json'
RESEARCH_PATH = PROJECT_ROOT / 'data' / 'research_projects.json'
CHARACTERS_DIR = PROJECT_ROOT / 'data' / 'characters'
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / 'build' / 'ship-art'
CACHE_DIR = PROJECT_ROOT / 'build' / 'aldb-cache'

NAME_CODE_URL = 'https://raw.githubusercontent.com/AzurLaneTools/AzurLaneData/main/CN/ShareCfg/name_code.json'
SKIN_TEMPLATE_URL = 'https://raw.githubusercontent.com/AzurLaneTools/AzurLaneData/main/CN/ShareCfg/ship_skin_template.json'
ALDB_CDN_BASE = 'https://als.mrlar.dev'

HEADERS = {
    'User-Agent': (
        'Mozilla/5.0 (Windows NT 10.0; Win64; x64) '
        'AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36'
    )
}

# 碧蓝航线常规及特殊非联动阵营（用于 --exclude-collab）
NON_COLLAB_FACTIONS = {
    '白鹰', '皇家', '重樱', '铁血', '东煌', '北方联合',
    '自由鸢尾', '维希教廷', '撒丁帝国', '郁金王国',
    'META', '飓风', '其他',
}

MAX_PORTRAIT_HEIGHT = 1280
AVATAR_SIZE = (116, 116)
WEBP_QUALITY = 85

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')


def safe_folder_name(name: str) -> str:
    """清理 Windows 不允许作为目录名的特殊字符。"""
    return re.sub(r'[<>:"/\\|?*]', '_', name).strip(' .')


def clean_ascii_key(text: str) -> str:
    """转为纯 ASCII 小写蛇形键名。"""
    normalized = unicodedata.normalize('NFKD', text)
    ascii_text = ''.join(c for c in normalized if not unicodedata.combining(c))
    ascii_text = ascii_text.replace('ß', 'ss').lower()
    cleaned = re.sub(r"[^\w\s'-]", '', ascii_text)
    cleaned = re.sub(r'[\s-]+', '_', cleaned)
    return cleaned.strip('_')


def fetch_json_cached(url: str, cache_file: Path, refresh: bool = False, timeout: int = 25) -> dict[str, Any]:
    """优先读本地缓存，缓存不存在或指定刷新时按多条镜像链路拉取 JSON。"""
    if not refresh and cache_file.is_file() and cache_file.stat().st_size > 100:
        return json.loads(cache_file.read_text(encoding='utf-8'))

    urls = [
        url,
        url.replace('raw.githubusercontent.com', 'fastly.jsdelivr.net/gh').replace('/main/', '@main/'),
        url.replace('raw.githubusercontent.com', 'cdn.jsdelivr.net/gh').replace('/main/', '@main/'),
        f'https://ghproxy.net/{url}',
    ]
    last_err: Exception | None = None
    for attempt in range(3):
        for candidate in urls:
            try:
                req = urllib.request.Request(candidate, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read().decode('utf-8')
                data = json.loads(raw)
                cache_file.parent.mkdir(parents=True, exist_ok=True)
                cache_file.write_text(raw, encoding='utf-8')
                return data
            except Exception as exc:
                last_err = exc
        time.sleep(1.0)
    raise RuntimeError(f'无法获取远程数据表 {url}: {last_err}')


def load_reference_ships() -> list[dict[str, Any]]:
    """读取离线资料库总索引，并补充科研项目 ID 与已有角色 ID。"""
    index = json.loads(INDEX_PATH.read_text(encoding='utf-8'))
    research_map = {}
    if RESEARCH_PATH.is_file():
        for row in json.loads(RESEARCH_PATH.read_text(encoding='utf-8')):
            research_map[row['name']] = row['id']

    local_charas = {}
    if CHARACTERS_DIR.is_dir():
        for f in CHARACTERS_DIR.glob('*.json'):
            if f.name.startswith('_'):
                continue
            try:
                d = json.loads(f.read_text(encoding='utf-8'))
                if d.get('name') and d.get('id'):
                    local_charas[d['name']] = d['id']
            except Exception:
                pass

    ships = []
    for entry in index['ships']:
        item = dict(entry)
        title = item['wiki_title']
        if not item.get('eral_id') and title in local_charas:
            item['eral_id'] = local_charas[title]
        item['research_id'] = research_map.get(title)
        ships.append(item)
    return ships


def load_ship_detail(ship: dict[str, Any]) -> dict[str, Any]:
    path = REFERENCE_DIR / ship['file']
    if path.is_file():
        return json.loads(path.read_text(encoding='utf-8'))
    return {}


def build_skin_groups(skins_template: dict[str, Any], name_codes: dict[str, Any]):
    """按 ship_group 分组官方皮肤表，并还原国服和谐词替换。"""
    code_to_name = {
        v.get('id'): v.get('name')
        for v in name_codes.values()
        if isinstance(v, dict) and v.get('id') is not None
    }

    def uncensor(text: str) -> str:
        return re.sub(r'\{namecode:(\d+)\}', lambda m: code_to_name.get(int(m.group(1)), m.group(0)), text)

    by_group: dict[int, list[dict[str, Any]]] = {}
    name_to_groups: dict[str, list[int]] = {}
    for entry in skins_template.values():
        if not isinstance(entry, dict):
            continue
        group = entry.get('ship_group')
        painting = str(entry.get('painting') or '').strip()
        if not group or not painting:
            continue
        item = dict(entry)
        item['name_uncensored'] = uncensor(str(entry.get('name') or '')).strip()
        item['painting'] = painting
        by_group.setdefault(int(group), []).append(item)
        if _is_default_painting(painting):
            name_to_groups.setdefault(item['name_uncensored'], []).append(int(group))

    for group_list in by_group.values():
        group_list.sort(key=lambda row: int(row.get('id', 0)))
    return by_group, name_to_groups


def _is_default_painting(painting: str) -> bool:
    return (
        bool(painting)
        and not painting.endswith('_g')
        and not painting.endswith('_h')
        and not re.search(r'_\d+$', painting)
    )


def resolve_group_id(
    ship: dict[str, Any],
    by_group: dict[int, list[dict[str, Any]]],
    name_to_groups: dict[str, list[int]],
) -> int | None:
    """按 ship_id -> hull.source_id -> 中文名的顺序精准定位 ship_group。"""
    sid = ship.get('ship_id')
    candidates: list[int] = []
    if isinstance(sid, int) and sid > 0:
        candidates.extend([sid // 10, sid])

    detail = load_ship_detail(ship)
    source_id = (detail.get('details') or {}).get('hull', {}).get('source_id')
    if isinstance(source_id, int) and source_id > 0:
        candidates.extend([source_id // 10, source_id])

    for gid in candidates:
        if gid in by_group:
            return gid

    for key_name in (ship.get('wiki_title', ''), ship.get('name', '')):
        groups = name_to_groups.get(key_name, [])
        if groups:
            if ship.get('faction') == 'META':
                meta_groups = [g for g in groups if g >= 900000]
                if meta_groups:
                    return meta_groups[0]
            normal_groups = [g for g in groups if g < 900000]
            return normal_groups[0] if normal_groups else groups[0]
    return None


def resolve_ship_id(ship: dict[str, Any], skins: list[dict[str, Any]], group_id: int) -> str:
    """确定皮肤键前缀用的 ship_id：优先沿用项目已有 ID，未实装舰娘取英文/默认立绘名。"""
    if ship.get('eral_id'):
        return str(ship['eral_id'])
    if ship.get('research_id'):
        return str(ship['research_id'])
    default_skin = next((s for s in skins if _is_default_painting(s['painting'])), skins[0])
    painting_key = clean_ascii_key(default_skin['painting'])
    if painting_key:
        return painting_key
    detail = load_ship_detail(ship)
    en_name = (detail.get('details') or {}).get('hull', {}).get('english_name', '')
    en_key = clean_ascii_key(en_name)
    return en_key or f'ship_{group_id}'


def probe_url_exists(url: str, timeout: int = 10) -> bool:
    """用 HEAD/GET 快速探测 ALDB 上是否存在指定立绘（用于补齐尚未同步进表的誓约皮）。"""
    for method in ('HEAD', 'GET'):
        try:
            req = urllib.request.Request(url, headers=HEADERS, method=method)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status == 200
        except urllib.error.HTTPError as exc:
            if exc.code == 405 and method == 'HEAD':
                continue
            return False
        except Exception:
            return False
    return False


def download_image(
    painting: str,
    kind: str,
    save_path: Path,
    *,
    overwrite: bool = False,
    retries: int = 3,
    timeout: int = 20,
    delay: float = 0.0,
) -> tuple[bool, str]:
    """下载单张立绘（full）或方形头像（compact，缺失时回退 qicon）并保存为 WebP。"""
    if not overwrite and save_path.is_file() and save_path.stat().st_size > 500:
        return True, 'skipped'

    variants = list(dict.fromkeys([painting.lower(), painting, painting.capitalize()]))
    if kind == 'portrait':
        endpoints = [('full', v) for v in variants]
    else:
        endpoints = [('compact', v) for v in variants] + [('qicon', v) for v in variants]

    last_reason = 'not_found'
    for attempt in range(retries):
        for folder, name in endpoints:
            url = f'{ALDB_CDN_BASE}/{folder}/{name}.webp'
            try:
                if delay > 0:
                    time.sleep(delay)
                req = urllib.request.Request(url, headers=HEADERS)
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    raw = resp.read()
                if len(raw) < 500:
                    continue
                with Image.open(BytesIO(raw)) as img:
                    if kind == 'portrait' and img.height > MAX_PORTRAIT_HEIGHT:
                        new_w = int(img.width * (MAX_PORTRAIT_HEIGHT / img.height))
                        img = img.resize((new_w, MAX_PORTRAIT_HEIGHT), Image.Resampling.LANCZOS)
                    elif kind == 'avatar' and img.size != AVATAR_SIZE:
                        img = img.resize(AVATAR_SIZE, Image.Resampling.LANCZOS)
                    save_path.parent.mkdir(parents=True, exist_ok=True)
                    img.save(save_path, 'WEBP', quality=WEBP_QUALITY, method=4)
                status = 'downloaded_qicon_fallback' if (kind == 'avatar' and folder == 'qicon') else 'downloaded'
                return True, status
            except urllib.error.HTTPError as exc:
                last_reason = f'HTTP {exc.code}'
            except Exception as exc:
                last_reason = str(exc)
        if attempt + 1 < retries:
            time.sleep(0.5 * (attempt + 1))

    return False, last_reason


def filter_ships(ships: list[dict[str, Any]], args: argparse.Namespace) -> list[dict[str, Any]]:
    """按命令行参数筛选待下载舰娘名单。"""
    wanted_names = {s.strip() for s in args.ships.split(',') if s.strip()} if args.ships else set()
    wanted_factions = {s.strip() for s in args.faction.split(',') if s.strip()} if args.faction else set()

    selected = []
    for ship in ships:
        if wanted_names:
            keys = {ship['wiki_title'], ship['name'], ship.get('eral_id') or '', ship.get('research_id') or ''}
            keys.update(ship.get('aliases') or [])
            if not (keys & wanted_names):
                continue
        if wanted_factions and ship['faction'] not in wanted_factions:
            continue
        if args.exclude_collab and ship['faction'] not in NON_COLLAB_FACTIONS:
            continue

        is_impl = bool(ship.get('eral_id'))
        is_research = bool(ship.get('research_id'))
        if args.scope == 'implemented' and not is_impl:
            continue
        if args.scope == 'unimplemented' and (is_impl or is_research):
            continue
        if args.scope == 'research' and not is_research:
            continue

        selected.append(ship)

    if args.limit and args.limit > 0:
        selected = selected[:args.limit]
    return selected


def plan_ship_skins(
    ship: dict[str, Any],
    skin_rows: list[dict[str, Any]],
    ship_id: str,
    *,
    only_default: bool,
    include_retrofit: bool,
    probe_oath: bool,
) -> list[dict[str, Any]]:
    """为单名舰娘生成皮肤计划列表（skin_key、中文名、painting、类型标记）。"""
    folder = safe_folder_name(ship['wiki_title'])
    planned: list[dict[str, Any]] = []
    used_keys: set[str] = set()
    extra_idx = 1
    base_painting = ''
    has_oath = False

    for row in skin_rows:
        painting = row['painting']
        cn_name = row['name_uncensored']
        is_default = _is_default_painting(painting)
        is_retro = painting.endswith('_g') or '.改' in cn_name or '·改' in cn_name
        is_oath = painting.endswith('_h') or '誓约' in cn_name

        if is_default and not base_painting:
            base_painting = painting
        if is_oath:
            has_oath = True

        if only_default and not (is_default or (include_retrofit and is_retro)):
            continue

        if is_default:
            skin_key = f'{ship_id}_default'
            display_name = '原始皮肤'
        elif is_retro:
            skin_key = f'{ship_id}_retrofit'
            display_name = f"{ship['name']}·改"
        elif is_oath:
            skin_key = f'{ship_id}_oath'
            display_name = f"{ship['name']}·誓约"
        else:
            slug = clean_ascii_key(painting.replace(ship_id, '').replace(base_painting, ''))
            if not slug:
                slug = f'skin_{extra_idx}'
                extra_idx += 1
            skin_key = f'{ship_id}_{slug}'

        while skin_key in used_keys:
            extra_idx += 1
            skin_key = f'{ship_id}_skin_{extra_idx}'
        used_keys.add(skin_key)

        entry: dict[str, Any] = {
            'name': display_name if (is_default or is_retro or is_oath) else cn_name,
            'avatar': f'frontend/assets/avatars/{folder}/{skin_key}.webp',
            'portrait': f'frontend/assets/portraits/{folder}/{skin_key}.webp',
        }
        if is_default:
            entry['default'] = True
        elif is_retro:
            entry['retrofit'] = True
        elif is_oath:
            entry['is_sale'] = False
            entry['oath'] = True
        else:
            entry['is_sale'] = True
            entry['price'] = 800

        planned.append({
            'skin_key': skin_key,
            'painting': painting,
            'folder': folder,
            'entry': entry,
        })

    # 若图鉴标注已实装誓约但国服数据表尚未收录，可探测 ALDB 上的 {base}_h
    if probe_oath and not only_default and not has_oath and base_painting and '誓约' in (ship.get('tags') or []):
        oath_painting = f'{base_painting}_h'
        if probe_url_exists(f'{ALDB_CDN_BASE}/full/{oath_painting.lower()}.webp'):
            skin_key = f'{ship_id}_oath'
            planned.append({
                'skin_key': skin_key,
                'painting': oath_painting,
                'folder': folder,
                'entry': {
                    'name': f"{ship['name']}·誓约",
                    'avatar': f'frontend/assets/avatars/{folder}/{skin_key}.webp',
                    'portrait': f'frontend/assets/portraits/{folder}/{skin_key}.webp',
                    'is_sale': False,
                    'oath': True,
                },
            })

    return planned


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description='从 ALDB (azurlane.mrlar.dev) 批量下载舰娘立绘与 116×116 方形头像。'
    )
    parser.add_argument('--scope', choices=('all', 'unimplemented', 'implemented', 'research'), default='all',
                        help='按实装状态筛选（默认 all：全部 915 名舰娘）')
    parser.add_argument('--faction', default='',
                        help='按阵营筛选，逗号分隔，如 白鹰,东煌,北方联合')
    parser.add_argument('--ships', default='',
                        help='按舰名/wiki_title/eral_id 精确筛选，逗号分隔，如 镇海,逸仙,鞍山')
    parser.add_argument('--exclude-collab', action='store_true',
                        help='排除外部联动阵营，仅保留碧蓝航线常规阵营')
    parser.add_argument('--only-default', action='store_true',
                        help='仅下载原始皮肤（适合先快速凑齐全部舰娘基础图像）')
    parser.add_argument('--include-retrofit', action='store_true',
                        help='配合 --only-default 使用，同时下载改造立绘与头像')
    parser.add_argument('--probe-oath', action='store_true',
                        help='对图鉴有誓约标签但数据表尚未收录的角色探测 _h 誓约皮肤')
    parser.add_argument('--kinds', choices=('both', 'portrait', 'avatar'), default='both',
                        help='下载类型：both（立绘+头像，默认）、portrait、avatar')
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT_DIR,
                        help=f'输出目录（默认 {DEFAULT_OUTPUT_DIR.relative_to(PROJECT_ROOT)}）')
    parser.add_argument('--apply', action='store_true',
                        help='直接写入项目目录 frontend/assets/ 与 data/skins/（忽略 --output）')
    parser.add_argument('--no-skin-json', action='store_true',
                        help='只下载图片，不生成皮肤 JSON 配置文件')
    parser.add_argument('--workers', type=int, default=6, help='并发下载线程数（默认 6）')
    parser.add_argument('--retries', type=int, default=3, help='单文件最大重试次数（默认 3）')
    parser.add_argument('--timeout', type=int, default=20, help='单请求超时秒数（默认 20）')
    parser.add_argument('--delay', type=float, default=0.0, help='每次请求前的礼貌间隔秒数（默认 0）')
    parser.add_argument('--limit', type=int, default=0, help='最多处理前 N 名舰娘（0 表示不限）')
    parser.add_argument('--overwrite', action='store_true', help='覆盖已存在的本地图片（默认断点跳过）')
    parser.add_argument('--refresh-cache', action='store_true', help='重新拉取远程 ship_skin_template 数据表')
    parser.add_argument('--dry-run', action='store_true', help='仅预览匹配结果与待下载数量，不实际下载')
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.apply:
        portraits_root = PROJECT_ROOT / 'frontend' / 'assets' / 'portraits'
        avatars_root = PROJECT_ROOT / 'frontend' / 'assets' / 'avatars'
        skins_root = PROJECT_ROOT / 'data' / 'skins'
        report_path = DEFAULT_OUTPUT_DIR / 'last_apply_report.json'
    else:
        portraits_root = args.output / 'portraits'
        avatars_root = args.output / 'avatars'
        skins_root = args.output / 'skins'
        report_path = args.output / 'report.json'

    print('=' * 72)
    print('  erAL 舰娘图像资源批量下载工具 (ALDB / als.mrlar.dev)')
    print('=' * 72)

    all_ships = load_reference_ships()
    selected = filter_ships(all_ships, args)
    print(f'[1/4] 离线资料库共 {len(all_ships)} 名舰娘，本次筛选命中 {len(selected)} 名。')
    if not selected:
        print('[!] 筛选结果为空，请检查 --faction / --ships / --scope 参数。')
        return 0

    print('[2/4] 加载国服皮肤数据表 (name_code & ship_skin_template)...')
    name_codes = fetch_json_cached(NAME_CODE_URL, CACHE_DIR / 'name_code.json',
                                   refresh=args.refresh_cache, timeout=args.timeout)
    skins_template = fetch_json_cached(SKIN_TEMPLATE_URL, CACHE_DIR / 'ship_skin_template.json',
                                       refresh=args.refresh_cache, timeout=args.timeout)
    by_group, name_to_groups = build_skin_groups(skins_template, name_codes)

    tasks: list[tuple[str, str, Path, str, str]] = []
    skin_manifests: dict[str, dict[str, Any]] = {}
    unmatched: list[str] = []

    want_portrait = args.kinds in ('both', 'portrait')
    want_avatar = args.kinds in ('both', 'avatar')

    for ship in selected:
        gid = resolve_group_id(ship, by_group, name_to_groups)
        if gid is None:
            unmatched.append(f"{ship['wiki_title']} (ship_id={ship.get('ship_id')})")
            continue
        skin_rows = by_group[gid]
        ship_id = resolve_ship_id(ship, skin_rows, gid)
        planned = plan_ship_skins(
            ship, skin_rows, ship_id,
            only_default=args.only_default,
            include_retrofit=args.include_retrofit,
            probe_oath=args.probe_oath and not args.dry_run,
        )
        folder = safe_folder_name(ship['wiki_title'])
        manifest: dict[str, Any] = {}
        for item in planned:
            skin_key = item['skin_key']
            painting = item['painting']
            manifest[skin_key] = item['entry']
            if want_portrait:
                tasks.append((painting, 'portrait', portraits_root / folder / f'{skin_key}.webp',
                              ship['wiki_title'], item['entry']['name']))
            if want_avatar:
                tasks.append((painting, 'avatar', avatars_root / folder / f'{skin_key}.webp',
                              ship['wiki_title'], item['entry']['name']))
        if manifest:
            skin_manifests[folder] = manifest

    print(f'[3/4] 规划完成：{len(skin_manifests)} 名舰娘，共 {len(tasks)} 个图像任务，未匹配 {len(unmatched)} 名。')
    if unmatched:
        print('  未匹配样例：' + '、'.join(unmatched[:10]) + ('...' if len(unmatched) > 10 else ''))

    if args.dry_run:
        for folder, manifest in list(skin_manifests.items())[:15]:
            names = '、'.join(v['name'] for v in manifest.values())
            print(f'  · {folder} ({len(manifest)} 套): {names}')
        if len(skin_manifests) > 15:
            print(f'  ... 其余 {len(skin_manifests) - 15} 名已省略')
        print('[Dry-Run] 预览结束，未执行下载。')
        return 0

    stats = {'downloaded': 0, 'downloaded_qicon_fallback': 0, 'skipped': 0, 'failed': 0}
    failed_items: list[dict[str, str]] = []
    qicon_fallbacks: list[str] = []

    print(f'[4/4] 开始并发下载（线程={args.workers}，输出目录={portraits_root.parent}）...')
    done_count = 0
    total = len(tasks)
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        future_map = {
            pool.submit(
                download_image, painting, kind, save_path,
                overwrite=args.overwrite, retries=args.retries,
                timeout=args.timeout, delay=args.delay,
            ): (painting, kind, save_path, chara_name, skin_name)
            for painting, kind, save_path, chara_name, skin_name in tasks
        }
        for future in as_completed(future_map):
            painting, kind, save_path, chara_name, skin_name = future_map[future]
            ok, status = future.result()
            done_count += 1
            if ok:
                stats[status] = stats.get(status, 0) + 1
                if status == 'downloaded_qicon_fallback':
                    qicon_fallbacks.append(f'{chara_name}/{skin_name} ({painting})')
            else:
                stats['failed'] += 1
                failed_items.append({
                    'ship': chara_name, 'skin': skin_name,
                    'kind': kind, 'painting': painting, 'reason': status,
                })
            if done_count % 25 == 0 or done_count == total:
                print(
                    f'  进度 {done_count}/{total} | '
                    f'新增 {stats["downloaded"] + stats["downloaded_qicon_fallback"]} | '
                    f'跳过 {stats["skipped"]} | 失败 {stats["failed"]}'
                )

    if not args.no_skin_json and skin_manifests:
        skins_root.mkdir(parents=True, exist_ok=True)
        for folder, manifest in skin_manifests.items():
            out_json = skins_root / f'{folder}.json'
            # 仅写入实际存在至少一张对应图片的皮肤条目
            valid = {
                k: v for k, v in manifest.items()
                if (not want_portrait or (portraits_root / folder / f'{k}.webp').is_file())
                and (not want_avatar or (avatars_root / folder / f'{k}.webp').is_file())
            }
            if valid:
                out_json.write_text(json.dumps(valid, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    report = {
        'matched_ships': len(skin_manifests),
        'unmatched_ships': unmatched,
        'total_tasks': total,
        'stats': stats,
        'qicon_fallbacks': qicon_fallbacks,
        'failed': failed_items,
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    print('-' * 72)
    print(f'下载完成：新增 {stats["downloaded"]}（其中 Q 版头像回退 {stats["downloaded_qicon_fallback"]}）'
          f' | 跳过 {stats["skipped"]} | 失败 {stats["failed"]}')
    print(f'详细报告已保存至：{report_path}')
    return 0 if not failed_items else 1


if __name__ == '__main__':
    raise SystemExit(main())

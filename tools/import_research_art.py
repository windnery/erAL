"""核对玩家提供的本地 eraALK 角色表和原始图片，仅复制已开放科研舰的默认形象。"""

import argparse
import json
import re
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'opensoure'
ARCHIVES = ('ALK画像基本パックwep.zip', '2025-07-31原本配布.zip')
REFERENCE = ROOT / 'reference/azurlane/skin_gaps.json'
MANIFEST = ROOT / 'data/research_art.json'


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def find_characters(folder):
    """以姓名和阵营联合定位，取各人的「番号」和「通常画像名」，不凭英文文件名猜测。"""
    index = defaultdict(list)
    for csv in sorted(folder.rglob('*.csv')):
        data = csv.read_text(encoding='utf-8-sig', errors='replace')
        fields = dict(re.findall(r'^(番号|名前|CSTR,所属|CSTR,通常画像名),([^,;\n]+)', data, re.M))
        number = fields.get('番号', '').strip()
        if not number.isdecimal() or not fields.get('CSTR,通常画像名'):
            continue
        faction = fields.get('CSTR,所属', '').strip()
        name = fields.get('名前', '').strip()
        index[name, '北方联合' if faction == '北連' else faction].append({
            'csv': csv.relative_to(ROOT).as_posix(),
            'number': int(number),
            'image_name': fields['CSTR,通常画像名'].strip(),
        })
    return index


def select_character(project, index):
    candidates = index[project['name'], project['faction']]
    # 汉化 CSV 的 3068 号 Little_Spee 与 3051 号 Ägir 重名。结合原舰种和常服图名排除前者。
    if project['name'] == '埃吉尔' and project['ship_type'] == '超巡':
        candidates = [c for c in candidates if c['number'] == 3051 and c['image_name'] == 'Ägir']
    if len(candidates) > 1:
        raise ValueError(f"同名资料需要人工核对 {project['name']}")
    return candidates[0] if candidates else None


def inventory(stack):
    members = {}
    for filename in ARCHIVES:
        path = SOURCE / '附加资源' / filename
        archive = stack.enter_context(ZipFile(path, metadata_encoding='cp932'))
        for entry in archive.infolist():
            member = Path(entry.filename)
            if member.parent.name not in ('FACE', 'IMAGE') or member.suffix not in ('.webp', '.png'):
                continue
            key = member.parent.name, member.stem
            # 已有 WebP 则优先使用以减小安装体积，无对应文件时保留 PNG 原图。
            members.setdefault(key, (path.relative_to(ROOT).as_posix(), archive, entry))
    return members


def collect():
    projects = read_json(ROOT / 'data/research_projects.json')
    reference = read_json(REFERENCE)
    rows = {row['eral_id']: row for row in reference['ships']}
    if set(rows) != {p['id'] for p in projects}:
        raise ValueError('缺图记录与可入港科研舰名单不一致')
    index = find_characters(SOURCE / 'eraALK1.067_14_α/CSV/Chara')
    if not index:
        raise ValueError('找不到 eraALK 角色表')
    manifest, copies = {}, {}
    with ExitStack() as stack:
        members = inventory(stack)
        for project in projects:
            uid, name = project['id'], project['name']
            if not re.fullmatch(r'research_\d{3}', uid) or not re.fullmatch(r'[\w·]+', name):
                raise ValueError(f'角色文件名不安全 {uid} {name}')
            row = rows[uid]
            if row['name'] != name:
                raise ValueError(f'角色名称与参考资料不符 {uid} {name}')
            meta = select_character(project, index)
            if not meta:
                row['eraalk'] = {'missing': '角色 CSV 中没有可按姓名和阵营核实的默认图记录。'}
                continue
            art = {}
            row['eraalk'] = meta
            for series, field, stem in (('FACE', 'avatar', f"{meta['number']:04d}"),
                                        ('IMAGE', 'portrait', meta['image_name'])):
                source = members.get((series, stem))
                if not source:
                    meta[field] = {'missing': f'未找到 {series}/{stem} 的默认图片。'}
                    continue
                pack, archive, member = source
                suffix = Path(member.filename).suffix
                relative = f'assets/{field}s/{name}/{uid}_eraalk{suffix}'
                # 不解压整个压缩包，不把压缩包内的任意名称用作落盘路径。
                target = ROOT / 'frontend' / relative
                if member.file_size > 16 * 1024 * 1024:
                    raise ValueError(f'图片异常大 {member.filename}')
                content = archive.read(member)
                if not (content.startswith(b'\x89PNG\r\n\x1a\n') if suffix == '.png'
                        else content[:4] == b'RIFF' and content[8:12] == b'WEBP'):
                    raise ValueError(f'图片与扩展名不符 {member.filename}')
                if target in copies or (target.exists() and target.read_bytes() != content):
                    raise ValueError(f'同名文件已有其他内容，不覆盖 {target}')
                copies[target] = content
                art[field] = relative
                meta[field] = {'archive': pack, 'member': member.filename, 'file': 'frontend/' + relative}
            if art:
                manifest[uid] = art
    counts = reference['counts']
    counts['bundled_avatars'] = sum('avatar' in art for art in manifest.values())
    counts['bundled_portraits'] = sum('portrait' in art for art in manifest.values())
    counts['missing_default_pairs'] = len(rows) - sum(len(art) == 2 for art in manifest.values())
    reference['notes'][0] = '本目录对应所有已实装科研舰。eraalk 记录玩家提供的本地原件，未下载第三方图片。'
    reference['notes'][2] = ('local_avatar 与 local_portrait 是独立的自备 WebP 路径，重启后优先使用。'
                             '缺少自备图片时依次使用 eraalk 所列原图、舰锚占位图。')
    return manifest, reference, copies


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true', help='仅在核对通过后新增文件并更新清单，默认只读')
    args = parser.parse_args()
    manifest, reference, copies = collect()
    if args.apply:
        for target, content in copies.items():
            if not target.exists():
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open('xb') as handle:
                    handle.write(content)
        write_json(REFERENCE, reference)
        write_json(MANIFEST, manifest)
    print(json.dumps(reference['counts'], ensure_ascii=False))
    print('未匹配', [r['name'] for r in reference['ships'] if 'missing' in r['eraalk']])


if __name__ == '__main__':
    main()

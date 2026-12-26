"""从碧蓝海事局《建造时间》静态网页提取原生舰的建造时间和来源标注。

首次运行 python tools/wiki_build_times.py --refresh 下载当前页，附加
--oldid 427897 可要求当前页必须与已核对版本一致。以后直接运行 python tools/wiki_build_times.py
即可离线重建。也可先保存原页面的 UTF-8 HTML，用 --cache 指定该文件。
"""

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from html import unescape
from pathlib import Path
from urllib.parse import quote, unquote, urljoin
from urllib.request import Request, urlopen
from xml.etree import ElementTree


DIRECTORY = Path(__file__).resolve().parents[1] / 'build/wiki-construction'
WIKI = 'https://wiki.biligame.com/blhx/'
URL = WIKI + '建造时间'
POOLS = {'轻': '轻型', '重': '重型', '特': '特型'}
AVAILABILITY = {'常': '常驻', '限': '限定'}


def revision_url(oldid):
    return WIKI + f'index.php?title=建造时间&oldid={oldid}'


def parse_card(card, duration):
    """用标题、锚点、两处链接交叉核对，避免把代称或不同改型当作同一舰。"""
    links = card.findall('.//a')
    anchor = card.find('./div/span[@id]')
    if len(links) != 2 or anchor is None:
        raise ValueError(f'{duration} 的舰船卡片缺少锚点或链接不完整')
    image, link = links
    title, href = link.get('title'), link.get('href', '')
    display = ''.join(link.itertext()).strip()
    if (not title or not display or title != anchor.get('id') or title != image.get('title')
            or href != image.get('href') or unquote(href) != '/blhx/' + title):
        raise ValueError(f'{duration} 舰名或链接不一致 {title!r} {href!r}')

    markers = [''.join(tag.itertext()).strip() for tag in card.findall('./div/div')]
    if not markers or markers[0] not in AVAILABILITY:
        raise ValueError(f'{title} 未识别的建造标记 {markers}')
    keys = [p for marker in markers[1:] if marker != '联' for p in marker.split('/')]
    if (any(p not in POOLS for p in keys) or len(set(keys)) != len(keys)
            or (markers[0] == '常' and not keys)):
        raise ValueError(f'{title} 池别缺失或异常 {markers}')
    note = (card.tail or '').strip()
    if note and not (note.startswith(title) and '需先解锁' in note):
        raise ValueError(f'{title} 未识别的卡片附注 {note}')
    hours, minutes, seconds = map(int, duration.split(':'))
    minutes += hours * 60
    return {
        'title': title, 'display_name': display, 'page_url': urljoin(URL, href),
        'source_url': URL + '#' + title, 'duration_hms': duration,
        'duration_seconds': minutes * 60 + seconds, 'duration_minutes': minutes,
        'remaining_seconds': seconds, 'availability': AVAILABILITY[markers[0]],
        'pools': [POOLS[p] for p in keys], 'collaboration': '联' in markers,
        'unlock_note': note or None, 'markers': markers,
    }


def parse_build_times(data, oldid=None, response_date=None):
    """校验网页版本和完整表格。重名或时长冲突保留全部记录，交由下游核对。"""
    html = data.decode('utf-8')
    revision = re.search(r'"wgRevisionId":\s*(\d+)', html)
    if not revision:
        raise ValueError('建造时间网页缺少版本号')
    version = int(revision[1])
    if oldid is not None and version != oldid:
        raise ValueError(f'需要建造表版本 {oldid}，实际为 {version}')
    footer = re.findall(r'href="([^"]*oldid=\d+)"', html)
    if revision_url(version) not in [unquote(unescape(s)) for s in footer]:
        raise ValueError('建造时间页脚与版本号不一致')

    # BWIKI 的这张表由成对标签和自闭合头像组成，单独解析，避免执行网页脚本。
    tables = re.findall(r'<table\b[^>]*class="[^"]*\bbuildingtable\b[^"]*"[^>]*>.*?</table>', html, re.S)
    if len(tables) != 1:
        raise ValueError(f'建造时间表应为 1 张，找到 {len(tables)} 张')
    table = ElementTree.fromstring(tables[0])
    rows = table.findall('.//tr')
    if len(rows) < 2 or [(th.text or '').strip() for th in rows[0].findall('th')] != ['时间', '舰娘']:
        raise ValueError('建造时间表为空或表头已变更')
    records, by_title = [], defaultdict(list)
    for row in rows[1:]:
        duration = row.findtext('th', '').strip()
        if not re.fullmatch(r'\d{2}:[0-5]\d:[0-5]\d', duration):
            raise ValueError(f'无效建造时长 {duration!r}')
        cells = row.findall('td')
        cards = row.findall('./td/div[@class="btable"]')
        if len(cells) != 1 or not cards or len(row.findall('.//a')) != 2 * len(cards):
            raise ValueError(f'{duration} 的舰船卡片不完整')
        # 解锁条件是紧跟卡片的正文。网页结构变化时不把附注遗漏或挂在另一名舰娘上。
        cell = cells[0]
        if (cell.text or '').strip() or any(
                (child.tail or '').strip() for child in cell if child.get('class') != 'btable'):
            raise ValueError(f'{duration} 有未归属的附注')
        for card in cards:
            record = parse_card(card, duration)
            by_title[record['title']].append(len(records))
            records.append(record)
    if len(records) != len(table.findall('.//div[@class="btable"]')):
        raise ValueError('表中存在未读取的舰船卡片')
    return {
        'source': {
            'title': '建造时间', 'url': URL, 'oldid': version, 'revision_url': revision_url(version),
            'response_date': response_date, 'sha256': hashlib.sha256(data).hexdigest(),
        },
        'counts': {
            'time_rows': len(rows) - 1, 'records': len(records), 'titles': len(by_title),
            'availability': dict(Counter(r['availability'] for r in records)),
            'pool_markers': dict(Counter(''.join(r['markers']) for r in records)),
            'collaboration': sum(r['collaboration'] for r in records),
            'with_seconds': sum(bool(r['remaining_seconds']) for r in records),
            'unlock_notes': sum(bool(r['unlock_note']) for r in records),
        },
        'ambiguities': [
            {'title': title, 'record_indices': ids, 'times': [records[i]['duration_hms'] for i in ids]}
            for title, ids in by_title.items() if len(ids) > 1
        ],
        'records': records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=DIRECTORY / 'construction.html', help='原网页缓存文件')
    parser.add_argument('--output', type=Path, default=DIRECTORY / 'ship_times.json', help='建造资料 JSON')
    parser.add_argument('--refresh', action='store_true', help='联网下载一次并在校验通过后更新缓存')
    parser.add_argument('--oldid', type=int, help='核对当前页或离线缓存的维基版本号，不匹配则停止')
    args = parser.parse_args()
    if args.cache.resolve() == args.output.resolve():
        parser.error('缓存和输出文件不能相同')
    try:
        if args.refresh:
            request = Request(quote(URL, safe='/:'), headers={'User-Agent': 'erAL reference data collector/1.0'})
            with urlopen(request, timeout=45) as response:
                data = response.read()
                result = parse_build_times(data, args.oldid, response.headers.get('Date'))
            args.cache.parent.mkdir(parents=True, exist_ok=True)
            args.cache.write_bytes(data)
        else:
            if not args.cache.is_file():
                parser.error(f'缺少缓存 {args.cache}，请用 --refresh 下载或用 --cache 指定已保存的原网页')
            result = parse_build_times(args.cache.read_bytes(), args.oldid)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n',
                               encoding='utf-8', newline='\n')
    except (OSError, ValueError, ElementTree.ParseError) as exc:
        parser.error(f'建造时间导出失败，{exc}')
    print(json.dumps(result['counts'], ensure_ascii=False))
    if result['ambiguities']:
        print(f"发现 {len(result['ambiguities'])} 个重复标题，请核对输出中的 ambiguities")


if __name__ == '__main__':
    main()

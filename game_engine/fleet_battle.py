"""演习和海域按秒同步推进装填和齐射。战斗单位全部来自开战时的独立副本。"""

from copy import deepcopy

from config.battle_config import ARMOR_FACTOR, RANK_BONUS, SKILLS, TIME_LIMIT


def unit(info, attributes, index, factor=1, *, enhancement=(0, 0)):
    """面板已含设备的逐级属性，武器强化仅对整舰齐射和作战防空额外换算一次。"""
    stats = {row['name']: row['estimate'] for row in attributes}
    kind = max(ARMOR_FACTOR, key=lambda k: stats[k])
    power = 65 + stats[kind] * .92 + sum(stats[k] for k in ARMOR_FACTOR if k != kind) * .25
    salvo, aa = enhancement
    power *= 1 + salvo / 100
    hp = max(1, round(stats['耐久'] * factor))
    return {**info, 'hp': hp, 'max_hp': hp, 'kind': kind,
            'power': round(power * factor), 'rate': min(34, 12 + stats['装填'] / 10),
            'accuracy': stats['命中'], 'agility': stats['机动'], 'aa': stats['防空'] + aa,
            'meter': index * 13, 'damage': 0, 'hit': 0, 'healed': 0}


def targets(team):
    living = [ship for ship in team if ship['hp'] > 0]
    return [ship for ship in living if ship['row'] == '前排'] or living


class FleetBattle:
    def __init__(self, allies, enemies, rank, learned, *, label='演习', limit=TIME_LIMIT):
        self.allies = allies
        self.enemies = enemies
        self.rank = rank
        self.learned = set(learned)
        self.label = label
        self.limit = limit
        self.elapsed = 0
        self.last_cast = -1
        self.cooldown = {}
        self.buffs = {}
        self.focus = None
        self.result = ''
        self.log = []
        self.recovery = 0
        for ship in allies:
            ship['hp'] = ship['max_hp'] = round(ship['hp'] * self.factor('armor'))
        self.record(f'{self.label}开始。优先攻击前排，可指定集火目标。')

    def factor(self, key):
        active = key in self.learned and (
            'cooldown' not in SKILLS[key] or self.buffs.get(key, 0) > self.elapsed)
        return 1 + SKILLS[key]['value'] / 100 if active else 1

    def record(self, message):
        self.log.append(f'{self.elapsed:03d} 秒　{message}')
        self.log = self.log[-80:]

    def aim(self, key):
        if self.result:
            return '本场战斗已结束。'
        if key is not None and key not in [s['id'] for s in targets(self.enemies)]:
            return '请先击破前排，并选择仍在作战的目标。'
        self.focus = key
        return ''

    def blocked(self, key):
        if self.result:
            return '本场战斗已结束。'
        if not isinstance(key, str) or key not in self.learned or 'cooldown' not in SKILLS.get(key, {}):
            return '尚未习得此主动技能。'
        if self.cooldown.get(key, 0) > self.elapsed:
            return '冷却中'
        if self.last_cast == self.elapsed:
            return '本秒已下令'
        if key == 'heal' and not any(0 < s['hp'] < s['max_hp'] for s in self.allies):
            return '无人需要抢修'
        return ''

    def cast(self, key):
        reason = self.blocked(key)
        if reason:
            return reason
        skill = SKILLS[key]
        self.last_cast = self.elapsed
        self.cooldown[key] = self.elapsed + skill['cooldown']
        value = skill['value']
        message = '指挥官发动「' + skill['name'] + '」'
        if key == 'heal':
            healed = 0
            for ship in self.allies:
                if not ship['hp']:
                    continue
                amount = min(ship['max_hp'] - ship['hp'],
                             round(ship['max_hp'] * value / 100 * self.factor('medic')))
                ship['hp'] += amount
                ship['healed'] = amount
                healed += amount
            self.recovery += healed
            message += f'，全队共恢复 {healed} 耐久'
        elif key == 'supply':
            for ship in self.allies:
                if ship['hp']:
                    ship['meter'] = min(100, ship['meter'] + value)
            message += f'，装填进度 +{value}%'
        else:
            self.buffs[key] = self.elapsed + skill['duration']
            message += f"，{skill['effect']} {value:+}% ，持续 {skill['duration']} 秒"
        self.record(message)
        return ''

    def damage(self, actor, target, friendly, *, level_factor=1):
        kind = actor['kind']
        amount = actor['power'] * level_factor * ARMOR_FACTOR[kind].get(target['armor'], 1)
        # 命中与机动修正有效伤害，避免低等级演习反复落空。防空只抵减航空。
        amount *= max(.78, min(1.12, 1 + (actor['accuracy'] - target['agility']) / 600))
        if kind == '航空':
            amount *= 900 / (900 + target['aa'])
        if friendly:
            amount *= (1 + (self.rank - 1) * RANK_BONUS / 100) * self.factor('sight') * self.factor('barrage')
            if actor['row'] == '后排':
                amount *= self.factor('support')
            if 2 * target['hp'] < target['max_hp']:
                amount *= self.factor('pursuit')
        else:
            amount *= self.factor('screen')
            if target['row'] == '前排':
                amount *= self.factor('escort')
        return max(1, round(amount))

    def tick(self):
        if self.result:
            return
        for ship in self.allies + self.enemies:
            ship['hit'] = ship['healed'] = 0
        # 同秒先锁定双方攻击，再统一扣耐久。双方都可打出最后一轮齐射。
        shots = []
        for friendly, team, opposite in [(True, self.allies, self.enemies), (False, self.enemies, self.allies)]:
            candidates = targets(opposite)
            focus = next((s for s in candidates if friendly and s['id'] == self.focus), None)
            speed = self.factor('reload') * self.factor('drill') if friendly else 1
            for i, actor in enumerate(team):
                if not actor['hp']:
                    continue
                actor['meter'] += actor['rate'] * speed
                if actor['meter'] >= 100:
                    actor['meter'] -= 100
                    target = focus or candidates[i % len(candidates)]
                    shots.append((actor, target, self.damage(actor, target, friendly)))
        self.elapsed += 1
        for actor, target, value in shots:
            actual = min(value, target['hp'])
            if not actual:
                continue
            actor['damage'] += actual
            target['hit'] += actual
            target['hp'] -= actual
            end = '　退出战斗' if not target['hp'] else ''
            self.record(f"{actor['name']} {actor['kind']} → {target['name']}　−{actual}{end}")
        if self.focus and not any(s['id'] == self.focus for s in targets(self.enemies)):
            self.focus = None
        left, right = bool(targets(self.allies)), bool(targets(self.enemies))
        if not left or not right:
            self.result = '平局' if left == right else ('胜利' if left else '战败')
        elif self.elapsed >= self.limit:
            self.result = '平局'
            self.record(f'{self.label}时间已到。')

    def snapshot(self):
        active = {}
        for key, skill in SKILLS.items():
            if key in self.learned and 'cooldown' in skill:
                active[key] = {'remaining': max(0, self.cooldown.get(key, 0) - self.elapsed),
                               'duration': max(0, self.buffs.get(key, 0) - self.elapsed),
                               'reason': self.blocked(key)}
        return {'allies': deepcopy(self.allies), 'enemies': deepcopy(self.enemies),
                'targets': [s['id'] for s in targets(self.enemies)], 'focus': self.focus,
                'elapsed': self.elapsed, 'limit': self.limit, 'result': self.result,
                'log': list(self.log), 'active': active, 'recovery': self.recovery}

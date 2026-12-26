"""演奏用文字项目。根据亲自弹奏的分钟数记录进度，旁听不记入。"""

PIECES = {'pier': '木笛 · 清早的栈桥', 'tide': '吉他 · 潮汐信箱', 'garden': '键盘 · 花架下的午后'}


class Repertoire:
    def __init__(self):
        self.minutes = {}

    def play(self, key, minutes):
        old = self.minutes.get(key, 0)
        total = self.minutes[key] = old + minutes
        status = '学会了' if old < 20 <= total else '练习'
        return f'{status}{PIECES[key]}，累计演奏{total}分钟，熟练度{min(100, total)}%。'

    def get_state(self):
        rows = []
        for i, (key, name) in enumerate(PIECES.items()):
            minutes = self.minutes.get(key, 0)
            hours = '、'.join(f'{h}时' for h in range(8, 21) if h % len(PIECES) == i)
            rows.append({'id': key, 'count': int(minutes >= 20), 'name': name,
                         'minutes': minutes, 'hint': hours, 'level': min(100, minutes)})
        return rows

    def restore(self, value):
        self.minutes.clear()
        if isinstance(value, dict):
            self.minutes.update({k: v for k, v in value.items() if k in PIECES and type(v) is int and v > 0})

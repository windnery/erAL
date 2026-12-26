"""短时挑战的玩法与临时回合。前端只提交操作，分数、对手表现和胜负在此判定。"""
from dataclasses import dataclass
import random
import uuid


@dataclass(frozen=True)
class Challenge:
    name: str
    places: dict[tuple[str, str], str]
    max_score: int
    stamina: int
    energy: int
    rules: str
    minutes: int = 10


CHALLENGES = {
    'card_game': Challenge('二十一点练习', {('entertainment_center', 'tabletop'): '桌游室'}, 21, 0, 10,
        '不下注。各发两张，陪练只亮一张。A 算 1 或 11，J、Q、K 算 10。可继续抽牌或停牌，超过 21 点即输，'
        '记 0 分。停牌后陪练抽到至少 17 点。未爆牌者点数高者获胜，同点算平。'),
    'signal_game': Challenge('街机挑战', {('entertainment_center', 'arcade'): '游戏厅'}, 150, 10, 20,
        '记住灯号，按「开始输入」后依次按键复现。共三轮，依次为 3、4、5 个灯号。'
        '每个位置正确得 10 分，全对另加 10 分。100 分过关。'),
    'ring_toss': Challenge('投环挑战', {('park', 'lawn'): '公园草坪', ('seaside', 'beach'): '沙滩'}, 50, 10, 10,
        '在标记移动时按「投环」或空格。落点等于当前格加风力。每轮对准金色目标得 10 分，'
        '相差 1 格得 6 分、2 格得 3 分，更远不得分。投 5 次，单人 30 分过关，比赛时总分高者获胜。'),
    'stone_stack': Challenge('叠石挑战', {('park', 'lakefront'): '公园湖畔', ('seaside', 'beach'): '沙滩'}, 50, 5, 10,
        '按「落石」或空格，把石头放在上一块石头中央。正中得 10 分，偏 1 格得 6 分，'
        '偏 2 格以上倒塌，本次不得分，从中间重搭。共 5 块，单人 30 分过关，比赛时总分高者获胜。'),
}
OUTDOOR_GAMES = ('ring_toss', 'stone_stack')
RANKS = ('A', '2', '3', '4', '5', '6', '7', '8', '9', '10', 'J', 'Q', 'K')


def card_points(hand: list[str]) -> int:
    """先把所有 A 当作 1，再在不爆牌的前提下把一张提升到 11。"""
    total = sum(1 if x == 'A' else 10 if x in ('J', 'Q', 'K') else int(x) for x in hand)
    return total + 10 if 'A' in hand and total <= 11 else total


class ChallengeRound:
    """一局只在操作期间保留，回合凭据在每次有效操作后更新。"""

    def __init__(self, key: str, start: int, location: dict, target_id: str | None):
        self.key = key
        self.start = start
        self.location = dict(location)
        self.target_id = target_id
        self.token = uuid.uuid4().hex
        self.started = False
        self.score = self.opponent_score = 0
        self.outcome = ''
        self.history: list[str] = []
        self.hand: list[str] = []
        self.dealer: list[str] = []
        self.deck: list[str] = []
        self.sequence: list[int] = []
        self.target = self.opponent_target = 5
        self.wind = 0

    def view(self, best, opponent: str) -> dict:
        spec = CHALLENGES[self.key]
        return {
            'game': self.key, 'title': spec.name, 'token': self.token, 'started': self.started,
            'rules': spec.rules, 'minutes': spec.minutes, 'stamina': spec.stamina, 'energy': spec.energy,
            'opponent': opponent, 'score': self.score, 'opponent_score': self.opponent_score, 'best': best,
            'history': list(self.history), 'hand': list(self.hand), 'points': card_points(self.hand),
            'dealer': self.dealer[:1], 'sequence': list(self.sequence), 'target': self.target, 'wind': self.wind,
        }

    def play(self, action: str, value=None) -> bool:
        """无效操作不改变牌局或消耗时间。结束后不再接受任何输入。"""
        if self.outcome:
            return False
        if not self.started:
            if action != 'start':
                return False
            self.started = True
            if self.key == 'card_game':
                self.deck = list(RANKS) * 4
                random.shuffle(self.deck)
                self.hand = [self.deck.pop(), self.deck.pop()]
                self.dealer = [self.deck.pop(), self.deck.pop()]
            else:
                self._next()
        elif action == 'quit':
            self.outcome = '中止'
        elif self.key == 'card_game' and action in ('hit', 'stand'):
            if action == 'hit' and card_points(self.hand) >= 21:
                return False
            self._cards(action)
        elif self.key == 'signal_game' and action == 'repeat':
            if (not isinstance(value, list) or len(value) != len(self.sequence)
                    or not all(type(x) is int and 1 <= x <= 4 for x in value)):
                return False
            correct = sum(a == b for a, b in zip(value, self.sequence))
            points = 10 * (correct + int(correct == len(value)))
            self.history.append(f'第{len(self.history) + 1}轮　答对 {correct}/{len(value)}　+{points} 分')
            self.score += points
            self._next()
        elif self.key in OUTDOOR_GAMES and action == 'place' and type(value) is int and 1 <= value <= 9:
            self._place(value)
            self._next()
        else:
            return False
        self.token = uuid.uuid4().hex
        return True

    def _cards(self, action: str):
        if action == 'hit':
            self.hand.append(self.deck.pop())
            if card_points(self.hand) < 21:
                return
        score = card_points(self.hand)
        if score <= 21:
            while card_points(self.dealer) < 17:
                self.dealer.append(self.deck.pop())
        other = card_points(self.dealer)
        self.history = [f'你的牌　{" ".join(self.hand)}　{score} 点',
                        f'陪练的牌　{" ".join(self.dealer)}　{other} 点']
        self.score = score if score <= 21 else 0
        self.opponent_score = other if other <= 21 else 0
        self._compare()

    def _next(self):
        turn = len(self.history)
        if self.key == 'signal_game':
            if turn == 3:
                self.outcome = '过关' if self.score >= 100 else '未过关'
            else:
                self.sequence = [random.randint(1, 4) for _ in range(turn + 3)]
        elif turn == 5:
            if self.target_id:
                self._compare()
            else:
                self.outcome = '过关' if self.score >= 30 else '未过关'
        elif self.key == 'ring_toss':
            self.target = random.randint(2, 8)
            self.opponent_target = self.target
            self.wind = random.randint(-1, 1)

    def _compare(self):
        self.outcome = '平局' if self.score == self.opponent_score else (
            '获胜' if self.score > self.opponent_score else '落败')

    def _place(self, position: int):
        def judge(value: int, target: int) -> tuple[int, int]:
            offset = abs(value + self.wind - target)
            if self.key == 'stone_stack':
                return ((10, 6)[offset], value) if offset <= 1 else (0, 5)
            return (10, 6, 3, 0)[min(offset, 3)], target

        points, self.target = judge(position, self.target)
        self.score += points
        line = f'第{len(self.history) + 1}次　落点 {position + self.wind}　+{points} 分'
        if self.key == 'stone_stack' and not points:
            line += '（倒塌）'
        if self.target_id:
            # 同场使用同一风力和计分规则。对手有独立落点，叠石倒塌也须从中央重搭。
            aim = self.opponent_target - self.wind + random.choice((-3, -2, -1, 0, 0, 1, 2, 3))
            other, self.opponent_target = judge(max(1, min(9, aim)), self.opponent_target)
            self.opponent_score += other
            line += f'　对手 +{other} 分'
        self.history.append(line)

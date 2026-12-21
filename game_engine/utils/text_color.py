"""文本颜色格式化工具库 (Text Color Formatting Utility)

提供全局统一的语义化颜色包装函数，避免在业务代码中硬编码十六进制颜色字符串。
格式遵循前端解析协议：[[c:#RRGGBB]]内容[[/c]]
"""

import re
from typing import Final

# 口上对白匹配：逐段识别成对「」，包含引号。
_DIALOGUE_RE = re.compile(r'「[^「」]+」')


class Palette:
    """港区全局统一设计调色板 (HEX 颜色常量)"""

    # 素质 / 关系 / 绝顶高潮 (粉色系)
    SEX_TALENT: Final[str] = "#ff6fae"
    ORGASM: Final[str] = "#ff6fae"

    # 一般素质 / 能力提升 / 刻印获取 / 焦点地点 / 主导权 (橙黄/金色系)
    COMMON_TALENT: Final[str] = "#ffd400"
    ABL: Final[str] = "#ffd400"
    MARK: Final[str] = "#ffd400"
    LOCATION: Final[str] = "#ffd400"
    INITIATIVE: Final[str] = "#ffd400"

    # 成功 / 良好 / 负面清除 (翠绿色系)
    SUCCESS: Final[str] = "#50c878"
    RECOVER: Final[str] = "#50c878"

    # 提示
    NOTICE: Final[str] = "#ffd400"

    # 危险 / 严重惩罚 / 体力气力精力消耗 (红色系)
    DANGER: Final[str] = "#ff0000"

    # 射精 / 纯白高亮 (纯白/亮白系)
    EJACULATION: Final[str] = "#f5f5f5"

    # 次要信息 / 一般数值扣减 (浅灰色系)
    MUTED: Final[str] = "#999999"


def color_text(text: str, hex_color: str) -> str:
    """底层颜色标签拼装函数：[[c:{hex_color}]]{text}[[/c]]"""
    return f"[[c:{hex_color}]]{text}[[/c]]"


def c_talent(text: str, talent_type: str = "sex") -> str:
    """素质 / 关系改变高亮（粉色）"""
    if talent_type == "sex":
        return color_text(text, Palette.SEX_TALENT)
    else:
        return color_text(text, Palette.COMMON_TALENT)


def c_orgasm(text: str) -> str:
    """绝顶 / 高潮相关文案（粉色）"""
    return color_text(text, Palette.ORGASM)


def c_abl(text: str) -> str:
    """ABL 能力升级高亮（橙黄色）"""
    return color_text(text, Palette.ABL)


def c_mark(text: str) -> str:
    """刻印获取高亮（橙黄色）"""
    return color_text(text, Palette.MARK)


def c_loc(text: str) -> str:
    """地点 / 地图节点高亮（橙黄色）"""
    return color_text(text, Palette.LOCATION)


def c_initiative(text: str) -> str:
    """主导权变动高亮（橙黄色）"""
    return color_text(text, Palette.INITIATIVE)


def c_success(text: str) -> str:
    """成功 / 良好 / 负面刻印清除高亮（翠绿色）"""
    return color_text(text, Palette.SUCCESS)


def c_recover(text: str) -> str:
    """恢复 / 负面刻印清除高亮（翠绿色）"""
    return color_text(text, Palette.RECOVER)


def c_notice(text: str) -> str:
    """提示高亮（橙黄色）"""
    return color_text(text, Palette.NOTICE)


def c_danger(text: str) -> str:
    """危险 / 严重惩罚 / 昏倒 / 体力气力精力消耗高亮（红色）"""
    return color_text(text, Palette.DANGER)


def c_resource_delta(name: str, delta: int) -> str:
    """属性名称保持正文色，仅对带正负号的数值使用红色或绿色。"""
    value = f"{delta:+d}"
    return name + (c_danger(value) if delta < 0 else c_recover(value))


def c_ejaculation(text: str) -> str:
    """射精文案高亮（亮白色）"""
    return color_text(text, Palette.EJACULATION)


def c_muted(text: str) -> str:
    """次要信息 / 一般数值扣减（浅灰色）"""
    return color_text(text, Palette.MUTED)


def c_chara(text: str, chara_color: str) -> str:
    """角色专属台词 / 姓名高亮"""
    return color_text(text, chara_color)


def c_dialogue(text: str, chara_color: str) -> str:
    """口上文本按「」对白逐段染色：仅成对「」内的角色对白（含引号）使用角色专属色，
    旁白 / 动作描写 / 心理活动等正文保持原样。

    - 支持同一行多个对白与叙述混合（非贪婪逐个匹配）；
    - 未闭合的引号不满足成对规则，保持原样不染色；
    - 无对白时原样返回。
    """
    return _DIALOGUE_RE.sub(lambda m: c_chara(m.group(0), chara_color), text)

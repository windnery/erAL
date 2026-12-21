# -*- coding: utf-8 -*-
"""文本颜色格式化工具模块测试"""

from game_engine.utils.text_color import (
    Palette,
    color_text,
    c_talent,
    c_orgasm,
    c_abl,
    c_mark,
    c_loc,
    c_initiative,
    c_success,
    c_danger,
    c_resource_delta,
    c_notice,
    c_ejaculation,
    c_muted,
    c_chara,
)


class TestTextColor:
    def test_color_text_base(self):
        """基础颜色拼接格式符合前端规范"""
        assert color_text("测试", "#123456") == "[[c:#123456]]测试[[/c]]"

    def test_semantic_helpers(self):
        """语义化函数正确绑定对应调色板色号"""
        assert c_talent("[恋人]") == f"[[c:{Palette.SEX_TALENT}]][恋人][[/c]]"
        assert c_talent("[献身]", talent_type="common") == f"[[c:{Palette.COMMON_TALENT}]][献身][[/c]]"
        assert c_orgasm("强绝顶！") == f"[[c:{Palette.ORGASM}]]强绝顶！[[/c]]"
        assert c_abl("亲密提升到1") == f"[[c:{Palette.ABL}]]亲密提升到1[[/c]]"
        assert c_mark("获得苦痛刻印") == f"[[c:{Palette.MARK}]]获得苦痛刻印[[/c]]"
        assert c_loc("指挥室") == f"[[c:{Palette.LOCATION}]]指挥室[[/c]]"
        assert c_initiative("主导权+5") == f"[[c:{Palette.INITIATIVE}]]主导权+5[[/c]]"
        assert c_success("完全失去失望刻印") == f"[[c:{Palette.SUCCESS}]]完全失去失望刻印[[/c]]"
        assert c_notice("提示信息") == f"[[c:{Palette.NOTICE}]]提示信息[[/c]]"
        assert c_danger("会话疲劳超标") == f"[[c:{Palette.DANGER}]]会话疲劳超标[[/c]]"
        assert c_ejaculation("射精了") == f"[[c:{Palette.EJACULATION}]]射精了[[/c]]"
        assert c_muted("次要信息") == f"[[c:{Palette.MUTED}]]次要信息[[/c]]"
        assert c_resource_delta("体力", -20) == "体力[[c:#ff0000]]-20[[/c]]"
        assert c_resource_delta("气力", 30) == "气力[[c:#50c878]]+30[[/c]]"
        assert c_resource_delta("精力", 0) == "精力[[c:#50c878]]+0[[/c]]"
        assert c_chara("拉菲台词", "#ffffff") == "[[c:#ffffff]]拉菲台词[[/c]]"


def test_resource_change_messages(world, z23):
    """指令、活动、道具和日终的实际变化文案统一使用语义颜色。"""
    from game_engine.activities.daily import Eat
    from game_engine.activities.leisure import Workout
    from game_engine.commands._context import CommandContext
    from game_engine.items.effect import royal_tea

    world.player.set_stamina(1000)
    world.player.set_energy(1000)
    z23.set_stamina(1000)
    z23.set_energy(1000)
    ctx = CommandContext(world)
    ctx.consume(20, 30)
    assert c_resource_delta("体力", -20) + f" ({world.player.name})" in ctx.result()
    assert c_resource_delta("气力", -30) + f" ({world.player.name})" in ctx.result()

    workout = Workout("workout")
    message = workout.tick(z23, 30)
    assert c_resource_delta("体力", -250) in message
    assert c_resource_delta("气力", -350) in message

    meal = Eat("eat")
    message = meal.tick(z23, meal.duration)
    assert c_resource_delta("体力", z23.get_max_stamina() // 10) in message
    assert c_resource_delta("气力", z23.get_max_energy() // 5) in message
    assert (
        c_resource_delta("体力", z23.get_max_stamina() // 10) + " "
        + c_resource_delta("气力", z23.get_max_energy() // 10)
    ) in royal_tea(z23)[0]

    result = world.settle_day(sleep=True)
    assert any(all(f"{name}[[c:#50c878]]+" in line for name in ("体力", "气力", "精力")) for line in result)

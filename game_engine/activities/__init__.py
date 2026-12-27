# 各模块导入时注册活动，保留顺序以便相同种子重放相同的候选抽取。
# ruff: noqa: F401
from .free import Free
from .relax import Relax
from . import daily
from . import leisure
from . import entertainment
from . import refreshment
from . import fishing
from . import outing
from . import nature
from . import bathing
from . import home_life
from . import gathering
from . import companionship

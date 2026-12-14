"""Scalar operation definitions shared by both graph builders."""

from . import abs
from . import min
from . import max
from . import fabs
from . import pow
from . import sqrt
from . import log
from . import log10
from . import exp
from . import sin
from . import cos
from . import tan
from . import asin
from . import acos
from . import atan
from . import sinh
from . import cosh
from . import tanh
from . import floor
from . import ceil
from . import trunc
from . import relu
from . import mod

OPERATIONS = {
    module.OPERATION.name: module.OPERATION
    for module in (
        abs, min, max, fabs, pow, sqrt, log, log10, exp,
        sin, cos, tan, asin, acos, atan, sinh, cosh, tanh, floor, ceil, trunc, relu, mod,
    )
}

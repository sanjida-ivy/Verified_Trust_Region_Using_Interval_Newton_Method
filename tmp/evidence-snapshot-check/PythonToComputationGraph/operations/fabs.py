"""Graph operation for fabs."""

from ._operation import Operation
from .abs import expand



OPERATION = Operation("fabs", expand)

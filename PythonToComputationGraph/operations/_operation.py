"""Shared definition for scalar call nodes."""
from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Operation:
    name: str
    expand: Callable | None = None
    internal_branches: Callable | None = None

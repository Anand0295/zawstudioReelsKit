from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from reelskit.delivery.profiles import Platform
from reelskit.standards import LAYOUT_SIZE, SAFE_MARGIN


@dataclass(frozen=True, slots=True)
class Element:
    """Part of the frame in layout pixels. ``y`` and ``height`` are given together, or left out."""

    name: str
    x: float
    width: float
    y: float | None = None
    height: float | None = None

    def __post_init__(self) -> None:
        if (self.y is None) != (self.height is None):
            raise ValueError(f"{self.name}: y and height must be set together")
        if self.width < 0:
            raise ValueError(f"{self.name}: width cannot be negative")
        if self.height is not None and self.height < 0:
            raise ValueError(f"{self.name}: height cannot be negative")


def violations(elements: Iterable[Element], margin: int = SAFE_MARGIN) -> list[str]:
    """List elements that leave the safe area, which allows for phones cropping the frame edges."""
    left_limit, right_limit = margin, LAYOUT_SIZE[0] - margin
    problems: list[str] = []
    for element in elements:
        left, right = element.x, element.x + element.width
        if left < left_limit:
            problems.append(f"{element.name}: left edge at {left:g} px, minimum is {left_limit} px")
        if right > right_limit:
            problems.append(f"{element.name}: right edge at {right:g} px, maximum is {right_limit} px")
    return problems


def covered(elements: Iterable[Element], platform: Platform) -> list[str]:
    """List elements that end up under the interface of a platform. Elements without a height are skipped."""
    top_limit, bottom_limit = platform.zones.top, LAYOUT_SIZE[1] - platform.zones.bottom
    app = "the apps cover" if platform.name == "all" else f"{platform.name} covers"
    problems: list[str] = []
    for element in elements:
        if element.y is None or element.height is None:
            continue
        top, bottom = element.y, element.y + element.height
        if top < top_limit:
            problems.append(f"{element.name}: top edge at {top:g} px, {app} everything above {top_limit} px")
        if bottom > bottom_limit:
            problems.append(f"{element.name}: bottom edge at {bottom:g} px, {app} everything below {bottom_limit} px")
    return problems

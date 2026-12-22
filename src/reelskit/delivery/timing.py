from __future__ import annotations


def require_moment(second: float, duration: float) -> None:
    """Refuse a moment that the film does not show. NaN is refused as well."""
    if not 0 <= second < duration:
        raise ValueError(f"{second:g} s is outside the film, choose a moment from 0 to less than {duration:g} s")

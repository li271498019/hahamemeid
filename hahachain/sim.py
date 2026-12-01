"""Heading-frame helpers re-exported for training code.

The observation itself is built in rules.encode. Rotations are removed by
facing the input "up" along the dog's heading. Training mirrors left/right
with encode(..., mirror=True).
"""
from rules import (
    absolute_action,
    body_code,
    from_heading_frame,
    relative_action,
    to_heading_frame,
)

__all__ = [
    "absolute_action",
    "body_code",
    "from_heading_frame",
    "relative_action",
    "to_heading_frame",
]

"""Reusable turnaround clip; decisions about when to turn belong to the caller.

Keep the entry direction and world position fixed while playing. Mirror these
right-to-left frames for a left-to-right turn. Commit the new direction only
after TURN_DURATION, so the exact last pose joins standing/walking frame zero.
"""

TURN_SEQUENCE = tuple((frame, .1) for frame in range(8))
TURN_DURATION = sum(duration for _, duration in TURN_SEQUENCE)


def turn_frame_at(elapsed):
    """Return a clamped clip frame, holding its last pose until the caller exits."""
    end = 0.0
    for frame, duration in TURN_SEQUENCE:
        end += duration
        if elapsed < end:
            return frame
    return TURN_SEQUENCE[-1][0]

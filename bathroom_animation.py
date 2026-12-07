"""Finite litter-tray action; behaviour decisions belong to the caller."""

BATHROOM_FRAME_COUNT = 16
BATHROOM_SEQUENCE = (
    (0, .12), (1, .08), (2, .08), (3, .14), (4, .14), (5, .18),
    (6, .80), (7, .16), (6, .80), (7, .16), (6, .60),
    (8, .18), (9, .20),
    (10, .20), (11, .20), (10, .20), (11, .20),
    (10, .20), (11, .20), (12, .18),
    (13, .08), (14, .08), (15, .16),
)
BATHROOM_DURATION = sum(duration for _, duration in BATHROOM_SEQUENCE)


def bathroom_frame_at(elapsed):
    """Clamp at the exact standing endpoint instead of looping."""
    for frame, duration in BATHROOM_SEQUENCE:
        if elapsed < duration:
            return frame
        elapsed -= duration
    return BATHROOM_SEQUENCE[-1][0]

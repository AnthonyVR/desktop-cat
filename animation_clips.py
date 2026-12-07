"""Reusable, deterministic animation timing; no personality or needs decisions."""
from dataclasses import dataclass


@dataclass(frozen=True)
class AnimationClip:
    sequence: tuple
    entry_pose: str = 'standing'
    exit_pose: str = 'standing'

    @property
    def duration(self):
        return sum(duration for _, duration in self.sequence)

    def frame_at(self, elapsed):
        end = 0.0
        for frame, duration in self.sequence:
            end += duration
            if elapsed < end:
                return frame
        return self.sequence[-1][0]


STRETCH_CLIP = AnimationClip(((0, .18), (1, .16), (2, .18), (3, .25),
                              (4, .60), (5, .22), (6, .18), (7, .20)))

MEOW_CLIP = AnimationClip(((0, .18), (1, .10), (2, .12), (3, .18),
                           (4, .18), (5, .12), (6, .10), (7, .22)),
                          entry_pose='seated', exit_pose='seated')

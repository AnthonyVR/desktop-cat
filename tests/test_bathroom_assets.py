"""Asset and playback contracts for the finite litter-tray clip."""
import json
from pathlib import Path
import unittest

from PIL import Image

from bathroom_animation import (
    BATHROOM_DURATION, BATHROOM_FRAME_COUNT, BATHROOM_SEQUENCE, bathroom_frame_at,
)

ROOT = Path(__file__).resolve().parents[1]


class BathroomAssetsTests(unittest.TestCase):
    def test_exact_standing_endpoints(self):
        reference = Image.open(ROOT / 'assets/reference/standing-right.png').convert('RGBA')
        for index in (0, BATHROOM_FRAME_COUNT - 1):
            frame = Image.open(ROOT / f'assets/animations/bathroom/frame-{index:02}.png').convert('RGBA')
            self.assertEqual(frame.tobytes(), reference.tobytes())

    def test_constant_scale_transparent_unclipped_frames(self):
        report = json.loads((ROOT / 'assets/candidates/bathroom-v1/review/report.json').read_text())
        self.assertEqual(len({t['scale'] for t in report['source_transforms']}), 1)
        for index in range(BATHROOM_FRAME_COUNT):
            frame = Image.open(ROOT / f'assets/animations/bathroom/frame-{index:02}.png').convert('RGBA')
            self.assertEqual(frame.size, (512, 512))
            alpha = frame.getchannel('A')
            self.assertEqual(alpha.getextrema()[0], 0)
            self.assertGreaterEqual(alpha.getextrema()[1], 250)
            bbox = alpha.point(lambda value: 255 if value > 128 else 0).getbbox()
            self.assertGreater(bbox[0], 0)
            self.assertGreater(bbox[1], 0)
            self.assertLess(bbox[2], 512)
            self.assertLess(bbox[3], 512)

    def test_timeline_holds_squat_and_clamps_to_standing(self):
        elapsed = 0
        for frame, duration in BATHROOM_SEQUENCE:
            self.assertGreater(duration, 0)
            self.assertTrue(0 <= frame < BATHROOM_FRAME_COUNT)
            self.assertEqual(bathroom_frame_at(elapsed + duration / 2), frame)
            elapsed += duration
        self.assertAlmostEqual(elapsed, BATHROOM_DURATION)
        self.assertGreater(sum(duration for frame, duration in BATHROOM_SEQUENCE if frame in (6, 7)), 2)
        self.assertEqual(bathroom_frame_at(BATHROOM_DURATION + 10), 15)


if __name__ == '__main__':
    unittest.main()

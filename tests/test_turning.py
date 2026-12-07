"""Endpoint and grounding contracts used when attaching the turn to movement."""
import json
from pathlib import Path
import unittest

from PIL import Image, ImageOps

from turn_animation import TURN_DURATION, TURN_SEQUENCE, turn_frame_at

ROOT = Path(__file__).resolve().parents[1]


class TurnAssetsTests(unittest.TestCase):
    def test_exact_standing_joins_both_directions(self):
        reference = Image.open(ROOT / 'assets/reference/standing-right.png').convert('RGBA')
        first = Image.open(ROOT / 'assets/animations/turn/frame-00.png').convert('RGBA')
        last = Image.open(ROOT / 'assets/animations/turn/frame-07.png').convert('RGBA')
        self.assertEqual(first.tobytes(), reference.tobytes())
        self.assertEqual(last.tobytes(), ImageOps.mirror(reference).tobytes())
        self.assertEqual(ImageOps.mirror(last).tobytes(), reference.tobytes())

    def test_fixed_scale_transparent_frames_stay_grounded(self):
        manifest = json.loads((ROOT / 'assets/animations/turn/manifest.json').read_text())
        self.assertEqual(len({t['scale'] for t in manifest['transforms']}), 1)
        reference = Image.open(ROOT / 'assets/reference/standing-right.png').convert('RGBA')
        reference_ground = reference.getchannel('A').point(lambda a: 255 if a > 128 else 0).getbbox()[3]
        for index in range(8):
            with self.subTest(frame=index):
                image = Image.open(ROOT / f'assets/animations/turn/frame-{index:02}.png')
                self.assertEqual(image.mode, 'RGBA')
                self.assertEqual(image.size, (512, 512))
                alpha = image.getchannel('A')
                self.assertGreater(alpha.histogram()[0], 0)
                box = alpha.point(lambda a: 255 if a > 128 else 0).getbbox()
                self.assertGreater(box[0], 0)
                self.assertLess(box[2], 512)
                # The reference's opaque paws end at 476; soft edge reaches 480.
                self.assertLessEqual(abs(box[3] - reference_ground), 1)

    def test_timeline_holds_endpoint_without_wrapping(self):
        self.assertAlmostEqual(TURN_DURATION, .8)
        elapsed = 0
        for frame, duration in TURN_SEQUENCE:
            self.assertEqual(turn_frame_at(elapsed + duration / 2), frame)
            elapsed += duration
        self.assertEqual(turn_frame_at(-1), 0)
        self.assertEqual(turn_frame_at(TURN_DURATION), 7)
        self.assertEqual(turn_frame_at(TURN_DURATION + 10), 7)


if __name__ == '__main__':
    unittest.main()

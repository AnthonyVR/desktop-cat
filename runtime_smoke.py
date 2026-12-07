"""Packaged-app self-test using a temporary save, never the player's cat."""
import json
from pathlib import Path
import tempfile
import traceback


def run_smoke(app, report_path):
    from gameplay import GameCat
    report = Path(report_path)
    pet = None
    try:
        with tempfile.TemporaryDirectory(prefix='desktop-cat-smoke-') as directory:
            save = Path(directory) / 'state.json'
            pet = GameCat(save_path=save)
            pet.timer.stop()
            pet.show()
            app.processEvents()
            if pet.grab().isNull():
                raise RuntimeError('Cat could not render')
            menu = pet.build_context_menu()
            labels = [action.text() for action in menu.actions()]
            menu.close()
            if not all(name in labels for name in ('Feed', 'Play', 'Pet (click and hold)')):
                raise RuntimeError('Normal care menu is incomplete')
            pet.needs.fullness, pet.needs.attention = 72, 64
            pet.close()
            pet = GameCat(save_path=save)
            pet.timer.stop()
            if (pet.needs.fullness, pet.needs.attention) != (72, 64):
                raise RuntimeError('Save did not survive relaunch')
            pet.close()
            pet = None
        report.write_text(json.dumps({'ok': True, 'platform': app.platformName()}))
        return 0
    except Exception:
        report.write_text(json.dumps({'ok': False, 'error': traceback.format_exc()}))
        return 1
    finally:
        if pet is not None:
            pet.close()

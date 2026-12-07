"""Package runtime files only; exclude saves, local environments and candidates."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'dist' / 'DesktopCat-Windows-v1.zip'
MODULES = ('cat', 'gameplay', 'behaviour', 'animation_clips', 'turn_animation',
           'bathroom_animation', 'sickness', 'sickness_color', 'play_toy',
           'happiness_meter', 'care_icons', 'runtime_smoke')
SHEETS = ('Tuxedo Cat Walk Cycle Sprite Sheet.png',
          'Tuxedo Cat Idle Animation Sprite Sheet.png',
          'Tuxedo Cat Walking to Sitting Sprite Sheet.png')

def main():
    files = [ROOT / f'{name}.py' for name in MODULES]
    files += [ROOT / name for name in (*SHEETS, 'requirements.txt')]
    for folder in ('assets/animations', 'assets/props'):
        files += sorted(p for p in (ROOT / folder).rglob('*')
                        if p.is_file() and p.suffix in ('.png', '.json'))
    OUTPUT.parent.mkdir(exist_ok=True)
    with ZipFile(OUTPUT, 'w', ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, 'DesktopCat/' + path.relative_to(ROOT).as_posix())
        for path in sorted((ROOT / 'packaging/windows').iterdir()):
            if path.suffix not in ('.bat', '.txt'):
                continue
            # Windows text files use CRLF, including when built on Linux.
            text = path.read_text().replace('\r\n', '\n').replace('\n', '\r\n')
            archive.writestr('DesktopCat/' + path.name, text.encode('utf-8'))
    with ZipFile(OUTPUT) as archive:
        assert archive.testzip() is None
        print(f'{OUTPUT} ({OUTPUT.stat().st_size / 1024**2:.1f} MB; {len(archive.namelist())} files)')

if __name__ == '__main__':
    main()

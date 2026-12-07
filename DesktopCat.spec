# Build on Windows: python -m PyInstaller --noconfirm --clean DesktopCat.spec
from pathlib import Path

root = Path(SPECPATH)
sheets = ('Tuxedo Cat Walk Cycle Sprite Sheet.png',
          'Tuxedo Cat Idle Animation Sprite Sheet.png',
          'Tuxedo Cat Walking to Sitting Sprite Sheet.png')
datas = [(str(root / name), '.') for name in sheets]
for directory in ('assets/animations', 'assets/props'):
    for path in sorted((root / directory).rglob('*')):
        if path.is_file() and path.suffix in ('.png', '.json'):
            datas.append((str(path), str(path.parent.relative_to(root))))
a = Analysis([str(root / 'cat.py')], pathex=[str(root)], binaries=[], datas=datas,
             hiddenimports=[], hookspath=[], runtime_hooks=[], excludes=[])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='DesktopCat',
          debug=False, strip=False, upx=False, console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name='DesktopCat')

"""Zip the Windows PyInstaller folder and add recipient instructions."""
from pathlib import Path
import hashlib
import shutil
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]

def main():
    folder = ROOT / 'dist/DesktopCat'
    executable = folder / 'DesktopCat.exe'
    if not executable.is_file() or executable.read_bytes()[:2] != b'MZ':
        raise SystemExit('Build DesktopCat.spec on Windows first; no Windows EXE found.')
    shutil.copyfile(ROOT / 'packaging/standalone/START HERE.txt', folder / 'START HERE.txt')
    output = ROOT / 'dist/DesktopCat-Windows.zip'
    with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
        for path in sorted(folder.rglob('*')):
            if path.is_file():
                archive.write(path, 'DesktopCat/' + path.relative_to(folder).as_posix())
    with ZipFile(output) as archive:
        if archive.testzip() is not None:
            raise RuntimeError('ZIP integrity check failed')
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix('.zip.sha256').write_text(f'{digest}  {output.name}\n')
    print(f'Created {output} ({output.stat().st_size / 1024**2:.1f} MB)')

if __name__ == '__main__':
    main()

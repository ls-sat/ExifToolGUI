"""Build a portable Windows release from source and the verified upstream ZIP."""
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from get_exiftool import ROOT, download, extract, read_lock


def collect_licenses(destination, vendor):
    destination.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / 'licenses', destination, dirs_exist_ok=True)
    exif = destination / 'ExifTool-Windows'
    exif.mkdir(exist_ok=True)
    for name in ('LICENSE', 'Licenses_Strawberry_Perl.zip', 'readme_windows.txt'):
        shutil.copy2(vendor / 'exiftool_files' / name, exif / name)
    for name in ('Pillow', 'tkinterdnd2', 'PyInstaller'):
        dist = importlib.metadata.distribution(name)
        found = []
        for file in dist.files or []:
            if any(token in file.name.lower() for token in ('license', 'copying', 'copyright')):
                source = Path(dist.locate_file(file))
                if source.is_file():
                    out = destination / name / str(file)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(source, out)
                    found.append(str(file))
        if not found:
            raise RuntimeError('Licença não localizada: ' + name)
    python_license = Path(sys.base_prefix) / 'LICENSE.txt'
    shutil.copy2(python_license, destination / 'Python-LICENSE.txt')
    tcl = Path(sys.base_prefix) / 'tcl'
    for source in tcl.rglob('license.terms'):
        out = destination / 'Tcl-Tk' / source.relative_to(tcl)
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, out)


def build():
    if os.name != 'nt' or struct.calcsize('P') != 8 or sys.version_info[:2] != (3, 11):
        raise SystemExit('Use Windows x64 e Python 3.11 x64 para esta versão.')
    lock = read_lock()
    archive = download(lock)
    work = ROOT / 'build'
    work.mkdir(exist_ok=True)
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='vendor-', dir=work) as scratch:
        vendor = extract(archive, Path(scratch) / 'unpacked', lock)
        version = subprocess.check_output([str(vendor / 'exiftool.exe'), '-ver'], timeout=30).decode().strip()
        if version != lock['version']:
            raise RuntimeError('Versão do ExifTool divergente')
        license_dir = Path(scratch) / 'licenses'
        collect_licenses(license_dir, vendor)
        subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-v'], cwd=ROOT, check=True)
        args = [sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--onefile', '--windowed',
                '--name', 'ExifToolGUI', '--icon', str(ROOT/'assets/app.ico'), '--collect-all', 'tkinterdnd2',
                '--add-data', f'{ROOT / "assets"};assets', '--add-data', f'{ROOT / "locales"};locales',
                '--add-data', f'{vendor / "exiftool.exe"};exiftool',
                '--add-data', f'{vendor / "exiftool_files"};exiftool/exiftool_files',
                '--add-data', f'{license_dir};licenses', '--add-data', f'{ROOT / "LICENSE"};.',
                '--add-data', f'{ROOT / "THIRD_PARTY_NOTICES.md"};.',
                '--specpath', str(work), '--workpath', str(work/'pyinstaller'), '--distpath', str(dist),
                str(ROOT/'exif_gui.py')]
        subprocess.run(args, cwd=ROOT, check=True)
        # Stage exactly the intended public files; never package local config/cache/build paths.
        release = Path(scratch) / 'ExifToolGUI-1.6.0-beta.1-windows-x64'
        release.mkdir()
        shutil.copy2(dist/'ExifToolGUI.exe', release/'ExifToolGUI.exe')
        for name in ('LICENSE', 'THIRD_PARTY_NOTICES.md', 'QUICKSTART.txt', 'CHANGELOG.md'):
            shutil.copy2(ROOT/name, release/name)
        shutil.copytree(license_dir, release/'licenses')
        manifest = {'app_version':'1.6.0-beta.1', 'exiftool':lock, 'python':sys.version.split()[0],
                    'packages':{name:importlib.metadata.version(name) for name in ('Pillow','tkinterdnd2','PyInstaller')}}
        (release/'BUILD-INFO.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
        output = dist/(release.name+'.zip')
        with zipfile.ZipFile(output,'w',zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(release.rglob('*')):
                if path.is_file():
                    bundle.write(path,Path(release.name)/path.relative_to(release))
        checksum = hashlib.sha256(output.read_bytes()).hexdigest()
        (dist/'SHA256SUMS.txt').write_text(f'{checksum}  {output.name}\n',encoding='ascii')
        print('Pronto:',output)


if __name__ == '__main__':
    build()

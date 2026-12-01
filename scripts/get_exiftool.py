"""Download a pinned, verified ExifTool archive. No third-party Python packages."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MAX_DOWNLOAD = 40 * 1024 * 1024
MAX_EXPANDED = 200 * 1024 * 1024


def read_lock():
    return json.loads((ROOT / 'exiftool.lock.json').read_text(encoding='utf-8-sig'))


def verify(path, expected):
    with Path(path).open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'SHA-256 divergente para {Path(path).name}. Download rejeitado.')


def download(lock=None, cache=None):
    lock = lock or read_lock()
    cache = Path(cache) if cache else ROOT / '.cache'
    cache.mkdir(parents=True, exist_ok=True)
    if Path(lock['filename']).name != lock['filename'] or not lock['url'].startswith('https://'):
        raise ValueError('Manifesto de download inválido')
    dest = cache / lock['filename']
    if dest.exists():
        verify(dest, lock['sha256'])
        return dest
    temporary = dest.with_suffix('.download')
    try:
        request = urllib.request.Request(lock['url'], headers={'User-Agent': 'ExifToolGUI-build/1.6'})
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open('wb') as output:
            if not response.url.startswith('https://'):
                raise ValueError('Redirecionamento sem HTTPS recusado')
            count = 0
            while chunk := response.read(1024 * 1024):
                count += len(chunk)
                if count > MAX_DOWNLOAD:
                    raise ValueError('Download excedeu 40 MiB')
                output.write(chunk)
        verify(temporary, lock['sha256'])
        temporary.replace(dest)
        return dest
    finally:
        temporary.unlink(missing_ok=True)


def extract(archive, target, lock=None):
    lock = lock or read_lock()
    verify(archive, lock['sha256'])
    target = Path(target).resolve()
    target.mkdir(parents=True, exist_ok=True)
    if any(target.iterdir()):
        raise ValueError('A extração exige uma pasta vazia')
    with zipfile.ZipFile(archive) as source:
        entries = source.infolist()
        if len(entries) > 10000 or sum(e.file_size for e in entries) > MAX_EXPANDED:
            raise ValueError('ZIP excede os limites de extração')
        seen = set()
        for entry in entries:
            name = entry.filename
            path = PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts or '\\' in name or ':' in name:
                raise ValueError('Caminho inseguro no ZIP')
            if stat.S_ISLNK(entry.external_attr >> 16):
                raise ValueError('Link simbólico no ZIP')
            destination = target.joinpath(*path.parts).resolve()
            if not destination.is_relative_to(target) or destination == target:
                raise ValueError('Caminho fora da pasta de extração')
            key = str(destination).casefold()
            if key in seen:
                raise ValueError('Caminho duplicado no ZIP')
            seen.add(key)
        source.extractall(target)
    package = target / f"exiftool-{lock['version']}_64"
    original = package / 'exiftool(-k).exe'
    if not original.is_file() or not (package / 'exiftool_files' / 'perl.exe').is_file():
        raise ValueError('Distribuição incompleta do ExifTool')
    original.rename(package / 'exiftool.exe')
    return package


if __name__ == '__main__':
    print(download())

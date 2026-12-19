"""Package the repository into dist/webintelligence.zip without secrets or build artifacts."""
from pathlib import Path
import zipfile

BASE_DIR = Path(__file__).resolve().parent.parent
DIST_ZIP = BASE_DIR / 'dist' / 'webintelligence.zip'

EXCLUDED_DIRS = {'.venv', '.git', '__pycache__', 'logs', 'dist', 'staticfiles', '.pytest_cache'}
EXCLUDED_FILES = {'.env'}
EXCLUDED_SUFFIXES = ('.pyc', '.sqlite3')


def is_excluded(rel_path: Path) -> bool:
    parts = rel_path.parts
    if any(part in EXCLUDED_DIRS for part in parts):
        return True
    if rel_path.name in EXCLUDED_FILES:
        return True
    if rel_path.name.endswith(EXCLUDED_SUFFIXES):
        return True
    return False


def build_package(output_path: Path = DIST_ZIP) -> dict[str, int]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output_path, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(BASE_DIR.rglob('*')):
            if path.is_dir():
                continue
            rel = path.relative_to(BASE_DIR)
            if is_excluded(rel):
                continue
            zf.write(path, rel.as_posix())

    counts = {
        '.env': 0,
        '.venv': 0,
        '.git': 0,
        '__pycache__': 0,
        '*.pyc': 0,
        'logs/': 0,
        'dist/': 0,
        'staticfiles/': 0,
        '*.sqlite3': 0,
    }
    with zipfile.ZipFile(output_path, 'r') as zf:
        for name in zf.namelist():
            parts = Path(name).parts
            if '.env' in parts:
                counts['.env'] += 1
            if '.venv' in parts:
                counts['.venv'] += 1
            if '.git' in parts:
                counts['.git'] += 1
            if '__pycache__' in parts:
                counts['__pycache__'] += 1
            if name.endswith('.pyc'):
                counts['*.pyc'] += 1
            if 'logs' in parts:
                counts['logs/'] += 1
            if 'dist' in parts:
                counts['dist/'] += 1
            if 'staticfiles' in parts:
                counts['staticfiles/'] += 1
            if name.endswith('.sqlite3'):
                counts['*.sqlite3'] += 1
    return counts


if __name__ == '__main__':
    excluded_counts = build_package()
    print(f'Created {DIST_ZIP}')
    for pattern, count in excluded_counts.items():
        print(f'{pattern}: {count}')

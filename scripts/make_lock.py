"""Build a clean temporary venv from requirements.txt and write requirements-lock.txt (UTF-8, LF)."""

from pathlib import Path
import subprocess
import sys
import tempfile
import venv


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    req_file = root / 'requirements.txt'
    lock_file = root / 'requirements-lock.txt'

    with tempfile.TemporaryDirectory(prefix='wi_lock_venv_') as tmp_dir:
        venv_dir = Path(tmp_dir) / 'venv'
        venv.create(venv_dir, with_pip=True)

        if sys.platform == 'win32':
            python_bin = venv_dir / 'Scripts' / 'python.exe'
        else:
            python_bin = venv_dir / 'bin' / 'python'

        subprocess.run(
            [str(python_bin), '-m', 'pip', 'install', '--no-cache-dir', '-r', str(req_file)],
            check=True,
        )
        freeze = subprocess.run(
            [str(python_bin), '-m', 'pip', 'freeze'],
            check=True,
            capture_output=True,
            text=True,
            encoding='utf-8',
        )

    lines = [line.strip() for line in freeze.stdout.splitlines() if line.strip()]
    content = '\n'.join(lines) + '\n'
    lock_file.write_bytes(content.encode('utf-8'))
    print(f'Wrote {len(lines)} packages to {lock_file} (UTF-8, LF).')


if __name__ == '__main__':
    main()

"""Check the actual Git index without printing credential contents."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    'possible_model_api_key': re.compile(rb'\b(?:sk|ark)-[A-Za-z0-9_-]{20,}'),
    'possible_github_token': re.compile(rb'\bgh[pousr]_[A-Za-z0-9]{30,}|\bgithub_pat_[A-Za-z0-9_]{40,}'),
    'private_key': re.compile(rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'),
}


def pinned_large_assets():
    """Only known data seeds and offline wheels may exceed the original 10 MiB cap."""
    manifest = ROOT / 'ShortTrip/config/publish-assets.json'
    if not manifest.is_file():
        return {}
    entries = json.loads(manifest.read_text(encoding='utf-8'))['assets']
    for name, row in entries.items():
        allowed = (name.startswith('ShortTrip/vendor/wheels/') and name.endswith('.whl')) or name == (
            'ShortTrip/app/ShortTrip/artifacts/data/5e0ee8a/catalog_v1_1_20261022/catalog.sqlite3.gz')
        if not allowed or row['size'] > 50 * 1024 * 1024:
            raise ValueError('Invalid pinned resource exception: ' + name)
    return entries


def main():
    top = subprocess.check_output(['git', 'rev-parse', '--show-toplevel'], cwd=ROOT, text=True).strip()
    if Path(top).resolve() != ROOT.resolve():
        raise SystemExit('This directory is not the Git repository root.')
    records = subprocess.check_output(['git', 'ls-files', '--stage', '-z'], cwd=ROOT).split(b'\0')
    failures = []
    allowed_assets = pinned_large_assets()
    total = 0
    files = 0
    # One Git process for all blobs also keeps this check usable for the full app.
    batch = subprocess.Popen(['git', 'cat-file', '--batch'], cwd=ROOT,
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    for record in records:
        if not record:
            continue
        metadata, raw_path = record.split(b'\t', 1)
        mode, blob, stage = metadata.split()
        name = raw_path.decode('utf-8')
        path = PurePosixPath(name)
        files += 1
        if stage != b'0' or mode not in (b'100644', b'100755'):
            failures.append((name, 'unexpected Git entry; possible conflict, symlink, or embedded repository'))
            continue
        if any(part in ('.git', '.venv', '__pycache__', 'node_modules') for part in path.parts):
            failures.append((name, 'environment or repository metadata'))
        if path.parts[0] in ('datasets', 'tmp') or name.startswith('reproduction/runs/'):
            failures.append((name, 'local data or raw experiment records'))
        if (path.name.startswith('.env') and path.name != '.env.example') or path.name == 'config.env':
            failures.append((name, 'local environment file'))
        if path.suffix.lower() in ('.pem', '.key', '.log', '.pid', '.dpapi', '.gguf') or path.name == 'translation_api_config.json':
            failures.append((name, 'local credential or log file'))
        batch.stdin.write(blob + b'\n')
        batch.stdin.flush()
        header = batch.stdout.readline().split()
        if len(header) != 3 or header[1] != b'blob':
            raise RuntimeError('Unexpected Git blob response for ' + name)
        data = batch.stdout.read(int(header[2]))
        if batch.stdout.read(1) != b'\n':
            raise RuntimeError('Incomplete Git blob response for ' + name)
        total += len(data)
        if len(data) > 10 * 1024 * 1024:
            pinned = allowed_assets.get(name)
            if not pinned or len(data) != pinned['size'] or hashlib.sha256(data).hexdigest() != pinned['sha256']:
                failures.append((name, 'file exceeds 10 MiB without a matching pinned-resource exception'))
        for kind, pattern in PATTERNS.items():
            if pattern.search(data):
                failures.append((name, kind))
    batch.stdin.close()
    batch.stdout.close()
    if batch.wait() != 0:
        failures.append(('Git blob check', 'batch reader failed'))
    for path, reason in failures:
        print(f'BLOCKED: {path}: {reason}')
    print(f'Checked {files} staged files, {total} bytes; findings: {len(failures)}.')
    return bool(failures)


if __name__ == '__main__':
    sys.exit(main())

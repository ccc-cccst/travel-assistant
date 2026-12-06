"""Restore compressed data before starting either backend."""
from pathlib import Path
import gzip
import hashlib
import json
import shutil
import tempfile


def _sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _inside(root, relative):
    relative = Path(relative)
    path = (root / relative).resolve()
    if relative.is_absolute() or not path.is_relative_to(root) or path == root:
        raise ValueError('Resource path must stay inside this project.')
    return path


def prepare_data(project):
    project = Path(project).resolve()
    manifest = project / 'config/data-resources.json'
    if not manifest.is_file():
        return []
    restored = []
    for entry in json.loads(manifest.read_text(encoding='utf-8'))['resources']:
        target = _inside(project, entry['path'])
        compressed = _inside(project, entry['compressed_path'])
        if target.is_file():
            # Sandbox loading independently checks the complete data hash.
            continue
        if not compressed.is_file():
            raise FileNotFoundError('Bundled compressed data is missing: '+str(compressed))
        if _sha256(compressed) != entry['compressed_sha256']:
            raise ValueError('Compressed data checksum mismatch: '+compressed.name)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=target.parent, prefix=target.name+'.',
                                             suffix='.partial', delete=False) as output:
                temporary = Path(output.name)
                with gzip.open(compressed, 'rb') as source:
                    shutil.copyfileobj(source, output, length=4*1024*1024)
            if temporary.stat().st_size != entry['size'] or _sha256(temporary) != entry['sha256']:
                raise ValueError('Restored data checksum mismatch: '+target.name)
            temporary.replace(target)
            restored.append(entry['path'])
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return restored

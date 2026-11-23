"""Atomic updates to personal resume JSON files."""

import hashlib
import json
import os
import tempfile
from pathlib import Path
from threading import Lock

_write_lock = Lock()


def save_json(path, data, version):
    with _write_lock:
        current = hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None
        if current != version:
            raise ValueError("The saved data changed while you were editing. Reopen the entry and try again.")
        pending = None
        try:
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, prefix=f".{path.stem}-", suffix=".tmp", delete=False) as file:
                pending = Path(file.name)
                json.dump(data, file, ensure_ascii=False, indent=2)
                file.write("\n")
            os.replace(pending, path)
        finally:
            if pending is not None:
                pending.unlink(missing_ok=True)

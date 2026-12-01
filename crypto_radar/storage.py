"""Escrita de arquivos completos antes de substituir o destino."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def write_bytes(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False) as output:
        temporary = Path(output.name)
        try:
            output.write(content)
            output.close()
            os.replace(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def write_json(path, data, *, indent=2):
    content = json.dumps(data, ensure_ascii=False, allow_nan=False, indent=indent) + "\n"
    write_bytes(path, content.encode("utf-8"))

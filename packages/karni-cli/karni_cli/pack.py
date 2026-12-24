"""The project as a tar stream, for a server: ``python -m karni_cli.pack <project>``.

``karni deploy vps`` pipes this into ``tar -x`` over ssh. It leaves out what
``deploy/deploy.sh`` leaves out of a release (its ``copy_source``): version control,
virtual environments, local data and the ``.env`` files, so no secret of this machine
reaches the server. Python's tarfile writes it, so it is the same on every system (a
local ``tar`` differs in how it matches ``--exclude`` and in the extended attributes it
adds).
"""

from __future__ import annotations

import os
import sys
import tarfile
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

__all__ = ["files", "left_out", "pack"]

#: Left out at the top of the project only.
TOP = frozenset({".git", ".venv", "venv", "data", ".karni", "node_modules"})
#: Left out at any depth.
ANYWHERE = frozenset({"__pycache__", "node_modules", ".pytest_cache", ".ruff_cache", ".mypy_cache"})


def left_out(name: str, *, top: bool) -> bool:
    """Whether a file or folder of this name stays on this machine."""
    return (
        name in ANYWHERE
        or name.endswith(".pyc")
        or name == ".env"
        or name.startswith(".env.")
        or (top and name in TOP)
    )


def files(root: Path) -> Iterator[Path]:
    """Every path packed, relative to ``root``, folders before what they hold."""
    for folder, names, filenames in os.walk(root):
        here = Path(folder)
        top = here == root
        names[:] = sorted(name for name in names if not left_out(name, top=top))
        for name in names:
            yield (here / name).relative_to(root)
        for name in sorted(filenames):
            if not left_out(name, top=top):
                yield (here / name).relative_to(root)


def pack(root: Path, out: BinaryIO) -> int:
    """Write ``root`` as a tar stream to ``out``. Returns the number of entries."""
    count = 0
    with tarfile.open(fileobj=out, mode="w|") as tar:
        for rel in files(root):
            tar.add(root / rel, arcname=rel.as_posix(), recursive=False)
            count += 1
    return count


if __name__ == "__main__":  # pragma: no cover - run by karni deploy vps
    pack(Path(sys.argv[1]).resolve(), sys.stdout.buffer)

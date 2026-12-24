"""Reading transactions out of a statement picture.

StatementReader is the seam: start with a vision-model reader (e.g. Claude
with an image input and a JSON schema for rows), or an OCR library plus
parsing. Tests use FakeReader.
"""
from pathlib import Path
from typing import Protocol

from .schemas import FoundRow


class StatementReader(Protocol):
    async def read(self, path: Path, content_type: str) -> list[FoundRow]: ...


class NotConfiguredReader:
    async def read(self, path: Path, content_type: str) -> list[FoundRow]:
        raise RuntimeError("No statement reader configured yet")


class FakeReader:
    def __init__(self, rows: list[FoundRow], fail: bool = False):
        self._rows, self._fail = rows, fail

    async def read(self, path: Path, content_type: str) -> list[FoundRow]:
        if self._fail:
            raise RuntimeError("Couldn't read that picture")
        return list(self._rows)


def reader_ready() -> bool:
    """False until a real reader is set up, so the app can refuse a bank statement instead of storing it."""
    return not isinstance(get_reader(), NotConfiguredReader)


def get_reader() -> StatementReader:
    # TODO: return the real reader once one is chosen.
    return NotConfiguredReader()

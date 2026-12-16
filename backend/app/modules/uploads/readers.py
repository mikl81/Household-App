"""Reading transactions out of a statement picture.

StatementReader is the seam: start with a vision-model reader (e.g. Claude
with an image input and a JSON schema for rows), or an OCR library plus
parsing. Tests use FakeReader.
"""
from pathlib import Path
from typing import Protocol

from .schemas import ParsedRow


class StatementReader(Protocol):
    async def read(self, path: Path, content_type: str) -> list[ParsedRow]: ...


class NotConfiguredReader:
    async def read(self, path: Path, content_type: str) -> list[ParsedRow]:
        raise RuntimeError("No statement reader configured yet")


class FakeReader:
    def __init__(self, rows: list[ParsedRow]):
        self._rows = rows

    async def read(self, path: Path, content_type: str) -> list[ParsedRow]:
        return list(self._rows)


def get_reader() -> StatementReader:
    # TODO: return the real reader once one is chosen.
    return NotConfiguredReader()

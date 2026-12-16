"""Transaction import behind one interface.

CSV upload is the first source. A bank feed (e.g. Plaid) plugs into the same
interface later. Statement pictures go through the uploads module, which
publishes StatementParsed; the budget subscriber turns those rows into
transactions with the same dedupe rules.
"""
import csv
import hashlib
import io
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Protocol


@dataclass(frozen=True)
class ImportedRow:
    posted_on: date
    amount_cents: int
    description: str

    @property
    def external_id(self) -> str:
        key = f"{self.posted_on.isoformat()}|{self.amount_cents}|{self.description.strip().lower()}"
        return hashlib.sha256(key.encode()).hexdigest()[:32]


class ImportSource(Protocol):
    def rows(self) -> list[ImportedRow]: ...


def to_cents(raw: str) -> int:
    """'$1,234.56' -> 123456, '(12.00)' -> -1200. Never goes through float."""
    s = raw.strip().replace("$", "").replace(",", "")
    negative = s.startswith("(") and s.endswith(")")
    s = s.strip("()")
    try:
        cents = int((Decimal(s) * 100).quantize(Decimal(1)))
    except InvalidOperation as exc:
        raise ValueError(f"Not an amount: {raw!r}") from exc
    return -cents if negative else cents


class CsvImportSource:
    """CSV with columns date, description, amount (names configurable)."""

    def __init__(
        self,
        content: str,
        date_col: str = "date",
        description_col: str = "description",
        amount_col: str = "amount",
        date_format: str = "%Y-%m-%d",
    ):
        self.content = content
        self.cols = (date_col, description_col, amount_col)
        self.date_format = date_format

    def rows(self) -> list[ImportedRow]:
        date_col, desc_col, amount_col = self.cols
        out = []
        for line in csv.DictReader(io.StringIO(self.content)):
            out.append(
                ImportedRow(
                    posted_on=datetime.strptime(line[date_col].strip(), self.date_format).date(),
                    amount_cents=to_cents(line[amount_col]),
                    description=line[desc_col].strip(),
                )
            )
        return out

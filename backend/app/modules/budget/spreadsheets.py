"""The spreadsheet format for importing a budget: writes the templates and reads filled-in files.

Nothing here touches the database. A workbook has a Budget sheet and a Transactions sheet; a CSV
file holds one or the other. Which is which is told by the headings, so the order of the columns
doesn't matter and extra columns are ignored.
"""
import csv
import datetime as dt
import io
import re
import zipfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.worksheet import Worksheet

from .models import INCOME

BUDGET_COLUMNS = ["Category", "Monthly amount", "Starting month"]
TRANSACTION_COLUMNS = ["Date", "Description", "Type", "Category", "Amount"]
# The columns a sheet has to have. The others can be left out altogether.
BUDGET_NEEDS = {"category", "monthly amount"}
TRANSACTION_NEEDS = {"date", "description", "category", "amount"}
TYPES = {"spending": "Spending", "expense": "Spending", "income": "Income", "refund": "Refund"}

MAX_ROWS = 2000
MAX_BLANK_ROWS = 1000  # Excel can claim a sheet is a million rows long when only a few are filled in
MAX_COLUMNS = 50
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024
MAX_CENTS = 100_000_000_000  # a billion dollars, so a slip can't overflow the totals
HOW_TO = "How to"


class SheetError(ValueError):
    """The file as a whole can't be used. The message is shown to the person."""


@dataclass
class BudgetLine:
    where: str
    category: str
    amount_cents: int
    from_month: dt.date | None  # None = left empty


@dataclass
class TransactionLine:
    where: str
    date: dt.date
    description: str
    category: str | None  # as written; None for income, "" when left empty
    amount_cents: int  # signed as in the database: spending is negative


@dataclass
class ReadFile:
    budget: list[BudgetLine] = field(default_factory=list)
    transactions: list[TransactionLine] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)  # sheets that hold something else


# --- Reading cells ---------------------------------------------------------------------------


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    text = " ".join(str(value).split())
    # The CSV template puts ' before a name like "+Extras" so that Excel doesn't run it as a formula.
    return text[1:] if re.match(r"'[=+\-@]", text) else text


def read_cents(value: Any) -> int:
    """Reads 42.5, "$1,234.50", "-42.50" or "(42.50)" as cents."""
    if isinstance(value, bool) or isinstance(value, (dt.date, dt.time)):
        raise ValueError
    if isinstance(value, (int, float)):
        number = Decimal(str(value))
    else:
        text = _text(value).replace("−", "-").replace(" ", "")
        negative = text.startswith("(") and text.endswith(")")
        text = text[1:-1] if negative else text
        m = re.fullmatch(r"(-?)\$?(-?)((?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d*)?|\.\d+)", text, re.ASCII)
        if not m or (m[1] and m[2]):
            raise ValueError
        number = Decimal(m[3].replace(",", ""))
        if negative or m[1] or m[2]:
            number = -number
    if not number.is_finite() or abs(number) * 100 > MAX_CENTS:
        raise ValueError
    return int((number * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def _parse(value: Any, formats: Iterable[str]) -> dt.date:
    if isinstance(value, dt.datetime):
        found = value.date()
    elif isinstance(value, dt.date):
        found = value
    else:
        text = _text(value)
        for f in formats:
            try:
                found = dt.datetime.strptime(text, f).date()
                break
            except ValueError:
                continue
        else:
            raise ValueError
    if not 2000 <= found.year <= 2100:
        raise ValueError
    return found


DATE_FORMATS = ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y-%m-%d %H:%M:%S", "%b %d, %Y", "%B %d, %Y")
# Excel rewrites 2026-12 in a CSV file as Dec-26 when it saves it.
MONTH_FORMATS = ("%Y-%m", "%m/%Y", "%B %Y", "%b %Y", "%b-%y", *DATE_FORMATS)


def read_date(value: Any) -> dt.date:
    return _parse(value, DATE_FORMATS)


def read_month(value: Any) -> dt.date:
    return _parse(value, MONTH_FORMATS).replace(day=1)


# --- Reading rows ----------------------------------------------------------------------------


def _budget_line(where: str, row: dict[str, Any]) -> BudgetLine:
    category = _text(row.get("category"))
    if not category:
        raise ValueError("the category is missing")
    if len(category) > 80:
        raise ValueError("the category name is too long")
    if category.lower() == INCOME.lower():
        raise ValueError("Income doesn't get a monthly budget. Put money you received in the transactions instead")
    if not _text(row.get("monthly amount")):
        raise ValueError(f"the monthly amount for {category} is missing. 0 is fine")
    try:
        cents = read_cents(row["monthly amount"])
    except ValueError:
        raise ValueError(f"“{_text(row['monthly amount'])}” isn't an amount. Use one like 150 or 89.99") from None
    if cents < 0:
        raise ValueError("a monthly amount can't be less than 0")
    month = None
    if _text(row.get("starting month")):
        try:
            month = read_month(row["starting month"])
        except ValueError:
            raise ValueError(f"“{_text(row['starting month'])}” isn't a month. Use one like 2026-12") from None
    return BudgetLine(where, category, cents, month)


def _transaction_line(where: str, row: dict[str, Any]) -> TransactionLine:
    if not _text(row.get("date")):
        raise ValueError("the date is missing")
    try:
        date = read_date(row["date"])
    except ValueError:
        raise ValueError(f"“{_text(row['date'])}” isn't a date. Use one like 2026-12-31 or 12/31/2026") from None
    description = _text(row.get("description"))
    if not description:
        raise ValueError("the description is missing")
    if len(description) > 255:
        raise ValueError("the description is longer than 255 characters")
    if not _text(row.get("amount")):
        raise ValueError("the amount is missing")
    try:
        cents = read_cents(row["amount"])
    except ValueError:
        raise ValueError(f"“{_text(row['amount'])}” isn't an amount. Use one like 42.50") from None
    if cents == 0:
        raise ValueError("the amount is 0")

    category = _text(row.get("category"))
    names_income = category.lower() == INCOME.lower()
    written = _text(row.get("type"))
    kind = TYPES.get(written.lower()) if written else ("Income" if names_income else "Spending")
    if kind is None:
        raise ValueError(f"“{written}” isn't a type. Use Spending, Income or Refund")
    if kind == "Income":
        if category and not names_income:
            raise ValueError(f"income doesn't have a category. Clear it, or use the type Refund for money back in {category}")
        category = None
    elif names_income:
        raise ValueError(f"the category is Income but the type is {kind}")
    if kind != "Spending" and cents < 0:
        raise ValueError(f"take the minus sign off the amount. The type already says it is {kind.lower()}")
    return TransactionLine(where, date, description, category, -abs(cents) if kind == "Spending" else cents)


def _heading(value: Any) -> str:
    return _text(value).lower().rstrip("*: ")


def _read_table(out: ReadFile, sheet: str | None, rows: Iterable[tuple]) -> None:
    """Adds one table's rows to `out`. `sheet` is its name in a workbook, None for a CSV file."""
    numbered: Iterator[tuple[int, tuple]] = enumerate(rows, start=1)
    first = next(((n, r) for n, r in numbered if any(_text(v) for v in r)), None)
    if first is None:
        return
    headings = [_heading(v) for v in first[1]]
    if BUDGET_NEEDS <= set(headings):
        read, into = _budget_line, out.budget
    elif TRANSACTION_NEEDS <= set(headings):
        read, into = _transaction_line, out.transactions
    elif sheet is None or sheet.strip().lower() in ("budget", "transactions"):
        name = "The file" if sheet is None else f"The {sheet} sheet"
        raise SheetError(
            f"{name} doesn't have the headings from the template. A budget needs {', '.join(BUDGET_COLUMNS[:2])}. "
            f"Transactions need {', '.join(c for c in TRANSACTION_COLUMNS if c != 'Type')}."
        )
    else:
        if sheet.strip().lower() != HOW_TO.lower():
            out.ignored.append(sheet)
        return
    repeated = {h for h in headings if h and headings.count(h) > 1} & {c.lower() for c in BUDGET_COLUMNS + TRANSACTION_COLUMNS}
    if repeated:
        raise SheetError(f"The heading “{sorted(repeated)[0].capitalize()}” appears twice. Keep one of them.")

    blank = 0
    for n, values in numbered:
        if not any(_text(v) for v in values):
            blank += 1
            if blank > MAX_BLANK_ROWS:
                break
            continue
        blank = 0
        where = f"Row {n}" if sheet is None else f"{sheet}, row {n}"
        try:
            into.append(read(where, dict(zip(headings, values))))
        except ValueError as exc:
            out.problems.append(f"{where}: {exc}.")
        if len(out.budget) + len(out.transactions) + len(out.problems) > MAX_ROWS:
            raise SheetError(f"That's more than {MAX_ROWS:,} rows. Split it into smaller files.")


def _csv_rows(data: bytes) -> list[tuple]:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        encoding = "utf-16"
    else:
        encoding = "utf-8-sig"
    try:
        text = data.decode(encoding)
    except UnicodeDecodeError:
        # Real UTF-8 letters around the bad bytes mean a damaged file, not another encoding.
        if encoding == "utf-16" or not data.decode(encoding, errors="ignore").isascii():
            raise SheetError("Some letters in that CSV file are damaged. Save it again as CSV UTF-8.") from None
        text = data.decode("cp1252", errors="replace")  # Excel's plain "CSV" on Windows
    if "\0" in text:
        raise SheetError("That isn't an Excel or CSV file.")
    heading = next((line for line in text.splitlines() if line.strip()), "")
    delimiter = max(",;\t", key=heading.count)
    try:
        return [tuple(r) for r in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)]
    except csv.Error:
        raise SheetError("That CSV file couldn't be read. Save it again from your spreadsheet.") from None


def read_file(data: bytes) -> ReadFile:
    """Reads a workbook or CSV file. Rows that can't be used are listed in `problems`."""
    out = ReadFile()
    if data.startswith(b"\xd0\xcf\x11\xe0"):
        raise SheetError("That is an old .xls file, or it has a password. Save it as .xlsx without a password.")
    if data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED_BYTES:
                    raise SheetError("That workbook is too big. Copy the rows into a new template.")
            book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
            try:
                for sheet in book.worksheets:
                    sheet.reset_dimensions()  # some programs write the wrong size
                    _read_table(out, sheet.title, sheet.iter_rows(values_only=True, max_col=MAX_COLUMNS))
            finally:
                book.close()
        except SheetError:
            raise
        except Exception:  # noqa: BLE001 - a damaged workbook can fail anywhere in the library
            raise SheetError("That Excel file couldn't be opened. Save it again as .xlsx, or use the template.") from None
    else:
        _read_table(out, None, _csv_rows(data))
    if not (out.budget or out.transactions or out.problems):
        raise SheetError("There are no filled-in rows in that file.")
    return out


# --- Writing the templates -------------------------------------------------------------------

BudgetRows = list[tuple[str, int]]  # each category and its monthly cents

HOW_TO_ROWS = [
    ("How to fill this in",),
    (),
    ("Fill in the Budget sheet, the Transactions sheet, or both. Then upload the file on the Budget page.",),
    ("You see everything before it is saved.",),
    (),
    ("Budget", "What goes in it", "Example"),
    ("Category", "The name of a category. A new name adds a category.", "Groceries"),
    ("Monthly amount", "How much it gets each month.", "600"),
    ("Starting month", "The first month with this amount. Leave it empty for this month.", "2026-12"),
    (),
    ("Transactions", "What goes in it", "Example"),
    ("Date", "The day the money moved.", "12/31/2026"),
    ("Description", "What it was for.", "Safeway"),
    ("Type", "Spending, Income or Refund. Leave it empty for spending.", "Spending"),
    ("Category", "One from the Budget sheet. Leave it empty for income.", "Groceries"),
    ("Amount", "How much, with no minus sign.", "42.50"),
]


def _put(sheet: Worksheet, row: int, col: int, value: Any) -> None:
    cell = sheet.cell(row, col, value)
    if isinstance(value, str):
        cell.data_type = "s"  # a name that starts with = is a name, not a formula


def _headings(sheet: Worksheet, columns: list[str], widths: list[int]) -> None:
    for i, (name, width) in enumerate(zip(columns, widths), start=1):
        cell = sheet.cell(1, i, name)
        cell.font = Font(bold=True)
        cell.fill = PatternFill("solid", fgColor="E3E8E5")
        sheet.column_dimensions[cell.column_letter].width = width
    sheet.freeze_panes = "A2"


def template_xlsx(budget: BudgetRows) -> bytes:
    book = Workbook()
    how = book.active
    how.title = HOW_TO
    for r, values in enumerate(HOW_TO_ROWS, start=1):
        for c, value in enumerate(values, start=1):
            _put(how, r, c, value)
            if r == 1 or "What goes in it" in values:
                how.cell(r, c).font = Font(bold=True, size=14 if r == 1 else 11)
    for column, width in zip("ABC", (18, 64, 16)):
        how.column_dimensions[column].width = width

    sheet = book.create_sheet("Budget")
    _headings(sheet, BUDGET_COLUMNS, [26, 18, 18])
    for r, (name, cents) in enumerate(budget, start=2):
        _put(sheet, r, 1, name)
        _put(sheet, r, 2, cents / 100)

    txs = book.create_sheet("Transactions")
    _headings(txs, TRANSACTION_COLUMNS, [14, 40, 14, 26, 14])
    kinds = DataValidation(type="list", formula1='"Spending,Income,Refund"', allow_blank=True)
    # A suggestion only: a category can also be typed in and matched up after uploading.
    names = DataValidation(type="list", formula1="Budget!$A$2:$A$200", allow_blank=True, showErrorMessage=False)
    kinds.add(f"C2:C{MAX_ROWS + 1}")
    names.add(f"D2:D{MAX_ROWS + 1}")
    txs.add_data_validation(kinds)
    txs.add_data_validation(names)
    for r in range(2, MAX_ROWS + 2):
        sheet.cell(r, 2).number_format = "#,##0.00"
        sheet.cell(r, 3).number_format = "yyyy-mm"
        txs.cell(r, 1).number_format = "yyyy-mm-dd"
        txs.cell(r, 5).number_format = "#,##0.00"

    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _csv(rows: Iterable[Iterable[str]]) -> bytes:
    out = io.StringIO(newline="")
    csv.writer(out).writerows([("'" + v if v[:1] in tuple("=+-@") else v) for v in row] for row in rows)
    return out.getvalue().encode("utf-8-sig")  # the mark makes Excel read accents correctly


def budget_csv(budget: BudgetRows) -> bytes:
    return _csv([BUDGET_COLUMNS, *((name, f"{cents / 100:.2f}", "") for name, cents in budget)])


def transactions_csv() -> bytes:
    return _csv([TRANSACTION_COLUMNS])

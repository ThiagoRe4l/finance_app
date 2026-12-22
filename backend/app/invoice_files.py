"""Fatura em qualquer formato baixado do banco — funções puras, sem banco de dados.

Decisões em `docs/importacao-fatura.md`, Fase 3 (D-Import-9 e -10). O formato sai
do **conteúdo**; tabela (CSV, Excel, HTML) é lida pelo **nome das colunas**, não
por banco. PDF e TXT sem colunas usam o leitor de linhas de `invoice_import.py`.

Como no PDF, tudo vive só em memória e nada vai para log (D-Import-2).
"""

import csv
import datetime
import html
import io
import re
import zipfile
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from html.parser import HTMLParser
from itertools import islice
from typing import Any, Iterable, List, NamedTuple, Optional, Sequence

from app.invoice_import import (
    MAX_TEXT_CHARS,
    MONTHS,
    InvoiceUnreadable,
    ParsedEntry,
    detect_bank,
    extract_text,
    installment_hint,
    is_payment_title,
    normalize_title,
    parse_invoice_text,
    year_for,
)

MAX_ROWS = 5_000
#: Planilha pode trazer milhares de linhas vazias formatadas: não contam em
#: `MAX_ROWS`, mas a varredura para aqui.
MAX_SCANNED_ROWS = 100_000
MAX_COLUMNS = 50
MAX_UNZIPPED_BYTES = 50 * 1024 * 1024
#: O teto do `title` no `confirm`.
MAX_TITLE_CHARS = 150
#: O que cabe em `Numeric(12, 2)`.
MAX_AMOUNT = Decimal("9999999999.99")
CENT = Decimal("0.01")

NOT_RECOGNISED = (
    "Arquivo não reconhecido como fatura. Envie em PDF, CSV, OFX, Excel (.xlsx ou .xls) ou TXT."
)
TOO_MANY_ROWS = "O arquivo tem mais de 5.000 linhas — não parece uma fatura."
SPREADSHEET_PASSWORD = "A planilha está protegida por senha. Salve uma cópia sem senha e envie de novo."

_OLE2 = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"

Row = Sequence[Any]


@dataclass(frozen=True)
class ParsedInvoice:
    format: str  # pdf, csv, ofx, xlsx, xls, html ou txt
    bank: str
    lines_read: int
    entries: List[ParsedEntry]


class _Signed(NamedTuple):
    """Lançamento antes de se saber qual sinal é a compra (D-Import-10)."""

    date: datetime.date
    title: str
    amount: Decimal


def parse_invoice_file(data: bytes, due_date: datetime.date) -> ParsedInvoice:
    """Reconhece o formato e lê. Levanta `InvoiceUnreadable` se não der."""
    if data[:1024].lstrip().startswith(b"%PDF"):
        return _parse_lines("pdf", extract_text(data), due_date)
    if data.startswith(b"PK\x03\x04"):
        return _require_table("xlsx", _xlsx_rows(data), due_date)
    if data.startswith(_OLE2):
        return _require_table("xls", _xls_rows(data), due_date)

    text = _decode(data)
    head = text[:2000].upper()
    if "OFXHEADER" in head or "<OFX>" in head:
        return _parse_ofx(text, due_date)
    if "<table" in text.lower():
        return _require_table("html", _html_rows(text), due_date)
    for delimiter in (";", "\t", ","):
        parsed = _parse_table("csv", _csv_rows(text, delimiter), due_date)
        if parsed is not None:
            return parsed

    if len(text) <= MAX_TEXT_CHARS:
        parsed = _parse_lines("txt", text, due_date)
        if parsed.entries:
            return parsed
    raise InvoiceUnreadable(NOT_RECOGNISED)


def _parse_lines(fmt: str, text: str, due_date: datetime.date) -> ParsedInvoice:
    bank = detect_bank(text)
    return ParsedInvoice(
        format=fmt,
        bank=bank,
        lines_read=sum(1 for line in text.splitlines() if line.strip()),
        entries=parse_invoice_text(text, due_date, bank=bank),
    )


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):  # "Texto Unicode" do Excel
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")


# --- de cada formato para linhas de células ----------------------------------


def _csv_rows(text: str, delimiter: str) -> List[Row]:
    try:
        return _limited(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter))
    except csv.Error:
        # Campo gigante ou aspas quebradas: não é CSV com este separador.
        return []


def _xlsx_rows(data: bytes) -> List[Row]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
    except (zipfile.BadZipFile, ValueError, NotImplementedError) as exc:
        raise InvoiceUnreadable(NOT_RECOGNISED) from exc
    if not any(entry.filename == "xl/workbook.xml" for entry in entries):
        raise InvoiceUnreadable(NOT_RECOGNISED)
    if sum(entry.file_size for entry in entries) > MAX_UNZIPPED_BYTES:
        raise InvoiceUnreadable("A planilha é grande demais para ser uma fatura.")

    from openpyxl import load_workbook

    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        return _limited(
            row
            for sheet in workbook.worksheets
            for row in sheet.iter_rows(max_col=MAX_COLUMNS, values_only=True)
        )
    except InvoiceUnreadable:
        raise
    except Exception as exc:  # noqa: BLE001 — planilha malformada quebra de mil jeitos
        raise InvoiceUnreadable(NOT_RECOGNISED) from exc


def _xls_rows(data: bytes) -> List[Row]:
    # XLSX com senha é um OLE2 que embrulha o pacote cifrado.
    if "EncryptedPackage".encode("utf-16-le") in data:
        raise InvoiceUnreadable(SPREADSHEET_PASSWORD)

    import xlrd

    def value(cell, datemode):
        if cell.ctype == xlrd.XL_CELL_DATE:
            try:
                return xlrd.xldate_as_datetime(cell.value, datemode)
            except (ValueError, OverflowError):
                return None
        return None if cell.ctype == xlrd.XL_CELL_ERROR else cell.value

    try:
        # `logfile`: o xlrd escreve avisos no stdout por padrão.
        book = xlrd.open_workbook(file_contents=data, logfile=io.StringIO(), ragged_rows=True)
        return _limited(
            [value(cell, book.datemode) for cell in sheet.row(index)[:MAX_COLUMNS]]
            for sheet in book.sheets()
            for index in range(sheet.nrows)
        )
    except InvoiceUnreadable:
        raise
    except Exception as exc:  # noqa: BLE001 — idem
        message = SPREADSHEET_PASSWORD if "encrypted" in str(exc).lower() else NOT_RECOGNISED
        raise InvoiceUnreadable(message) from exc


class _TableParser(HTMLParser):
    """Linhas de todas as tabelas. Tolera `</td>` e `</tr>` omitidos."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: List[List[str]] = []
        self._in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.rows.append([])
            self._in_cell = False
        elif tag in ("td", "th"):
            if not self.rows:
                self.rows.append([])
            self.rows[-1].append("")
            self._in_cell = True

    def handle_endtag(self, tag):
        if tag in ("td", "th", "tr", "table"):
            self._in_cell = False

    def handle_data(self, data):
        if self._in_cell:
            self.rows[-1][-1] += data


def _html_rows(text: str) -> List[Row]:
    parser = _TableParser()
    parser.feed(text)
    parser.close()
    return _limited(parser.rows)


def _limited(rows: Iterable[Row]) -> List[Row]:
    """As linhas com algum conteúdo, até `MAX_ROWS`."""
    kept: List[Row] = []
    for row in islice(rows, MAX_SCANNED_ROWS):
        if any(cell is not None and str(cell).strip() for cell in row):
            kept.append(row)
            if len(kept) > MAX_ROWS:
                raise InvoiceUnreadable(TOO_MANY_ROWS)
    return kept


# --- tabela ------------------------------------------------------------------


class _Columns(NamedTuple):
    date: int
    title: int
    amount: int
    installment: Optional[int]


#: Em ordem de preferência: a mais descritiva primeiro.
_TITLE_NAMES = (
    "title", "description", "descricao", "estabelecimento", "nome do estabelecimento",
    "lancamento", "lancamentos", "historico", "transacao", "movimentacao", "memo",
)
_NOT_PURCHASE_DATE = ("vencimento", "fechamento", "pagamento")
_FOREIGN_AMOUNT = ("us$", "usd", "dolar", "moeda", "original")


def _find_columns(row: Row) -> Optional[_Columns]:
    """As colunas, se a linha é o cabeçalho (D-Import-10)."""
    names = [normalize_title(cell) if isinstance(cell, str) else "" for cell in row]

    def first(matches) -> Optional[int]:
        return next((i for i, name in enumerate(names) if matches(name)), None)

    date = first(
        lambda n: n in ("date", "dia")
        or (re.match(r"data\b", n) and not any(word in n for word in _NOT_PURCHASE_DATE))
    )
    title = next((names.index(known) for known in _TITLE_NAMES if known in names), None)
    if title is None:
        title = first(lambda n: n.startswith("descricao "))
    amounts = [
        i for i, name in enumerate(names)
        if (name in ("amount", "value") or re.match(r"valor\b", name))
        and not any(word in name for word in _FOREIGN_AMOUNT)
    ]
    amount = next((i for i in amounts if "r$" in names[i]), amounts[0] if amounts else None)
    if date is None or title is None or amount is None:
        return None
    return _Columns(date, title, amount, first(lambda n: n in ("parcela", "parcelas")))


def _require_table(fmt: str, rows: List[Row], due_date: datetime.date) -> ParsedInvoice:
    parsed = _parse_table(fmt, rows, due_date)
    if parsed is None:
        raise InvoiceUnreadable(
            "Não encontrei as colunas de data, descrição e valor neste arquivo. "
            "Tente baixar a fatura em PDF, CSV ou OFX."
        )
    return parsed


def _parse_table(fmt: str, rows: List[Row], due_date: datetime.date) -> Optional[ParsedInvoice]:
    """`None` se nenhuma linha é um cabeçalho reconhecível."""
    columns: Optional[_Columns] = None
    bank = "generic"
    found: List[_Signed] = []
    for index, row in enumerate(rows):
        header = _find_columns(row)
        if header is not None:
            if columns is None:
                bank = _table_bank(rows[:index], row)
            columns = header  # pode se repetir, um por cartão
            continue
        if columns is None:
            continue
        entry = _parse_row(row, columns, due_date)
        if entry is not None:
            found.append(entry)
    if columns is None:
        return None
    return ParsedInvoice(fmt, bank, len(rows), _to_entries(found, due_date, tie_is_negative=False))


def _table_bank(before: List[Row], header: Row) -> str:
    """O banco só pelo que vem antes do cabeçalho: nas linhas há nome de loja."""
    if [normalize_title(str(cell)) for cell in header] == ["date", "title", "amount"]:
        return "nubank"  # o CSV do Nubank não traz o nome do banco
    return detect_bank("\n".join(" ".join(str(c) for c in row if c is not None) for row in before))


def _parse_row(row: Row, columns: _Columns, due_date: datetime.date) -> Optional[_Signed]:
    def cell(index: Optional[int]) -> Any:
        return row[index] if index is not None and index < len(row) else None

    date = _to_date(cell(columns.date), due_date)
    title = " ".join(str(cell(columns.title) or "").split())
    amount = _to_amount(cell(columns.amount))
    if date is None or not title or not amount:
        return None

    suffix = ""
    installment = re.search(r"\b([0-9]{1,2})\s*(?:/|de)\s*([0-9]{1,2})\s*$", str(cell(columns.installment) or ""))
    if installment and installment_hint(title) is None:
        suffix = f" - Parcela {installment[1]}/{installment[2]}"
    return _Signed(date, title[: MAX_TITLE_CHARS - len(suffix)] + suffix, amount)


def _to_entries(
    found: List[_Signed], due_date: datetime.date, *, tie_is_negative: bool
) -> List[ParsedEntry]:
    """Decide qual sinal é a compra (D-Import-10): o contrário do sinal do
    pagamento; sem pagamento, o da maioria."""
    def balance(rows: Iterable[_Signed]) -> int:
        return sum(1 if row.amount > 0 else -1 for row in rows)

    payments = balance(row for row in found if is_payment_title(row.title))
    majority = balance(row for row in found if not is_payment_title(row.title))
    if payments:
        expense_is_negative = payments > 0
    elif majority:
        expense_is_negative = majority < 0
    else:
        expense_is_negative = tie_is_negative

    entries = []
    for row in found:
        hint = installment_hint(row.title)
        entries.append(ParsedEntry(
            # D-Import-5: a parcela é cobrada nesta fatura.
            date=due_date if hint else row.date,
            title=row.title,
            amount=abs(row.amount),
            type="SAÍDA" if (row.amount < 0) == expense_is_negative else "ENTRADA",
            installment_hint=hint,
            is_payment=is_payment_title(row.title),
        ))
    return entries


# --- OFX ---------------------------------------------------------------------


def _parse_ofx(text: str, due_date: datetime.date) -> ParsedInvoice:
    """Regex, e não parser de XML: o OFX 1.x é SGML, com tag folha sem fechar."""
    def leaf(block: str, tag: str) -> str:
        match = re.search(rf"<{tag}>([^<\r\n]*)", block, re.IGNORECASE)
        return " ".join(html.unescape(match[1]).split()) if match else ""

    head, *blocks = re.split(r"<STMTTRN>", text, flags=re.IGNORECASE)
    if len(blocks) > MAX_ROWS:
        raise InvoiceUnreadable(TOO_MANY_ROWS)

    found = []
    for block in blocks:
        block = re.split(r"</STMTTRN>", block, maxsplit=1, flags=re.IGNORECASE)[0]
        day = re.match(r"([0-9]{4})([0-9]{2})([0-9]{2})", leaf(block, "DTPOSTED"))
        date = _valid_date(int(day[1]), int(day[2]), int(day[3])) if day else None
        title = leaf(block, "MEMO") or leaf(block, "NAME")
        amount = _ofx_amount(leaf(block, "TRNAMT"))
        if date and title and amount:
            found.append(_Signed(date, title[:MAX_TITLE_CHARS], amount))
    return ParsedInvoice(
        format="ofx",
        bank=detect_bank(leaf(head, "ORG")),
        lines_read=len(blocks),
        entries=_to_entries(found, due_date, tie_is_negative=True),
    )


def _ofx_amount(raw: str) -> Optional[Decimal]:
    """No OFX o separador único é sempre o decimal ("12.500" são 12,50)."""
    if re.fullmatch(r"[-+]?[0-9]{1,12}(?:[.,][0-9]{1,6})?", raw):
        return _in_range(Decimal(raw.replace(",", ".")))
    return _to_amount(raw)


# --- células -----------------------------------------------------------------

_AMOUNT = re.compile(
    r"([-+]?)([0-9]{1,3}(?:[.,][0-9]{3})+(?:[.,][0-9]{1,2})?|[0-9]{1,12}(?:[.,][0-9]{1,2})?)(-?)"
)


def _in_range(value: Decimal) -> Optional[Decimal]:
    return value.quantize(CENT, ROUND_HALF_UP) if abs(value) <= MAX_AMOUNT else None


def _to_amount(value: Any) -> Optional[Decimal]:
    """Valor com sinal, ou `None` se a célula não é um valor."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        # Via `str`: `Decimal(12.1)` traria o erro binário do float da planilha.
        number = Decimal(str(value))
        return _in_range(number) if number.is_finite() else None

    raw = re.sub(r"R\$|\s", "", str(value), flags=re.IGNORECASE).replace("\u2212", "-")
    match = _AMOUNT.fullmatch(raw)
    if not match or (match[1] and match[3]):
        return None
    digits = match[2]
    # O último separador só é decimal se seguido de 1 ou 2 dígitos.
    decimal = re.search(r"[.,]([0-9]{1,2})$", digits)
    whole = digits[: decimal.start()] if decimal else digits
    number = Decimal(re.sub(r"[.,]", "", whole) + "." + (decimal[1] if decimal else "0"))
    return _in_range(-number if "-" in (match[1], match[3]) else number)


def _valid_date(year: int, month: int, day: int) -> Optional[datetime.date]:
    # 1900–2200: a mesma faixa que o `confirm` aceita.
    try:
        return datetime.date(year, month, day) if 1900 <= year <= 2200 else None
    except ValueError:
        return None


def _to_date(value: Any, due_date: datetime.date) -> Optional[datetime.date]:
    if isinstance(value, datetime.date):  # inclui `datetime`
        return _valid_date(value.year, value.month, value.day)
    if not isinstance(value, str):
        return None
    raw = value.strip()

    if match := re.match(r"([0-9]{4})-([0-9]{2})-([0-9]{2})(?![0-9])", raw):
        return _valid_date(int(match[1]), int(match[2]), int(match[3]))
    if match := re.match(r"([0-9]{1,2})[/-]([0-9]{1,2})(?:[/-]([0-9]{4}|[0-9]{2}))?(?![0-9/-])", raw):
        day, month, year = int(match[1]), int(match[2]), match[3]
    elif match := re.match(r"([0-9]{1,2})[\s/-]+([A-Za-z]{3})[a-z]*\.?(?:[\s/-]+([0-9]{4}|[0-9]{2}))?$", raw):
        day, month, year = int(match[1]), MONTHS.get(match[2].casefold(), 0), match[3]
    else:
        return None
    if year is None:
        return _valid_date(year_for(month, due_date), month, day)
    return _valid_date(int(year) + (2000 if len(year) == 2 else 0), month, day)

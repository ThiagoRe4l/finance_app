"""Fatura em CSV, OFX, Excel e TXT — `docs/importacao-fatura.md`, Fase 3.

Escrito **antes** da implementação (22/12/2026). Tudo passa pela rota: hoje ela
recusa `application/octet-stream` com 415, e esse é o vermelho esperado.
Lançamentos inventados; só o **formato** do CSV do Nubank veio de arquivo real.
"""

from decimal import Decimal

import pytest

from tests.conftest import money
from tests.invoice_file_fixture import NUBANK_CSV, XLS, make_ofx, make_xlsx
from tests.pdf_fixture import make_pdf

DUE = "2027-01-10"


def send(client, account_id, body, due=DUE):
    return client.post(
        "/api/imports/invoice/preview",
        params={"due_date": due, "account_id": account_id},
        content=body.encode("utf-8") if isinstance(body, str) else body,
        headers={"Content-Type": "application/octet-stream"},
    )


def read(client, account_id, body, due=DUE):
    response = send(client, account_id, body, due)
    assert response.status_code == 200, response.text
    return response.json()


def rows(body):
    # O dia da linha: `purchase_date` no crédito, `date` no resto (CR-5).
    return [(i["purchase_date"] or i["date"], i["title"], money(i["amount"]), i["type"]) for i in body["items"]]


# --- CSV ---------------------------------------------------------------------


def test_nubank_csv(client, default_account):
    body = read(client, default_account, NUBANK_CSV)
    assert (body["format"], body["bank"], body["lines_read"]) == ("csv", "nubank", 5)
    assert rows(body) == [
        ("2026-12-21", "Padaria Exemplo", Decimal("16.97"), "SAÍDA"),
        # Parcela vai para o vencimento (D-Import-5).
        ("2027-01-10", "Oficina Exemplo - Parcela 1/2", Decimal("147.00"), "SAÍDA"),
        ("2026-12-09", "Pagamento recebido", Decimal("3000.17"), "ENTRADA"),
        ("2026-12-08", "Estorno Loja Exemplo", Decimal("20.00"), "ENTRADA"),
    ]
    assert body["items"][1]["installment_hint"] == {"current": 1, "total": 2}
    assert [i["selected"] for i in body["items"]] == [True, True, False, True]


def test_csv_with_dot_decimal(client, default_account):
    body = read(client, default_account, "date,title,amount\n2026-12-21,Padaria,1016.97\n")
    assert money(body["items"][0]["amount"]) == Decimal("1016.97")


def test_csv_keeps_the_year_of_the_file(client, default_account):
    body = read(client, default_account, "date,title,amount\n2025-11-30,Padaria,10.00\n")
    assert body["items"][0]["purchase_date"] == "2025-11-30"


def test_semicolon_csv_with_summary_brl_column_and_installments(client, default_account):
    """Resumo antes do cabeçalho, Windows-1252, US$ e R$, e parcela em coluna."""
    text = (
        "Fatura do cartão;;;;\n;;;;\n"
        "Data de Compra;Descrição;Parcela;Valor (em US$);Valor (em R$)\n"
        "15/12/2026;PADARIA SÃO JOÃO;Única;0;12,50\n"
        "03/11/2026;LOJA X;2/6;0;1.150,00\n"
        "Total;;;;1.162,50\n"
    )
    body = read(client, default_account, text.encode("cp1252"))
    assert rows(body) == [
        ("2026-12-15", "PADARIA SÃO JOÃO", Decimal("12.50"), "SAÍDA"),
        ("2027-01-10", "LOJA X - Parcela 2/6", Decimal("1150.00"), "SAÍDA"),
    ]


@pytest.mark.parametrize("prefix,sep", [("\ufeff", ","), ("", "\t")])
def test_csv_bom_and_tab(client, default_account, prefix, sep):
    text = prefix + sep.join(["Data", "Lançamento", "Valor"]) + "\n" + sep.join(["15/12/2026", "Padaria", "R$ 10.00"])
    body = read(client, default_account, text)
    assert rows(body) == [("2026-12-15", "Padaria", Decimal("10.00"), "SAÍDA")]


def test_date_without_year_uses_the_due_date(client, default_account):
    body = read(client, default_account, "Data;Descrição;Valor\n15/12;Padaria;10,00\n")
    assert body["items"][0]["purchase_date"] == "2026-12-15"


@pytest.mark.parametrize(
    "raw,amount,kind",
    [
        ("-1.234,56", "1234.56", "ENTRADA"),
        ("R$ -10,00", "10.00", "ENTRADA"),
        ("10,00-", "10.00", "ENTRADA"),
        ("\u2212 10,00", "10.00", "ENTRADA"),
        ("1.234", "1234.00", "SAÍDA"),
    ],
)
def test_amount_variants(client, default_account, raw, amount, kind):
    text = f"Data;Descrição;Valor\n14/12/2026;A;1,00\n14/12/2026;B;1,00\n15/12/2026;Loja;{raw}\n"
    item = read(client, default_account, text)["items"][2]
    assert (money(item["amount"]), item["type"]) == (Decimal(amount), kind)


def test_purchases_written_as_negative_are_expenses(client, default_account):
    """Sem pagamento na fatura, o sinal da maioria é o da compra."""
    text = "Data;Descrição;Valor\n14/12/2026;A;-10,00\n15/12/2026;B;-20,00\n16/12/2026;Estorno;5,00\n"
    assert [r[3] for r in rows(read(client, default_account, text))] == ["SAÍDA", "SAÍDA", "ENTRADA"]


def test_payment_sign_wins_over_the_majority(client, default_account):
    """Fatura com mais estornos que compras: o pagamento diz qual sinal é crédito."""
    text = (
        "Data;Descrição;Valor\n14/12/2026;Loja;10,00\n15/12/2026;Estorno A;-1,00\n"
        "15/12/2026;Estorno B;-2,00\n16/12/2026;Pagamento recebido;-50,00\n"
    )
    assert [r[3] for r in rows(read(client, default_account, text))] == ["SAÍDA", "ENTRADA", "ENTRADA", "ENTRADA"]


def test_csv_with_only_the_header_is_empty_not_an_error(client, default_account):
    assert read(client, default_account, "date,title,amount\n")["items"] == []


# --- OFX -----------------------------------------------------------------------


@pytest.mark.parametrize("xml", [False, True])
def test_ofx(client, default_account, xml):
    data = make_ofx([
        ("20261215", "-12.50", "PADARIA SÃO JOÃO &amp; CIA"),
        ("20261203", "-99.90", "LOJA X - Parcela 2/6"),
        ("20261209", "3000.17", "Pagamento recebido"),
    ], xml=xml)
    body = read(client, default_account, data)
    assert (body["format"], body["bank"]) == ("ofx", "nubank")
    assert rows(body) == [
        ("2026-12-15", "PADARIA SÃO JOÃO & CIA", Decimal("12.50"), "SAÍDA"),
        ("2027-01-10", "LOJA X - Parcela 2/6", Decimal("99.90"), "SAÍDA"),
        ("2026-12-09", "Pagamento recebido", Decimal("3000.17"), "ENTRADA"),
    ]


# --- Excel -----------------------------------------------------------------------

SHEET = [
    ["Fatura do cartão"],
    ["Data", "Lançamento", "Valor"],
    [("date", 46371), "PADARIA", 12.5],  # 46371 = 15/12/2026
    ["16/12/2026", "MERCADO", "1.234,56"],
    ["Total", "", 1247.06],
]
SHEET_ROWS = [
    ("2026-12-15", "PADARIA", Decimal("12.50"), "SAÍDA"),
    ("2026-12-16", "MERCADO", Decimal("1234.56"), "SAÍDA"),
]


def test_xlsx(client, default_account):
    body = read(client, default_account, make_xlsx(SHEET))
    assert body["format"] == "xlsx"
    assert rows(body) == SHEET_ROWS


def test_xls(client, default_account):
    body = read(client, default_account, XLS.read_bytes())
    assert body["format"] == "xls"
    assert rows(body) == SHEET_ROWS


def test_xls_that_is_really_an_html_table(client, default_account):
    html = (
        "<html><table><tr><th>Data</th><th>Descri&ccedil;&atilde;o</th><th>Valor</th></tr>"
        "<tr><td>15/12/2026</td><td>PADARIA</td><td>12,50</td></tr></table></html>"
    )
    body = read(client, default_account, html)
    assert body["format"] == "html"
    assert rows(body) == [("2026-12-15", "PADARIA", Decimal("12.50"), "SAÍDA")]


def test_xlsx_that_expands_too_much_is_422(client, default_account):
    bomb = make_xlsx(SHEET, extra_entry=("xl/media/x.bin", b"0" * (51 * 1024 * 1024)))
    response = send(client, default_account, bomb)
    assert response.status_code == 422
    assert "grande" in response.json()["detail"]


# --- TXT, PDF e recusas -------------------------------------------------------------


def test_txt_uses_the_line_reader(client, default_account):
    body = read(client, default_account, "Banco Exemplo\n15/12 PADARIA 12,50\n")
    assert body["format"] == "txt"
    assert rows(body) == [("2026-12-15", "PADARIA", Decimal("12.50"), "SAÍDA")]


def test_pdf_is_recognised_by_content(client, default_account):
    body = read(client, default_account, make_pdf(["15/12 PADARIA 12,50"]))
    assert body["format"] == "pdf"
    assert len(body["items"]) == 1


@pytest.mark.parametrize("data", [b"", b"uma carta qualquer", b"\x89PNG\r\n\x1a\n\x00\x00", b"PK\x03\x04quebrado"])
def test_unknown_or_broken_file_is_422_naming_the_formats(client, default_account, data):
    response = send(client, default_account, data)
    assert response.status_code == 422
    for name in ("PDF", "CSV", "OFX", "Excel"):
        assert name in response.json()["detail"]


def test_password_protected_pdf_says_so(client, default_account):
    import io

    from pypdf import PdfReader, PdfWriter

    writer = PdfWriter(clone_from=PdfReader(io.BytesIO(make_pdf(["15/12 PADARIA 12,50"]))))
    writer.encrypt("12345", algorithm="RC4-128")
    out = io.BytesIO()
    writer.write(out)
    response = send(client, default_account, out.getvalue())
    assert response.status_code == 422
    assert "senha" in response.json()["detail"]


def test_more_than_5000_rows_is_422(client, default_account):
    text = "date,title,amount\n" + "2026-12-15,Padaria,1.00\n" * 5001
    response = send(client, default_account, text)
    assert response.status_code == 422
    assert "5.000" in response.json()["detail"]


# --- Escritos **depois** da implementação (22/12/2026), na revisão -------------------


def test_ofx_amount_with_three_decimals_is_not_thousands(client, default_account):
    body = read(client, default_account, make_ofx([("20261215", "-12.500", "PADARIA")]))
    assert money(body["items"][0]["amount"]) == Decimal("12.50")


def test_password_protected_spreadsheet_says_so(client, default_account):
    data = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + "EncryptedPackage".encode("utf-16-le")
    response = send(client, default_account, data)
    assert response.status_code == 422
    assert "senha" in response.json()["detail"]


def test_amount_beyond_the_money_column_is_ignored_not_500(client, default_account):
    body = read(client, default_account, f"date,title,amount\n2026-12-15,Loja,{'9' * 40}\n")
    assert body["items"] == []

"""Quanto saiu no crédito e no débito — `docs/credito.md`, CR-7.

Escrito **antes** da implementação (23/12/2026). Hoje tudo falha por `KeyError:
'payment_split'`: o campo ainda não existe em `GET /dashboard/summary`.

`split()` confere em **toda** leitura a regra inegociável da CR-7
(`credit + debit == total_expenses`), então cada cenário abaixo também a testa.
Relógio travado em 23/12/2026, para os meses serem literais.
"""

import datetime
from decimal import Decimal

import pytest

from tests.conftest import installment_payload, money

UTC = datetime.timezone.utc
DEC, JAN = "2026-12", "2027-01"
FIELDS = {"credit", "credit_purchases", "credit_installments", "debit", "credit_later"}


@pytest.fixture(autouse=True)
def _today(time_machine):
    time_machine.move_to(datetime.datetime(2026, 12, 23, 12, tzinfo=UTC), tick=False)


@pytest.fixture(name="ids")
def ids_fixture(default_account, default_category):
    return {"account_id": default_account, "category_id": default_category["id"]}


def split(client, period=DEC):
    response = client.get("/api/dashboard/summary", params={"period": period})
    assert response.status_code == 200, response.text
    body = response.json()
    raw = body["payment_split"]
    assert set(raw) == FIELDS
    values = {key: money(value) for key, value in raw.items()}
    for key, value in values.items():
        assert value.as_tuple().exponent == -2, f"{key} sem duas casas: {raw[key]!r}"
    assert values["credit"] + values["debit"] == money(body["total_expenses"])
    assert values["credit_purchases"] + values["credit_installments"] == values["credit"]
    return values


def expect(client, period=DEC, **amounts):
    """Os campos citados têm o valor pedido; os outros são zero."""
    wanted = {key: Decimal(amounts.get(key, "0.00")) for key in FIELDS}
    assert split(client, period) == wanted


def post(client, ids, amount, date, purchase_date=None, **fields):
    payload = {"title": "Compra", "type": "SAÍDA", "amount": amount, "date": date, **ids, **fields}
    if purchase_date:
        payload["purchase_date"] = purchase_date
    response = client.post("/api/transactions", json=payload)
    assert response.status_code == 201, response.text
    assert response.json()["purchase_date"] == purchase_date
    return response.json()


def installment(client, ids, **overrides):
    response = client.post("/api/installments", json=installment_payload(
        ids["account_id"], ids["category_id"], **overrides))
    assert response.status_code == 201, response.text
    return response.json()


def subscribe(client, ids, first_charge_date):
    response = client.post("/api/subscriptions", json={
        "title": "Streaming", "amount": "49.90", "first_charge_date": first_charge_date, **ids})
    assert response.status_code == 201, response.text


# --- contrato -------------------------------------------------------------------


def test_empty_database_returns_two_decimal_zeros(client):
    body = client.get("/api/dashboard/summary").json()
    assert body["payment_split"] == dict.fromkeys(FIELDS, "0.00")


def test_default_period_is_the_current_month(client, ids):
    post(client, ids, "30.00", "2026-12-05")
    summary = client.get("/api/dashboard/summary").json()
    assert money(summary["payment_split"]["debit"]) == Decimal("30.00")


# --- débito ---------------------------------------------------------------------


def test_plain_outflow_is_debit(client, ids):
    post(client, ids, "120.10", "2026-12-05")
    post(client, ids, "0.20", "2026-12-06")
    expect(client, debit="120.30")


def test_posted_subscription_is_debit(client, ids):
    subscribe(client, ids, "2026-12-10")  # já cobrada: é linha no extrato
    [row] = client.get("/api/transactions", params={"period": DEC}).json()
    assert row["title"] == "Streaming"
    expect(client, debit="49.90")


def test_projected_subscription_is_debit(client, ids):
    subscribe(client, ids, "2026-12-28")  # ainda não aconteceu: só projeção
    assert client.get("/api/transactions", params={"period": DEC}).json() == []
    expect(client, debit="49.90")
    expect(client, JAN, debit="49.90")


def test_shared_expense_part_is_debit(client_as):
    ana, bia = client_as("ana@example.com"), client_as("bia@example.com")
    for person in (ana, bia):
        assert person.get("/api/auth/me").status_code == 200
    response = ana.post("/api/shared-expenses", json={
        "title": "Pizza", "amount": "100.00", "date": "2026-12-20",
        "account_id": ana.get("/api/accounts").json()[0]["id"],
        "category_id": ana.get("/api/categories").json()[0]["id"],
        "participants": ["bia@example.com"],
    })
    assert response.status_code == 201, response.text
    expect(ana, debit="50.00")
    expect(bia, debit="50.00")


# --- crédito --------------------------------------------------------------------


def test_purchase_counts_as_credit_in_the_invoice_month(client, ids):
    post(client, ids, "200.00", "2027-01-10", "2026-12-22")
    expect(client, JAN, credit="200.00", credit_purchases="200.00")


def test_generated_installment_is_credit_without_purchase_date(client, ids):
    installment(client, ids)  # parcela 2 de 12, R$ 500, vence hoje
    expect(client, credit="500.00", credit_installments="500.00")
    expect(client, JAN, credit="500.00", credit_installments="500.00")


def test_linked_installment_with_purchase_date_is_not_a_purchase(client, ids):
    """`installment_id` vence `purchase_date`: senão contaria duas vezes."""
    owner = installment(client, ids, current_due_date="2026-06-10", current_installment=1,
                        total_installments=1)
    post(client, ids, "80.00", "2026-12-10", "2026-11-20", installment_id=owner["id"])
    expect(client, credit="80.00", credit_installments="80.00")


def test_everything_together(client, ids):
    post(client, ids, "70.00", "2026-12-05")
    post(client, ids, "110.05", "2026-12-10", "2026-11-22")
    post(client, ids, "33.33", "2027-01-10", "2026-12-22")
    post(client, ids, "6000.00", "2026-12-01", type="ENTRADA")
    installment(client, ids)
    subscribe(client, ids, "2026-12-28")
    expect(client, credit="610.05", credit_purchases="110.05", credit_installments="500.00",
           debit="119.90", credit_later="33.33")


def test_refund_on_the_invoice_does_not_reduce_credit(client, ids):
    post(client, ids, "200.00", "2027-01-10", "2026-12-22")
    post(client, ids, "50.00", "2027-01-10", "2026-12-23", type="ENTRADA")
    expect(client, JAN, credit="200.00", credit_purchases="200.00")
    expect(client, credit_later="200.00")


# --- credit_later ---------------------------------------------------------------


def test_credit_later_boundaries_are_half_open(client, ids):
    """Comprada no último dia do mês, fatura no primeiro dia do seguinte."""
    post(client, ids, "10.00", "2027-01-01", "2026-12-31")
    post(client, ids, "20.00", "2027-01-01", "2026-12-01")
    post(client, ids, "40.00", "2026-12-31", "2026-12-31")   # sai ainda em dezembro
    post(client, ids, "80.00", "2027-01-10", "2026-11-30")   # comprada antes
    post(client, ids, "160.00", "2027-02-10", "2027-01-01")  # comprada depois
    expect(client, credit="40.00", credit_purchases="40.00", credit_later="30.00")


def test_credit_later_in_a_range_ignores_what_is_billed_inside_it(client, ids):
    post(client, ids, "10.00", "2026-12-10", "2026-11-15")
    post(client, ids, "20.00", "2027-01-10", "2026-12-15")
    expect(client, "2026-11", credit_later="10.00")
    expect(client, "2026-11..2026-12", credit="10.00", credit_purchases="10.00", credit_later="20.00")
    expect(client, "2026-11..2027-01", credit="30.00", credit_purchases="30.00")
    expect(client, "2026", credit="10.00", credit_purchases="10.00", credit_later="20.00")


def test_credit_later_alone_does_not_enter_the_expenses(client, ids):
    post(client, ids, "90.00", "2027-01-10", "2026-12-22")
    summary = client.get("/api/dashboard/summary", params={"period": DEC}).json()
    assert money(summary["payment_split"]["credit_later"]) == Decimal("90.00")
    assert money(summary["total_expenses"]) == Decimal("0.00")
    assert summary["recent_transactions"] == []


# --- isolamento por dono --------------------------------------------------------


def test_each_owner_sees_only_their_own_split(client_as):
    def ids_of(person):
        return {"account_id": person.get("/api/accounts").json()[0]["id"],
                "category_id": person.get("/api/categories").json()[0]["id"]}

    ana, bia = client_as("ana@example.com"), client_as("bia@example.com")
    ana_ids, bia_ids = ids_of(ana), ids_of(bia)
    post(ana, ana_ids, "7.00", "2026-12-05")
    post(ana, ana_ids, "11.00", "2026-12-10", "2026-11-22")
    post(ana, ana_ids, "13.00", "2027-01-10", "2026-12-22")
    installment(ana, ana_ids)
    subscribe(ana, ana_ids, "2026-12-28")
    post(bia, bia_ids, "3.00", "2026-12-05")

    expect(bia, debit="3.00")
    expect(ana, credit="511.00", credit_purchases="11.00", credit_installments="500.00",
           debit="56.90", credit_later="13.00")

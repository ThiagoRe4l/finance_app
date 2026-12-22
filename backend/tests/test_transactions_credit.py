"""Débito ou crédito — `docs/credito.md`, etapa 1 (banco e API).

Escrito **antes** da implementação (22/12/2026). Hoje o POST ignora
`purchase_date` em silêncio e o PATCH o recusa com 422; por isso os testes
conferem primeiro que o campo **voltou** na resposta, senão as somas passariam
por `date` já ser o que conta.
"""

import datetime
from decimal import Decimal

import pytest

from tests.conftest import create_account, create_category, installment_payload, money

TODAY = datetime.date.today()
FIRST = TODAY.replace(day=1)
NEXT_MONTH = (FIRST + datetime.timedelta(days=32)).replace(day=10)
SUGGESTION = "/api/transactions/credit-due-date"


def post(client, account_id, category_id, **fields):
    return client.post("/api/transactions", json={
        "title": "Mercado", "type": "SAÍDA", "amount": "50.00", "date": NEXT_MONTH.isoformat(),
        "category_id": category_id, "account_id": account_id, **fields,
    })


def credit(client, account_id, category_id, purchase=TODAY, due=NEXT_MONTH, **fields):
    response = post(
        client, account_id, category_id, purchase_date=str(purchase), date=str(due), **fields
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body.get("purchase_date") == str(purchase)
    return body


@pytest.fixture(name="ids")
def ids_fixture(default_account, default_category):
    return default_account, default_category["id"]


# --- POST -----------------------------------------------------------------------


def test_credit_keeps_both_dates(client, ids):
    body = credit(client, *ids)
    assert body["date"] == NEXT_MONTH.isoformat()
    [listed] = client.get("/api/transactions").json()
    assert listed["purchase_date"] == TODAY.isoformat()


def test_debit_has_null_purchase_date(client, ids):
    body = post(client, *ids).json()
    assert "purchase_date" in body and body["purchase_date"] is None


def test_refund_on_the_invoice_can_be_credit(client, ids):
    assert credit(client, *ids, type="ENTRADA")["type"] == "ENTRADA"


def test_purchase_on_the_due_date_is_accepted(client, ids):
    credit(client, *ids, purchase=NEXT_MONTH, due=NEXT_MONTH)


@pytest.mark.parametrize("purchase", [NEXT_MONTH + datetime.timedelta(days=1), datetime.date(1899, 12, 31)])
def test_impossible_purchase_date_is_422(client, ids, purchase):
    assert post(client, *ids, purchase_date=purchase.isoformat()).status_code == 422
    assert client.get("/api/transactions").json() == []


# --- conta no vencimento --------------------------------------------------------


def test_credit_counts_in_the_due_month_everywhere(client, ids):
    account_id, category_id = ids
    before = client.get("/api/accounts").json()[0]["current_balance"]
    credit(client, account_id, category_id)

    # O saldo de hoje não desconta a fatura que ainda vai vencer.
    assert client.get("/api/accounts").json()[0]["current_balance"] == before

    for month, expected in ((FIRST, "0.00"), (NEXT_MONTH, "50.00")):
        params = {"period": f"{month:%Y-%m}"}
        dashboard = client.get("/api/dashboard/summary", params=params).json()
        assert money(dashboard["total_expenses"]) == Decimal(expected)
        [category] = [c for c in dashboard["category_distribution"] if c["id"] == category_id]
        assert money(category["spent"]) == Decimal(expected)
        report = client.get("/api/reports/overview", params=params).json()
        assert money(report["total_expenses"]) == Decimal(expected)
        # A lista mostra nos dois meses (CR-6); só a soma é do vencimento.
        assert len(client.get("/api/transactions", params=params).json()) == 1


def test_same_invoice_is_listed_by_purchase_day_newest_first(client, ids):
    days = [TODAY - datetime.timedelta(days=n) for n in (2, 0, 1)]
    for day in days:
        credit(client, *ids, purchase=day)
    expected = [str(day) for day in sorted(days, reverse=True)]
    params = {"period": f"{NEXT_MONTH:%Y-%m}"}
    listed = client.get("/api/transactions", params=params).json()
    assert [t["purchase_date"] for t in listed] == expected
    recent = client.get("/api/dashboard/summary", params=params).json()["recent_transactions"]
    assert [t["purchase_date"] for t in recent] == expected


def test_list_is_ordered_by_the_purchase_day(client, ids):
    """CR-6, escrito antes: a compra fica no dia dela, não no do vencimento."""
    yesterday = TODAY - datetime.timedelta(days=1)
    credit(client, *ids, purchase=yesterday, title="Crédito de ontem")
    post(client, *ids, date=str(TODAY), title="Débito de hoje")
    titles = [t["title"] for t in client.get("/api/transactions").json()]
    assert titles == ["Débito de hoje", "Crédito de ontem"]


def test_list_leaves_out_credit_of_other_months(client, ids):
    """✅ CR-6: nem a compra nem o vencimento no mês, fora da lista."""
    credit(client, *ids, purchase="2026-03-20", due="2026-04-10")
    for month, count in (("2026-02", 0), ("2026-04", 1), ("2026-05", 0)):
        listed = client.get("/api/transactions", params={"period": month}).json()
        assert len(listed) == count, month


# --- PATCH ------------------------------------------------------------------------


def test_debit_becomes_credit_and_back(client, ids):
    created = post(client, *ids, date=TODAY.isoformat()).json()
    url = f"/api/transactions/{created['id']}"

    to_credit = client.patch(url, json={"purchase_date": str(TODAY), "date": str(NEXT_MONTH)})
    assert to_credit.status_code == 200, to_credit.text
    assert (to_credit.json()["purchase_date"], to_credit.json()["date"]) == (str(TODAY), str(NEXT_MONTH))

    # Só `null` não mexe em `date` (CR-2).
    to_debit = client.patch(url, json={"purchase_date": None}).json()
    assert (to_debit["purchase_date"], to_debit["date"]) == (None, str(NEXT_MONTH))


def test_editing_another_field_keeps_the_credit(client, ids):
    created = credit(client, *ids)
    body = client.patch(f"/api/transactions/{created['id']}", json={"title": "Outro"}).json()
    assert body["purchase_date"] == TODAY.isoformat()


def test_patch_checks_the_dates_on_the_merged_state(client, ids):
    created = credit(client, *ids)
    url = f"/api/transactions/{created['id']}"
    response = client.patch(url, json={"date": str(TODAY - datetime.timedelta(days=1))})
    assert response.status_code == 400
    assert "vencimento" in response.json()["detail"]
    assert client.get("/api/transactions").json()[0]["date"] == NEXT_MONTH.isoformat()


def test_generated_parcel_cannot_become_credit(client, ids):
    account_id, category_id = ids
    created = client.post("/api/installments", json=installment_payload(account_id, category_id))
    assert created.status_code == 201, created.text
    parcel = client.get("/api/transactions").json()[0]
    response = client.patch(
        f"/api/transactions/{parcel['id']}", json={"purchase_date": parcel["date"]}
    )
    assert response.status_code == 409
    assert "parcela" in response.json()["detail"].lower()


def test_subscription_charge_cannot_become_credit(client, ids):
    account_id, category_id = ids
    created = client.post("/api/subscriptions", json={
        "title": "Streaming", "amount": "30.00", "category_id": category_id,
        "account_id": account_id, "first_charge_date": TODAY.isoformat(),
    })
    assert created.status_code == 201, created.text
    [charge] = client.get("/api/transactions").json()
    response = client.patch(
        f"/api/transactions/{charge['id']}", json={"purchase_date": charge["date"]}
    )
    assert response.status_code == 409
    assert "assinatura" in response.json()["detail"].lower()


# --- vencimento sugerido (CR-3) -----------------------------------------------------


def suggest(client, purchase):
    response = client.get(SUGGESTION, params={"purchase_date": purchase})
    assert response.status_code == 200, response.text
    return response.json()["due_date"]


def test_suggestion_without_history_is_the_same_day_next_month(client, ids):
    assert suggest(client, "2026-12-22") == "2027-01-22"
    assert suggest(client, "2027-01-31") == "2027-02-28"


def test_suggestion_uses_the_day_of_the_last_registered_invoice(client, ids):
    credit(client, *ids, purchase="2026-10-05", due="2026-11-15")
    credit(client, *ids, purchase="2026-09-05", due="2026-10-10")
    post(client, *ids, date="2026-12-03")  # débito não conta
    assert suggest(client, "2026-12-22") == "2027-01-10"
    # Antes do dia da fatura continua sendo o mês seguinte.
    assert suggest(client, "2026-12-02") == "2027-01-10"


def test_suggestion_defaults_to_today(client, ids):
    response = client.get(SUGGESTION)
    assert response.status_code == 200, response.text
    assert response.json()["due_date"] > TODAY.isoformat()


def test_suggestion_out_of_range_is_422_not_500(client, ids):
    assert suggest(client, "2026-12-22")  # a rota existe
    assert client.get(SUGGESTION, params={"purchase_date": "9999-12-31"}).status_code == 422


def test_suggestion_ignores_another_users_invoices(client_as):
    ana, bia = client_as("ana@example.com"), client_as("bia@example.com")
    account_id, category_id = create_account(ana, name="Cartão"), create_category(ana, name="Loja")["id"]
    credit(ana, account_id, category_id, purchase="2026-10-05", due="2026-11-15")
    assert suggest(ana, "2026-12-22") == "2027-01-15"
    assert suggest(bia, "2026-12-22") == "2027-01-22"

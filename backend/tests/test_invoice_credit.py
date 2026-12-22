"""Importação como crédito — `docs/credito.md`, CR-5 (etapa 3).

Escrito **antes** da implementação (22/12/2026), com lançamentos inventados.
Os que já passam estão rotulados com ✅.
"""

import pytest

from tests.conftest import create_account, installment_payload

PREVIEW = "/api/imports/invoice/preview"
CONFIRM = "/api/imports/invoice/confirm"
DUE = "2027-01-10"
CSV = (
    "date,title,amount\n"
    "2026-12-21,Padaria Exemplo,16.97\n"
    "2026-10-04,Oficina Exemplo - Parcela 1/2,147.00\n"
    "2026-12-09,Pagamento recebido,-3000.17\n"
    "2026-12-08,Estorno Loja Exemplo,-20.00\n"
)


@pytest.fixture(name="ids")
def ids_fixture(default_account, default_category):
    return default_account, default_category["id"]


def items_of(client, account_id, body=CSV, due=DUE):
    response = client.post(
        PREVIEW,
        params={"due_date": due, "account_id": account_id},
        content=body,
        headers={"Content-Type": "application/octet-stream"},
    )
    assert response.status_code == 200, response.text
    return response.json()["items"]


def add(client, ids, title="Padaria Exemplo", amount="16.97", date="2026-12-21", **extra):
    response = client.post("/api/transactions", json={
        "title": title, "type": "SAÍDA", "amount": amount, "date": date,
        "account_id": ids[0], "category_id": ids[1], **extra,
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def line(ids, **over):
    return {"date": DUE, "purchase_date": "2026-12-21", "title": "Padaria Exemplo",
            "amount": "16.97", "type": "SAÍDA", "category_id": ids[1], **over}


def confirm(client, ids, items=(), to_credit=None):
    body = {"account_id": ids[0], "items": list(items)}
    if to_credit is not None:
        body["to_credit"] = {"due_date": DUE, "transaction_ids": to_credit}
    return client.post(CONFIRM, json=body)


# --- preview ----------------------------------------------------------------------


def test_common_purchase_comes_as_credit_and_the_rest_does_not(client, ids):
    dates = [(i["purchase_date"], i["date"]) for i in items_of(client, ids[0])]
    assert dates == [
        ("2026-12-21", DUE),
        (None, DUE),  # parcela: já vai para o vencimento (D-Import-5)
        (None, "2026-12-09"),  # pagamento da fatura: sai da conta no dia dele
        ("2026-12-08", DUE),  # estorno abate a fatura
    ]


def test_line_after_the_due_date_stays_as_debit(client, ids):
    """Vencimento errado no campo: não dá para ser crédito dessa fatura."""
    [item] = items_of(client, ids[0], "date,title,amount\n2027-01-15,Padaria,10.00\n")
    assert (item["purchase_date"], item["date"]) == (None, "2027-01-15")


def test_reimporting_offers_to_convert_the_debit(client, ids):
    debit = add(client, ids)
    padaria, oficina, *_ = items_of(client, ids[0])
    assert (padaria["duplicate"], padaria["selected"]) == (True, False)
    assert padaria["convert_transaction_id"] == debit
    assert oficina["convert_transaction_id"] is None


def test_purchase_already_on_credit_is_duplicate_with_nothing_to_convert(client, ids):
    add(client, ids, date=DUE, purchase_date="2026-12-21")
    padaria = items_of(client, ids[0])[0]
    assert padaria["duplicate"] is True
    assert padaria["convert_transaction_id"] is None


def test_two_equal_debits_convert_one_each(client, ids):
    saved = {add(client, ids), add(client, ids)}
    twice = "date,title,amount\n" + "2026-12-21,Padaria Exemplo,16.97\n" * 3
    found = [i["convert_transaction_id"] for i in items_of(client, ids[0], twice)]
    assert set(found[:2]) == saved
    assert found[2] is None


# --- confirm ----------------------------------------------------------------------


def test_confirm_stores_both_dates_and_reimport_is_skipped(client, ids):
    first = confirm(client, ids, [line(ids)])
    assert first.status_code == 201, first.text
    assert first.json() == {"created": 1, "skipped_duplicates": 0, "converted": 0}
    [saved] = client.get("/api/transactions").json()
    assert (saved["purchase_date"], saved["date"]) == ("2026-12-21", DUE)

    again = confirm(client, ids, [line(ids)])
    assert again.json() == {"created": 0, "skipped_duplicates": 1, "converted": 0}


@pytest.mark.parametrize("over", [
    {"purchase_date": "2027-01-11"},
    {"purchase_date": "1899-12-31"},
    {"title": "LOJA 1/3", "create_installment": True, "installment_current": 1,
     "installment_total": 3},
])
def test_confirm_refuses_impossible_credit(client, ids, over):
    assert confirm(client, ids, [line(ids)]).status_code == 201  # o campo existe
    assert confirm(client, ids, [line(ids, **over)]).status_code == 422


def test_to_credit_moves_the_debit_to_the_due_date(client, ids):
    debit = add(client, ids)
    response = confirm(client, ids, to_credit=[debit, debit])
    assert response.status_code == 201, response.text
    assert response.json() == {"created": 0, "skipped_duplicates": 0, "converted": 1}
    [saved] = client.get("/api/transactions").json()
    assert (saved["id"], saved["purchase_date"], saved["date"]) == (debit, "2026-12-21", DUE)

    # Reenvio (clique duplo): já é crédito, nada muda.
    assert confirm(client, ids, to_credit=[debit]).json()["converted"] == 0
    assert items_of(client, ids[0])[0]["convert_transaction_id"] is None


def test_new_lines_and_conversion_are_all_or_nothing(client, ids):
    debit = add(client, ids)
    new = line(ids, title="Livraria Exemplo", amount="30.00")
    response = confirm(client, ids, [new], to_credit=[debit, 9999])
    assert response.status_code == 404
    assert response.json()["detail"] == "Transação não encontrada."
    [saved] = client.get("/api/transactions").json()
    assert (saved["purchase_date"], saved["date"]) == (None, "2026-12-21")

    both = confirm(client, ids, [new], to_credit=[debit])
    assert both.json() == {"created": 1, "skipped_duplicates": 0, "converted": 1}


def test_to_credit_refuses_purchase_after_the_due_date(client, ids):
    late = add(client, ids, date="2027-01-15")
    response = confirm(client, ids, to_credit=[late])
    assert response.status_code == 409
    assert "vencimento" in response.json()["detail"]


def test_to_credit_refuses_generated_parcels(client, ids):
    created = client.post("/api/installments", json=installment_payload(*ids))
    assert created.status_code == 201, created.text
    parcel = client.get("/api/transactions").json()[0]["id"]
    response = confirm(client, ids, to_credit=[parcel])
    assert response.status_code == 409
    assert "parcela" in response.json()["detail"].lower()


def test_to_credit_from_another_account_is_404(client, ids):
    other = add(client, (create_account(client, name="Outra"), ids[1]))
    response = confirm(client, ids, to_credit=[other])
    assert response.status_code == 404
    assert response.json()["detail"] == "Transação não encontrada."


def test_to_credit_from_another_user_is_404(client_as):
    from tests.conftest import create_category

    ana, bia = client_as("ana@example.com"), client_as("bia@example.com")
    ids_ana = (create_account(ana, name="Cartão"), create_category(ana, name="Loja")["id"])
    ids_bia = (create_account(bia, name="Cartão"), create_category(bia, name="Loja")["id"])
    debit = add(ana, ids_ana)
    response = confirm(bia, ids_bia, to_credit=[debit])
    assert response.status_code == 404
    assert response.json()["detail"] == "Transação não encontrada."
    assert ana.get("/api/transactions").json()[0]["purchase_date"] is None


def test_empty_confirm_is_still_422(client, ids):
    assert confirm(client, ids, to_credit=[add(client, ids)]).status_code == 201
    assert confirm(client, ids).status_code == 422
    assert confirm(client, ids, to_credit=[]).status_code == 422

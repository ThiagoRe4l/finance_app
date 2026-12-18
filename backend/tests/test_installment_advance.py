"""Avançar e antecipar parcela em parcelamento com calendário.

Decisão em `docs/design-patterns.md` → "Avançar e antecipar parcela com
cronograma" (A-1 a A-5), registrada em 18/12/2026 antes deste arquivo.

Escrito **antes** da implementação. Datas **relativas a hoje**
(`add_months(hoje, n)`), nunca literais: nada aqui depende do mês em que a suíte
roda (backlog 0.1).

* **Avançar (A-1)** é `PATCH current_installment` com valor à frente: re-ancora
  e **não mexe em transação**.
* **Antecipar (A-2)** é `POST /installments/{id}/prepay`: puxa a transação
  gerada mais próxima, com data depois de hoje, para hoje.

Todo teste que espera 400/404/409 assere o `detail`: o 404 `"Not Found"` do
FastAPI para uma rota ausente passaria pela asserção de status sozinha.
"""

import datetime
from decimal import Decimal

from app.installment_metrics import effective_current
from app.installment_schedule import add_months
from tests.conftest import create_account, create_legacy_installment, money

TODAY = datetime.date.today()
TOMORROW = TODAY + datetime.timedelta(days=1)

NOT_FOUND = "Parcelamento não encontrado."
NO_SCHEDULE = "Este parcelamento não tem cronograma: use Avançar."
NO_FUTURE_PARCEL = "Não há parcela futura para antecipar."


def create(client, account_id, category_id, **overrides):
    """5× de R$ 100, parcela 1 vencendo hoje: 1 no extrato hoje e 2 a 5 nos
    quatro meses seguintes."""
    body = {
        "title": "Geladeira", "category_id": category_id, "account_id": account_id,
        "installment_amount": "100.00", "total_installments": 5,
        "current_installment": 1, "current_due_date": TODAY.isoformat(),
    }
    body.update(overrides)
    response = client.post("/api/installments", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def parcels(client, installment_id):
    rows = client.get("/api/transactions").json()
    return sorted(
        (t for t in rows
         if t["installment_id"] == installment_id and t["installment_number"] is not None),
        key=lambda t: t["installment_number"],
    )


def dates(client, installment_id):
    return {t["installment_number"]: t["date"] for t in parcels(client, installment_id)}


def advance(client, installment_id, to):
    return client.patch(f"/api/installments/{installment_id}", json={"current_installment": to})


def prepay(client, installment_id):
    return client.post(f"/api/installments/{installment_id}/prepay")


def listed(client, installment_id):
    return next(i for i in client.get("/api/installments").json() if i["id"] == installment_id)


def balance(client, account_id):
    rows = {a["id"]: a for a in client.get("/api/accounts").json()}
    return money(rows[account_id]["current_balance"])


# --- A-1: Avançar -----------------------------------------------------------


def test_advance_moves_to_the_next_parcel_even_with_the_calendar_on(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"])
    assert inst["current_installment"] == 1

    response = advance(client, inst["id"], 2)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["current_installment"] == 2
    assert money(body["remaining_amount"]) == Decimal("400.00")
    # A re-âncora: o vencimento da parcela 2, um mês depois da 1.
    assert body["anchor_due_date"] == add_months(TODAY, 1).isoformat()
    assert listed(client, inst["id"])["current_installment"] == 2


def test_advancing_leaves_every_transaction_where_it_was(client, default_account, default_category):
    """A-1: Avançar é só o número. O extrato não é tocado."""
    inst = create(client, default_account, default_category["id"])

    def ledger():
        # Sem o `installment` aninhado: é o progresso derivado, que muda de
        # propósito quando a parcela atual avança.
        return [(t["id"], t["date"], t["amount"]) for t in parcels(client, inst["id"])]

    before = ledger()

    assert advance(client, inst["id"], 2).status_code == 200

    assert ledger() == before


def test_after_advancing_the_calendar_resumes_from_the_new_anchor(client, session, default_account, default_category):
    """A-3: o piso segura a parcela 2 até o mês dela; dali o calendário anda."""
    from app import models

    inst = create(client, default_account, default_category["id"])
    assert advance(client, inst["id"], 2).status_code == 200

    session.expire_all()
    row = session.get(models.Installment, inst["id"])
    assert effective_current(row, TODAY) == 2
    assert effective_current(row, add_months(TODAY, 1)) == 2
    assert effective_current(row, add_months(TODAY, 2)) == 3


def test_advance_can_skip_several_parcels_at_once(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"])
    response = advance(client, inst["id"], 4)
    assert response.status_code == 200, response.text
    assert response.json()["current_installment"] == 4
    assert money(response.json()["remaining_amount"]) == Decimal("200.00")


def test_advancing_past_the_last_parcel_pays_the_installment_off(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"],
                  current_installment=5, current_due_date=TODAY.isoformat())
    response = advance(client, inst["id"], 6)

    assert response.status_code == 200, response.text
    assert response.json()["current_installment"] == 6
    assert money(response.json()["remaining_amount"]) == Decimal("0.00")
    summary = client.get("/api/installments/summary").json()
    assert summary["active_count"] == 0
    assert client.get("/api/dashboard/summary").json()["active_installments_count"] == 0


def test_advancing_beyond_paid_off_is_rejected(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"])
    response = advance(client, inst["id"], 7)  # total 5 → no máximo 6

    assert response.status_code == 400
    assert "não pode passar" in response.json()["detail"]
    assert listed(client, inst["id"])["current_installment"] == 1


def test_going_back_after_an_advance_is_still_rejected(client, default_account, default_category):
    """O calendário puxaria o número de volta: voltar não é suportado."""
    inst = create(client, default_account, default_category["id"])
    assert advance(client, inst["id"], 3).status_code == 200

    response = advance(client, inst["id"], 2)

    assert response.status_code == 400
    assert "calculada pela data" in response.json()["detail"]
    assert listed(client, inst["id"])["current_installment"] == 3


def test_resending_the_current_installment_after_an_advance_is_not_rejected(client, default_account, default_category):
    """O formulário de edição manda o objeto inteiro, inclusive o número atual."""
    inst = create(client, default_account, default_category["id"])
    assert advance(client, inst["id"], 2).status_code == 200

    response = client.patch(
        f"/api/installments/{inst['id']}",
        json={"title": "Geladeira nova", "current_installment": 2},
    )

    assert response.status_code == 200, response.text
    assert response.json()["current_installment"] == 2
    assert response.json()["title"] == "Geladeira nova"


def test_the_legacy_installment_still_advances_the_stored_number(client, session, default_account, default_category):
    """✅ Já passava antes da mudança: o modo antigo não muda (S-4)."""
    legacy = create_legacy_installment(client, session, default_account, default_category["id"])
    response = advance(client, legacy["id"], legacy["current_installment"] + 1)
    assert response.status_code == 200, response.text
    assert response.json()["current_installment"] == legacy["current_installment"] + 1
    assert response.json()["anchor_due_date"] is None


# --- A-2 / A-5: Antecipar ---------------------------------------------------


def test_prepay_pulls_the_next_future_parcel_to_today(client, default_account, default_category):
    account = create_account(client, name="Conta B", initial_balance=1000.0)
    inst = create(client, account, default_category["id"])
    assert balance(client, account) == Decimal("900.00")  # só a parcela 1, de hoje

    response = prepay(client, inst["id"])

    assert response.status_code == 200, response.text
    assert dates(client, inst["id"])[2] == TODAY.isoformat()
    assert balance(client, account) == Decimal("800.00")
    body = response.json()
    assert body["current_installment"] == 3
    assert money(body["remaining_amount"]) == Decimal("300.00")


def test_prepay_moves_only_that_parcel(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"])
    before = dates(client, inst["id"])

    assert prepay(client, inst["id"]).status_code == 200

    after = dates(client, inst["id"])
    assert after[2] == TODAY.isoformat()
    assert {n: d for n, d in after.items() if n != 2} == {n: d for n, d in before.items() if n != 2}


def test_prepay_when_the_current_parcel_is_still_to_come(client, default_account, default_category):
    """Parcela 1 vence amanhã: ela mesma é a mais próxima depois de hoje."""
    account = create_account(client, name="Conta B", initial_balance=1000.0)
    inst = create(client, account, default_category["id"], current_due_date=TOMORROW.isoformat())
    assert inst["current_installment"] == 1
    assert balance(client, account) == Decimal("1000.00")

    response = prepay(client, inst["id"])

    assert response.status_code == 200, response.text
    assert dates(client, inst["id"])[1] == TODAY.isoformat()
    assert balance(client, account) == Decimal("900.00")
    assert response.json()["current_installment"] == 2


def test_prepay_never_creates_or_deletes_a_transaction(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"])
    before = len(client.get("/api/transactions").json())

    assert prepay(client, inst["id"]).status_code == 200

    assert len(client.get("/api/transactions").json()) == before


def test_prepay_twice_pulls_the_following_parcel(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"])

    assert prepay(client, inst["id"]).status_code == 200
    response = prepay(client, inst["id"])

    assert response.status_code == 200, response.text
    after = dates(client, inst["id"])
    assert after[2] == TODAY.isoformat() and after[3] == TODAY.isoformat()
    assert response.json()["current_installment"] == 4


def test_prepay_skips_a_parcel_the_user_deleted(client, default_account, default_category):
    """A-5: parcela apagada é pulada; a seguinte é a movida."""
    inst = create(client, default_account, default_category["id"])
    second = parcels(client, inst["id"])[1]
    assert second["installment_number"] == 2
    assert client.delete(f"/api/transactions/{second['id']}").status_code == 204

    response = prepay(client, inst["id"])

    assert response.status_code == 200, response.text
    assert dates(client, inst["id"])[3] == TODAY.isoformat()
    assert response.json()["current_installment"] == 4


def test_prepay_never_moves_a_transaction_linked_by_hand(client, default_account, default_category):
    """A-5: só as geradas (`installment_number` preenchido). A ligada à mão é do
    usuário, mesmo com data mais próxima que a da parcela."""
    inst = create(client, default_account, default_category["id"])
    manual = client.post("/api/transactions", json={
        "title": "Entrada extra", "type": "SAÍDA", "amount": 10.0,
        "date": TOMORROW.isoformat(), "category_id": default_category["id"],
        "account_id": default_account, "installment_id": inst["id"],
    })
    assert manual.status_code == 201, manual.text

    assert prepay(client, inst["id"]).status_code == 200

    rows = {t["id"]: t for t in client.get("/api/transactions").json()}
    assert rows[manual.json()["id"]]["date"] == TOMORROW.isoformat()
    assert dates(client, inst["id"])[2] == TODAY.isoformat()


def test_prepaying_the_last_parcel_pays_the_installment_off(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"],
                  current_installment=4, current_due_date=TODAY.isoformat())  # 4 hoje, 5 mês que vem

    response = prepay(client, inst["id"])

    assert response.status_code == 200, response.text
    assert dates(client, inst["id"])[5] == TODAY.isoformat()
    assert response.json()["current_installment"] == 6
    assert money(response.json()["remaining_amount"]) == Decimal("0.00")
    assert client.get("/api/installments/summary").json()["active_count"] == 0


def test_prepay_without_a_future_parcel_is_409(client, default_account, default_category):
    inst = create(client, default_account, default_category["id"],
                  total_installments=1, current_installment=1)  # a única vence hoje
    before = dates(client, inst["id"])

    response = prepay(client, inst["id"])

    assert response.status_code == 409
    assert response.json()["detail"] == NO_FUTURE_PARCEL
    assert dates(client, inst["id"]) == before
    assert listed(client, inst["id"])["current_installment"] == 1


def test_prepay_on_a_legacy_installment_without_a_schedule_is_400(client, session, default_account, default_category):
    legacy = create_legacy_installment(client, session, default_account, default_category["id"])

    response = prepay(client, legacy["id"])

    assert response.status_code == 400
    assert response.json()["detail"] == NO_SCHEDULE
    assert listed(client, legacy["id"])["current_installment"] == legacy["current_installment"]


def test_prepay_unknown_installment_is_404_with_detail(client):
    response = prepay(client, 9999)
    assert response.status_code == 404
    assert response.json()["detail"] == NOT_FOUND


def test_another_users_installment_cannot_be_prepaid_or_advanced(client_as):
    """D-Tenant-4: o parcelamento de outro dono é 404 com o `detail` do inexistente,
    e nada dele muda."""
    ana, bia = client_as("ana@example.com"), client_as("bia@example.com")
    for person in (ana, bia):
        assert person.get("/api/auth/me").status_code == 200  # provisiona
    account = ana.get("/api/accounts").json()[0]["id"]
    category = ana.get("/api/categories").json()[0]["id"]
    inst = create(ana, account, category)
    before = dates(ana, inst["id"])

    assert prepay(bia, inst["id"]).status_code == 404
    assert prepay(bia, inst["id"]).json()["detail"] == NOT_FOUND
    foreign = advance(bia, inst["id"], 2)
    assert foreign.status_code == 404
    assert foreign.json()["detail"] == NOT_FOUND

    assert dates(ana, inst["id"]) == before
    assert listed(ana, inst["id"])["current_installment"] == 1

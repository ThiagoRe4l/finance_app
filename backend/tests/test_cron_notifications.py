"""`GET /api/cron/notifications` — o disparo diário (N-1 a N-3).

Escrito antes da implementação: vermelho por 404 de rota ausente.
"""

import datetime
import json

import pytest

from app import models
from tests.push_fixture import device_body, endpoint_for

ANA, BIA = "ana@example.com", "bia@example.com"
PHONE, TABLET, BIA_PHONE = endpoint_for("celular"), endpoint_for("tablet"), endpoint_for("da-bia")
CRON = "/api/cron/notifications"
SECRET = {"Authorization": "Bearer segredo-do-cron-de-teste"}
DECEMBER_31 = datetime.date(2026, 12, 31)


@pytest.fixture(name="today", autouse=True)
def today_fixture(monkeypatch, push_env):
    """`today(dia)` fixa o "hoje" do cron, seja qual for o relógio da suíte."""
    from app import notification_rules

    def _set(day):
        monkeypatch.setattr(notification_rules, "today_in_brazil", lambda now=None: day)

    _set(DECEMBER_31)
    return _set


@pytest.fixture(name="run")
def run_fixture(anon_client, client_as):
    """O disparo da Vercel: sem cookie, com o segredo. `client_as` vem depois de
    `anon_client` para que valha a sessão de banco por requisição."""
    def _run(**params):
        response = anon_client.get(CRON, headers=SECRET, params=params)
        assert response.status_code == 200, response.text
        return response.json()

    return _run


def _register(client, *endpoints):
    for endpoint in endpoints:
        response = client.post("/api/notifications/devices", json=device_body(endpoint))
        assert response.status_code == 201, response.text


def _days(open_session):
    with open_session() as db:
        return {d.endpoint: d.last_sent_on for d in db.query(models.PushSubscription)}


def _result(sent=0, skipped=0, removed=0, failed=0, date="2026-12-31"):
    return {"date": date, "sent": sent, "skipped": skipped, "removed": removed, "failed": failed}


# ---------------------------------------------------------------------------
# Quem pode chamar
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("header", [
    None, "", "Bearer", "Bearer ", "Bearer errado", "segredo-do-cron-de-teste",
    "Basic segredo-do-cron-de-teste", "Bearer segredo-do-cron-de-teste-e-mais",
    "Bearer ção".encode("latin-1"),
])
def test_without_the_right_secret_it_is_401(anon_client, fake_push, header):
    headers = {} if header is None else {"Authorization": header}

    response = anon_client.get(CRON, headers=headers)

    assert response.status_code == 401
    assert response.json()["detail"] != "Unauthorized"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_without_a_configured_secret_nobody_gets_in(anon_client, monkeypatch, value):
    """🔴 Fail closed: segredo vazio não pode casar com `Bearer `."""
    if value is None:
        monkeypatch.delenv("CRON_SECRET")
    else:
        monkeypatch.setenv("CRON_SECRET", value)

    for header in ("Bearer ", "Bearer", "Bearer None", f"Bearer {value}"):
        assert anon_client.get(CRON, headers={"Authorization": header}).status_code == 401


def test_a_logged_in_person_does_not_get_in(client_as):
    assert client_as(ANA).get(CRON).status_code == 401


def test_the_secret_is_checked_before_the_parameters(anon_client):
    assert anon_client.get(CRON, params={"date": "lixo"}).status_code == 401
    assert anon_client.get(CRON, params={"date": "lixo"}, headers=SECRET).status_code == 422


def test_the_comparison_is_constant_time(anon_client, monkeypatch):
    import hmac

    calls = []
    real = hmac.compare_digest
    monkeypatch.setattr(hmac, "compare_digest", lambda a, b: calls.append(1) or real(a, b))

    anon_client.get(CRON, headers={"Authorization": "Bearer errado"})

    assert calls


# ---------------------------------------------------------------------------
# O que sai
# ---------------------------------------------------------------------------

def test_month_end_reaches_every_device_of_the_person(client_as, run, fake_push):
    _register(client_as(ANA), PHONE, TABLET)

    assert run() == _result(sent=2)
    assert sorted(fake_push.endpoints) == sorted([PHONE, TABLET])


def test_an_ordinary_day_sends_nothing(client_as, run, fake_push, today, open_session):
    _register(client_as(ANA), PHONE)
    today(datetime.date(2026, 12, 30))

    assert run() == _result(date="2026-12-30")
    assert _days(open_session) == {PHONE: None}


def test_each_person_gets_only_what_they_asked_for(client_as, run, fake_push, today):
    """🔴 As preferências de uma pessoa não valem para a outra."""
    ana, bia = client_as(ANA), client_as(BIA)
    _register(ana, PHONE)
    _register(bia, BIA_PHONE)
    ana.patch("/api/notifications", json={"month_end": False, "closing_day": 10})

    today(datetime.date(2026, 12, 10))
    assert run()["sent"] == 1
    assert fake_push.endpoints == [PHONE]

    today(DECEMBER_31)
    assert run()["sent"] == 1
    assert fake_push.endpoints == [PHONE, BIA_PHONE]


def test_both_reminders_on_the_same_day_are_one_notification(client_as, run, fake_push, today):
    """Fechamento no 31 em fevereiro cai no último dia, junto do fim do mês."""
    ana = client_as(ANA)
    _register(ana, PHONE)
    ana.patch("/api/notifications", json={"closing_day": 31})
    today(datetime.date(2027, 2, 28))

    assert run()["sent"] == 1
    assert len(fake_push.sent) == 1


def test_no_amount_nor_title_of_any_entry_in_the_text(client_as, run, fake_push):
    """🔴 O texto aparece na tela bloqueada."""
    ana = client_as(ANA)
    account = ana.get("/api/accounts").json()[0]["id"]
    category = ana.get("/api/categories").json()[0]["id"]
    created = ana.post("/api/transactions", json={
        "title": "SENTINELA", "type": "SAÍDA", "amount": "777777.77", "date": "2026-12-31",
        "category_id": category, "account_id": account,
    })
    assert created.status_code == 201
    _register(ana, PHONE)

    run()

    text = json.dumps(fake_push.sent[0][1], ensure_ascii=False)
    assert "SENTINELA" not in text and "777777" not in text and "R$" not in text


def test_someone_out_of_the_allowlist_receives_nothing(client_as, run, fake_push, open_session):
    """🔴 A pessoa saiu do app; o aparelho dela continua inscrito."""
    _register(client_as(ANA), PHONE)
    _register(client_as(BIA), BIA_PHONE)
    client_as.revoke(ANA)

    assert run() == _result(sent=1)
    assert fake_push.endpoints == [BIA_PHONE]
    assert _days(open_session)[PHONE] is None


def test_the_answer_carries_no_email_nor_endpoint(client_as, anon_client, fake_push):
    _register(client_as(ANA), PHONE)

    text = anon_client.get(CRON, headers=SECRET).text

    assert "@" not in text and "http" not in text


# ---------------------------------------------------------------------------
# Sem repetição
# ---------------------------------------------------------------------------

def test_a_double_trigger_does_not_repeat(client_as, run, fake_push):
    _register(client_as(ANA), PHONE)

    assert run() == _result(sent=1)
    assert run() == _result(skipped=1)
    assert len(fake_push.sent) == 1


def test_the_day_is_reserved_before_sending(client_as, run, fake_push, monkeypatch):
    """🔴 O segundo disparo chega **durante** o envio do primeiro. Marcar só depois
    de enviar deixaria os dois passarem."""
    from app import push_sender

    _register(client_as(ANA), PHONE)
    nested = []

    def send(**kwargs):
        if not nested:
            nested.append(None)
            nested[0] = run()
        fake_push.send(**kwargs)

    monkeypatch.setattr(push_sender, "send", send)

    assert run() == _result(sent=1)
    assert nested == [_result(skipped=1)]
    assert len(fake_push.sent) == 1


def test_the_reservation_is_a_single_conditional_update(client_as, session, open_session):
    """Os dois disparos leram o aparelho livre antes de qualquer um reservar."""
    from app import push_devices
    from tests.conftest import owner_id_of

    _register(client_as(ANA), PHONE)
    owner = owner_id_of(session, ANA)
    device_id = session.query(models.PushSubscription.id).scalar()
    session.rollback()

    with open_session() as one, open_session() as two:
        assert push_devices.reserve_day(one, owner, device_id, DECEMBER_31) is True
        assert push_devices.reserve_day(two, owner, device_id, DECEMBER_31) is False


def test_a_reservation_does_not_reach_a_device_that_changed_owner(client_as, session, open_session):
    """🔴 O aparelho passou para outra conta entre a leitura e o envio: a pessoa
    nova não pode receber o aviso da anterior."""
    from app import push_devices
    from tests.conftest import owner_id_of

    _register(client_as(ANA), PHONE)
    ana_id = owner_id_of(session, ANA)
    device_id = session.query(models.PushSubscription.id).scalar()
    session.rollback()
    _register(client_as(BIA), PHONE)

    with open_session() as db:
        assert push_devices.reserve_day(db, ana_id, device_id, DECEMBER_31) is False
        push_devices.release_day(db, ana_id, device_id, DECEMBER_31, None)
        push_devices.delete_device(db, ana_id, device_id)

    assert _days(open_session) == {PHONE: None}


def test_the_next_reminder_goes_out(client_as, run, fake_push, today):
    _register(client_as(ANA), PHONE)
    run()
    today(datetime.date(2027, 1, 31))

    assert run() == _result(sent=1, date="2027-01-31")


# ---------------------------------------------------------------------------
# Falhas
# ---------------------------------------------------------------------------

def test_a_dead_subscription_is_deleted(client_as, run, fake_push, open_session):
    _register(client_as(ANA), PHONE)
    fake_push.outcomes[PHONE] = "gone"

    assert run() == _result(removed=1)
    assert _days(open_session) == {}


def test_a_temporary_error_gives_the_day_back(client_as, run, fake_push, today, open_session):
    """Volta ao valor **anterior**, não a nulo, e o segundo disparo tenta de novo."""
    _register(client_as(ANA), PHONE)
    today(datetime.date(2026, 11, 30))
    run()
    today(DECEMBER_31)
    fake_push.outcomes[PHONE] = "failed"

    assert run() == _result(failed=1)
    assert _days(open_session) == {PHONE: datetime.date(2026, 11, 30)}

    fake_push.outcomes.clear()
    assert run() == _result(sent=1)


@pytest.mark.parametrize("outcome, counts", [
    ("gone", {"removed": 1}), ("failed", {"failed": 1}), (RuntimeError("imprevisto"), {"failed": 1}),
])
def test_one_broken_device_does_not_stop_the_others(client_as, run, fake_push, outcome, counts):
    _register(client_as(ANA), PHONE, TABLET)
    _register(client_as(BIA), BIA_PHONE)
    fake_push.outcomes[PHONE] = outcome

    assert run() == _result(sent=2, **counts)
    assert sorted(fake_push.endpoints) == sorted([TABLET, BIA_PHONE])


def test_without_keys_the_real_run_is_503(client_as, anon_client, fake_push, monkeypatch, open_session):
    """Responder 200 com zeros esconderia a configuração faltando."""
    _register(client_as(ANA), PHONE)
    monkeypatch.delenv("VAPID_PRIVATE_KEY")

    assert anon_client.get(CRON, headers=SECRET).status_code == 503
    assert _days(open_session) == {PHONE: None}


# ---------------------------------------------------------------------------
# Simulação
# ---------------------------------------------------------------------------

def test_the_simulation_counts_without_sending_nor_writing(client_as, run, fake_push, today, open_session):
    ana = client_as(ANA)
    _register(ana, PHONE, TABLET)
    ana.patch("/api/notifications", json={"closing_day": 5})
    today(datetime.date(2026, 12, 22))

    assert run(date="2027-01-05") == _result(sent=2, date="2027-01-05")
    assert run(date="2027-01-06") == _result(date="2027-01-06")
    assert fake_push.sent == []
    assert _days(open_session) == {PHONE: None, TABLET: None}


def test_the_simulation_of_a_day_already_sent_counts_as_skipped(client_as, run, fake_push):
    _register(client_as(ANA), PHONE)
    run()

    assert run(date="2026-12-31") == _result(skipped=1)


def test_the_simulation_of_today_does_not_use_up_the_day(client_as, run, fake_push):
    _register(client_as(ANA), PHONE)

    assert run(date="2026-12-31") == _result(sent=1)
    assert run() == _result(sent=1)

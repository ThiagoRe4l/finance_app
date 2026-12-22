"""Rotas `/api/notifications` (contrato N-3, docs/pwa-notificacoes.md).

Escrito antes da implementação: vermelho por 404 `"Not Found"` de rota ausente.
"""

import datetime

import pytest

from app import models
from tests.push_fixture import b64url, device_body, endpoint_for

ANA = "ana@example.com"
PHONE = endpoint_for("celular")

DEFAULTS = {
    "configured": True, "public_key": "chave-publica-de-teste",
    "month_end": True, "closing_day": None, "devices": 0,
}


def _count(open_session, model):
    with open_session() as db:
        return db.query(model).count()


# ---------------------------------------------------------------------------
# GET e PATCH
# ---------------------------------------------------------------------------

def test_defaults_without_any_row_and_the_read_writes_nothing(client_as, push_env, open_session):
    ana = client_as(ANA)

    response = ana.get("/api/notifications")

    assert response.status_code == 200
    assert response.json() == DEFAULTS
    assert _count(open_session, models.NotificationPreferences) == 0


def test_without_keys_it_says_not_configured(client_as):
    body = client_as(ANA).get("/api/notifications").json()

    assert body == {**DEFAULTS, "configured": False, "public_key": None}


@pytest.mark.parametrize("missing", ["VAPID_PUBLIC_KEY", "VAPID_PRIVATE_KEY", "VAPID_SUBJECT"])
def test_a_partial_configuration_is_not_configured(client_as, push_env, monkeypatch, missing):
    monkeypatch.setenv(missing, "  ")

    body = client_as(ANA).get("/api/notifications").json()

    assert (body["configured"], body["public_key"]) == (False, None)


def test_the_private_key_never_leaves_the_server(client_as, push_env):
    assert "chave-privada" not in client_as(ANA).get("/api/notifications").text


def test_patch_changes_only_what_was_sent(client_as, push_env, open_session):
    ana = client_as(ANA)

    first = ana.patch("/api/notifications", json={"closing_day": 31})
    assert first.status_code == 200
    assert first.json() == {**DEFAULTS, "closing_day": 31}

    second = ana.patch("/api/notifications", json={"month_end": False})
    assert second.json() == {**DEFAULTS, "month_end": False, "closing_day": 31}
    assert ana.get("/api/notifications").json() == second.json()
    assert _count(open_session, models.NotificationPreferences) == 1


def test_null_closing_day_switches_it_off(client_as, push_env):
    ana = client_as(ANA)
    ana.patch("/api/notifications", json={"closing_day": 10})

    assert ana.patch("/api/notifications", json={"closing_day": None}).json() == DEFAULTS


@pytest.mark.parametrize("body", [
    {"closing_day": 0}, {"closing_day": 32}, {"closing_day": -1}, {"closing_day": 1.5},
    {"month_end": None}, {"month_end": "talvez"}, {"owner_id": 1}, {"closing_day": 5, "outro": 1},
])
def test_invalid_patch_is_422_and_changes_nothing(client_as, push_env, body):
    ana = client_as(ANA)

    assert ana.patch("/api/notifications", json=body).status_code == 422
    assert ana.get("/api/notifications").json() == DEFAULTS


# ---------------------------------------------------------------------------
# Inscrever aparelho
# ---------------------------------------------------------------------------

def test_registering_is_idempotent(client_as, push_env, open_session):
    ana = client_as(ANA)

    for _ in range(2):
        response = ana.post("/api/notifications/devices", json=device_body(PHONE))
        assert response.status_code == 201
        assert response.json() == {**DEFAULTS, "devices": 1}

    assert _count(open_session, models.PushSubscription) == 1


def test_registering_again_updates_the_keys_and_keeps_the_day(client_as, push_env, open_session):
    """O browser pode trocar as chaves. O dia reservado fica: reabrir o app logo
    depois do aviso não pode fazê-lo sair de novo no segundo disparo."""
    ana = client_as(ANA)
    ana.post("/api/notifications/devices", json=device_body(PHONE))
    day = datetime.date(2026, 12, 31)
    with open_session() as db:
        db.query(models.PushSubscription).one().last_sent_on = day
        db.commit()
    renewed = device_body(PHONE)

    ana.post("/api/notifications/devices", json=renewed)

    with open_session() as db:
        row = db.query(models.PushSubscription).one()
        assert (row.p256dh, row.auth) == (renewed["keys"]["p256dh"], renewed["keys"]["auth"])
        assert row.last_sent_on == day


def test_changing_accounts_frees_the_day(client_as, push_env, open_session):
    """O aviso que já saiu era da conta anterior."""
    client_as(ANA).post("/api/notifications/devices", json=device_body(PHONE))
    with open_session() as db:
        db.query(models.PushSubscription).one().last_sent_on = datetime.date(2026, 12, 31)
        db.commit()

    client_as("bia@example.com").post("/api/notifications/devices", json=device_body(PHONE))

    with open_session() as db:
        assert db.query(models.PushSubscription).one().last_sent_on is None


def test_the_browser_json_is_accepted_as_it_comes(client_as, push_env):
    """`PushSubscription.toJSON()` traz `expirationTime`; recusar o campo
    quebraria a inscrição em todo browser."""
    body = {**device_body(PHONE), "expirationTime": None}

    assert client_as(ANA).post("/api/notifications/devices", json=body).status_code == 201


def test_registering_without_server_keys_is_503(client_as, open_session):
    response = client_as(ANA).post("/api/notifications/devices", json=device_body(PHONE))

    assert response.status_code == 503
    assert response.json()["detail"] != "Service Unavailable"
    assert _count(open_session, models.PushSubscription) == 0


@pytest.mark.parametrize("endpoint", [
    "https://fcm.googleapis.com/fcm/send/abc:def-_123",
    "https://updates.push.services.mozilla.com/wpush/v2/gAAA",
    "https://web.push.apple.com/QOx1",
    "https://db5p.notify.windows.com/w/?token=BQYAAAB%2b",
])
def test_the_known_push_services_are_accepted(client_as, push_env, endpoint):
    response = client_as(ANA).post("/api/notifications/devices", json=device_body(endpoint))

    assert response.status_code == 201, response.text


@pytest.mark.parametrize("endpoint", [
    "https://example.com/push",
    "http://fcm.googleapis.com/fcm/send/x",
    "https://localhost/x",
    "https://169.254.169.254/latest/meta-data",
    # Sufixo sem o ponto, e o nome conhecido no lugar errado.
    "https://evilpush.apple.com/x",
    "https://push.apple.com/x",
    "https://fcm.googleapis.com.evil.com/x",
    "https://x.fcm.googleapis.com/x",
    "https://evil.com/fcm.googleapis.com",
    "https://evil.com#.push.apple.com/x",
    "https://evil.com?.push.apple.com/x",
    # Usuário, porta e barra invertida: parsers diferentes leem hosts diferentes.
    "https://fcm.googleapis.com@evil.com/x",
    "https://evil.com\\@fcm.googleapis.com/x",
    "https://fcm.googleapis.com:8443/x",
    "https://fcm.googleapis.com/x\nHost: evil.com",
    " https://fcm.googleapis.com/x",
    "https://fcm.googleapis.com/" + "a" * 3000,
    "",
])
def test_any_other_address_is_422(client_as, push_env, endpoint, open_session):
    """🔴 O servidor faz POST neste endereço."""
    response = client_as(ANA).post("/api/notifications/devices", json=device_body(endpoint))

    assert response.status_code == 422
    assert _count(open_session, models.PushSubscription) == 0


@pytest.mark.parametrize("keys", [
    {}, {"p256dh": "AAAA"}, {"p256dh": "AAAA", "auth": "AAAA"},
    {"p256dh": "não é base64!", "auth": b64url(b"0" * 16)},
    {"p256dh": b64url(b"\x02" + b"0" * 64), "auth": b64url(b"0" * 16)},
])
def test_malformed_browser_keys_are_422(client_as, push_env, keys):
    """Chave impossível entraria no banco e falharia em todo envio, para sempre."""
    response = client_as(ANA).post(
        "/api/notifications/devices", json={"endpoint": PHONE, "keys": keys}
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Remover e testar
# ---------------------------------------------------------------------------

def test_removing_is_204_even_when_it_does_not_exist(client_as, push_env):
    ana = client_as(ANA)
    ana.post("/api/notifications/devices", json=device_body(PHONE))
    ana.post("/api/notifications/devices", json=device_body(endpoint_for("tablet")))

    for _ in range(2):
        response = ana.post("/api/notifications/devices/remove", json={"endpoint": PHONE})
        assert response.status_code == 204
        assert ana.get("/api/notifications").json()["devices"] == 1


def test_removing_works_without_server_keys(client_as, push_env, monkeypatch):
    ana = client_as(ANA)
    ana.post("/api/notifications/devices", json=device_body(PHONE))
    monkeypatch.delenv("VAPID_PRIVATE_KEY")

    ana.post("/api/notifications/devices/remove", json={"endpoint": PHONE})

    assert ana.get("/api/notifications").json()["devices"] == 0


def _try(client, endpoint=PHONE):
    return client.post("/api/notifications/devices/test", json={"endpoint": endpoint})


def test_the_test_reaches_only_the_asked_device(client_as, fake_push):
    ana = client_as(ANA)
    ana.post("/api/notifications/devices", json=device_body(PHONE))
    ana.post("/api/notifications/devices", json=device_body(endpoint_for("tablet")))

    assert _try(ana).status_code == 204
    assert fake_push.endpoints == [PHONE]


def test_the_test_does_not_use_up_the_day(client_as, fake_push, open_session):
    ana = client_as(ANA)
    ana.post("/api/notifications/devices", json=device_body(PHONE))

    _try(ana)

    with open_session() as db:
        assert db.query(models.PushSubscription).one().last_sent_on is None


def test_testing_an_unknown_device_is_404(client_as, fake_push):
    response = _try(client_as(ANA))

    assert response.status_code == 404
    assert response.json()["detail"] != "Not Found"


def test_testing_an_expired_device_is_410_and_deletes_it(client_as, fake_push):
    ana = client_as(ANA)
    ana.post("/api/notifications/devices", json=device_body(PHONE))
    fake_push.outcomes[PHONE] = "gone"

    assert _try(ana).status_code == 410
    assert ana.get("/api/notifications").json()["devices"] == 0


def test_testing_with_the_service_down_is_502_and_keeps_it(client_as, fake_push):
    ana = client_as(ANA)
    ana.post("/api/notifications/devices", json=device_body(PHONE))
    fake_push.outcomes[PHONE] = "failed"

    assert _try(ana).status_code == 502
    assert ana.get("/api/notifications").json()["devices"] == 1


def test_testing_without_server_keys_is_503(client_as):
    assert _try(client_as(ANA)).status_code == 503

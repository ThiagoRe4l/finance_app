"""Envio com `pywebpush` (N-4). Nenhum teste sai para a rede.

As chaves são geradas na hora e o POST é interceptado no último ponto antes do
socket, então a cifra e a assinatura são as de verdade. Escrito antes da
implementação: vermelho por `app.push_sender` não existir.
"""

import base64
import json
import logging
import subprocess
import sys

import pytest

from tests.push_fixture import b64url, endpoint_for

ENDPOINT = endpoint_for("aparelho-secreto")
MESSAGE = {"title": "Título", "body": "Corpo", "tag": "t", "url": "/"}


def _unb64(value):
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


@pytest.fixture(name="keys")
def keys_fixture():
    """Par do servidor (VAPID) e do aparelho, como o passo a passo da Parte B gera."""
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

    def pair():
        private = ec.generate_private_key(ec.SECP256R1())
        public = private.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)
        return private, b64url(public)

    (server, server_public), (device, device_public) = pair(), pair()
    return {
        "server_private": b64url(server.private_numbers().private_value.to_bytes(32, "big")),
        "server_public": server_public,
        "device": device, "p256dh": device_public, "auth": b64url(b"0123456789abcdef"),
    }


@pytest.fixture(name="wire", autouse=True)
def wire_fixture(monkeypatch):
    """O fio cortado: guarda a requisição pronta e devolve a resposta escolhida."""
    requests = pytest.importorskip("requests")

    class Wire:
        status, headers, error, requests = 201, {}, None, []

    wire = Wire()
    wire.requests = []

    def send(self, request, **kwargs):
        wire.requests.append((request, kwargs))
        if wire.error:
            raise wire.error
        response = requests.Response()
        response.status_code, response.request, response.url = wire.status, request, request.url
        response.headers.update(wire.headers)
        response._content = b""
        return response

    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    return wire


def _send(keys, **overrides):
    from app.push_sender import send
    from app.settings import PushConfig

    config = PushConfig(
        public_key=keys["server_public"], private_key=keys["server_private"],
        subject="mailto:teste@example.com",
    )
    send(**{
        "endpoint": ENDPOINT, "p256dh": keys["p256dh"], "auth": keys["auth"],
        "message": MESSAGE, "config": config, "ttl": 3600, **overrides,
    })


def test_the_real_request_is_encrypted_for_the_device_and_signed(keys, wire):
    """🔴 Só o aparelho lê, e o serviço de push confere quem mandou."""
    import http_ece
    import jwt
    from cryptography.hazmat.primitives.asymmetric import ec

    _send(keys)

    (request, options), = wire.requests
    assert (request.method, request.url) == ("POST", ENDPOINT)
    assert request.headers["content-encoding"] == "aes128gcm"
    assert request.headers["ttl"] == "3600"
    assert 0 < options["timeout"] <= 10
    assert options["verify"] is not False

    assert "Título".encode() not in request.body
    opened = http_ece.decrypt(
        request.body, private_key=keys["device"], auth_secret=_unb64(keys["auth"]),
        version="aes128gcm",
    )
    assert json.loads(opened) == MESSAGE

    scheme, _, rest = request.headers["authorization"].partition(" ")
    fields = dict(part.strip().split("=", 1) for part in rest.split(","))
    assert scheme == "vapid"
    assert fields["k"] == keys["server_public"]
    public = ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _unb64(fields["k"]))
    claims = jwt.decode(
        fields["t"], public, algorithms=["ES256"], audience="https://fcm.googleapis.com"
    )
    assert claims["sub"] == "mailto:teste@example.com"


@pytest.mark.parametrize("status", [404, 410])
def test_a_dead_subscription_is_told_apart(keys, wire, status):
    from app.push_sender import PushGone

    wire.status = status
    with pytest.raises(PushGone):
        _send(keys)


@pytest.mark.parametrize("status", [400, 401, 403, 413, 429, 500, 503])
def test_any_other_refusal_is_a_failure_to_retry(keys, wire, status):
    from app.push_sender import PushFailed

    wire.status = status
    with pytest.raises(PushFailed):
        _send(keys)


def test_a_redirect_is_not_followed(keys, wire):
    """🔴 O host foi conferido no cadastro; o destino de um redirect, não."""
    from app.push_sender import PushFailed

    wire.status, wire.headers = 307, {"location": "https://169.254.169.254/"}
    with pytest.raises(PushFailed):
        _send(keys)

    assert len(wire.requests) == 1


def test_a_network_error_is_a_failure_and_the_log_hides_the_endpoint(
    keys, wire, caplog, monkeypatch
):
    """O endpoint é a senha do aparelho, e a exceção do `requests` o traz."""
    import requests

    from app.push_sender import PushFailed, logger

    # O Alembic da suíte (`fileConfig`) desliga os loggers que já existiam.
    monkeypatch.setattr(logger, "disabled", False)
    wire.error = requests.ConnectionError(f"falhou em {ENDPOINT}")
    with caplog.at_level(logging.DEBUG), pytest.raises(PushFailed) as failure:
        _send(keys)

    assert "ConnectionError" in caplog.text
    assert "aparelho-secreto" not in caplog.text + str(failure.value)


def test_a_malformed_server_key_is_a_failure_not_a_crash(keys):
    from app.push_sender import PushFailed

    with pytest.raises(PushFailed):
        _send({**keys, "server_private": "isto-nao-e-uma-chave"})


def test_the_library_is_not_loaded_when_the_api_starts():
    """Cold start: só quem envia paga o import. Processo novo, porque este já pode
    tê-la carregado."""
    code = (
        "import sys, app.main, app.push_sender; "
        "print([m for m in ('pywebpush', 'requests', 'aiohttp') if m in sys.modules])"
    )
    from tests.conftest import BACKEND_DIR

    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, cwd=BACKEND_DIR, timeout=60,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]"

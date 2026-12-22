"""Aparelhos de mentira para os testes de notificação.

As chaves são geradas a cada execução: nenhuma vai para o repositório.
"""

import base64
import os


def b64url(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def endpoint_for(name: str) -> str:
    return f"https://fcm.googleapis.com/fcm/send/{name}"


def device_body(endpoint: str) -> dict:
    """O corpo que o browser manda (`PushSubscription.toJSON()`): 65 bytes de
    ponto sem compressão e 16 de segredo. Tem o formato certo, não um ponto da
    curva: serve para o cadastro, não para cifrar."""
    return {
        "endpoint": endpoint,
        "keys": {"p256dh": b64url(b"\x04" + os.urandom(64)), "auth": b64url(os.urandom(16))},
    }

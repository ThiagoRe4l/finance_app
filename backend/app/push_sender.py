"""Envio de uma notificação por Web Push (N-4, `docs/pwa-notificacoes.md`).

`pywebpush` (e com ele `requests` e `aiohttp`) é importado **dentro** de `send`:
só o cron e o botão de teste pagam por ele, não o cold start da API.

⚠️ O endpoint é, na prática, a senha do aparelho, e as exceções do `requests` o
trazem no texto. Daqui só saem o tipo do erro e o status, sem a exceção original.
"""

import json
import logging
from typing import Dict

from app.settings import PushConfig

logger = logging.getLogger(__name__)

TIMEOUT_SECONDS = 5


class PushGone(Exception):
    """404 ou 410: a inscrição morreu e deve ser apagada."""


class PushFailed(Exception):
    """Qualquer outra falha: vale tentar de novo."""


def send(
    *, endpoint: str, p256dh: str, auth: str, message: Dict[str, str], config: PushConfig, ttl: int
) -> None:
    """Cifra e envia. `ttl`: por quantos segundos o serviço guarda a mensagem para
    um aparelho sem rede (o padrão da biblioteca, zero, a descartaria)."""
    failure = None
    try:
        import requests
        from pywebpush import WebPushException, webpush

        with requests.Session() as http:
            # O host foi conferido no cadastro; o destino de um redirect, não.
            http.max_redirects = 0
            try:
                webpush(
                    subscription_info={
                        "endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth},
                    },
                    data=json.dumps(message, ensure_ascii=False),
                    vapid_private_key=config.private_key,
                    vapid_claims={"sub": config.subject},
                    timeout=TIMEOUT_SECONDS,
                    ttl=ttl,
                    requests_session=http,
                )
                return
            except WebPushException as exc:
                status = getattr(exc.response, "status_code", None)
                if status in (404, 410):
                    failure = PushGone()
                else:
                    logger.warning("push recusado: status %s", status)
                    failure = PushFailed()
    except Exception as exc:  # rede, chave malformada: nada disso pode virar 500
        logger.warning("push falhou: %s", type(exc).__name__)
        failure = PushFailed()

    # Fora do `except`: assim a exceção original não vai no traceback.
    raise failure

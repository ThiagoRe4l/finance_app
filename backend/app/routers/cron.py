"""Disparo diário das notificações (N-1 a N-3, `docs/pwa-notificacoes.md`).

Chamado pela Vercel, sem cookie: fica **fora** dos `DATA_ROUTERS`, e a proteção é
o `CRON_SECRET`.

A sessão daqui não tem dono. A única tabela lida assim é `users`; preferências e
aparelhos são lidos dentro de `acting_as`, uma pessoa por vez, com o filtro de
dono ligado.
"""

import datetime
import hmac
import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session

from app import models, notification_rules, push_devices, push_sender, schemas, settings
from app.database import get_db
from app.tenancy import acting_as

logger = logging.getLogger(__name__)

# Aparelho desligado à noite ainda recebe na manhã seguinte.
REMINDER_TTL_SECONDS = 24 * 60 * 60


def require_cron_secret(request: Request) -> None:
    """401 sem segredo configurado (fail closed) ou com o cabeçalho errado.

    Em bytes: `compare_digest` recusa texto fora do ASCII, e o cabeçalho vem de fora.
    """
    secret = settings.resolve_cron_secret()
    received = request.headers.get("authorization", "")
    if secret is None or not hmac.compare_digest(
        received.encode("utf-8"), f"Bearer {secret}".encode("utf-8")
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Não autorizado.")


router = APIRouter(
    prefix="/cron",
    tags=["Cron"],
    dependencies=[Depends(require_cron_secret)],
)


@router.get("/notifications", response_model=schemas.CronNotificationsResult)
def send_notifications(
    date: Optional[datetime.date] = Query(
        None, description="Simulação: conta o que sairia nesta data, sem enviar nem gravar"
    ),
    db: Session = Depends(get_db),
):
    simulation = date is not None
    day = date if simulation else notification_rules.today_in_brazil()
    config = settings.resolve_push_config()
    if config is None and not simulation:
        # 200 com zeros esconderia a configuração faltando.
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Notificações não configuradas no servidor.",
        )

    counts = {"sent": 0, "skipped": 0, "removed": 0, "failed": 0}
    allowed = settings.resolve_allowed_emails()
    # Colunas, não objetos: cada `commit` abaixo expiraria os objetos carregados.
    users = db.query(models.User.id, models.User.email).order_by(models.User.id).all()

    for user_id, email in users:
        if not settings.is_email_allowed(email, allowed):
            continue
        with acting_as(db, user_id):
            preferences = db.query(models.NotificationPreferences).first()
            message = notification_rules.message_for(
                day,
                month_end=preferences.month_end if preferences else True,
                closing_day=preferences.closing_day if preferences else None,
            )
            if message is None:
                continue
            devices = db.query(
                models.PushSubscription.id,
                models.PushSubscription.endpoint,
                models.PushSubscription.p256dh,
                models.PushSubscription.auth,
                models.PushSubscription.last_sent_on,
            ).order_by(models.PushSubscription.id).all()

            for device in devices:
                if simulation:
                    outcome = "skipped" if device.last_sent_on == day else "sent"
                else:
                    outcome = _deliver(db, user_id, device, day, message, config)
                counts[outcome] += 1

    return schemas.CronNotificationsResult(date=day, **counts)


def _deliver(db: Session, user_id: int, device, day, message, config) -> str:
    """Reserva, envia e desfaz a reserva se falhar. Nunca levanta por causa do
    envio: o erro de um aparelho não pode parar os outros."""
    if not push_devices.reserve_day(db, user_id, device.id, day):
        return "skipped"
    try:
        push_sender.send(
            endpoint=device.endpoint, p256dh=device.p256dh, auth=device.auth,
            message=message, config=config, ttl=REMINDER_TTL_SECONDS,
        )
    except push_sender.PushGone:
        push_devices.delete_device(db, user_id, device.id)
        return "removed"
    except Exception as exc:
        logger.warning("aparelho %s: %s", device.id, type(exc).__name__)
        push_devices.release_day(db, user_id, device.id, day, device.last_sent_on)
        return "failed"
    return "sent"

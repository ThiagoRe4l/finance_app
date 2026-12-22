"""Escritas em `push_subscriptions` que precisam ser atômicas (N-2).

⚠️ **Único arquivo com `UPDATE`/`DELETE` em massa**, travado por
`test_bulk_writes_are_confined_to_the_device_module`: o filtro de dono da
D-Tenant-3 só age em `SELECT`, então aqui o dono vai escrito em cada `WHERE`.

A exceção é `register_device`, que muda o dono da linha. O que a autoriza é
conhecer o `endpoint`, um endereço secreto que só o próprio aparelho tem. Ela não
lê nem devolve nada da pessoa anterior.
"""

import datetime
from typing import Optional

from sqlalchemy import case, delete, or_, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import PushSubscription


def register_device(db: Session, owner: int, endpoint: str, p256dh: str, auth: str) -> None:
    """Inscreve o aparelho, ou o traz para `owner` se já estava inscrito.

    O dia reservado é mantido quando o dono é o mesmo (reabrir o app não pode
    repetir o aviso) e liberado na troca (o aviso que saiu era da outra conta).
    """
    take = (
        update(PushSubscription)
        .where(PushSubscription.endpoint == endpoint)
        .values(
            owner_id=owner,
            p256dh=p256dh,
            auth=auth,
            last_sent_on=case(
                (PushSubscription.owner_id == owner, PushSubscription.last_sent_on), else_=None
            ),
        )
        .execution_options(synchronize_session=False)
    )
    if db.execute(take).rowcount:
        db.commit()
        return

    db.add(PushSubscription(owner_id=owner, endpoint=endpoint, p256dh=p256dh, auth=auth))
    try:
        db.commit()
    except IntegrityError:
        # Outra requisição inscreveu o mesmo aparelho no meio: agora ele existe.
        db.rollback()
        if not db.execute(take).rowcount:
            raise
        db.commit()


def reserve_day(db: Session, owner: int, device_id: int, day: datetime.date) -> bool:
    """Reserva `day` antes de enviar. `False` se já estava reservado ou se o
    aparelho não é mais de `owner`. Um `UPDATE` só: dois disparos simultâneos do
    cron não passam os dois."""
    reserved = db.execute(
        update(PushSubscription)
        .where(
            PushSubscription.id == device_id,
            PushSubscription.owner_id == owner,
            or_(PushSubscription.last_sent_on.is_(None), PushSubscription.last_sent_on != day),
        )
        .values(last_sent_on=day)
        .execution_options(synchronize_session=False)
    ).rowcount
    db.commit()
    return bool(reserved)


def release_day(
    db: Session, owner: int, device_id: int, day: datetime.date, previous: Optional[datetime.date]
) -> None:
    """Devolve o valor anterior: o envio falhou e pode ser tentado de novo."""
    db.execute(
        update(PushSubscription)
        .where(
            PushSubscription.id == device_id,
            PushSubscription.owner_id == owner,
            PushSubscription.last_sent_on == day,
        )
        .values(last_sent_on=previous)
        .execution_options(synchronize_session=False)
    )
    db.commit()


def delete_device(db: Session, owner: int, device_id: int) -> None:
    db.execute(
        delete(PushSubscription)
        .where(PushSubscription.id == device_id, PushSubscription.owner_id == owner)
        .execution_options(synchronize_session=False)
    )
    db.commit()

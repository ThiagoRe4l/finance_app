"""Preferências e aparelhos das notificações (N-3, `docs/pwa-notificacoes.md`)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import models, push_devices, push_sender, schemas, settings
from app.notification_rules import TEST_MESSAGE
from app.tenancy import owned_db, owner_id

router = APIRouter(
    prefix="/notifications",
    tags=["Notifications"],
)

TEST_TTL_SECONDS = 60


def _require_push_config() -> settings.PushConfig:
    config = settings.resolve_push_config()
    if config is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Notificações não configuradas no servidor.",
        )
    return config


def _find_device(db: Session, endpoint: str) -> Optional[models.PushSubscription]:
    """Só acha aparelho do dono da sessão: o filtro da D-Tenant-3 age aqui."""
    return db.query(models.PushSubscription).filter(
        models.PushSubscription.endpoint == endpoint
    ).first()


def _state(db: Session) -> schemas.NotificationSettings:
    """Sem linha de preferências valem os padrões, e a leitura não a cria."""
    config = settings.resolve_push_config()
    preferences = db.query(models.NotificationPreferences).first()
    return schemas.NotificationSettings(
        configured=config is not None,
        public_key=config.public_key if config else None,
        month_end=preferences.month_end if preferences else True,
        closing_day=preferences.closing_day if preferences else None,
        devices=db.query(models.PushSubscription).count(),
    )


@router.get("", response_model=schemas.NotificationSettings)
def get_notifications(db: Session = Depends(owned_db)):
    return _state(db)


@router.patch("", response_model=schemas.NotificationSettings)
def update_notifications(
    payload: schemas.NotificationSettingsUpdate, db: Session = Depends(owned_db)
):
    changes = payload.model_dump(exclude_unset=True)
    # Duas primeiras edições simultâneas: a perdedora cai no UNIQUE do dono e, na
    # segunda volta, edita a linha que a outra criou.
    for attempt in range(2):
        preferences = db.query(models.NotificationPreferences).first()
        if preferences is None:
            preferences = models.NotificationPreferences(owner_id=owner_id(db))
            db.add(preferences)
        for field, value in changes.items():
            setattr(preferences, field, value)
        try:
            db.commit()
            break
        except IntegrityError:
            db.rollback()
            if attempt:
                raise
    return _state(db)


@router.post(
    "/devices", response_model=schemas.NotificationSettings, status_code=status.HTTP_201_CREATED
)
def register_device(payload: schemas.PushDeviceCreate, db: Session = Depends(owned_db)):
    _require_push_config()
    push_devices.register_device(
        db, owner_id(db), payload.endpoint, payload.keys.p256dh, payload.keys.auth
    )
    return _state(db)


@router.post("/devices/remove", status_code=status.HTTP_204_NO_CONTENT)
def remove_device(payload: schemas.PushDeviceRef, db: Session = Depends(owned_db)):
    device = _find_device(db, payload.endpoint)
    if device is not None:
        push_devices.delete_device(db, owner_id(db), device.id)


@router.post("/devices/test", status_code=status.HTTP_204_NO_CONTENT)
def test_device(payload: schemas.PushDeviceRef, db: Session = Depends(owned_db)):
    """Manda uma mensagem de teste. Não conta como o aviso do dia."""
    config = _require_push_config()
    device = _find_device(db, payload.endpoint)
    if device is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Aparelho não inscrito."
        )
    try:
        push_sender.send(
            endpoint=device.endpoint, p256dh=device.p256dh, auth=device.auth,
            message=TEST_MESSAGE, config=config, ttl=TEST_TTL_SECONDS,
        )
    except push_sender.PushGone:
        push_devices.delete_device(db, owner_id(db), device.id)
        raise HTTPException(
            status_code=status.HTTP_410_GONE,
            detail="A inscrição deste aparelho expirou. Ative de novo.",
        )
    except push_sender.PushFailed:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="O serviço de notificações não respondeu. Tente de novo.",
        )

"""Importação de fatura (PDF, CSV, OFX, Excel, TXT) — `docs/importacao-fatura.md`.

Duas etapas (D-Import-1): `preview` lê e devolve as linhas, sem gravar;
`confirm` grava as escolhidas, tudo ou nada. O arquivo fica só em memória
(D-Import-2).
"""

import datetime
from decimal import Decimal
from typing import Iterable, NamedTuple

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from starlette.concurrency import run_in_threadpool
from sqlalchemy import func
from sqlalchemy.orm import Session

from app import models, schemas
from app import installment_service
from app.invoice_import import (
    InvoiceUnreadable,
    installment_base_title,
    normalize_title,
)
from app.invoice_files import parse_invoice_file
from app.routers.transactions import schedule_owner
from app.tenancy import owned_db, owner_id

router = APIRouter(prefix="/imports", tags=["Imports"])

#: Abaixo do limite de corpo da função serverless da Vercel (4,5 MB).
MAX_FILE_BYTES = 4 * 1024 * 1024

#: D-Import-9: o formato sai do conteúdo; o `Content-Type` só barra o que o
#: browser mandaria sem *preflight* (`text/plain`, formulário).
ACCEPTED_CONTENT_TYPES = ("application/octet-stream", "application/pdf")

DedupKey = tuple[datetime.date, str, Decimal, str]


def _key(date: datetime.date, tx_type: str, amount: Decimal, title: str) -> DedupKey:
    """D-Import-4: mesma data, tipo, valor e descrição normalizada."""
    return (date, tx_type, Decimal(amount).quantize(Decimal("0.01")), normalize_title(title))


def _account_or_404(db: Session, account_id: int) -> models.Account:
    account = db.query(models.Account).filter(models.Account.id == account_id).first()
    if not account:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conta não encontrada.")
    return account


class _Existing(NamedTuple):
    id: int
    #: Débito que pode passar para crédito (CR-5, `docs/credito.md`).
    convertible: bool


def _existing_by_key(
    db: Session, account_id: int, days: Iterable[datetime.date]
) -> dict[DedupKey, list[_Existing]]:
    """As transações da conta por chave, nos dias da fatura. Pela sessão
    escopada: só o que é do dono (D-Import-6).

    O dia é o da **compra**, `coalesce(purchase_date, date)` (CR-5): casa tanto
    com o que já é crédito quanto com o que ficou débito.

    **Uma lista por chave, não conjunto** (revisão de 12/11/2026): com um CAFE
    já lançado e dois na fatura, só um é a duplicada — o segundo é outra compra.
    As que não se convertem vêm antes: são as primeiras a casar."""
    days = list(days)
    if not days:
        return {}
    tx = models.Transaction
    day = func.coalesce(tx.purchase_date, tx.date)
    rows = db.query(tx).filter(
        tx.account_id == account_id, day >= min(days), day <= max(days)
    ).order_by(tx.id).all()
    found: dict[DedupKey, list[_Existing]] = {}
    for row in rows:
        key = _key(row.purchase_date or row.date, row.type, row.amount, row.title)
        convertible = row.purchase_date is None and schedule_owner(row) is None
        found.setdefault(key, []).append(_Existing(row.id, convertible))
    for matches in found.values():
        matches.sort(key=lambda match: match.convertible)
    return found


def _installment_match(db: Session, scheduled, entry) -> "schemas.InstallmentMatch | None":
    """D-Import-8: o parcelamento com cronograma, nesta conta, com o mesmo total
    de parcelas e o título normalizado contido no da linha (ou o contrário)."""
    if entry.installment_hint is None:
        return None
    number, total = entry.installment_hint
    line_title = normalize_title(installment_base_title(entry.title))
    if not line_title:
        return None
    candidates = [
        (installment, normalize_title(installment_base_title(installment.title)))
        for installment in scheduled
        if installment.total_installments == total
    ]
    # Título igual vence; só então um contido no outro **por palavras inteiras**
    # e com 4+ letras ("TV" casava toda linha com "TV"; "MAGAZINE" casava
    # "MAGAZINELUIZA" — revisão de 12/11/2026).
    exact = [c for c in candidates if c[1] == line_title]
    partial = [c for c in candidates if c[1] != line_title and _words_contained(c[1], line_title)]
    for installment, _ in (exact or partial)[:1]:
        parcel = db.query(models.Transaction.id).filter(
            models.Transaction.installment_id == installment.id,
            models.Transaction.installment_number == number,
        ).first()
        return schemas.InstallmentMatch(
            installment_id=installment.id,
            installment_title=installment.title,
            transaction_id=parcel.id if parcel else None,
        )
    return None


MIN_MATCH_CHARS = 4


def _words_contained(a: str, b: str) -> bool:
    """`a` dentro de `b` ou `b` dentro de `a`, por palavras inteiras, e o menor
    com pelo menos `MIN_MATCH_CHARS` letras."""
    small, big = sorted((a, b), key=len)
    return len(small) >= MIN_MATCH_CHARS and f" {small} " in f" {big} "


def _category_by_title(db: Session) -> dict[str, int]:
    """Descrição normalizada → categoria da transação **mais recente** com ela
    (D-Import-5). Só colunas, só do dono."""
    rows = db.query(models.Transaction.title, models.Transaction.category_id).order_by(
        models.Transaction.date.desc(), models.Transaction.id.desc()
    ).all()
    suggestions: dict[str, int] = {}
    for title, category_id in rows:
        suggestions.setdefault(normalize_title(title), category_id)
    return suggestions


async def _read_body(request: Request) -> bytes:
    """O corpo, lido em pedaços até o teto de 4 MB (revisão de segurança,
    12/11/2026). `Content-Length` declarado acima do teto é recusado sem ler
    nada; sem o cabeçalho (chunked), a leitura para no primeiro byte a mais."""
    declared = request.headers.get("content-length")
    if declared is not None and declared.isdigit() and int(declared) > MAX_FILE_BYTES:
        raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="O arquivo passa de 4 MB.")
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_FILE_BYTES:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail="O arquivo passa de 4 MB.")
    return bytes(body)


@router.post(
    "/invoice/preview",
    response_model=schemas.InvoicePreview,
    openapi_extra={
        "requestBody": {
            "required": True,
            "content": {
                content_type: {"schema": {"type": "string", "format": "binary"}}
                for content_type in ACCEPTED_CONTENT_TYPES
            },
        }
    },
)
async def preview_invoice(
    request: Request,
    due_date: datetime.date = Query(..., description="Vencimento da fatura: dá o ano das linhas"),
    account_id: int = Query(..., description="Conta (cartão) onde as linhas serão lançadas"),
    db: Session = Depends(owned_db),
):
    """Lê a fatura e devolve as linhas reconhecidas, **sem gravar nada**.

    `async` só para ler o corpo com teto; o trabalho de banco e de arquivo é
    síncrono e vai para o threadpool, como nas rotas `def`."""
    content_type = request.headers.get("content-type") or ""
    if content_type.split(";")[0].strip().lower() not in ACCEPTED_CONTENT_TYPES:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Envie o arquivo da fatura como application/octet-stream ou application/pdf.",
        )
    data = await _read_body(request)
    return await run_in_threadpool(_preview, data, due_date, account_id, db)


def _preview(data: bytes, due_date: datetime.date, account_id: int, db: Session) -> schemas.InvoicePreview:
    _account_or_404(db, account_id)

    try:
        invoice = parse_invoice_file(data, due_date)
    except InvoiceUnreadable as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))

    entries = invoice.entries
    existing = _existing_by_key(db, account_id, (e.date for e in entries))
    suggestions = _category_by_title(db) if entries else {}
    scheduled = (
        db.query(models.Installment).filter(
            models.Installment.account_id == account_id,
            models.Installment.first_due_date.isnot(None),
        ).order_by(models.Installment.id).all()
        if any(e.installment_hint for e in entries) else []
    )

    items = []
    for entry in entries:
        # Crédito (CR-5): menos a parcela, que o leitor já pôs no vencimento, o
        # pagamento da fatura e a linha depois do vencimento informado.
        is_credit = (
            entry.installment_hint is None and not entry.is_payment and entry.date <= due_date
        )
        matches = existing.get(_key(entry.date, entry.type, entry.amount, entry.title))
        found = matches.pop(0) if matches else None
        duplicate = found is not None
        match = _installment_match(db, scheduled, entry)
        if match is not None and match.transaction_id is not None:
            # A parcela já está no extrato (gerada pelo parcelamento).
            duplicate = True
        items.append(schemas.InvoicePreviewItem(
            date=due_date if is_credit else entry.date,
            purchase_date=entry.date if is_credit else None,
            title=entry.title,
            amount=entry.amount,
            type=entry.type,
            installment_hint=(
                schemas.InstallmentHint(current=entry.installment_hint[0], total=entry.installment_hint[1])
                if entry.installment_hint else None
            ),
            is_payment=entry.is_payment,
            duplicate=duplicate,
            selected=not (duplicate or entry.is_payment),
            suggested_category_id=suggestions.get(normalize_title(entry.title)),
            installment_match=match,
            convert_transaction_id=(
                found.id if found is not None and found.convertible and is_credit else None
            ),
        ))

    return schemas.InvoicePreview(
        format=invoice.format,
        bank=invoice.bank,
        lines_read=invoice.lines_read,
        items=items,
    )


def _pass_to_credit(db: Session, account_id: int, request: "schemas.InvoiceToCredit | None") -> int:
    """CR-5: o débito vira crédito desta fatura. Sem commit, e confere tudo antes
    de mudar a primeira linha. Quem já é crédito é ignorado (clique duplo)."""
    if request is None:
        return 0
    ids = set(request.transaction_ids)
    rows = db.query(models.Transaction).filter(
        models.Transaction.id.in_(ids), models.Transaction.account_id == account_id
    ).all()
    if len(rows) != len(ids):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transação não encontrada.")
    debits = [row for row in rows if row.purchase_date is None]
    for row in debits:
        reason = schedule_owner(row)
        if reason:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{reason} não pode virar crédito: a data dela não é editável.",
            )
        if row.date > request.due_date:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=schemas.PURCHASE_AFTER_DUE)
    for row in debits:
        row.purchase_date, row.date = row.date, request.due_date
    return len(debits)


@router.post(
    "/invoice/confirm",
    response_model=schemas.InvoiceConfirmResult,
    status_code=status.HTTP_201_CREATED,
)
def confirm_invoice(payload: schemas.InvoiceConfirm, db: Session = Depends(owned_db)):
    """Grava as linhas escolhidas, numa transação de banco só. Confere a
    duplicidade de novo no servidor e pula a repetida (D-Import-4)."""
    _account_or_404(db, payload.account_id)

    category_ids = {item.category_id for item in payload.items}
    found = {
        row.id for row in db.query(models.Category.id).filter(models.Category.id.in_(category_ids)).all()
    }
    if found != category_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoria não encontrada.")

    # D-Import-8: parcelamento a vincular, buscado pela sessão escopada e na
    # mesma conta — de outro dono ou de outra conta é 404, antes de gravar.
    linked_ids = {item.installment_id for item in payload.items if item.installment_id is not None}
    linked = {
        row.id: row for row in db.query(models.Installment).filter(
            models.Installment.id.in_(linked_ids),
            models.Installment.account_id == payload.account_id,
        ).all()
    } if linked_ids else {}
    if set(linked) != linked_ids:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Parcelamento não encontrado.")
    if any(row.first_due_date is None for row in linked.values()):
        # Parcelamento antigo não tem cronograma: vincular marcaria a linha como
        # parcela gerada (o PATCH a renomearia, o DELETE a apagaria) e o restante
        # dele contaria a parcela duas vezes no saldo comprometido.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Parcelamento antigo, sem cronograma, não aceita parcelas vinculadas pela importação.",
        )
    claimed: set[tuple[int, int]] = set()
    for item in payload.items:
        if item.installment_id is None:
            continue
        if item.installment_number > linked[item.installment_id].total_installments:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="O número da parcela passa do total do parcelamento.",
            )
        # Uma parcela k por parcelamento: vincular a k quando ela já está no
        # extrato (ou duas vezes no mesmo pedido) duplicaria a parcela, que o
        # PATCH e o DELETE do parcelamento tratam como gerada (revisão de 12/11).
        slot = (item.installment_id, item.installment_number)
        exists = db.query(models.Transaction.id).filter(
            models.Transaction.installment_id == item.installment_id,
            models.Transaction.installment_number == item.installment_number,
        ).first()
        if exists or slot in claimed:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"A parcela {item.installment_number} deste parcelamento já está lançada.",
            )
        claimed.add(slot)

    converted = _pass_to_credit(db, payload.account_id, payload.to_credit)

    existing = _existing_by_key(
        db, payload.account_id, (item.purchase_date or item.date for item in payload.items)
    )
    owner = owner_id(db)
    created = skipped = 0
    for item in payload.items:
        # O parcelamento criado grava a parcela com o título **sem** o sufixo
        # ("LOJA X"), então a chave tem que usar esse mesmo título; com o da
        # linha ("LOJA X PARC 03/10") o reenvio nunca casava e criava outro
        # parcelamento (revisão de 12/11/2026).
        stored_title = (
            installment_base_title(item.title) or item.title
            if item.create_installment else item.title
        )
        key = _key(item.purchase_date or item.date, item.type, item.amount, stored_title)
        # Cada transação existente "consome" uma linha igual da fatura; a
        # escolha explícita do usuário (`allow_duplicate`) vence a checagem.
        if existing.get(key) and not item.allow_duplicate:
            existing[key].pop(0)
            skipped += 1
            continue
        if item.create_installment:
            # A parcela atual é esta linha: o cadastro a gera junto com as
            # futuras, sem uma avulsa a mais (D-Import-8).
            installment_service.create_with_parcels(
                db,
                owner,
                title=installment_base_title(item.title) or item.title,
                category_id=item.category_id,
                account_id=payload.account_id,
                total_installments=item.installment_total,
                current_installment=item.installment_current,
                current_due_date=item.date,
                installment_amount=item.amount,
            )
        else:
            db.add(models.Transaction(
                owner_id=owner,
                title=item.title,
                type=item.type,
                amount=item.amount,
                date=item.date,
                purchase_date=item.purchase_date,
                category_id=item.category_id,
                is_fixed=False,
                account_id=payload.account_id,
                installment_id=item.installment_id,
                installment_number=item.installment_number,
            ))
        created += 1

    db.commit()
    return schemas.InvoiceConfirmResult(created=created, skipped_duplicates=skipped, converted=converted)

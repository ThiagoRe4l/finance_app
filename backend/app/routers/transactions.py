import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload
from typing import List, Optional

from app.tenancy import owned_db, owner_id
from app import models, schemas
from app import period_aggregates as agg
from app.installment_schedule import add_months

router = APIRouter(
    prefix="/transactions",
    tags=["Transactions"]
)


def schedule_owner(transaction: models.Transaction) -> Optional[str]:
    """Quem decide a data desta transação, se não for o usuário: ela não vira
    crédito (CR-2 e CR-5)."""
    if transaction.installment_number is not None:
        return "Parcela gerada"
    if transaction.subscription_id is not None:
        return "Cobrança de assinatura"
    if transaction.shared_expense_id is not None:
        return "Parte de despesa compartilhada"
    return None


def newest_first():
    """Ordem de toda lista de transações: `date` desc; no mesmo dia, o dia da
    compra desc (CR-2: a fatura inteira tem a mesma `date`); depois `id` desc."""
    return (
        models.Transaction.date.desc(),
        func.coalesce(models.Transaction.purchase_date, models.Transaction.date).desc(),
        models.Transaction.id.desc(),
    )


@router.post("", response_model=schemas.TransactionResponse, status_code=status.HTTP_201_CREATED)
def create_transaction(transaction: schemas.TransactionCreate, db: Session = Depends(owned_db)):
    # 1. Busca a conta correspondente
    account = db.query(models.Account).filter(models.Account.id == transaction.account_id).first()
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conta não encontrada."
        )

    # 2. Valida a categoria
    category = db.query(models.Category).filter(
        models.Category.id == transaction.category_id
    ).first()
    if not category:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Categoria não encontrada."
        )

    # 3. Valida o parcelamento de origem, quando informado
    if transaction.installment_id is not None:
        installment = db.query(models.Installment).filter(
            models.Installment.id == transaction.installment_id
        ).first()
        if not installment:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parcelamento não encontrado."
            )

    # 4. Verifica o tipo da transação
    #
    # O saldo **não** é tocado aqui: ele é derivado do ledger na leitura
    # (`app/account_balance.py`). A ordem "valide as FKs antes de mutar saldo"
    # perdeu o objeto — não há mais saldo a corromper no meio da requisição.
    if transaction.type not in ("ENTRADA", "SAÍDA"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tipo de transação inválido. Deve ser 'ENTRADA' ou 'SAÍDA'."
        )

    # 5. Instancia a transação
    db_transaction = models.Transaction(
        owner_id=owner_id(db),
        title=transaction.title,
        type=transaction.type,
        amount=transaction.amount,
        date=transaction.date,
        purchase_date=transaction.purchase_date,
        category_id=transaction.category_id,
        is_fixed=transaction.is_fixed,
        account_id=transaction.account_id,
        installment_id=transaction.installment_id
    )

    # 6. Salva no banco de dados
    db.add(db_transaction)
    db.commit()
    db.refresh(db_transaction)

    return db_transaction

@router.get("", response_model=List[schemas.TransactionResponse])
def list_transactions(
    period: Optional[str] = Query(
        None,
        description="YYYY-MM, YYYY, YYYY-MM..YYYY-MM, 3m, 6m, 12m ou all. Ausente = o histórico inteiro.",
    ),
    db: Session = Depends(owned_db),
):
    """Transações do dono, **da mais nova para a mais antiga** (`newest_first`).

    Com `period` (`docs/periodos.md`, PER-8) devolve só o período, com a mesma
    gramática do Dashboard; valor inválido é 422. Sem `period` devolve tudo, como
    antes — a tela de Transações é quem manda o período.
    """
    query = db.query(models.Transaction).options(
        joinedload(models.Transaction.installment),
        joinedload(models.Transaction.category)
    )
    if period is not None:
        chosen = agg.resolve_period(db, period)
        # `end` é exclusivo (PER-2).
        query = query.filter(
            models.Transaction.date >= chosen.start,
            models.Transaction.date < chosen.end,
        )
    return query.order_by(*newest_first()).all()


@router.get("/credit-due-date", response_model=schemas.CreditDueDate)
def suggest_credit_due_date(
    purchase_date: Optional[datetime.date] = Query(None, description="Dia da compra. Ausente = hoje."),
    db: Session = Depends(owned_db),
):
    """CR-3: o mês seguinte ao da compra, no dia da fatura do último crédito
    cadastrado; sem nenhum, no mesmo dia da compra. É sugestão, não regra."""
    purchase = purchase_date or datetime.date.today()
    if not 1900 <= purchase.year <= 2200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Data fora do intervalo aceito (1900 a 2200).",
        )
    last_due = db.query(models.Transaction.date).filter(
        models.Transaction.purchase_date.isnot(None)
    ).order_by(models.Transaction.id.desc()).limit(1).scalar()

    # `add_months` limita o dia ao fim do mês a partir da âncora, que por isso
    # tem que ter o dia certo: um mês de 31 dias antes do mês da compra serve
    # para qualquer dia (dezembro do ano anterior).
    day = (last_due or purchase).day
    anchor = datetime.date(purchase.year - 1, 12, day)
    return schemas.CreditDueDate(due_date=add_months(anchor, purchase.month + 1))


@router.patch("/{transaction_id}", response_model=schemas.TransactionResponse)
def update_transaction(
    transaction_id: int,
    payload: schemas.TransactionUpdate,
    db: Session = Depends(owned_db)
):
    """Edição parcial.

    Não há estorno nem reaplicação de saldo: com o saldo derivado do ledger, a
    próxima leitura simplesmente recalcula. O `_apply_to_balance` que existia
    aqui — e a regra de ordenar as validações antes de encostar no saldo —
    perderam o objeto junto com a coluna.
    """
    transaction = db.query(models.Transaction).filter(
        models.Transaction.id == transaction_id
    ).first()
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transação não encontrada."
        )

    # `exclude_unset` separa "não enviado" de "enviado como null" — é o que
    # torna `installment_id: null` um desvínculo explícito em vez de ruído.
    data = payload.model_dump(exclude_unset=True)

    # Parte de despesa compartilhada: só a categoria é do dono da parte
    # (D-Shared-6). Valor, data e título são do grupo — mexer neles por aqui
    # quebraria a soma das partes. Vem **antes** das outras validações: um
    # `type` ou `installment_id` numa parte é 409 pela trava, não 400 por
    # outra regra que o acaso pegasse primeiro.
    if transaction.shared_expense_id is not None and set(data) - {"category_id"}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Esta transação é parte de uma despesa compartilhada: só a "
                "categoria pode ser alterada por aqui. O resto muda pela despesa."
            ),
        )

    # A data da parcela gerada e da cobrança de assinatura é do cronograma delas
    # (CR-2): virar crédito daria duas donas para a mesma data.
    if data.get("purchase_date") is not None:
        owner_of_the_date = schedule_owner(transaction)
        if owner_of_the_date:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"{owner_of_the_date} não pode virar crédito: a data dela vem do cronograma.",
            )

    # --- 1. Validações. Nada de saldo antes daqui. ---
    if "category_id" in data:
        category = db.query(models.Category).filter(
            models.Category.id == data["category_id"]
        ).first()
        if not category:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Categoria não encontrada."
            )

    # Decisão B6: o vínculo com parcelamento só pode ser desfeito, nunca criado
    # ou movido depois da criação.
    if "installment_id" in data and data["installment_id"] is not None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                "O vínculo com um parcelamento só pode ser removido (installment_id: null). "
                "Para vincular a outro parcelamento, exclua a transação e crie novamente."
            )
        )

    new_type = data.get("type", transaction.type)
    if new_type not in ("ENTRADA", "SAÍDA"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tipo de transação inválido. Deve ser 'ENTRADA' ou 'SAÍDA'."
        )

    # Decisão B8: a regra exclusiva vale sobre o estado **mesclado** (payload +
    # linha do banco), não sobre o payload isolado — por isso vive aqui e não no
    # schema, e por isso é 400 e não o 422 do POST.
    merged_installment_id = (
        data["installment_id"] if "installment_id" in data else transaction.installment_id
    )
    merged_is_fixed = data.get("is_fixed", transaction.is_fixed)
    if merged_installment_id is not None and merged_is_fixed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uma transação não pode ser fixa e parcelada ao mesmo tempo."
        )

    # CR-2: mesma natureza da B8 — vale sobre o estado mesclado, por isso 400.
    merged_purchase_date = data.get("purchase_date", transaction.purchase_date)
    merged_date = data.get("date", transaction.date)
    if merged_purchase_date is not None and merged_date is not None and merged_purchase_date > merged_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=schemas.PURCHASE_AFTER_DUE,
        )

    # --- 2. Aplica os campos ---
    for field, value in data.items():
        setattr(transaction, field, value)

    # Desvincular uma parcela gerada zera o número junto: "parcela 3" sem
    # parcelamento não significa nada (P-6).
    if "installment_id" in data and data["installment_id"] is None:
        transaction.installment_number = None

    db.commit()
    db.refresh(transaction)

    return transaction


@router.delete("/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: int, db: Session = Depends(owned_db)):
    """Exclui a transação.

    Sem estorno de saldo: a linha some do ledger e o saldo derivado acompanha.
    """
    transaction = db.query(models.Transaction).filter(
        models.Transaction.id == transaction_id
    ).first()
    if not transaction:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Transação não encontrada."
        )

    # Vale para todos, inclusive quem criou: a exclusão é do grupo, e apagar
    # uma parte sozinha deixaria as outras somando menos que o total.
    if transaction.shared_expense_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Esta transação é parte de uma despesa compartilhada: "
                "exclua pela despesa."
            ),
        )

    db.delete(transaction)
    db.commit()

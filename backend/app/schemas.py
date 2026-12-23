import base64
import datetime
import re
from decimal import Decimal
from typing import Annotated, List, Optional

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)

class AccountBase(BaseModel):
    name: str = Field(..., max_length=100, description="Nome da conta bancária")
    initial_balance: Decimal = Field(Decimal("0.00"), description="Saldo inicial da conta")

class AccountCreate(AccountBase):
    pass

class AccountResponse(AccountBase):
    id: int
    current_balance: Decimal

    # Configuração moderna para compatibilidade com SQLAlchemy no Pydantic v2
    model_config = ConfigDict(from_attributes=True)

class InstallmentProgress(BaseModel):
    current_installment: int
    total_installments: int

    model_config = ConfigDict(from_attributes=True)


class CategoryRef(BaseModel):
    """Categoria aninhada nas responses de transação e parcelamento.

    Carrega `color` e `icon_name` junto do nome para que o front pinte a badge
    sem uma segunda chamada a /categories. Serialização direta do ORM pela
    relação — ver "Design Patterns" no CLAUDE.md; toda listagem que expõe este
    campo precisa de `joinedload`, senão vira N+1.
    """
    id: int
    name: str
    color: str
    icon_name: str

    model_config = ConfigDict(from_attributes=True)


def _check_calendar_year(value: datetime.date) -> datetime.date:
    """O cronograma soma até 120 meses: perto do ano 1 ou do 9999 o calendário
    estourava como 500. Uma regra só para o cadastro e para a importação."""
    if not 1900 <= value.year <= 2200:
        raise ValueError("Data fora do intervalo aceito (1900 a 2200).")
    return value


PURCHASE_AFTER_DUE = "A data da compra não pode ser depois do vencimento da fatura."


class TransactionCreate(BaseModel):
    title: str = Field(..., max_length=150, description="Título/descrição da transação")
    type: str = Field(..., description="Tipo de transação: 'ENTRADA' ou 'SAÍDA'")
    amount: Decimal = Field(..., gt=0, description="Valor da transação")
    date: datetime.date = Field(
        ..., description="Dia em que o dinheiro sai ou entra; no crédito, o vencimento da fatura"
    )
    purchase_date: Optional[datetime.date] = Field(
        None, description="Dia da compra no crédito (CR-1); nulo = débito"
    )
    category_id: int = Field(..., description="ID da categoria cadastrada")
    is_fixed: bool = Field(False, description="Indica se é uma despesa fixa/recorrente")
    account_id: int = Field(..., description="ID da conta bancária relacionada")
    installment_id: Optional[int] = Field(None, description="ID do parcelamento de origem, se houver")

    @field_validator('type')
    @classmethod
    def normalize_type(cls, v: str) -> str:
        if isinstance(v, str):
            return v.upper()
        return v

    @model_validator(mode='after')
    def check_fixed_and_installment_exclusive(self):
        if self.installment_id is not None and self.is_fixed:
            raise ValueError("Uma transação não pode ser fixa e parcelada ao mesmo tempo.")
        return self

    @field_validator("purchase_date")
    @classmethod
    def check_purchase_date_range(cls, v: Optional[datetime.date]) -> Optional[datetime.date]:
        return v if v is None else _check_calendar_year(v)

    @model_validator(mode='after')
    def check_purchase_before_due(self):
        if self.purchase_date is not None and self.purchase_date > self.date:
            raise ValueError(PURCHASE_AFTER_DUE)
        return self


class TransactionUpdate(BaseModel):
    """Payload parcial do `PATCH /transactions/{id}`.

    Todo campo é opcional: o que não vier no corpo não é tocado. O router lê
    `model_dump(exclude_unset=True)` para distinguir "não enviado" de "enviado
    como null" — a diferença importa em `installment_id`, onde `null` é um
    pedido explícito de desvínculo.

    `account_id` **não existe aqui de propósito** (decisão A3). Com
    `extra="forbid"` a tentativa vira 422; sem ele, o Pydantic descartaria o
    campo em silêncio e a resposta 200 faria o cliente acreditar que a
    transação mudou de conta.

    As regras `is_fixed` × `installment_id` e compra × vencimento **não** estão neste schema — ver
    `update_transaction` no router. Num payload parcial elas dependem do estado
    mesclado com a linha do banco, que o schema não enxerga.
    """
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(None, max_length=150)
    type: Optional[str] = Field(None, description="'ENTRADA' ou 'SAÍDA'")
    amount: Optional[Decimal] = Field(None, gt=0)
    date: Optional[datetime.date] = None
    purchase_date: Optional[datetime.date] = Field(
        None, description="Dia da compra no crédito; null volta para débito, sem mexer em `date` (CR-2)"
    )
    category_id: Optional[int] = None
    is_fixed: Optional[bool] = None
    installment_id: Optional[int] = Field(
        None, description="Só aceita null (desvincular) — ver decisão B6"
    )

    @field_validator('type')
    @classmethod
    def normalize_type(cls, v: Optional[str]) -> Optional[str]:
        if isinstance(v, str):
            return v.upper()
        return v

    @field_validator("purchase_date")
    @classmethod
    def check_purchase_date_range(cls, v: Optional[datetime.date]) -> Optional[datetime.date]:
        return v if v is None else _check_calendar_year(v)


class CreditDueDate(BaseModel):
    """Vencimento sugerido para uma compra no crédito (CR-3)."""
    due_date: datetime.date


class TransactionResponse(BaseModel):
    id: int
    title: str
    type: str
    amount: Decimal
    date: datetime.date
    # Preenchido = crédito; `date` é então o vencimento da fatura (CR-1).
    purchase_date: Optional[datetime.date] = None
    category: CategoryRef
    is_fixed: bool
    account_id: int
    installment_id: Optional[int] = None
    # k de N quando a transação foi gerada pelo parcelamento (P-1).
    installment_number: Optional[int] = None
    # Nulo para transação comum; preenchido nas cobranças lançadas por uma
    # assinatura (R-3).
    subscription_id: Optional[int] = None
    installment: Optional[InstallmentProgress] = None
    # Nulo para transação comum. É por ele que o front distingue a parte de
    # uma despesa compartilhada, que só muda de categoria por aqui (D-Shared-6).
    shared_expense_id: Optional[int] = None

    model_config = ConfigDict(from_attributes=True)


class InvestmentCreate(BaseModel):
    name: str = Field(..., max_length=100, description="Nome do investimento")
    current_balance: Decimal = Field(..., description="Aporte ou saldo inicial do investimento")


class InvestmentResponse(BaseModel):
    id: int
    name: str
    current_balance: Decimal

    # Configuração moderna para compatibilidade com SQLAlchemy no Pydantic v2
    model_config = ConfigDict(from_attributes=True)


class InvestmentHistoryCreate(BaseModel):
    date: datetime.date = Field(..., description="Data do registro de histórico")
    balance: Decimal = Field(..., description="Saldo do investimento na data informada")


class InvestmentHistoryResponse(BaseModel):
    id: int
    date: datetime.date
    balance: Decimal
    investment_id: int

    model_config = ConfigDict(from_attributes=True)


# Novas Schemas para Categoria e Parcelamento
class CategoryBase(BaseModel):
    name: str = Field(..., max_length=50, description="Nome da categoria")
    icon_name: str = Field(..., max_length=50, description="Nome do ícone da Lucide")
    budget: Decimal = Field(Decimal("0.00"), description="Orçamento mensal para a categoria")
    color: str = Field(..., max_length=50, description="Cor em formato OKLCH ou HEX")

class CategoryCreate(CategoryBase):
    pass

class CategoryUpdate(BaseModel):
    """Payload parcial do `PATCH /categories/{id}`.

    `extra="forbid"` pelo mesmo motivo de `TransactionUpdate`: campo
    desconhecido tem que falhar barulhento, não ser descartado.
    """
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(None, max_length=50)
    icon_name: Optional[str] = Field(None, max_length=50)
    budget: Optional[Decimal] = None
    color: Optional[str] = Field(None, max_length=50)


class CategoryResponse(CategoryBase):
    id: int
    spent: Decimal = Decimal("0.00")
    txs_count: int = 0

    model_config = ConfigDict(from_attributes=True)


#: Maior valor de `Numeric(12, 2)` (`models.MONEY`): passar disso estoura a
#: coluna no Postgres, como 500 (revisão de segurança, 12/11/2026).
MAX_MONEY = Decimal("9999999999.99")


class InstallmentScheduleInput(BaseModel):
    """O que define o cronograma (P-3 a P-5). Usado pelo cadastro e pela
    pré-visualização, que por isso validam igual.

    `extra="forbid"`: `end_date` deixou de ser aceito e tem que falhar
    barulhento (422), não ser descartado em silêncio.
    """
    model_config = ConfigDict(extra="forbid")

    total_amount: Optional[Decimal] = Field(
        None, gt=0, decimal_places=2, description="Valor total. Informe este ou installment_amount."
    )
    installment_amount: Optional[Decimal] = Field(
        None, gt=0, decimal_places=2, description="Valor da parcela. Informe este ou total_amount."
    )
    total_installments: int = Field(..., ge=1, le=120)
    current_installment: int = Field(
        1, ge=1, description="Parcela ainda a pagar (D13); no cadastro, não passa do total"
    )
    current_due_date: datetime.date = Field(
        ..., description="Data de vencimento da parcela atual; ancora o cronograma"
    )

    @field_validator("current_due_date")
    @classmethod
    def check_due_date_range(cls, value: datetime.date) -> datetime.date:
        return _check_calendar_year(value)

    @model_validator(mode="after")
    def check_schedule(self):
        if (self.total_amount is None) == (self.installment_amount is None):
            raise ValueError("Informe o valor total ou o valor da parcela — exatamente um dos dois.")
        if self.current_installment > self.total_installments:
            raise ValueError("A parcela atual não pode ser maior que a quantidade de parcelas.")
        # R$ 0,02 em 3 daria uma parcela de R$ 0,00: uma SAÍDA de zero, que o
        # `TransactionCreate` recusaria (revisão de 12/11/2026).
        if (
            self.total_amount is not None
            and self.total_amount < Decimal("0.01") * self.total_installments
        ):
            raise ValueError("O valor total precisa dar pelo menos R$ 0,01 por parcela.")
        total = self.total_amount or self.installment_amount * self.total_installments
        if total > MAX_MONEY:
            raise ValueError("O valor total passa do maior valor aceito.")
        return self


class InstallmentCreate(InstallmentScheduleInput):
    title: str = Field(..., max_length=100)
    category_id: int = Field(..., description="ID da categoria cadastrada")
    account_id: int


class InstallmentPreviewParcel(BaseModel):
    number: int
    date: datetime.date
    amount: Decimal


class InstallmentPreview(BaseModel):
    """Resposta de `POST /installments/preview`: o cronograma, sem gravar."""
    total_amount: Decimal
    installment_amount: Decimal
    remaining_amount: Decimal
    first_due_date: datetime.date
    end_date: str
    installments: List[InstallmentPreviewParcel]


class InstallmentUpdate(BaseModel):
    """Payload parcial do `PATCH /installments/{id}`.

    `account_id` está fora do schema pela regra geral: IDs de relacionamento
    central são imutáveis via PATCH em toda a API. Com `extra="forbid"` a
    tentativa vira 422 em vez de ser descartada em silêncio.

    A trava de `installment_amount`/`total_installments`/`total_amount` **não**
    está aqui — ver `update_installment` no router. Ela depende de haver
    transação vinculada e de o valor ter de fato mudado, dois fatos que só o
    banco conhece.
    """
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(None, max_length=100)
    category_id: Optional[int] = None
    total_amount: Optional[Decimal] = None
    installment_amount: Optional[Decimal] = None
    current_installment: Optional[int] = Field(
        None, description="Pode exceder total_installments — significa quitado"
    )
    total_installments: Optional[int] = None
    # `end_date` saiu: é calculado do cronograma (P-3). Com `extra="forbid"`,
    # enviá-lo é 422.


class InstallmentResponse(BaseModel):
    id: int
    title: str
    category_id: int
    total_amount: Decimal
    installment_amount: Decimal
    current_installment: int
    total_installments: int
    end_date: str
    account_id: int
    first_due_date: Optional[datetime.date] = Field(
        None, description="Data da parcela 1; nula nos parcelamentos sem cronograma"
    )
    anchor_due_date: Optional[datetime.date] = Field(
        None,
        description="Com ela, current_installment vem do calendário (S-3); nula = modo antigo",
    )
    category: CategoryRef
    remaining_amount: Decimal = Field(
        ..., description="Quanto ainda falta pagar: parcela × parcelas restantes"
    )

    model_config = ConfigDict(from_attributes=True)


class InstallmentSummary(BaseModel):
    """Totais do cabeçalho da tela de parcelamentos.

    Endpoint próprio em vez de campos novos em `DashboardSummary`: a tela
    precisa dos três números e faria duas requisições — uma delas ao resumo do
    dashboard, que não é o assunto dela. Ver a decisão no CLAUDE.md.

    `active_count` e `monthly_committed_amount` repetem valores que
    `DashboardSummary` também expõe, mas vêm da **mesma função**
    (`app/installment_metrics.py`), não de uma segunda implementação.
    """
    active_count: int
    monthly_committed_amount: Decimal
    remaining_total_amount: Decimal
    committed_balance: Decimal = Field(
        ...,
        description=(
            "Saldo total até hoje menos as parcelas geradas que ainda vão vencer e o "
            "restante dos parcelamentos antigos (S-2)"
        ),
    )


# Schemas para Agregações (Dashboard e Relatórios)
class PeriodInfo(BaseModel):
    """Período em vigor. `end` é exclusivo (`docs/periodos.md`, PER-2)."""
    key: str
    start: datetime.date
    end: datetime.date


class PeriodRange(BaseModel):
    min_month: str
    max_month: str
    current_month: str


class MonthlyFlow(BaseModel):
    month: str
    # "2026-11": o rótulo curto sozinho é ambíguo com `all` e `YYYY` (PER-7).
    month_key: str
    income: Decimal
    outcome: Decimal

class PaymentSplit(BaseModel):
    """Saídas do período por forma de pagamento (CR-7, `docs/credito.md`)."""
    credit: Decimal = Field(..., description="credit_purchases + credit_installments")
    credit_purchases: Decimal
    credit_installments: Decimal
    debit: Decimal = Field(..., description="total_expenses - credit; inclui assinatura e despesa compartilhada")
    credit_later: Decimal = Field(
        ...,
        description="Comprado no crédito no período, com fatura depois dele. Fora de credit e de total_expenses",
    )


class DashboardSummary(BaseModel):
    total_balance: Decimal
    total_revenues: Decimal
    total_expenses: Decimal
    total_savings: Decimal
    monthly_flow: List[MonthlyFlow]
    recent_transactions: List[TransactionResponse]
    category_distribution: List[CategoryResponse]
    active_installments_count: int
    monthly_committed_amount: Decimal
    # R-7: assinaturas. Os dois campos acima seguem só de parcelamento.
    active_subscriptions_count: int
    monthly_subscriptions_amount: Decimal
    monthly_recurring_amount: Decimal = Field(
        ..., description="Parcelamentos + assinaturas, somados no backend"
    )
    balance_change_pct: Optional[float] = None
    expenses_change_pct: Optional[float] = None
    savings_pct_of_revenue: Optional[float] = None
    period: PeriodInfo
    projected_expenses: Decimal
    is_projection: bool
    payment_split: PaymentSplit

class CategoryReport(BaseModel):
    name: str
    value: Decimal

class ReportSummary(BaseModel):
    total_revenues: Decimal
    total_expenses: Decimal
    average_savings: float
    monthly_comparative: List[MonthlyFlow]
    top_categories: List[CategoryReport]
    period: PeriodInfo
    projected_expenses: Decimal
    is_projection: bool
    # `insights` foi removido em 13/08/2026: frase pronta em português é
    # apresentação, e o backend não duplica lógica de apresentação (padrão do
    # dia 3). A tela monta o único insight com lastro — parcelamentos — a partir
    # de `GET /installments/summary`. Ver o registro no CLAUDE.md.



# ---------------------------------------------------------------------------
# Despesa compartilhada (D-Shared-1 a 9)
# ---------------------------------------------------------------------------

def _normalize_participants(emails: List[str]) -> List[str]:
    """Minúsculo e sem espaço, como a allowlist e a sessão (D-Auth-2).

    Lista vazia ou com repetição é payload malformado — 422, sem olhar o banco.
    Repetição só é detectável **depois** de normalizar: `Bia@x` e `bia@x` são a
    mesma pessoa.
    """
    normalized = [email.strip().lower() for email in emails]
    if not normalized:
        raise ValueError("Informe ao menos um participante além de você.")
    if len(set(normalized)) != len(normalized):
        raise ValueError("Participante repetido.")
    return normalized


class SharedExpenseCreate(BaseModel):
    """Só SAÍDA, sem parcelamento e sem `is_fixed` (D-Shared-7).

    `extra="forbid"`: esses campos não existem aqui, e mandá-los tem que ser
    422 barulhento — ignorar em silêncio faria o cliente achar que criou uma
    despesa fixa.
    """

    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., max_length=150)
    amount: Decimal = Field(..., gt=0, decimal_places=2, description="Total, antes da divisão")
    date: datetime.date
    account_id: int = Field(..., description="Conta de quem cria — a das outras partes é a primeira de cada um")
    category_id: int = Field(..., description="Categoria de quem cria — os outros recebem a de mesmo nome")
    participants: List[str] = Field(..., description="E-mails dos **outros** participantes")

    @field_validator("participants")
    @classmethod
    def normalize_participants(cls, v: List[str]) -> List[str]:
        return _normalize_participants(v)

    @model_validator(mode="after")
    def every_part_gets_at_least_one_cent(self):
        """Depende só do payload: o total e o número de participantes estão
        aqui. Por isso 422, e não 400 (D-Shared-3)."""
        if self.amount * 100 < len(self.participants) + 1:
            raise ValueError("O valor não dá um centavo a cada participante.")
        return self


class SharedExpenseUpdate(BaseModel):
    """Edição do grupo — só por quem criou (D-Shared-8).

    `account_id`/`category_id` ficam de fora: IDs de relacionamento central são
    imutáveis via PATCH em toda a API (regra geral do dia 4).
    """

    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(None, max_length=150)
    amount: Optional[Decimal] = Field(None, gt=0, decimal_places=2)
    date: Optional[datetime.date] = None
    participants: Optional[List[str]] = None

    @field_validator("participants")
    @classmethod
    def normalize_participants(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        return None if v is None else _normalize_participants(v)


class SharedExpensePart(BaseModel):
    email: str
    amount: Decimal


class SharedExpenseResponse(BaseModel):
    id: int
    title: str
    total_amount: Decimal
    date: datetime.date
    creator: str
    parts: List[SharedExpensePart]


class Participant(BaseModel):
    email: str


# --- Importação de fatura (`docs/importacao-fatura.md`) ---------------------


class InstallmentHint(BaseModel):
    current: int
    total: int


class InstallmentMatch(BaseModel):
    """A linha é a parcela de um parcelamento que já existe (D-Import-8)."""
    installment_id: int
    installment_title: str
    transaction_id: Optional[int] = Field(
        None, description="A parcela já gerada; nula se foi apagada"
    )


class InvoicePreviewItem(BaseModel):
    """Uma linha reconhecida na fatura. Nada foi gravado (D-Import-1)."""
    date: datetime.date = Field(..., description="Quando sai ou entra: no crédito, o vencimento (CR-5)")
    purchase_date: Optional[datetime.date] = Field(
        None, description="O dia da linha, quando ela entra como crédito; nulo = débito"
    )
    title: str
    amount: Decimal
    type: str
    installment_hint: Optional[InstallmentHint] = None
    is_payment: bool
    duplicate: bool = Field(..., description="Já existe na conta (D-Import-4)")
    selected: bool = Field(..., description="Sugestão da tela: falso para pagamento e duplicada")
    suggested_category_id: Optional[int] = None
    installment_match: Optional[InstallmentMatch] = None
    convert_transaction_id: Optional[int] = Field(
        None, description="A transação que casou e ainda é débito: pode passar para crédito (CR-5)"
    )


class InvoicePreview(BaseModel):
    format: str = Field(..., description="pdf, csv, ofx, xlsx, xls, html ou txt (D-Import-9)")
    bank: str = Field(..., description="itau, nubank, mercado_pago ou generic (D-Import-7)")
    lines_read: int = Field(..., description="Linhas com conteúdo lidas no arquivo (no OFX, lançamentos)")
    items: List[InvoicePreviewItem]


#: Teto de linhas gravadas por confirmação, contando as parcelas geradas.
MAX_CONFIRM_ROWS = 500


class InvoiceConfirmItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: datetime.date
    purchase_date: Optional[datetime.date] = Field(None, description="Dia da compra no crédito (CR-5)")
    title: str = Field(..., min_length=1, max_length=150)
    amount: Decimal = Field(..., gt=0, decimal_places=2)
    type: str = Field(..., pattern="^(ENTRADA|SAÍDA)$")
    category_id: int
    allow_duplicate: bool = Field(
        False,
        description="O usuário marcou de novo uma linha apontada como duplicada: importar mesmo assim",
    )
    # D-Import-8: vincular a um parcelamento existente...
    installment_id: Optional[int] = None
    installment_number: Optional[int] = Field(None, ge=1, le=120)
    # ...ou criar o parcelamento a partir desta linha.
    create_installment: bool = False
    installment_current: Optional[int] = Field(None, ge=1, le=120)
    installment_total: Optional[int] = Field(None, ge=1, le=120)

    @field_validator("date")
    @classmethod
    def check_date_range(cls, value: datetime.date) -> datetime.date:
        return _check_calendar_year(value)

    @field_validator("purchase_date")
    @classmethod
    def check_purchase_date_range(cls, value: Optional[datetime.date]) -> Optional[datetime.date]:
        return value if value is None else _check_calendar_year(value)

    @property
    def rows_written(self) -> int:
        """Linhas que este item grava: as parcelas de `current` a `total` ao
        criar parcelamento, senão uma."""
        if self.create_installment:
            return self.installment_total - self.installment_current + 1
        return 1

    @model_validator(mode="after")
    def check_installment_fields(self):
        if self.create_installment:
            if self.installment_id is not None:
                raise ValueError("Vincular e criar parcelamento são excludentes.")
            if self.installment_current is None or self.installment_total is None:
                raise ValueError("Criar parcelamento exige a parcela atual e o total.")
            if self.installment_current > self.installment_total:
                raise ValueError("A parcela atual não pode ser maior que o total.")
            if self.type != "SAÍDA":
                raise ValueError("Só uma saída vira parcelamento.")
            if self.amount * self.installment_total > MAX_MONEY:
                raise ValueError("O valor total do parcelamento passa do maior valor aceito.")
        if (self.installment_id is None) != (self.installment_number is None):
            raise ValueError("Vincular exige o parcelamento e o número da parcela.")
        return self

    @model_validator(mode="after")
    def check_credit(self):
        if self.purchase_date is None:
            return self
        if self.purchase_date > self.date:
            raise ValueError(PURCHASE_AFTER_DUE)
        if self.create_installment or self.installment_id is not None:
            raise ValueError("Parcela vai só com o vencimento, sem a data da compra.")
        return self


class InvoiceToCredit(BaseModel):
    """Débitos já lançados que passam para o crédito desta fatura (CR-5)."""
    model_config = ConfigDict(extra="forbid")

    due_date: datetime.date
    transaction_ids: List[int] = Field(..., min_length=1, max_length=MAX_CONFIRM_ROWS)

    @field_validator("due_date")
    @classmethod
    def check_date_range(cls, value: datetime.date) -> datetime.date:
        return _check_calendar_year(value)


class InvoiceConfirm(BaseModel):
    model_config = ConfigDict(extra="forbid")

    account_id: int
    items: List[InvoiceConfirmItem] = Field(..., max_length=500)
    to_credit: Optional[InvoiceToCredit] = None

    @model_validator(mode="after")
    def check_not_empty(self):
        if not self.items and self.to_credit is None:
            raise ValueError("Nada para importar.")
        return self

    @model_validator(mode="after")
    def check_rows_written(self):
        # 500 itens × 120 parcelas eram 60 mil linhas numa requisição — o
        # timeout da função serverless (revisão de segurança, 12/11/2026).
        if sum(item.rows_written for item in self.items) > MAX_CONFIRM_ROWS:
            raise ValueError(
                f"A importação gravaria mais de {MAX_CONFIRM_ROWS} lançamentos; divida a fatura."
            )
        return self


class InvoiceConfirmResult(BaseModel):
    created: int
    skipped_duplicates: int
    converted: int = Field(..., description="Débitos que passaram para crédito (CR-5)")


# ---------------------------------------------------------------------------
# Assinaturas (R-1 a R-6, docs/recorrencias.md)
# ---------------------------------------------------------------------------

# Retroativo máximo da primeira cobrança (R-2): um teto contra lançar dezenas de
# linhas por engano.
SUBSCRIPTION_MAX_BACKFILL_MONTHS = 12


class SubscriptionCreate(BaseModel):
    """`extra="forbid"`: campo desconhecido é 422, não descarte silencioso."""
    model_config = ConfigDict(extra="forbid")

    title: str = Field(..., min_length=1, max_length=100)
    amount: Decimal = Field(..., gt=0, decimal_places=2, le=MAX_MONEY)
    category_id: int
    account_id: int
    first_charge_date: datetime.date = Field(
        ..., description="Primeira cobrança que o app lança; o dia dela é o dia da cobrança"
    )

    @field_validator("first_charge_date")
    @classmethod
    def check_first_charge_date(cls, value: datetime.date) -> datetime.date:
        from app.installment_schedule import add_months

        _check_calendar_year(value)
        oldest = add_months(datetime.date.today(), -SUBSCRIPTION_MAX_BACKFILL_MONTHS)
        if value < oldest:
            raise ValueError(
                f"A primeira cobrança pode ser de até {SUBSCRIPTION_MAX_BACKFILL_MONTHS} "
                "meses atrás."
            )
        return value


class SubscriptionUpdate(BaseModel):
    """`PATCH`: só o que vale daqui para frente (R-4). `first_charge_date` e
    `account_id` não entram, e mandá-los é 422. `ended_on: null` reativa."""
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(None, min_length=1, max_length=100)
    amount: Optional[Decimal] = Field(None, gt=0, decimal_places=2, le=MAX_MONEY)
    category_id: Optional[int] = None
    ended_on: Optional[datetime.date] = None

    @field_validator("ended_on")
    @classmethod
    def check_ended_on(cls, value: Optional[datetime.date]) -> Optional[datetime.date]:
        return value if value is None else _check_calendar_year(value)

    @model_validator(mode="after")
    def check_no_explicit_null(self):
        # `null` só faz sentido em `ended_on`; nos outros viraria NOT NULL no banco.
        for name in ("title", "amount", "category_id"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError(f"{name} não pode ser nulo.")
        return self


class SubscriptionResponse(BaseModel):
    id: int
    title: str
    amount: Decimal
    category_id: int
    account_id: int
    first_charge_date: datetime.date
    ended_on: Optional[datetime.date] = None
    status: str = Field(..., description='"ativa" ou "encerrada"')
    next_charge_date: Optional[datetime.date] = Field(
        None, description="Primeira cobrança depois de hoje; nula se a assinatura já terá acabado"
    )
    category: CategoryRef


class SubscriptionSummary(BaseModel):
    active_count: int
    monthly_amount: Decimal = Field(..., description="Soma exata das assinaturas ativas")


class SubscriptionSyncResult(BaseModel):
    created: int


# ---------------------------------------------------------------------------
# Notificações (N-3, docs/pwa-notificacoes.md)
# ---------------------------------------------------------------------------

# 🔴 O servidor faz POST no `endpoint`, então só entram os serviços de push
# conhecidos. O host é restrito a letras, dígitos, ponto e hífen: sem usuário,
# porta ou barra invertida, onde dois parsers de URL leriam hosts diferentes.
_PUSH_ENDPOINT_RE = re.compile(r"https://([A-Za-z0-9.-]+)/[!-~]+")
_PUSH_HOSTS = ("fcm.googleapis.com",)
_PUSH_HOST_SUFFIXES = (".push.services.mozilla.com", ".push.apple.com", ".notify.windows.com")


def _check_push_endpoint(value: str) -> str:
    match = _PUSH_ENDPOINT_RE.fullmatch(value)
    host = match.group(1).lower() if match else ""
    if host not in _PUSH_HOSTS and not host.endswith(_PUSH_HOST_SUFFIXES):
        raise ValueError("Endereço de notificação desconhecido.")
    return value


def _check_push_key(value: str, length: int, prefix: bytes = b"") -> str:
    try:
        raw = base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except ValueError:
        raw = b""
    if len(raw) != length or not raw.startswith(prefix):
        raise ValueError("Chave do navegador inválida.")
    return value


PushEndpoint = Annotated[str, Field(max_length=2048), AfterValidator(_check_push_endpoint)]


class NotificationSettings(BaseModel):
    configured: bool = Field(..., description="Se o servidor tem as chaves VAPID")
    public_key: Optional[str] = Field(None, description="Nula se não configurado")
    month_end: bool
    closing_day: Optional[int] = Field(None, description="Nulo = sem aviso de fechamento")
    devices: int = Field(..., description="Quantos aparelhos da pessoa estão inscritos")


class NotificationSettingsUpdate(BaseModel):
    """`PATCH`: `closing_day: null` desliga; `month_end` não aceita nulo."""
    model_config = ConfigDict(extra="forbid")

    month_end: Optional[bool] = None
    closing_day: Optional[int] = Field(None, ge=1, le=31)

    @model_validator(mode="after")
    def check_no_explicit_null(self):
        if "month_end" in self.model_fields_set and self.month_end is None:
            raise ValueError("month_end não pode ser nulo.")
        return self


class PushKeys(BaseModel):
    p256dh: str = Field(..., max_length=100)
    auth: str = Field(..., max_length=50)

    @field_validator("p256dh")
    @classmethod
    def check_p256dh(cls, value: str) -> str:
        # Ponto P-256 sem compressão.
        return _check_push_key(value, 65, b"\x04")

    @field_validator("auth")
    @classmethod
    def check_auth(cls, value: str) -> str:
        return _check_push_key(value, 16)


class PushDeviceCreate(BaseModel):
    """O `PushSubscription.toJSON()` do browser. **Sem** `extra="forbid"`: ele traz
    `expirationTime`, e o que mais o browser vier a incluir."""

    endpoint: PushEndpoint
    keys: PushKeys


class PushDeviceRef(BaseModel):
    endpoint: PushEndpoint


class CronNotificationsResult(BaseModel):
    """Contagem de aparelhos. Sem e-mail nem endpoint."""

    date: datetime.date
    sent: int
    skipped: int = Field(..., description="Já tinham recebido o aviso do dia")
    removed: int = Field(..., description="Inscrição morta, apagada")
    failed: int = Field(..., description="Erro temporário; o dia foi liberado")

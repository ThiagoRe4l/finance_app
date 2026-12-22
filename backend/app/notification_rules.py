"""O que avisar num dia (N-1, `docs/pwa-notificacoes.md`). Função pura, sem banco.

O texto aparece na tela bloqueada: nunca leva valor nem título de lançamento. E
não diz "hoje", porque o serviço de push pode entregar horas depois, quando o
aparelho voltar a ter rede.
"""

import datetime
from typing import Dict, Optional

# Fixo: o Brasil não tem horário de verão, e assim o Windows não precisa de `tzdata`.
BRAZIL = datetime.timezone(datetime.timedelta(hours=-3))

MONTHS = (
    "janeiro", "fevereiro", "março", "abril", "maio", "junho",
    "julho", "agosto", "setembro", "outubro", "novembro", "dezembro",
)

TEST_MESSAGE: Dict[str, str] = {
    "title": "Notificações ativadas",
    "body": "Este aparelho vai receber os lembretes do Fisco.",
    "tag": "teste",
    "url": "/notificacoes",
}


def today_in_brazil(now: Optional[datetime.datetime] = None) -> datetime.date:
    return (now or datetime.datetime.now(datetime.timezone.utc)).astimezone(BRAZIL).date()


def _is_last_day(day: datetime.date) -> bool:
    return (day + datetime.timedelta(days=1)).month != day.month


def _is_closing_day(day: datetime.date, closing_day: Optional[int]) -> bool:
    """Em mês mais curto que `closing_day`, o fechamento é o último dia."""
    if closing_day is None:
        return False
    return day.day == closing_day or (_is_last_day(day) and closing_day > day.day)


def message_for(
    day: datetime.date, *, month_end: bool, closing_day: Optional[int]
) -> Optional[Dict[str, str]]:
    """A mensagem do dia, ou `None`. Os dois lembretes juntos são **uma** só."""
    ends = month_end and _is_last_day(day)
    closes = _is_closing_day(day, closing_day)
    month = MONTHS[day.month - 1]

    if ends and closes:
        title = f"Fim de {month} e fechamento da fatura"
        body = "Confira se os lançamentos do mês e as compras no crédito estão no Fisco."
    elif ends:
        title = f"Fim de {month}"
        body = "Confira se todos os lançamentos do mês estão no Fisco."
    elif closes:
        title = "Fechamento da fatura"
        body = "Confira se as compras no crédito estão no Fisco."
    else:
        return None

    return {
        "title": title, "body": body,
        "tag": f"lembrete-{day.isoformat()}", "url": "/transacoes",
    }

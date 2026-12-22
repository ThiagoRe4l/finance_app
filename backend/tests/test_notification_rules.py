"""O que avisar num dia (N-1, docs/pwa-notificacoes.md). Função pura.

Escrito antes da implementação: vermelho por `app.notification_rules` não existir.
"""

import datetime
import re

import pytest


def _message(day, month_end=True, closing_day=None):
    from app.notification_rules import message_for

    return message_for(day, month_end=month_end, closing_day=closing_day)


def _d(raw):
    return datetime.date.fromisoformat(raw)


# Um mês de cada tamanho: 28, 29, 30 e 31 dias, e a virada do ano.
MONTH_ENDS = ["2027-02-28", "2028-02-29", "2027-04-30", "2027-01-31", "2026-12-31"]


@pytest.mark.parametrize("last_day", MONTH_ENDS)
def test_month_end_fires_only_on_the_last_day(last_day):
    last = _d(last_day)
    days = [last.replace(day=n) for n in range(1, last.day + 1)]
    days.append(last + datetime.timedelta(days=1))

    assert [day for day in days if _message(day)] == [last]


def test_february_28_is_not_the_end_of_a_leap_year_february():
    assert _message(_d("2028-02-28")) is None


@pytest.mark.parametrize("last_day", MONTH_ENDS)
def test_month_end_switched_off_never_fires(last_day):
    assert _message(_d(last_day), month_end=False) is None


@pytest.mark.parametrize("closing_day, year_month, expected", [
    (31, "2027-02", 28), (31, "2028-02", 29), (31, "2027-04", 30), (31, "2027-01", 31),
    (30, "2027-02", 28), (29, "2027-02", 28), (29, "2028-02", 29), (30, "2027-01", 30),
    (15, "2027-02", 15), (1, "2027-03", 1),
])
def test_closing_day_falls_on_the_last_day_of_a_shorter_month(closing_day, year_month, expected):
    """Exatamente um aviso no mês, no dia certo."""
    first = _d(f"{year_month}-01")
    month = [first + datetime.timedelta(days=n) for n in range(31)]
    month = [day for day in month if day.month == first.month]

    fired = [day.day for day in month if _message(day, month_end=False, closing_day=closing_day)]

    assert fired == [expected]


def test_without_a_closing_day_there_is_no_invoice_reminder():
    assert _message(_d("2027-01-15"), closing_day=None) is None


def test_both_on_the_same_day_become_one_message_about_both():
    day = _d("2027-02-28")
    month = _message(day)
    closing = _message(day, month_end=False, closing_day=31)
    both = _message(day, closing_day=31)

    assert isinstance(both, dict)
    assert both["title"] not in (month["title"], closing["title"])
    text = f"{both['title']} {both['body']}".lower()
    assert "fevereiro" in text and "fatura" in text


def test_the_message_names_the_month_that_is_ending():
    assert "dezembro" in _message(_d("2026-12-31"))["title"].lower()


@pytest.mark.parametrize("options", [
    {}, {"month_end": False, "closing_day": 31}, {"closing_day": 31},
])
def test_message_shape_and_no_amount_on_the_locked_screen(options):
    """🔴 O texto aparece na tela bloqueada: nenhum algarismo, nenhum cifrão."""
    message = _message(_d("2026-12-31"), **options)

    assert set(message) == {"title", "body", "tag", "url"}
    assert all(isinstance(v, str) and v for v in message.values())
    assert not re.search(r"\d|R\$", message["title"] + message["body"])
    # Caminho do próprio site: `//host` seria outra origem.
    assert message["url"].startswith("/") and not message["url"].startswith("//")


def test_the_test_message_has_the_same_shape():
    from app.notification_rules import TEST_MESSAGE

    assert set(TEST_MESSAGE) == {"title", "body", "tag", "url"}


@pytest.mark.parametrize("utc, expected", [
    # O cron dispara às 22h UTC, até 22h59.
    ("2026-12-31T22:00", "2026-12-31"),
    ("2026-12-31T22:59", "2026-12-31"),
    # Depois das 21h de Brasília já é o dia seguinte em UTC.
    ("2027-01-01T02:59", "2026-12-31"),
    ("2027-01-01T03:00", "2027-01-01"),
])
def test_today_is_the_date_in_brazil(utc, expected):
    from app.notification_rules import today_in_brazil

    now = datetime.datetime.fromisoformat(utc).replace(tzinfo=datetime.timezone.utc)

    assert today_in_brazil(now) == _d(expected)

"""Configuração de deploy na Vercel — contrato sobre arquivo.

Escrito **antes** da implementação, conforme o processo do CLAUDE.md.

Os dois invariantes aqui nasceram de falhas reais em produção, e nenhum dos
dois é verificável pela suíte de comportamento: são propriedades de arquivos de
configuração que só a plataforma interpreta.

1. **Nenhum rewrite do backend com `destination` de caminho.** O backend
   deployado devolvia `{"detail":"Not Found"}` em **toda** rota, inclusive
   `/health`. A causa estava em `backend/vercel.json`:

       {"rewrites": [{"source": "/(.*)", "destination": "/api/index"}]}

   O log de build da Vercel explicitou o mecanismo:

       WARNING! Internal rewrites in backend framework projects now route
       requests using the rewritten destination path.

   Ou seja, o `destination` passou a ser o caminho que roteia a requisição, e o
   app ASGI recebia `/api/index` em toda chamada — rota que ele não tem. A
   Vercel detecta o FastAPI nativamente ("backend framework project") e já
   roteia para o app; o rewrite competia com isso e vencia.

2. **A versão do Python de produção tem que bater com a do CI.** O log
   mostrou `Using python version: 3.12`, porque não havia `.python-version`,
   enquanto a `.venv` e os dois jobs de CI rodam **3.11**. Divergência dev/prod
   silenciosa — nada quebrou ainda, e é exatamente a classe de problema que a
   D-Vercel-1 existe para evitar.
"""

import json
import pathlib
import re

BACKEND_DIR = pathlib.Path(__file__).resolve().parent.parent
REPO_DIR = BACKEND_DIR.parent
CI_WORKFLOW = REPO_DIR / ".github" / "workflows" / "ci.yml"


# ---------------------------------------------------------------------------
# 1. Rewrites do backend
# ---------------------------------------------------------------------------

def test_backend_declares_no_path_destination_rewrite():
    """🔴 O defeito que devolvia 404 em toda rota do backend.

    O teste **não** exige que `backend/vercel.json` não exista: um dia pode ser
    preciso declarar `headers`, `regions` ou `maxDuration` ali. O que não pode
    voltar é rewrite cujo `destination` seja um **caminho** — porque é o
    caminho, e não o arquivo, que a Vercel passa a usar para rotear.

    `destination` com URL absoluta (`https://...`) é outra coisa: é proxy para
    outro projeto, que é o que o frontend faz de propósito.
    """
    config_file = BACKEND_DIR / "vercel.json"
    if not config_file.is_file():
        return  # sem config, sem rewrite — é o estado desejado

    config = json.loads(config_file.read_text(encoding="utf-8"))

    offending = [
        rewrite
        for rewrite in config.get("rewrites", [])
        if str(rewrite.get("destination", "")).startswith("/")
    ]

    assert not offending, (
        "rewrite com destination de caminho em backend/vercel.json — a Vercel "
        f"roteia pelo caminho reescrito e o app ASGI nunca vê a rota original: {offending}"
    )


def test_backend_declares_no_legacy_routes():
    """`routes` é mutuamente exclusivo com `rewrites`/`headers` e conflita com a
    detecção nativa de backend framework. Se um dia for necessário, que seja
    por decisão registrada — não por tentativa de contornar um 404."""
    config_file = BACKEND_DIR / "vercel.json"
    if not config_file.is_file():
        return

    config = json.loads(config_file.read_text(encoding="utf-8"))

    assert "routes" not in config


# ---------------------------------------------------------------------------
# 2. Versão do Python
# ---------------------------------------------------------------------------

def _pinned_python_version() -> str:
    return (BACKEND_DIR / ".python-version").read_text(encoding="utf-8").strip()


def _ci_python_versions() -> list[str]:
    """Versões declaradas nos `setup-python` do workflow.

    Lido por regex em vez de parser YAML de propósito: PyYAML não está
    instalado, e acrescentá-lo às dependências de teste para um assert sobre
    uma linha conhecida seria dependência nova por conveniência. A estrutura
    procurada é literal e estável.
    """
    source = CI_WORKFLOW.read_text(encoding="utf-8")

    return re.findall(r'python-version:\s*"([^"]+)"', source)


# A versão é **3.12 porque é a que a Vercel oferece**, não porque é a mais nova
# nem a do container de desenvolvimento.
#
# A primeira tentativa pinou **3.11**, para casar com o container local. O
# deploy falhou: `No interpreter found for Python 3.11 in managed installations
# or search path` — o uv da Vercel só tem 3.12 nas instalações gerenciadas. A
# direção foi invertida: produção manda, e dev/CI acompanham.
VERCEL_PYTHON_VERSION = "3.12"


def test_python_version_is_pinned_to_what_vercel_supports():
    """🔴 Sem `.python-version`, a Vercel escolhe a versão dela.

    O literal aqui é deliberado e não é a mesma coisa que o caminho hardcoded
    do item 4 dos Common Hurdles. Ele codifica uma **restrição externa** — o
    que a Vercel aceita —, não um fato derivável do repositório.

    O valor é o que impede alguém de subir dev e CI juntos para 3.13 sem antes
    confirmar que a Vercel suporta: a consistência entre os três (teste abaixo)
    ficaria verde, e só o deploy falharia.

    ⚠️ Mudar este valor exige confirmar suporte na Vercel primeiro. O sintoma
    de errar é falha de instalação no build, não teste vermelho.
    """
    assert _pinned_python_version() == VERCEL_PYTHON_VERSION


def test_the_pinned_version_matches_every_ci_job():
    """O pin só vale se não divergir do que a suíte exercita.

    Se o CI subir de versão e este arquivo ficar atrás, produção passa a rodar
    numa versão que nenhum teste tocou — e o contrário é pior, porque a suíte
    ficaria verde contra um interpretador que não é o de produção.
    """
    versions = _ci_python_versions()

    assert versions, "nenhum setup-python encontrado no workflow"
    assert set(versions) == {_pinned_python_version()}


def test_the_dev_container_image_matches_the_pinned_version():
    """O invariante é dev **+** CI **+** produção, não só os dois últimos.

    `docker-compose.yml` é o ambiente de desenvolvimento canônico do projeto
    (ver "Comandos de Execução"). Deixá-lo numa minor diferente reintroduz
    exatamente a divergência que o pin existe para fechar — e no lugar onde ela
    é menos visível, porque nada falha: o código só roda em dois interpretadores
    diferentes e um deles nunca é exercitado por produção.
    """
    compose = (REPO_DIR / "docker-compose.yml").read_text(encoding="utf-8")
    images = re.findall(r"image:\s*python:([0-9]+\.[0-9]+)", compose)

    assert images, "nenhuma imagem python: encontrada no docker-compose.yml"
    assert set(images) == {_pinned_python_version()}


# ---------------------------------------------------------------------------
# 3. Cron das notificações (N-1, docs/pwa-notificacoes.md)
# ---------------------------------------------------------------------------

def test_backend_vercel_config_carries_only_the_cron():
    """🔴 Só `crons`. `rewrites` ali já derrubou toda rota do backend, e qualquer
    outra chave é decisão a registrar antes."""
    config = json.loads((BACKEND_DIR / "vercel.json").read_text(encoding="utf-8"))

    assert config == {
        "crons": [{"path": "/api/cron/notifications", "schedule": "0 22 * * *"}]
    }


def test_the_cron_path_is_a_real_get_route():
    """A Vercel não valida o caminho: um erro de digitação daria 404 todo dia, em
    silêncio."""
    from tests.test_auth_routes import _effective_routes

    config = json.loads((BACKEND_DIR / "vercel.json").read_text(encoding="utf-8"))
    gets = {r.path for r in _effective_routes() if "GET" in (getattr(r, "methods", None) or ())}

    assert {cron["path"] for cron in config["crons"]} <= gets

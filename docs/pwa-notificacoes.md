## 📲 PWA e notificações

**Decidido em 22/12/2026, antes da implementação**, com o plano aprovado pelo usuário. Substitui a
M-8 (`docs/mobile-first.md`), que deixava o PWA fora de escopo. Modelo: o app de viagens do usuário
(Web Push com VAPID e um cron diário da Vercel). A aprovação dos testes foi **delegada** nesta data
("pode começar todas as etapas"): cada parte escreve o teste antes, vê o vermelho pelo motivo certo
e segue. **Não foram delegados:** migration em produção, variáveis na Vercel e publicação na `main`.

Três partes em paralelo, cada uma numa sessão e numa branch: **A** app instalável, **B** backend
das notificações, **C** tela. O contrato abaixo é o que as liga.

### PWA-1: o service worker não guarda dado nenhum

O risco apontado na M-8 era cache de dado financeiro. O `public/sw.js` guarda **só** a página
`/offline.html` e os ícones que ela usa. `/api/` nunca é interceptado; navegação vai à rede e cai em
`/offline.html` sem conexão; o resto segue direto (os assets com hash já têm cache HTTP imutável).
*Descartado:* guardar o shell e os assets, como no app de viagens. Sem dado, o app aberto offline só
mostraria erro. O registro só acontece em build de produção.

### PWA-2: aviso de versão nova pela página, não pelo service worker

Ao voltar para o primeiro plano, o app busca `/` sem cache e compara os scripts de `/assets/` com os
que carregou; se mudaram, um aviso oferece "Atualizar". Nunca recarrega sozinho: haveria formulário
aberto. *Descartado:* o aviso por troca do `sw.js`, que só aparece quando alguém lembra de subir a
versão à mão.

### PWA-3: manifesto e ícones

`public/manifest.webmanifest` (`id`, `start_url` e `scope` = `/`, `display: standalone`, pt-BR),
ícones PNG de 192 e 512, um `maskable` de 512 e um `badge` monocromático de 72, todos no desenho da
M-17. `sw.js` e manifesto saem com `Cache-Control: no-cache` (`frontend/vercel.json`).

### N-1: o que é enviado, e quando

* **Fim do mês:** no último dia do mês, sobre o mês que termina. Ligado por padrão.
* **Fechamento da fatura:** no dia informado pelo usuário (1 a 31; em mês mais curto, o último dia).
  O app só conhece o vencimento, então sem dia informado não há aviso. **Um dia por pessoa**, não por
  cartão.
* Os dois no mesmo dia = **uma** notificação. **Nenhum valor nem título de lançamento** no texto: ele
  aparece na tela bloqueada.
* Hoje = data em UTC-3 fixo (o Brasil não tem horário de verão; dispensa `tzdata` no Windows).
* Cron em `backend/vercel.json`, `0 22 * * *` UTC. No plano Hobby é uma vez por dia e o disparo cai
  em qualquer minuto da hora: das 19h às 20h de Brasília. ⚠️ O arquivo leva **só** `crons`: `rewrites`
  ali derruba toda rota (`backend/VERCEL.md`).

### N-2: tabelas

* `notification_preferences`: `owner_id` único (CASCADE), `month_end` (padrão verdadeiro),
  `closing_day` (nulo = desligado; CHECK 1–31). Sem linha = padrões. **O GET não grava.**
* `push_subscriptions`: `owner_id` (CASCADE), `endpoint` único **global**, `p256dh`, `auth`,
  `created_at`, `last_sent_on`. O mesmo aparelho que entra com outra conta **troca de dono**: senão
  receberia os avisos das duas.
* **Sem repetição:** a Vercel pode disparar o mesmo cron duas vezes. Antes de enviar, um `UPDATE`
  condicional em `last_sent_on` reserva o dia; falha temporária devolve o valor anterior.
* Resposta 404 ou 410 do serviço de push = inscrição morta, apagada.

### N-3: contrato

Todas em `/api`, com sessão, menos a do cron.

| Rota | Corpo | Resposta |
|---|---|---|
| `GET /notifications` | — | `{configured, public_key, month_end, closing_day, devices}` (`public_key` nulo se não configurado; `devices` = quantos aparelhos da pessoa) |
| `PATCH /notifications` | `{month_end?, closing_day?}`; campo estranho ou dia fora de 1–31 = 422; `closing_day: null` desliga | igual ao GET |
| `POST /notifications/devices` | `{endpoint, keys: {p256dh, auth}}` | 201, igual ao GET; repetir é idempotente; sem chaves no servidor = 503 |
| `POST /notifications/devices/remove` | `{endpoint}` | 204, mesmo se não existir |
| `POST /notifications/devices/test` | `{endpoint}` | 204; 404 aparelho não inscrito; 410 inscrição expirada (e apagada); 502 serviço fora; 503 sem chaves |
| `GET /cron/notifications` | `Authorization: Bearer CRON_SECRET` | `{date, sent, skipped, removed, failed}`; sem segredo configurado ou errado = 401 |

* `GET /cron/notifications?date=AAAA-MM-DD` é **simulação**: conta o que sairia, sem enviar nem gravar.
* `endpoint` só `https` e só dos serviços conhecidos (`fcm.googleapis.com`, `*.push.services.mozilla.com`,
  `*.push.apple.com`, `*.notify.windows.com`), senão 422: o servidor faz POST nesse endereço.
* O cron envia só para quem continua na allowlist, e o erro de um aparelho não para os outros.
* A resposta do cron não traz e-mail nem endpoint.
* **Mensagem** (JSON do push): `{title, body, tag, url}`. `url` é caminho do próprio site.
* **Service worker (parte A):** trata `push`, `notificationclick` (foca a janela aberta ou abre `url`,
  nunca outra origem) e `pushsubscriptionchange` (inscreve de novo com a mesma chave e chama
  `POST /api/notifications/devices` com o cookie).

### N-4: chaves

`VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, `VAPID_SUBJECT` e `CRON_SECRET`, só no projeto do **backend**.
Sem elas a API sobe normalmente e responde "não configurado". Nunca no repositório.
Envio com `pywebpush`, importado só na hora de enviar (cold start). *Descartado:* cifrar à mão com
`cryptography`: criptografia própria sem necessidade.

### N-5: tela

Rota `/notificacoes`, aberta por um sino ao lado da conta (Sidebar e barra superior). Não entra na
barra inferior, que já está cheia. Pedido de permissão só no toque em "Ativar neste aparelho". Estados:
sem suporte, iPhone fora da tela inicial (explica como instalar), bloqueado, desativado, ativo,
servidor sem chaves.

**Fora:** fechamento por cartão, uso offline, outros lembretes.

---

### Parte A — app instalável

**Feita em 22/12/2026**, só em `frontend/`, com os testes num commit anterior (vermelhos).

**Onde está cada coisa**

* `public/manifest.webmanifest`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`,
  `badge-72.png`. Gerados do `favicon.svg` por `scripts/generate-pwa-icons.mjs` (usa o Chromium do
  Playwright, que não é dependência do projeto; só se roda se o desenho mudar).
* `public/sw.js` e `public/offline.html`. O cache guarda a página e o `icon-192.png`. **O nome do
  cache termina no hash desses dois arquivos:** mudou um deles, `pwa-files.test.ts` falha e mostra o
  nome novo. Sem isso, a página velha ficaria no aparelho.
* `components/pwa/PwaLifecycle.tsx`, no `__root.tsx`: registra o service worker e mostra o aviso de
  versão nova ("Depois" e "Atualizar"). Quem toca em "Depois" vê o aviso de novo na próxima volta ao
  app.
* `components/pwa/InstallButton.tsx`, sem props e **ainda em nenhuma tela** (é da parte C). A oferta
  do navegador é guardada em `lib/install-prompt.ts` desde a abertura do app, porque chega antes de
  a tela do botão existir. Vale um uso: depois do toque o botão some, aceita ou não.

**Decisões que o contrato deixava em aberto**

* **Tocar na notificação com o app aberto só traz a janela para a frente**, sem ir para a `url`:
  trocar de página perderia um formulário pela metade. Com o app fechado, abre a `url`.
* `pushsubscriptionchange` sem a inscrição antiga (nem todo navegador a entrega) busca a chave
  pública em `GET /api/notifications`. Sem sessão, não faz nada.
* Push com mensagem ilegível mostra um aviso genérico: push sem notificação pode custar a
  permissão.
* No Chrome do Android, a faixa automática de instalação deixa de aparecer (o botão a substitui); o
  menu do navegador continua oferecendo a instalação.

⚠️ **Para a parte C:** se o `POST` do `pushsubscriptionchange` falhar (sem rede, sessão vencida), o
service worker não tenta de novo. A tela deve reenviar a inscrição do aparelho ao abrir; o `POST` é
idempotente.

**Conferido no Chromium (Playwright), build de produção com `VITE_API_BASE_URL=/api`**, num servidor
local que aplica os `headers` do `vercel.json` e imita o rewrite, com API falsa: service worker ativo;
manifesto sem erro e `Page.getInstallabilityErrors` vazio; `beforeinstallprompt` disparado; cache só
com os dois arquivos depois de navegar logado; aviso de versão sem recarregar sozinho, com botão de
44 px; push entregue pelo navegador vira notificação; servidor derrubado mostra "Sem conexão" e
"Tentar de novo" volta à tela pedida.

**Não conferido**

* Nada num aparelho real: instalação no Android e no iPhone, recorte do ícone, silhueta na barra de
  status, cor da barra do sistema.
* O toque na notificação e o `pushsubscriptionchange` só têm teste com `self` falso.
* A volta automática da tela sem conexão com o evento `online` real (modo avião); na conferência, o
  evento foi disparado pelo roteiro.
* Os cabeçalhos servidos pela própria Vercel.

### Parte B — backend

**Implementada em 22/12/2026.** Testes antes, em commit próprio. Nada foi aplicado em produção.

| Onde | O quê |
|---|---|
| `app/notification_rules.py` | regra pura: que mensagem sai num dia, e o "hoje" em UTC-3 |
| `app/push_devices.py` | inscrever/trocar de dono, reservar e liberar o dia, apagar |
| `app/push_sender.py` | envio com `pywebpush`, timeout de 5 s, sem seguir redirect |
| `app/routers/notifications.py`, `app/routers/cron.py` | rotas do N-3 |
| `d9f3a6b1c842` | migration: duas tabelas novas, nenhuma linha existente muda |
| `backend/vercel.json` | só `crons` |

**Isolamento.** As duas tabelas entram no filtro automático (D-Tenant-3). Dois pontos fora do comum:

* **Troca de dono do aparelho.** O filtro só age em `SELECT`, então `push_devices.py` usa um `UPDATE`
  por `endpoint` que muda o dono sem ler nada da pessoa anterior. O que autoriza é conhecer o
  `endpoint`, endereço secreto do aparelho. É o único arquivo com `UPDATE`/`DELETE` em massa, e um
  teste trava isso. Na troca, o dia reservado é liberado; na reinscrição da mesma pessoa, é mantido.
* **Cron.** Entra no escopo de cada pessoa com `acting_as`, uma por vez. `cron.py` virou o segundo
  arquivo autorizado no teste que limita esse uso. Fora do escopo só `users` é lida.

**O que o contrato não dizia e ficou decidido** (nenhum campo, rota ou código do N-3 mudou):

* As contagens do cron são de **aparelhos**. `skipped` = já tinha recebido o aviso do dia; pessoa fora
  da allowlist ou sem aviso no dia não é contada.
* Cron de verdade sem chaves VAPID = **503**, para a configuração faltando não parecer um dia sem
  avisos. A simulação funciona sem elas.
* `keys` com formato impossível = 422 (falharia em todo envio, para sempre). Campo a mais no corpo do
  aparelho é ignorado: o browser manda `expirationTime`.
* A regra do host do `endpoint` vale também em `remove` e `test`.
* O serviço de push guarda o lembrete por 24 h para aparelho sem rede; por isso o texto não diz "hoje".
* Qualquer recusa que não seja 404/410 (inclusive 400/403, típicos de chave trocada) conta como
  temporária: o aparelho fica, e tenta de novo no próximo aviso. ⚠️ **Trocar as chaves VAPID invalida
  todas as inscrições**: cada pessoa precisa desativar e ativar de novo.

**Verificado:** suíte completa em SQLite (também em 31/12, 01/01 e 29/02) e em Postgres 16; Alembic
sobe, desce, sobe e `check` limpo nos dois. Com chaves geradas na hora e o POST interceptado, a
mensagem foi decifrada com a chave do aparelho e a assinatura VAPID conferida. No Postgres, 40 rodadas
de 8 inscrições e 8 reservas simultâneas: sempre uma linha e uma reserva só. **Não verificado:** entrega
num aparelho real e o disparo do cron pela Vercel.

#### Passo a passo: chaves e segredo na Vercel

1. **Gerar.** No Git Bash, em `backend/`, com o venv ativo:

```bash
python - <<'PY'
import base64, secrets
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
b64 = lambda raw: base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
key = ec.generate_private_key(ec.SECP256R1())
print("VAPID_PUBLIC_KEY=" + b64(key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)))
print("VAPID_PRIVATE_KEY=" + b64(key.private_numbers().private_value.to_bytes(32, "big")))
print("CRON_SECRET=" + secrets.token_urlsafe(48))
PY
```

2. **Cadastrar.** Na Vercel, projeto do **backend** (não o do frontend) → *Settings → Environment
   Variables*, ambiente **Production**: as três linhas acima, uma variável cada, só o que vem depois do
   `=`, mais `VAPID_SUBJECT` = `mailto:` seguido do seu e-mail (o `mailto:` é obrigatório). Marque
   `VAPID_PRIVATE_KEY` e `CRON_SECRET` como *Sensitive*. Não cole esses valores em chat nem em arquivo do
   projeto.
3. **Migration antes do deploy:** `alembic upgrade head` em produção, pelo
   `docs/runbook-migracao-producao.md`. O código atual ignora as tabelas novas.
4. **Publicar.** Variável nova só vale em deploy novo: se ela entrou depois, *Redeploy*.
5. **Conferir:** em *Settings → Cron Jobs* aparece `/api/cron/notifications`. A simulação não envia nada
   e pede o segredo sem mostrá-lo:

```bash
read -rs CRON_SECRET   # cole e Enter
curl -s -H "Authorization: Bearer $CRON_SECRET" \
  "https://<domínio do backend>/api/cron/notifications?date=2026-12-31"
```

   Esperado: `{"date":"2026-12-31","sent":N,...}`, com N = aparelhos inscritos. `Não autorizado.` = o
   segredo não bate ou o deploy é anterior a ele.

### Integração (22/12/2026)

As três partes juntas, conferidas no Chromium sobre o build de produção, com a API e um SQLite reais
(só a inscrição do navegador simulada): ativar, gravar o dia 31, cron sem segredo (401), simulação em
31/12, 28/02 e 30/01, troca de conta no mesmo navegador, cache só com os dois arquivos e tela sem
conexão. O texto dos lembretes voltou ao aprovado pelo usuário ("Cadastre o que falta do mês").

### Parte C — tela

**Decidido em 22/12/2026, antes da implementação**, no que a N-5 deixava em aberto. Sem mudança no
contrato N-3.

* **Onde fica:** `lib/push.ts` (navegador, com as dependências por parâmetro, testável no Node),
  `lib/notifications.ts` (contrato e textos de erro) e `components/notifications/` (painel e sino).
  `lib/api-error.ts` ganha `ApiError`, com o `status`: 404, 410, 502 e 503 pedem textos diferentes.
* **Uma consulta só** (`["notifications"]`) lê o servidor e depois o aparelho, porque o reenvio depende
  de `devices`. Volta a ler ao focar a janela: é como a tela percebe um desbloqueio nos ajustes.
* **Ordem dos estados:** servidor sem chaves vence todos (não adianta instalar nem desbloquear), depois
  suporte, permissão e inscrição.
* **Permissão:** `requestPermission()` é chamado direto no toque, antes de qualquer `await` (Safari).
* **Ativar que falha no servidor desfaz a inscrição do navegador**: com outro aparelho cadastrado, a
  tela diria "ativo" sem estar. **Desativar cancela primeiro no navegador**, e a falha da remoção no
  servidor não vira erro: a inscrição morta responde 410 e é apagada.
* **"Enviar teste":** 404 reenvia a inscrição e tenta mais uma vez; 410 cancela a do navegador e a tela
  volta a "desativado".
* **Fechamento da fatura:** ligar só mostra a escolha do dia; nada é gravado até escolher.
  *Descartado:* um dia padrão, que ligaria um aviso na data errada.
* **Sem atualização otimista** (como em `docs/ux-leis.md`): o interruptor muda com a resposta.
* **Sino:** na barra superior, só o ícone, com 44 px; na Sidebar, linha com ícone e nome, acima do
  e-mail. `UserMenu` não muda.

**Implementado em 22/12/2026.** Testes: `lib/push.test.ts`, `lib/notifications.test.ts` e, de
componente, `NotificationsPanel.test.tsx` e `NotificationBell.test.tsx` em `components/notifications/`.
`app-shell.test.ts` passou a cobrir a rota nova. Conferido no Playwright a 360, 390, 768 e 1280 px, com
API e navegador simulados, em 12 estados: sem rolagem horizontal, barra inferior inteira e alvos de
44 px abaixo de `lg`.

* **Não testado:** push de verdade, em aparelho nenhum. Depende das partes A e B e das chaves.
* **Integração (22/12/2026):** `InstallButton` ligado no topo da tela. A inscrição passou a ser
  reenviada **a cada abertura** da tela, não só com `devices = 0`: cobre a troca de conta no mesmo
  navegador e o reenvio do service worker que falhou. Até a pessoa nova abrir a tela, o aparelho
  continua recebendo os avisos da anterior (genéricos, sem valor).

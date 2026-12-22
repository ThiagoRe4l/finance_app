## 📱 Mobile-first — reforma do frontend (decidido em 07/10/2026)

**Decidido em 07/10/2026, antes da implementação.** Nada implementado ainda; a ordem está em
"Fatias", no fim desta seção.

**Por quê.** O layout foi pensado para desktop. A `Sidebar` é `hidden md:flex`: abaixo de 768 px
não há navegação nem logout. A auditoria por leitura de código (07/10/2026), confirmada por
prints (Chrome Android real e DevTools), achou:

* valores vazando dos cartões do Dashboard em 360–390 px;
* a tabela de Transações (`grid-cols-12`) ilegível em **toda** largura até 768 px — ~4 px por
  coluna em 320, ~16 px em 768 com a Sidebar;
* o card de parcelamento e o Comparativo dos Relatórios estourando a largura;
* editar/excluir só no hover, invisíveis no toque, com alvos de 28 px;
* a busca de Transações com 14 px, o que dá zoom no iOS.

Já estava certo: `inputMode="decimal"` nos campos de dinheiro, e as grades começam em 1 coluna.

🔴 **Restrição: o frontend da despesa compartilhada nasce mobile-first.** O contrato está em
"👥 Multiusuário → Contrato novo com o frontend". Base desenhada para 360 px, `md:`/`lg:`
ampliando. Entregá-lo desktop e adaptar depois não é aceitável.

### M-1: barra inferior, conta na barra superior

Abaixo de `lg`: barra inferior com as 5 telas (Início, Transações, Categorias, Parcelas,
Relatórios — "Parcelamentos" não cabe em ~64 px) e uma barra superior fina com o menu da conta
(e-mail e Sair).

**Descartado: menu hambúrguer.** Esconde navegação de uso frequente atrás de dois toques.
Custo aceito: ~56 px de altura mais `safe-area-inset-bottom`.

### M-2: "Nova transação" vira botão flutuante, só onde é a ação principal

No celular, botão flutuante no Dashboard e em Transações; no desktop continua no cabeçalho.
Categorias e Parcelamentos mantêm a ação própria no cabeçalho — um flutuante de "nova
transação" ali competiria com ela. Custo: a lista precisa de folga inferior para o botão não
cobrir o último item.

### M-3: formulários — o Dialog atual, responsivo só com CSS

Sem Drawer, sem hook de largura e sem troca de componente na hidratação. No celular: ancorado
embaixo (ou altura total), `max-h` em `dvh`, rolagem interna, rodapé fixo, margem lateral e
cantos. A partir de `sm`, centrado como hoje.

As classes entram **no ponto de uso** (ou num invólucro em `components/shared/`), não em
`components/ui/`, que não se edita à mão. O `cn` usa `tailwind-merge`, então a classe do ponto
de uso vence a do shadcn.

**Descartado por ora: Drawer** (`vaul`, já instalado). O gesto de arrastar disputa com a
rolagem de formulário longo, `Select`/`Popover` do Radix dentro dele são atrito conhecido, e
escolher Drawer ou Dialog pela largura no SSR faz a página nascer desktop e trocar na
hidratação. **Volta só se o print com o teclado aberto mostrar problema.** A confirmação de
exclusão (`AlertDialog`) continua centrada, com margem lateral.

**`dvh` e teclado — o que é certo e o que depende do aparelho:**

* **Certo:** `dvh` acompanha a barra do browser que aparece e some com a rolagem (`svh`/`lvh` são
  os extremos). Suporte a partir do Chrome 108 e do Safari 15.4.
* **Depende do browser, não verificado aqui:** se o teclado virtual encolhe `dvh`. Pelo
  comportamento documentado, o Chrome Android (108+) por padrão redimensiona só o *visual
  viewport* (`interactive-widget=resizes-visual`), então `dvh` **não** encolhe com o teclado; a
  meta `interactive-widget=resizes-content` muda isso no Chrome/Firefox Android, e o Safari do
  iOS a ignora.
* **Visto no print do Android (07/10/2026):** o Dialog fixo com o teclado cobrindo a metade de
  baixo. O campo focado, no topo, ficou visível. **Campo mais baixo e rodapé não foram
  testados.**
* **Consequência:** `max-h` em `dvh` resolve a barra do browser, não garante o teclado. A prova é
  o print com um campo baixo focado e o rodapé à vista.

**`interactive-widget=resizes-content` (decidido em 08/10/2026, fatia 1a).** Verificado na
documentação: o MDN define que `resizes-content` redimensiona o próprio viewport (e com ele o
bloco que contém e as unidades de viewport), e `resizes-visual` é o default; o blog do Chrome
(developer.chrome.com/blog/viewport-resize-behavior) diz que o Chrome Android passou a
`resizes-visual` por padrão **no 108** e que a chave `interactive-widget` chegou na **mesma
versão**. Com `resizes-content`, o teclado encolhe o layout viewport: `dvh` encolhe junto, e o
`max-h-[90dvh]` do Dialog passa a caber acima do teclado. O Safari do iOS ignora a chave.
**Não verificado num aparelho** — a prova continua sendo o print com campo baixo focado.

⚠️ **Impacto previsto na fatia 1c.** O mesmo encolhimento move o que é `position: fixed`
ancorado embaixo: a **barra inferior** e o **botão flutuante** sobem junto com o teclado e
ficam colados nele, ocupando ~56 px acima do teclado enquanto se digita (o blog do Chrome:
elementos `position: fixed` "can end up elsewhere in the layout"). A 1c decide o que fazer —
aceitar, ou esconder os dois com o teclado aberto — e confere no aparelho.

### M-4: listas viram cartões

Cartões empilhados no celular. Na prática só Transações muda: as outras telas já são cards.
**Descartado: rolagem horizontal**, que esconde justamente o valor e as ações.

### M-5: gráficos

* **Fluxo Mensal (Dashboard) e Comparativo (Relatórios):** ⚠️ **substituído em 13/10/2026 pela
  M-11** — os dois ficam em barras, com rolagem horizontal **dentro do gráfico** no celular. A
  decisão anterior (Fluxo Mensal compactado; Comparativo virando lista mês a mês) saiu.
* ⚠️ Continua valendo: **sem coluna de saldo** — entrada − saída seria aritmética monetária no
  cliente, o que o front não faz (ver "Nenhuma soma monetária sobrou no front").
* Distribuição de gastos, Maiores categorias e Insights ficam como estão — já são listas.

### M-6: mobile-first, e a Sidebar passa de `md` para `lg`

Classes base = celular; `md:`/`lg:` ampliam. As grades já seguem isso; mudam as exceções: o
`grid-cols-12` de Transações, o `gap-8` do card de parcelamento, o `gap-6` dos gráficos, o `p-8`
dos cards e a Sidebar.

**A Sidebar aparece só a partir de `lg` (1024 px)**; abaixo, barra inferior. Em 768 com a
Sidebar sobram 416 px de conteúdo, e é ali que quase tudo quebrava. Custo aceito: tablet em pé
usa a navegação de celular.

### M-7: regressão sem teste de componente — três camadas

1. **Funções puras com teste vermelho** (por exemplo, a configuração da navegação).
2. **Teste de contrato sobre os arquivos** (abaixo).
3. **Checklist visual por tela**, em 320, 360, 390, 768 e desktop, feita pelo usuário.

**O teste de contrato.** Escopo: `src/routes/**/*.tsx` e `src/components/**/*.tsx`, **exceto**
`src/components/ui/` (shadcn gerado). Padrões proibidos:

| # | Proibido | Por quê | Exceção justificada |
|---|---|---|---|
| P1 | `grid-cols-N` com N ≥ 5 sem prefixo de breakpoint | colunas fixas em largura de celular | nenhuma |
| P2 | `opacity-0` sem prefixo junto de `group-hover:opacity-100` | ação invisível no toque | nenhuma: esconder no hover só a partir de breakpoint (`md:opacity-0 md:group-hover:opacity-100`) |
| P3 | `<input>` cru com `text-xs`/`text-sm` sem prefixo | o iOS dá zoom em fonte < 16 px | nenhuma: `text-base md:text-sm`, como o `ui/input` |
| P4 | `<button>`, `<Button>`, `<a>` ou `<Link>` com altura base explícita abaixo de `h-11` (44 px) | alvo de toque | `Sidebar.tsx`: só renderiza a partir de `lg`, com mouse |
| P5 | `100vh`, `h-screen`, `min-h-screen`, `vh` em valor arbitrário | a barra do browser no celular | nenhuma |
| P6 | largura fixa de 320 px ou mais sem prefixo (`w-[Npx]`/`min-w-[Npx]` com N ≥ 320, `w-80` = 320 px, `w-96`) | overflow horizontal | nenhuma |
| P7 | `overflow-x-auto`, `overflow-x-scroll`, `overflow-auto` ou `overflow-scroll`, com ou sem prefixo (`overflow-y-*` é livre) | rolagem horizontal esconde valor e ações (M-4) | `components/shared/MonthScroller.tsx`, e só numa tag com `role="region"`, `tabIndex={0}` e `aria-label` |

* **P7:** decidido em 13/10/2026 (M-11); entra na fatia 1d.
* **Migração:** o teste entra na fatia 1a com uma lista de pendências (arquivo × padrão) que
  **só diminui** — cada fatia remove as suas. Acrescentar uma entrada é mudança no próprio teste,
  visível no diff.
* **Guarda contra varredura vazia:** o teste assere quantos arquivos leu, no espírito de
  `test_the_behavioural_sweep_actually_covered_something`.
* **Limite:** é heurística sobre strings de classe. Pega a volta dos padrões conhecidos, não
  problema novo de layout. P4 só vê altura **explícita**: alvo dimensionado por padding passa, e
  fica com a checklist.

**Endurecimento do contrato (09/10/2026, depois da revisão da 1a).** O detector
(`src/lib/mobile-contract.ts`) continua sendo **heurística sobre strings de classe**, agora com:

* **P2 com breakpoint no hover:** `opacity-0 md:group-hover:opacity-100` também é pego — abaixo do
  breakpoint a ação fica invisível do mesmo jeito.
* **P1 arbitrário:** `grid-cols-[…]` conta as trilhas (`repeat(N,…)` = N; senão, os pedaços
  separados por `_`) e pega a partir de 5. `repeat(auto-fill|auto-fit,…)` passa: se adapta.
* **P4 e P6 em rem:** valor arbitrário em `px` ou `rem` (1 rem = 16 px): `h-[2rem]`, `w-[20rem]`.
* **Pendências por contagem:** a lista passa a arquivo × padrão × **quantidade**. Uma ocorrência a
  mais falha; uma a menos também, para a fatia que corrigiu baixar a contagem.
* **Guarda por diretório**, no lugar do piso de arquivos: `routes/` e cada subpasta de
  `components/` (menos `ui/`) têm que contribuir com pelo menos um arquivo. A lista de pastas vem
  do disco, não da varredura.
* **Uma definição só de "classe"** (`CLASS_TOKEN`), que respeita colchetes, usada por todas as
  regras.

⚠️ **Limitação: uma violação por padrão por linha.** Uma segunda violação do mesmo padrão na
mesma linha não é detectada — nem contada na lista de pendências. A contagem é de linhas, não de
classes.

**Item futuro: Playwright.** Viewport de 360 por rota, conferindo `scrollWidth <= innerWidth`. É
a única opção que **mede** overflow. Custo estimado, não orçado: `@playwright/test` como
dependência de dev; Chromium no CI (~150 MB, cacheável); um job novo de alguns minutos; backend
real em SQLite no job, com sessão emitida pelo segredo de desenvolvimento (o `AuthGate` exige
`/auth/me`) e dados semeados. Uma fatia própria. Não roda no container do agente.

### M-8: PWA fora de escopo

⚠️ **Superado em 22/12/2026** por `docs/pwa-notificacoes.md` (PWA-1 responde ao risco abaixo).

Manifest e ícones são baratos; o risco é o *service worker*: cache de dado financeiro com
cookie de sessão e SSR é a mesma classe de problema do `queryClient.clear()` no logout.
`viewport-fit=cover` e `lang="pt-BR"` entram na fatia 1a como pré-requisitos da barra inferior,
não como PWA.

### M-9: `AppShell` — layout externo único (decidido em 11/10/2026, fatia 1b)

**Decidido.** `components/layout/AppShell.tsx` renderiza o que as 5 rotas repetem hoje, com as
mesmas classes: `<div className="flex min-h-dvh bg-background text-foreground">`, `<Sidebar />`
e `<main className="flex-1 p-6 md:p-12 max-w-[1400px] mx-auto">` com `children`. Conferido
token por token em 11/10/2026: o wrapper, a `Sidebar` e o `<main>` são idênticos nas 5; nada
fica entre `</main>` e `</div>`. O cabeçalho **fica fora**: o Dashboard tem `Header` local
sem o `max-w-xl` do `PageHeader`, e unificar mudaria o desktop (backlog, fatia 3).

**Descartado: rota de layout do TanStack** (pathless, `_app.tsx`). Mexe na árvore de rotas e no
`routeTree.gen.ts` — raio maior que uma extração sem mudança visual.

**Prova de "sem mudança visual":** estática — classes e estrutura idênticas, então o DOM
renderizado é o mesmo — mais o teste de contrato sobre arquivo (as 5 rotas usam `<AppShell>` e
não têm mais `<Sidebar`/`<main`; os tokens do `AppShell` escritos por extenso no teste; `Sidebar`
antes do `<main>`; varredura P1–P6 inalterada). **Conferência visual pelo usuário: a 1280 e a
768 px, nas 5 telas** (Início, Transações, Categorias, Parcelamentos, Relatórios). Sem impacto no
contrato com o backend.

**`min-w-0` no `<main>` — primeiro item da 1c, com teste vermelho.** O `<main>` é `flex-1`
dentro de um `flex`; item de flex tem `min-width: auto` e cresce até a largura mínima do
conteúdo, então um descendente largo alarga a página inteira e todos os cards vazam junto
(Parcelamentos a 768 com a Sidebar, Relatórios a 360, Dashboard a 720 — prints do usuário).
⚠️ **O `min-w-0` só confina:** o descendente largo continua saindo da própria caixa, e esse
transbordo visível ainda dá rolagem horizontal. As causas reais ficam nas fatias:
**3** — Dashboard a 720, causa não identificada por leitura, **a medir**; **4** — a grade
`md:grid-cols-3` dos cards de resumo de Parcelamentos (trilha `1fr` não encolhe abaixo de
"COMPROMETIDO/MÊS" + `p-6`); **5** — as barras do Comparativo (6 colunas × 2 barras `w-5` +
`gap-6` ≈ 396 px mínimos) — ⚠️ **medido e confirmado em 13/10/2026, tratado na fatia 1d (M-11)**.
**Descartado: `overflow-x-hidden`**, que cortaria valores e ações em
silêncio (M-4).

### M-10: fatia 1c — barras, medidas e empilhamento (decidido em 11/10/2026)

**Decidido antes da implementação.** Só CSS para mostrar e esconder (`lg:hidden` / `hidden lg:flex`):
sem `useIsMobile`, sem troca de componente na hidratação (mesmo motivo do M-3).

* **Ordem dos itens:** 1) `min-w-0` no `<main>` (M-9); 2) navegação em fonte única; 3) barra
  inferior; 4) barra superior; 5) Sidebar de `md` para `lg`.
* **Fonte única da navegação:** `lib/navigation.ts`, função pura e sem ícone (ícone é componente
  React; o mapa chave → ícone fica em `components/layout/`). Cada item tem `key`, `to`, `label`
  (Sidebar: "Dashboard", "Parcelamentos" — **≥ 1024 px fica idêntico a hoje**) e `shortLabel`
  (barra inferior: "Início", "Parcelas"; até 10 caracteres, para caber em ~64 px).
* **Item ativo:** `activeNavKey(pathname)`, função pura. `/` só casa com `/`; as outras casam com
  o caminho exato ou com um subcaminho (`/transacoes/…`), barra final ignorada; `/transacoesx` e
  rota desconhecida dão `null`. A barra inferior a usa e marca `aria-current="page"`. **A Sidebar
  mantém o `activeOptions={{ exact: true }}` do `Link`** — trocar o mecanismo mudaria o DOM dela.
  Para as 5 rotas de hoje, os dois dão o mesmo resultado (testado).
* **Medidas em variável CSS** (`styles.css`, `:root`): `--app-topbar-height: 3rem` (48 px; cabe o
  alvo de 44 px de "Sair") e `--app-bottombar-height: 3.5rem` (56 px, M-1). A partir de `lg`
  (`64rem`) as duas valem `0px`. A área segura vai **por fora** da variável: a barra soma
  `env(safe-area-inset-*)` no próprio padding, e quem compensa soma também.
* **Espaço do `<main>`:** abaixo de `lg`, `pt`/`pb` = altura da barra + área segura + o padding de
  hoje (`1.5rem`, `md:` `3rem`); `lg:pt-12 lg:pb-12` devolvem o `p-12` de hoje. Descartado: padding
  no wrapper, porque o pedido é o `<main>` reservar o espaço e a Sidebar `sticky h-dvh` mora no
  wrapper.
* **Toast:** `mobileOffset.top` já soma `var(--app-topbar-height, 0px)` (1a). **Falta o `offset`:**
  o sonner só usa `mobileOffset` até 600 px; de 601 a 1023 px ele usa `offset` (padrão `24px`) e o
  toast cairia sobre a barra superior. Entra
  `offset={{ top: "calc(env(safe-area-inset-top) + var(--app-topbar-height, 0px) + 24px)" }}`; a
  partir de `lg` a variável é 0 e dá os mesmos 24 px de hoje.
* **Barra superior:** `fixed top-0`, só abaixo de `lg`, com a marca à esquerda e o `UserMenu` à
  direita, em linha. O `UserMenu` ganha uma prop de disposição (`variant="topbar"`); **sem a prop,
  o DOM é o de hoje** (a Sidebar continua chamando `<UserMenu />`). Na barra, "Sair" tem `min-h-11`.
* **Barra inferior:** `<nav aria-label="Navegação principal">` `fixed bottom-0`, só abaixo de
  `lg`, 5 `Link` com `flex-1` e `min-h-11`, ícone + `shortLabel`, `pb` com
  `env(safe-area-inset-bottom)`.
* **(a) Teclado aberto:** com `interactive-widget=resizes-content` (1a), a barra inferior sobe e
  fica colada no teclado. **Aceito na 1c, sem JS.** Os formulários abrem em `Dialog`, cujo overlay
  (`z-50`) cobre as barras (`z-40`): com o teclado aberto num formulário a barra não aparece. O caso
  que sobra é a busca de Transações, fora de diálogo — conferir no aparelho na **fatia 2**, junto do
  botão flutuante, que tem o mesmo comportamento. **Descartado:** esconder com JS (`visualViewport`
  ou `focusin`): estado novo e heurística de "teclado aberto" que não dá para verificar no
  container; e voltar a `resizes-visual`, que desfaz o motivo da 1a.
* **(b) Empilhamento (z-index):** conteúdo (`auto`) < **barras `z-40`** < `Dialog`, `AlertDialog`,
  `Select` e `Popover` do shadcn (`z-50`, em portal) < toast do sonner (`z-index: 999999999`, do
  próprio CSS dele). As barras abaixo de 50 é o que faz o overlay do diálogo cobri-las; o botão
  flutuante da fatia 2 entra no mesmo nível das barras. A Sidebar não tem z-index (não é fixa).
* **Prova de ≥ 1024 px idêntico:** a Sidebar muda só `md:flex` → `lg:flex`; os itens dela vêm da
  fonte única com os mesmos rótulos, a mesma ordem e o mesmo `exact`; o `<main>` a partir de `lg`
  tem o mesmo padding; as barras são `lg:hidden`; o toast dá os mesmos 24 px. A única mudança
  computada é o `min-w-0`, neutro quando nada transborda. O usuário confere por olho a 1280.
  **Abaixo de 1024 px a mudança é intencional** (768 passa a usar a navegação de celular, M-6).

### M-11: fatia 1d — barra inferior cortada e gráficos com rolagem interna (decidido em 13/10/2026)

**Decidido antes da implementação**, a partir da validação da 1c no DevTools (360/390/768).

**Diagnóstico — confirmado por medição.** A barra inferior aparecia cortada (só os ícones, sem
rótulos, colada na borda) em **Relatórios** (o primeiro relato atribuía a tela ao Dashboard; era
Relatórios). As classes das barras estão certas (`BottomNav.tsx`: `fixed bottom-0 inset-x-0`;
`TopBar.tsx`: `fixed top-0 inset-x-0`), e nenhum ancestral tem `transform`, `filter`,
`backdrop-filter`, `will-change`, `contain`, `container-type`, `perspective` ou `overflow`
(cadeia: `AppShell` → fragmento do `AuthGate` → `body` → `html`). Quem rola é a janela. A causa é
o **transbordo horizontal do documento**: no Chrome em modo celular, com o conteúdo mais largo
que o viewport, a escala mínima cai abaixo de 1 e o *layout viewport* — a referência de
`position: fixed` — cresce na mesma proporção, **inclusive na altura**. O `bottom-0` se ancora
abaixo da borda visível; a barra de cima não sofre, porque os dois topos coincidem.

Medido pelo usuário a 440×956, modo Mobile:

| Tela | `cw` | `sw` | `vvH` | `navBottom` | `largos` |
|---|---|---|---|---|---|
| Relatórios | 440 | 453 | 956 | 985 | as colunas do Comparativo (`div.flex-1…`, `div.flex.items-end.gap-1.5.h-56…`, `div.w-5…`), borda direita em 453 |
| Transações | = `cw` | = `cw` | — | = `vvH` | vazio |
| Dashboard (dados zerados) | = `cw` | = `cw` | — | = `vvH` | vazio |

Previsão para Relatórios: `vvH × (sw/cw − 1)` = 956 × (453/440 − 1) ≈ 28 px; medido: 985 − 956 =
29 px. O 453 bate com as classes: a 440, o `<main>` tem 392 px úteis (`p-6`), o conteúdo do card
começa em x = 57 (24 + borda + `p-8`) e as colunas exigem 6 × 46 + 5 × 24 = 396 px. Transações
não transborda porque o card da tabela tem `overflow-hidden`.

**Consequência:** nada muda nas barras. A barra fica inteira quando o documento não transborda —
a correção é tirar o transbordo. **Descartado:** `overflow-x-hidden`/`clip` no wrapper, pelo mesmo
motivo do M-9 (corta valor e ação em silêncio).

**Procedimento de verificação** (Console do DevTools, modo Mobile; o Chrome exige digitar
`allow pasting` antes de colar):

```js
({cw: document.documentElement.clientWidth, sw: document.documentElement.scrollWidth, vvH: Math.round(visualViewport.height), vvScale: visualViewport.scale, navBottom: (()=>{const n=[...document.querySelectorAll('nav')].find(n=>getComputedStyle(n).position==='fixed'); return n?Math.round(n.getBoundingClientRect().bottom):null})(), largos: [...document.querySelectorAll('main *')].filter(e=>e.getBoundingClientRect().right>document.documentElement.clientWidth+0.5).map(e=>[e.tagName,e.className.toString().slice(0,60),Math.round(e.getBoundingClientRect().right)]).slice(0,10)})
```

Esperado: `sw === cw`, `navBottom === vvH`, `largos` vazio. A partir de `lg`, `navBottom` é o da
barra escondida e não vale.

**Decisão: os gráficos de meses rolam para o lado dentro do card** (pedido do usuário; substitui
o M-5). Valem para os dois — e só eles — gráficos de meses: **Fluxo Mensal**
(`components/dashboard/CashFlow.tsx`) e **Comparativo Mensal** (`MonthlyComparison` em
`routes/relatorios.tsx`).

* **Estrutura:** componente único `components/shared/MonthScroller.tsx` (fora de `ui/`). O título
  e a legenda ficam **fora** da área rolável, num cabeçalho com `flex-wrap gap-x-4` (hoje é
  `justify-between` sem `gap`, e no Comparativo título e legenda ficam no limite da largura). A
  área rolável tem `overflow-x-auto`; dentro dela, a trilha é `w-max` e cada coluna tem largura
  fixa e `flex-none` (pelo menos a das duas barras: 28 px no Fluxo, 46 px no Comparativo), então
  **a largura do conteúdo sai do número de meses** (n × coluna + (n − 1) × gap) **sem nenhum
  `min-w-[…]`**, que seria P6. A partir de `md`, `md:w-full` e `md:flex-1` devolvem o layout de
  hoje (cabe: 606 px úteis no Comparativo a 768; ~374 px no Fluxo a 1024 com a Sidebar).
* **Acessibilidade:** a área rolável tem `role="region"`, `aria-label` e `tabIndex={0}` (o Safari
  não torna área rolável focável sozinho), e anel de foco visível. Custo aceito: uma parada de Tab
  no desktop, onde nada rola.
* **Posição inicial: o mês mais recente**, que é o último da API (ordem cronológica). Via
  `useLayoutEffect` (`scrollLeft = scrollWidth`) **dependente de `months.length`**: refetch com o
  mesmo número de meses não faz a posição pular. Sem salto na hidratação: o gráfico só monta no
  cliente, depois do `useQuery` (nenhuma rota tem loader). A **barra de rolagem fica visível** — é
  o que avisa que há meses à esquerda. Contras aceitos: a leitura começa no fim da série, e os
  meses antigos ficam fora da vista. **Descartado:** `flex-row-reverse` com o array invertido (só
  CSS, mas a ordem de leitura fica invertida em relação à visual) e `justify-end` (o transbordo à
  esquerda fica inalcançável pela rolagem).
* **P7 no contrato:** hoje nenhuma regra fala de overflow. O P7 (tabela do M-7) proíbe rolagem
  horizontal fora do `MonthScroller` — o que também barra de vez a rolagem horizontal da lista de
  Transações, descartada no M-4. `overflow-y-auto` (os formulários em `Dialog`) continua livre.
  `style={{ minWidth }}` fica evitado: o detector não lê `style` além do `100vh`.
* **Descartados:** a lista mês a mês do M-5 (pedido do usuário); só compactar as colunas (o
  Comparativo, com barras `w-5`, não cabe a 360).
* **Sem impacto no contrato com o backend.**

**Fora da 1d, registrado:**

* **Cartão de métrica do Dashboard — risco não confirmado.** Por leitura, a 360 o valor em
  `text-2xl` (sem quebra: o `Intl` põe espaço inseparável depois de "R$") tem ~98 px úteis na
  grade `grid-cols-2`. A medição foi com dados zerados e não transbordou. **Medir na fatia 3**,
  com o teste de "R$ 100.000,00" que ela já prevê.
* **Cabeçalho da tabela de Transações sobreposto a 360/390** (DATA sobre DESCRIÇÃO, CATEGORIA
  sobre TIPO): `grid-cols-12` é `repeat(12, minmax(0, 1fr))`, as trilhas encolhem a ~7 px e cada
  título, uma palavra só, sai da célula e é desenhado sobre a vizinha. As linhas têm o mesmo
  mecanismo. **Fica para a fatia 2**, que troca a tabela por cartões (M-4): um remendo no
  cabeçalho esconderia só metade e seria jogado fora.
* **Rótulos de mês não se sobrepõem:** cada coluna tem pelo menos a largura do próprio rótulo; o
  problema era só o transbordo.
* Linhas nome × valor, texto alternativo por mês e Playwright: ver `docs/backlog.md`.

**Critério de aceite da 1d:** o usuário roda o procedimento acima em Relatórios a 360, 390 e 440 e
espera `sw === cw`, `navBottom === vvH` e `largos` vazio. Se `largos` listar algo, o que aparecer
vira uma fatia seguinte, com decisão própria.

### M-12: fatia 2 — Transações no celular (decidido em 24/10/2026)

**Decidido antes da implementação**, a partir do mapa da fatia 2. Dividida em dois commits verdes,
**2a** (formulário) e **2b** (lista), porque mudam arquivos diferentes e se conferem de formas
diferentes: o 2a no teclado de um aparelho real, o 2b em largura e alvos no DevTools. Em cada um,
depois do verde e do code-review, o diff fica staged; o usuário confere no DevTools e só então
autoriza o commit.

**Pendências do contrato.** As 6 são de `routes/transacoes.tsx` e saem no 2b: P1 × 2
(`COLUMNS` e o cabeçalho, `grid-cols-12`), P2 × 1 (ações com `opacity-0 group-hover:opacity-100`),
P4 × 2 (editar e excluir com `h-7`) e P3 × 1 (busca com `text-sm`).
`TransactionFormDialog.tsx` e `DeleteTransactionDialog.tsx` não têm nenhuma; entram pelo M-3.

**2a — formulário de transação (M-3).** `TransactionFormDialog.tsx` muda; o Dashboard o usa e
muda junto, sem tocar em `routes/index.tsx`. Classes no ponto de uso; `components/ui/` não muda.

* **Ancorado embaixo no celular**, com margem lateral, cantos e a área segura de baixo; `max-h`
  em `dvh` descontando as duas áreas seguras (com `viewport-fit=cover`, o topo de um formulário
  longo iria para baixo do entalhe). `outline-none` no diálogo: no toque o foco vai para ele, e
  o contorno do browser desenharia em volta da folha inteira. **Com variantes `max-sm:`** sobre
  as classes do `ui/dialog` (posição, largura — `max-sm:w-auto max-sm:max-w-none`, senão o
  `w-full` com `left-2 right-2` estoura 8 px —, translação, cantos e a animação): a partir de
  `sm` as classes do shadcn ficam sem nenhuma sobreposição e o diálogo é o de hoje por
  construção. A animação do shadcn entra de `left-1/2` e `top-[48%]` com zoom; abaixo de `sm`
  ela é anulada (`slide-in-from-left-0`, `slide-in-from-bottom-8`, `zoom-in-100` e os
  `slide-out`/`zoom-out` equivalentes), e a folha só sobe. **Ordem do CSS verificada em
  24/10/2026**, compilando com `tailwindcss` 4.3.3 e `tw-animate-css` 1.4.0 fora do repo: as
  regras `max-sm:` saem dentro de `@media (width < 40rem)`, depois das do shadcn, com a mesma
  especificidade, e vencem.
* **Rodapé fixo:** o conteúdo do formulário rola por dentro (`overflow-y-auto`, livre no P7) e o
  `DialogFooter` fica fora da rolagem. Botões do rodapé com `h-11 sm:h-9`, e `max-sm:gap-2` entre
  eles quando empilham. O miolo tem `-mx-1 px-1`, para a rolagem não cortar o anel de foco dos
  campos. `Popover` e `Select` são portalizados (`ui/popover.tsx`, `ui/select.tsx`): o
  `overflow-hidden` do diálogo não os corta. Vale em toda largura: no desktop só faz diferença se
  o formulário passar de `90dvh`.
* **Alvos de 44 px no celular, sem editar `ui/`:** a linha de cada `Switch` ("Despesa fixa",
  "Desvincular") vira alvo inteiro: a linha ganha `relative max-sm:min-h-11` e o `<Label>` do
  shadcn, que continua onde está, estica a área de clique sobre ela só abaixo de `sm`
  (`max-sm:after:absolute max-sm:after:inset-0`); no desktop a linha é a de hoje. Fazer do
  `<Label>` o invólucro da linha mudaria o desktop: o `leading-none` dele define `--tw-leading`,
  que é herdado pela descrição. `Input`, `SelectTrigger` e o botão de data com `h-11 sm:h-9` (o
  acréscimo de inventário aplicado ao formulário). A categoria usa o `CategorySelect`
  compartilhado, que ganha a prop opcional `triggerClassName`; sem ela o gatilho é o de hoje, e
  Parcelamentos não muda. Os campos de texto já têm 16 px no celular (`ui/input.tsx`: `text-base
  md:text-sm`); o `SelectTrigger` tem `text-sm`, mas é `<button>` e não dá zoom. **O X de fechar
  do shadcn fica como está** ("Cancelar" é a alternativa de 44 px).
* **Sem teclado sozinho em tela de toque.** O `autoFocus` da descrição foca o campo na montagem,
  antes do efeito do `FocusScope` do Radix — que então vê o foco já dentro do diálogo e **nem
  dispara** `onOpenAutoFocus` (`@radix-ui/react-focus-scope` 1.1.16). Tirar só o `autoFocus` não
  basta: sem ele, o Radix foca o primeiro campo sozinho, com `select: true` — o que selecionaria o
  título na edição. **Proposta:** sem `autoFocus`; `onOpenAutoFocus` no `DialogContent` sempre chama
  `preventDefault()` e, se `matchMedia("(pointer: coarse)")` casar, foca o próprio diálogo (o
  `FocusScope` tem `tabIndex={-1}`: o leitor de tela entra nele e o teclado não abre); se não, foca
  a descrição por `ref`, como o `autoFocus` de hoje (sem selecionar o texto). É consulta de
  modalidade de entrada no momento do evento, não hook de largura: sem estado e sem hidratação (o
  diálogo só abre no cliente). O `autoFocus` do `Calendar`, dentro do `Popover` da data, fica:
  não é campo de texto. Categorias e Parcelamentos têm o mesmo `autoFocus` — fatia 4.
* **Exclusão (`DeleteTransactionDialog.tsx`):** o `AlertDialog` continua centrado e ganha margem
  lateral e cantos no celular (`max-sm:w-[calc(100%-2rem)] max-sm:rounded-lg`, M-3); Cancelar e
  Excluir com `h-11 sm:h-9`.

**2b — lista de Transações (M-4).** Muda `routes/transacoes.tsx` e cria
`components/shared/FloatingActionButton.tsx`.

* **Cartões abaixo de `lg`, tabela a partir de `lg`**, só com CSS e as duas marcações renderizadas
  (`lg:hidden` / `hidden lg:block`). `display: none` tira a oculta da árvore de acessibilidade e da
  ordem de Tab. Custo aceito: DOM em dobro por transação, sem paginação. A partir de `lg` a tabela é
  a de hoje: as classes ganham prefixo, e o teste as escreve por extenso. De 768 a 1023 a mudança é
  intencional (M-6): o tablet é de toque, e a coluna de ações da tabela teria ~37 px, sem espaço
  para dois alvos de 44 px. **Descartados:** marcação única responsiva (classes densas, e a ordem
  do cartão presa à das colunas); trocar por JS (M-3, M-10).
* **Cartão:** linha 1, descrição e valor (`shrink-0 whitespace-nowrap tabular-nums`); linha 2,
  data · categoria (`truncate`) e o tipo, com `flex-wrap`, e editar/excluir à direita, `h-11 w-11`,
  sempre visíveis. **Descrição em até duas linhas (`line-clamp-2`)**, com `min-w-0` no pai, e
  **palavra única longa quebra** (`wrap-anywhere`, que entra no cálculo da largura mínima, ao
  contrário de `break-words`). `title` não conta como solução: não funciona no toque. O
  `aria-label` dos botões já leva o título inteiro.
* **Ações na tabela:** `h-11 w-11 lg:h-7 lg:w-7` e esconder no hover só a partir de `lg`
  (`lg:opacity-0 lg:group-hover:opacity-100`, mais o `focus-within`).
* **Esqueleto e estados:** abaixo de `lg`, esqueleto de cartão no lugar das linhas de
  `grid-cols-12`; o estado vazio e o banner de erro aparecem **uma vez só**, fora das duas
  marcações.
* **Controles da página (inventário):** busca com `text-base md:text-sm` e `min-h-11 lg:min-h-0`
  (hoje ~38 px de altura; com `text-base`, ~42 px); "Nova" no cabeçalho com `hidden lg:flex` (o
  flutuante a substitui no celular); "Tentar novamente" do banner de erro com
  `min-h-11 lg:min-h-0`. Não há filtro nem seletor na página.
* **Botão flutuante** (`components/shared/FloatingActionButton.tsx`), só em Transações nesta
  fatia: `fixed`, `lg:hidden`, `z-40` (o nível das barras, M-10b), à direita, acima da barra
  inferior (`--app-bottombar-height` + `env(safe-area-inset-bottom)` + 1rem), `h-14 w-14`
  (≥ 44 px, com teste) e `aria-label="Nova transação"`. Não colide com o toast, que fica no topo. A
  lista ganha folga embaixo abaixo de `lg`, para o botão não cobrir o último cartão. **O Dashboard
  o adota na fatia 3**; `routes/index.tsx` não muda na 2.
* O cabeçalho sobreposto (M-11) some junto com a tabela abaixo de `lg`.

**Decidido em 24/10/2026, na aprovação dos testes vermelhos da 2b:**

* **Nomes:** `TransactionCard` e `LoadingCards` em `routes/transacoes.tsx`; o botão flutuante é
  `FloatingActionButton` com as props `label` e `onClick` (o Dashboard o reusa na fatia 3).
* **Folga do último cartão: pelo menos 4rem** (`pb-16` na lista de cartões). O botão cobre 3rem
  acima do padding do `<main>` (1rem de distância + 3.5rem de altura − 1.5rem de padding); sobra
  1rem.
* **Os 16 px vazios do `PageHeader` ficam aceitos na 2b.** O `PageHeader` põe o `action` num
  `<div>` próprio; com o "Nova" em `hidden`, ele fica vazio no celular e o `gap-4` do cabeçalho
  ainda soma 16 px. Mexer no `PageHeader` muda as outras telas: vai para a **fatia 3**, junto de
  `Header` × `PageHeader`.
* **Consequência da implementação:** o estado vazio fica fora das duas marcações, então **a partir
  de `lg` ele não tem mais o cabeçalho da tabela** em cima (antes ficava dentro do card da tabela).
  É a única mudança a 1280 px, só com a lista vazia.
* **Backlog:** a tabela a partir de `lg` esconde as ações no hover, e num tablet na horizontal
  (≥ 1024 px) sem mouse elas não aparecem; o `group-focus-within` só ajuda com teclado. Avaliar
  condicionar o esconder a `@media (hover: hover)`.

**Verificação pelo usuário.** No 2a, num Android real — **observação no aparelho, não garantia**:
abrir "Nova transação" e conferir que o teclado não abre sozinho; focar "Valor" e o campo mais
baixo e conferir que **o campo focado fica visível e que dá para chegar ao rodapé** (rolando, se
preciso). Não se promete o rodapé acima do teclado: no padrão do Chrome Android
(`resizes-visual`) o teclado não redimensiona o layout, e o rodapé pode ficar sob ele sem ser
defeito. A 1a pôs `interactive-widget=resizes-content`, com o qual o layout deveria encolher —
nunca verificado num aparelho; o Safari do iOS ignora a chave. No
2b, rodar o procedimento da M-11 em Transações a 360, 390 e 768, com uma descrição de 60
caracteres sem espaço e o valor "R$ 100.000,00"; conferir os alvos na aba Computed (≥ 44 × 44);
rolar até o fim e ver o último cartão descoberto; focar a busca num Android e ver onde a barra e o
botão flutuante ficam (M-10a). Por olho a 1280, nas duas telas.

**Conferido pelo Thiago em Android real em 08/11/2026** (2a, 2b e 3a): botão redondo, formulário
sem teclado automático, lixeira visível, aviso de exclusão cabendo, busca sem zoom, Dashboard em
coluna única com valores numa linha. Não reportou problemas.

**Sem impacto no contrato com o backend.**

### M-13: fatia 3 — Dashboard no celular (decidido em 26/10/2026)

**Decidido antes da implementação**, a partir do que o Thiago viu a ~390 px: os cartões de métrica
(2 × 2, valor em 24 px, cartão de ~170 px) estouram, e "−R$ 4.500,00" quebra depois do sinal com
o número passando da borda direita. Dividida em dois commits, como a 2: **3a** e, só depois da 3a
validada, **3b**.

**Diagnóstico.** O `formatBRL` devolve `"-R$ 100.000,00"` com hífen ASCII (U+002D) no sinal e
espaço inseparável (U+00A0) depois de "R$" (medido no Node): a única quebra possível é logo
depois do sinal. Abaixo de `md` o cartão tem (W − 64) / 2 px, e o útil com `p-6` é 78 / 98 /
113 px a 320 / 360 / 390. "−R$ 100.000,00" em 24 px tem **~175 px (estimativa**: ~7,3 em em Inter
semibold `tabular-nums`; a Inter não está no container — confere com o que o Thiago viu).

**3a — cartões de métrica, recentes e botão flutuante.** Muda `routes/index.tsx`,
`components/dashboard/MetricCard.tsx` e `components/dashboard/Transactions.tsx`.

* **Cartões de métrica: coluna única abaixo de `sm`** (`grid-cols-1 sm:grid-cols-2`, mantendo o
  `lg:grid-cols-4` e o `gap-4 md:gap-6` de hoje), com 24 px e `p-6` como estão. Útil a 320: 222 px.
  O `LoadingState` usa a mesma grade. **Descartados:** fonte e padding menores em 2 colunas
  (`text-base` com `p-4` só garante a partir de ~366 px; `text-sm` com `p-3` garante 320, mas o
  número fica do tamanho do texto corrido) e fonte proporcional ao cartão (`cqi`: 12,9 px a 320, e
  com piso legível de 14 px só garante a partir de ~336). Custo aceito: os 4 cartões empilhados
  ocupam ~560 px, e o gráfico desce abaixo da dobra.
* **O valor ganha `whitespace-nowrap`** (com o `tabular-nums` que já tem), **sem `truncate` nem
  `overflow-hidden`: dinheiro nunca é cortado.** O valor continua um elemento só, sinal e número
  juntos. **Vale em toda largura** (decidido em 27/10/2026, no code-review da 3a): a grade de `lg`
  não muda, mas o valor não quebra em nenhuma largura. De 1024 a 1535 px o pior caso (estimativa)
  já estourava por poucos pixels antes, com o sinal numa linha separada, e continua estourando,
  agora numa linha só (item do backlog, abaixo).
* **Limite aceito:** a 320 px o útil é 222 px, e valores a partir de ~R$ 1.000.000 (~230 px em
  24 px, **estimativa**) podem estourar o cartão e, com ele, o documento (M-11).
* **Transações recentes:** linha com `gap-3`; à esquerda `min-w-0 flex-1`, com `truncate` no
  título e na categoria; o valor com `shrink-0 whitespace-nowrap`. "Ver todas" continua `<a>`, com
  `inline-flex min-h-11 items-center lg:min-h-0`.
* ⚠️ **Superado em 13/11/2026 (T-4, `docs/integracao-frontend.md`): o Dashboard não cria mais transação — botão flutuante, "Nova transação" do cabeçalho e a folga `pb-16` saíram.** Texto original: **Botão flutuante:** `<FloatingActionButton label="Nova transação">` no Dashboard (o componente
  da 2b), e o "Nova transação" do cabeçalho com `hidden lg:flex`. Folga embaixo: `pb-16 lg:pb-0` na
  última seção, a mesma conta dos 4rem da M-12 — no `Summary` e no `LoadingState`, porque o
  flutuante aparece também durante o carregamento (code-review da 3a).

**Conferido pelo Thiago em Android real em 08/11/2026** (2a, 2b e 3a): botão redondo, formulário
sem teclado automático, lixeira visível, aviso de exclusão cabendo, busca sem zoom, Dashboard em
coluna única com valores numa linha. Não reportou problemas.

**3b — `PageHeader` com `actionClassName`** (detalhada em 09/11/2026, antes da implementação).
Commit separado, depois da 3a validada. Muda `components/dashboard/PageHeader.tsx`,
`routes/index.tsx` e `routes/transacoes.tsx`.

* **`PageHeader`:** prop opcional `actionClassName`, aplicada com
  `cn("flex items-center gap-3", actionClassName)` no `<div>` da ação, que continua condicional a
  `action` (Relatórios não tem ação). Sem a prop, o `cn` devolve `"flex items-center gap-3"`, a
  string de hoje; Categorias, Parcelamentos e Relatórios não a passam e não mudam.
* **Dashboard:** troca o `Header` local pelo `PageHeader` (`eyebrow="Mês corrente"`, mesmo título
  e descrição). `<header>`, eyebrow e `h1` têm classes idênticas nos dois.
* **A visibilidade passa para o contêiner.** Transações e Dashboard passam
  `actionClassName="hidden lg:flex"`, e o botão volta a `flex items-center …`, sem `hidden` nem
  `lg:flex` (substitui o que a M-12 e a 3a puseram no botão). O `tailwind-merge` tira o `flex` sem
  prefixo: o `cn` resolve para `"items-center gap-3 hidden lg:flex"` (verificado no Node).
  **Descartado:** o `hidden` nos dois lugares, duas fontes para a mesma regra.
* **O que muda na tela:** abaixo de 768 px o cabeçalho das duas telas fica 16 px mais baixo (some
  o `<div>` vazio e o `gap-4`, M-12). De 768 a 1023 px, em linha, o `<div>` vazio não tem largura e
  nada muda. A partir de `lg`, só o `max-w-xl` da descrição do Dashboard, que a ~440 px
  (estimativa) não quebra, e o contêiner condicional, que muda só o código: o Dashboard sempre
  passa `action`.
* **"Tentar novamente" do banner de erro do Dashboard:** `min-h-11 lg:min-h-0`, paridade com
  Transações (M-12); veio do code-review da 3b.
* **Prova:** teste sobre arquivo mais o `cn` real, em `lib/page-header-mobile.test.ts`. Prova as
  strings de classe, não a renderização; a conferência visual fica com o usuário.

**Fora da 3, registrado em `docs/backlog.md`:**

* **Dashboard de 1024 a 1535 px:** cartões de métrica com ~100 a ~164 px úteis, o pior caso
  estoura (com o `whitespace-nowrap`, numa linha só); candidato `lg:grid-cols-2 2xl:grid-cols-4`;
  medir antes de decidir. A grade de desktop não muda na 3.
* **Cor do valor:** o `tone` com percentual `null` cai em verde (defeito, não corrigido na 3).

**Sem impacto no contrato com o backend.**

### M-14: fatias 4 e 5 — Categorias, Parcelamentos e os totais de Relatórios (decidido em 11/11/2026)

**Decidido antes da implementação.** A aprovação dos testes foi **delegada pelo usuário** nesta
data ("siga implementando todas as fases"). O formulário de parcelamento já foi refeito na issue
#4, com o layout da 2a; aqui fica o resto da fatia 4 e a fatia 5 inteira. Um commit verde.

**Pendências do contrato que saem:** `routes/categorias.tsx` P2 × 1 e P4 × 2;
`routes/parcelamentos.tsx` P4 × 2; `components/categories/CategoryFormDialog.tsx` P4 × 2. A
lista `PENDING` fica **vazia**.

* **Categorias — ações visíveis no toque** (o padrão da 2b, M-12): esconder no hover só a
  partir de `lg` (`lg:opacity-0 lg:group-hover:opacity-100 lg:group-focus-within:opacity-100`) e
  botões `h-11 w-11 lg:h-7 lg:w-7`. A partir de `lg` o card é o de hoje.
* **Formulário de categoria (M-3):** as mesmas classes `max-sm:` do formulário de transação
  (folha ancorada embaixo, rolagem interna, rodapé fixo); sem `autoFocus` (o `onOpenAutoFocus`
  da 2a: em tela de toque o foco vai para o diálogo); campos e botões do rodapé `h-11 sm:h-9`;
  as amostras de cor `h-11 w-11 sm:h-8 sm:w-8` e os ícones `h-11 w-11 sm:h-9 sm:w-9`. A partir
  de `sm` o diálogo é o de hoje.
* **Parcelamentos — card empilhado:** o bloco de valores e ações passa de `flex items-center
  gap-8` para `flex flex-wrap items-center gap-x-6 gap-y-3 lg:gap-8`, com as ações num grupo
  `ml-auto`; editar `h-11 w-11 lg:h-8 lg:w-8` e "Avançar" `h-11 lg:h-8`. O título ganha
  `min-w-0` e `wrap-anywhere`.
* **Totais de Parcelamentos e de Relatórios (fatia 5):** a grade passa de `md:grid-cols-3` para
  `lg:grid-cols-3` (de 768 a 1023 px, empilhados), e o valor ganha `whitespace-nowrap`, como os
  cartões do Dashboard (M-13): dinheiro não quebra nem é cortado. Motivo: a 768 px a trilha de
  `1fr` tem ~208 px, menos que "R$ 100.000,00" em 24 px mais o `p-6` (~223 px, estimativa — a
  mesma conta da M-13). **A partir de `lg` a grade é a de hoje**, e o mesmo pior caso continua
  possível de 1024 a ~1150 px com a Sidebar: é o item do backlog "Dashboard de 1024 a 1535 px",
  que passa a valer para as três telas.
* **Descartado:** `overflow-x-hidden` nos cards (M-9) e fonte menor no valor (M-13).

**Prova:** o contrato (lista vazia) e um teste sobre arquivo (`lib/slice4-mobile.test.ts`) com
as classes escritas por extenso. **Conferência visual pelo usuário:** 360, 390 e 768 px nas três
telas, e por olho a 1280. **Sem impacto no contrato com o backend.**

### M-15: cartões de valor de 1024 a 1535 px e ações só no hover de quem tem hover (decidido em 12/11/2026)

**Decidido antes da implementação**, a partir do pedido do usuário para seguir com os itens I e J
do backlog. Duas mudanças pequenas; um commit.

**I — medido, não estimado.** Playwright (Chromium) no app local, fonte Inter carregada
(`document.fonts.check` verdadeiro), valores de seis dígitos semeados (até "−R$ 207.768,51").
Quanto o **texto** do valor passa da borda interna do cartão (negativo = sobra):

| Largura | Dashboard, 4 colunas | Parcelamentos e Relatórios, 3 colunas |
|---|---|---|
| 1024 | +90 px | +17 px |
| 1100 | +71 | −8 |
| 1280 | +26 | −68 |
| 1366 | +5 | −97 |
| 1400 | −4 | −108 |
| 1536 | −38 | −154 |

* **Dashboard:** `lg:grid-cols-4` sai; a grade fica `grid-cols-1 sm:grid-cols-2 2xl:grid-cols-4`
  (o candidato do backlog). Duas colunas de 640 a 1535 px, quatro a partir de 1536. As quatro
  colunas só cabem a partir de ~1390 px, e o próximo breakpoint padrão é o `2xl`. **Descartado:**
  breakpoint arbitrário (`min-[1400px]:`), que seria o único do projeto.
* **Totais de Parcelamentos e Relatórios:** `lg:grid-cols-3` vira `xl:grid-cols-3` (empilhados
  até 1279 px, como já eram até 1023). O estouro é só de 1024 a ~1090 px, mas o `xl` é o
  breakpoint padrão seguro mais próximo.
* **Muda o desktop de propósito:** a 1280 px o Dashboard passa a 2 × 2. É o custo de nunca
  cortar dinheiro (M-13); a medição mostra que em 4 colunas o valor vazava a 1280.
* **Prova:** o mesmo script de medição depois da mudança, com todo valor dentro do cartão de
  1024 a 1920 px.

**J — ações escondidas no hover só onde existe hover.** A tabela de Transações e os cards de
Categorias escondem editar/excluir a partir de `lg` (`lg:opacity-0`, M-12 e M-14). Num tablet na
horizontal (≥ 1024 px) sem mouse, elas nunca aparecem. Entra em `styles.css` a variante
`hover-capable` = `@media (hover: hover) and (pointer: fine)`, e o esconder vira
`lg:hover-capable:opacity-0`. O `group-hover` do Tailwind v4 já só age em `@media (hover: hover)`.
**Descartado:** detectar toque por JS (estado novo e troca na hidratação, M-3). **Prova:** opacidade
computada no Playwright, com contexto de toque (`hasTouch`, `isMobile`) e sem, a 1280 px.

**Sem impacto no contrato com o backend.**

### M-16: fatia 4c — nome longo sem quebra e diálogo de exclusão (decidido em 13/11/2026)

**Decidido antes da implementação**, a partir da auditoria Playwright de 13/11/2026
(`.git/relatorio-auditoria-mobile.txt`, fora do repo), com dados de pior caso num banco à parte.

**Medido:** (A) um nome de categoria de 50 letras sem espaço faz `/categorias` e `/relatorios`
transbordarem a 320, 360 e 390 px (`scrollWidth` 490–501), e a barra inferior sai da tela (base em
1006–1225 contra 800 de altura visível), o mecanismo da M-11; (B) por consequência, os diálogos
de Categorias medem 474–490 px e saem da tela; (C) "Excluir categoria" sem margem lateral, sem
cantos e com botões de 36 px; (D) "Nova categoria" e "Novo parcelamento" com 36 px de altura. A
320 a linha do gasto do cartão também não cabe: "R$ 100.000,00" + "de R$ 100.000,00" = 234 px
contra 222 úteis.

**Padrão para nome e título longos:** o contêiner é `min-w-0` (item de flex encolhe), o texto é
`wrap-anywhere` (entra no cálculo da largura mínima, ao contrário de `break-words`), o que fica ao
lado é `shrink-0`, e dinheiro é `whitespace-nowrap` (M-13). Nome não é truncado onde é o
conteúdo principal; `truncate` fica onde já estava (recentes do Dashboard, chip de Transações).

* **Categorias (cartão):** o cartão com `min-w-0`; o grupo ícone + nome e o invólucro do nome com
  `min-w-0`; o ícone de 40 px com `shrink-0`; o nome com `wrap-anywhere`; o percentual e "sem
  orçamento" com `shrink-0`. A linha do gasto ganha `flex-wrap gap-x-2` (o "de R$ …" desce quando
  não cabe), com o gasto `whitespace-nowrap` e "de R$ …" / "sem orçamento definido" `shrink-0`.
* **Relatórios ("Maiores categorias") e Dashboard (distribuição por categoria):** a linha
  `justify-between` ganha `gap-3`; o nome, `min-w-0 wrap-anywhere`; o valor,
  `shrink-0 whitespace-nowrap`.
* **Exclusão de categoria:** o padrão do `DeleteTransactionDialog`/`DeleteInstallmentDialog`
  (`max-sm:w-[calc(100%-2rem)] max-sm:rounded-lg`, botões `h-11 sm:h-9`); o título com o nome
  quebra (`wrap-anywhere`). O comportamento bloqueado da M-14 fica.
* **Cabeçalho:** "Nova categoria" e "Novo parcelamento" com
  `w-full justify-center min-h-11 md:w-auto lg:min-h-0` no próprio botão, **sem
  `actionClassName`** (os testes ✅ da 3b exigem).

**Varredura de onde nome de categoria e título aparecem** (grep por `.name`, `.title` e o chip):
protegidos e fora da 4c — o cartão de Transações (`min-w-0 flex-1`, `line-clamp-2
wrap-anywhere`), o chip de categoria de Transações (`min-w-0 truncate`), os recentes do
Dashboard (`truncate`, 3a), o título do cartão de parcelamento (`min-w-0 wrap-anywhere`, M-14) e
a importação de fatura (`line-clamp-2 wrap-anywhere`). **Sem proteção e dentro da 4c:**

* `routes/parcelamentos.tsx`, a linha "Categoria · termina em …" (`wrap-anywhere`); a auditoria
  não pegou porque os parcelamentos semeados estavam numa categoria de nome curto;
* `components/dashboard/CategoryBars.tsx` (acima); `/` não estava na auditoria;
* os títulos de "Excluir transação" e "Excluir parcelamento" (`wrap-anywhere`), o mesmo caso do
  de categoria;
* a tabela de Transações, a partir de `lg`: as células de título e categoria (`min-w-0
  wrap-anywhere`); com `grid-cols-12`, a palavra longa invade a coluna vizinha;
* o `CategorySelect` (o item da lista com `min-w-0 wrap-anywhere`, o ícone `shrink-0`) e a lista
  de parcelamentos do formulário de transação (o título num `<span className="wrap-anywhere">`):
  o conteúdo do `Select` é `fixed` e se ajusta ao conteúdo; sem ponto de quebra, uma palavra
  longa o alarga além da tela. O gatilho continua com o `line-clamp-1` do `ui/select`.
  **Medido na prova (13/11/2026):** só o `wrap-anywhere` não bastou — o Radix põe
  `min-width: max-content` no invólucro, e as listas mediram 415 e 805 px a 360. Os dois
  `SelectContent` ganham `max-w-(--radix-select-content-available-width)` (a largura disponível
  que o próprio Radix calcula); depois, 340 px, dentro da tela.
  **O gatilho, medido depois (13/11/2026, review da 4c):** com a categoria de nome longo
  selecionada, o gatilho cresceu para 407 px a 360 (é item de grade com mínimo automático) e o
  nome saía cortado pela borda da folha, sem reticências, levando a seta junto. O gatilho ganha
  `min-w-0` dentro do próprio `CategorySelect` (`cn("min-w-0", triggerClassName)`, vale para os
  três formulários que o usam) e o nome fica num `<span>` com `in-[[role=combobox]]:truncate`:
  reticências só no gatilho, e na lista o nome continua quebrando. Depois: gatilho de 294 px, nome
  com reticências e a seta à vista.
* **Do review da 4c, também:** "Excluir categoria" guarda a última categoria aberta (`shown`, como
  o de parcelamento), senão o título piscava `Excluir "undefined"?` ao fechar; a linha do nome do
  cartão ganha `gap-3`; na linha do gasto, "de R$ …" e "sem orçamento definido" ganham `ml-auto`
  (quando descem sozinhos, ficam à direita) e a linha ganha `gap-y-1`.
* **Do review final da 4c (medido a 360 px, 17/11/2026):** o gatilho da lista de parcelamentos do
  formulário de transação crescia para 797 px com o título longo selecionado (o mesmo mecanismo do
  de categoria): ganha `min-w-0`, e o título, `in-[[role=combobox]]:block` e
  `in-[[role=combobox]]:truncate` (reticências só no gatilho). A seta dos dois gatilhos era
  espremida para 6–11 px — ela é filha direta do gatilho, em `ui/` — e ganha `[&>svg]:shrink-0`
  pelo ponto de uso; depois, 16 px. "Excluir transação" passa a guardar a última transação aberta
  (`shown`), como os outros dois diálogos: o título piscava `Excluir ""?` e o valor R$ 0,00 ao
  fechar. **Fora da 4c, no backlog:** o valor da tabela de Transações quebra depois do sinal a
  1024 px (célula de 90 px).

**Prova:** `lib/slice4c-mobile.test.ts` (um teste por asserção) e a mesma auditoria Playwright,
com o mesmo banco e os mesmos dados, sobre uma cópia do working tree, acrescentando `/` e
`/transacoes`, a 320, 360, 390, 768 e 1280 px. Critério: `scrollWidth === clientWidth` em todas
as telas e os diálogos dentro da tela, com os números crus no relatório. **Sem impacto no
contrato com o backend.**

### M-17: a marca do Fisco e os ícones do app (decidido em 18/11/2026)

**Decidido em 18/11/2026 para os ícones; a parte do `BrandMark` é documentada retroativamente em
18/11** (saiu no commit `3320a53`, em 17/11, antes deste registro). O desenho da marca (quadrado
arredondado em gradiente azul-escuro, "F" claro com a barra do meio verde) existe em **dois
lugares**: `frontend/public/favicon.svg`, de onde saem o ícone da aba (`favicon.ico` em 16/32/48 px
e `favicon.svg`) e o atalho do iOS (`apple-touch-icon.png`, 180 × 180), declarados nos `links` do
`head()` de `routes/__root.tsx`; e `components/shared/BrandMark.tsx`, o mesmo SVG inline, usado na
Sidebar e na barra superior (commit `3320a53`). **Descartado:** `<img src="/favicon.svg">` dentro
do app, que dependeria de arquivo servido de `public/`. O custo de ter duas cópias é coberto por
`lib/favicon.test.ts`: lê o `favicon.svg` e exige que o `BrandMark` tenha o mesmo desenho, elemento
por elemento e nos dois sentidos (cores e ordem do gradiente, `rx`, traços e espessura), e confere
o formato dos três arquivos (IHDR do PNG, cabeçalho e 3 imagens do `.ico`, `viewBox` do SVG, sem
metadado de proveniência). O `.ico` é declarado com `sizes="32x32"`, não `"any"`: com `"any"` o
Chrome e o Edge o preferem ao SVG. **Não é PWA:** sem manifest e sem service worker, que continuam
fora pela M-8. **Sem impacto no contrato com o backend.**

### Fatias

Um commit verde por fatia, na `main`, conferido num checkout limpo. Em cada uma: `tsc --noEmit`,
eslint e `npm test` rodam no container; **`vite build` não roda** (o `node_modules` é win32).

| # | Conteúdo |
|---|---|
| 0 | Esta seção, a doc desatualizada (stack, árvore de diretórios), "Ver as telas localmente" e `.claude/worktrees/` no `.gitignore` |
| 1a | `viewport-fit=cover`, `interactive-widget=resizes-content`, `lang="pt-BR"`, `dvh` no lugar de `100vh`, posição do toast escolhida para não colidir com as barras e o botão flutuante; o teste de contrato entra aqui |
| 1b | Componente de layout único (`AppShell`, M-9) no lugar das 5 cópias de `<div flex min-h-dvh><Sidebar/><main …>`, **sem mudança visual** |
| 1c | `min-w-0` no `<main>` do `AppShell` (primeiro item, M-9), barra inferior, barra superior com conta e logout, Sidebar de `md` para `lg` |
| 1d | Gráficos de meses com rolagem interna (`MonthScroller`, M-11): Fluxo Mensal e Comparativo, cabeçalhos com `flex-wrap gap-x-4`, regra P7 no contrato |
| 2 | Transações (M-12), em dois commits: **2a**, formulário de transação responsivo (M-3), que o Dashboard também usa, e margem lateral na exclusão; **2b**, cartões, ações visíveis com 44 px, busca com 16 px, botão flutuante |
| 3 | Dashboard (M-13), em dois commits: **3a**, cartões de métrica em coluna única abaixo de `sm`, recentes com truncamento, "Ver todas" com 44 px, botão flutuante (o componente da 2b); **3b**, `PageHeader` com `actionClassName`, o Dashboard adotando o `PageHeader` e o `<div>` vazio da ação no celular (M-12) |
| 4 | Categorias e Parcelamentos (M-14): ações visíveis, card de parcelamento empilhado, os dois formulários responsivos — o de parcelamento saiu junto da issue #4 |
| 4c | Nome longo sem quebra e exclusão de categoria (M-16): `min-w-0`/`wrap-anywhere` onde o nome é conteúdo, "Excluir categoria" no padrão dos outros diálogos, botões do cabeçalho de Categorias e Parcelamentos com 44 px |
| 5 | Relatórios: totais (M-14; o Comparativo saiu para a 1d, M-11) |

---


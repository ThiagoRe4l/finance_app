## 🧭 Itens futuros — **não decididos**

**Sem prazo. Nenhum é bug: a suíte está verde e o comportamento atual está correto.** Cada
um se resolve quando aparecer motivo concreto para investir, e passa pelo processo normal —
decisão registrada, teste vermelho, implementação.

| Item | Onde está registrado |
|---|---|
| Bloco "Fixas vs Variáveis" do Dashboard | aqui, item 0 |
| Mecanismo contra teste dependente de data | aqui, item 0.1 |
| Vitest para teste de componente | "Testes do frontend: runner nativo do Node" |
| SSR sem benefício → virar SPA estático | "🚢 Deploy → D-Deploy-1", e item 0.2 abaixo |
| Playwright medindo overflow em 360 px | "📱 Mobile-first → M-7"; defeito real em "Pendências da validação da fatia 1c" |
| ~~PWA (manifest, instalável)~~ — decidido em 22/12/2026 | `docs/pwa-notificacoes.md` |
| ✅ Resolvido em 12/11/2026 (M-15): Ações da tabela de Transações só no hover: invisíveis em tablet na horizontal sem mouse; avaliar `hover: hover` | "📱 Mobile-first → M-12" (decisões da 2b) |
| ✅ Resolvido em 12/11/2026 (M-15): Dashboard de 1024 a 1535 px: cartões de métrica com ~100 a ~164 px úteis, o pior caso estoura (numa linha só, com o `whitespace-nowrap` da 3a); candidato `lg:grid-cols-2 2xl:grid-cols-4`; medir antes de decidir. **Desde a M-14 (11/11/2026) vale também para os totais de Parcelamentos e Relatórios** (`lg:grid-cols-3`, de 1024 a ~1150 px) | "📱 Mobile-first → M-13" e "M-14" |
| ✅ Corrigido em 11/11/2026: cor do valor nos cartões de métrica com percentual `null` caía em verde | aqui, "Cor do valor nos cartões de métrica" |
| ✅ Resolvido em 12/11/2026: extraídos para `lib/jsx-source.ts` (com teste próprio); `elements` ignora genérico TS e a prop do `<PageHeader>` é lida só no nível da tag (`propValue`). Era: Auxiliares de leitura de JSX copiados em 5 arquivos de teste; extrair para `lib/jsx-source.ts`; heurística frágil com genéricos TS e apóstrofos; o bloco que confere o botão dentro do `<PageHeader>` está copiado em `dashboard-mobile.test.ts` e `transactions-list-mobile.test.ts`, e o `header.includes` procura na tag inteira, inclusive dentro da prop `action` (code-review da 3a, 27/10/2026, e da 3b, 09/11/2026; fora da reforma) | — |
| ✅ Corrigido em 11/11/2026: `refetch` que falha trocava o Dashboard já carregado pelo banner de erro | aqui, "Banner de erro sobre o Dashboard já carregado" |
| Revisão de 12/11/2026, não corrigido: "comprometido/mês" usa a parcela regular, 1 centavo abaixo da 1ª parcela quando o total não divide exato; valor sem teto pode estourar `Numeric(12,2)` (500 no Postgres); a sugestão de categoria da importação lê o histórico inteiro | `docs/design-patterns.md` (P-4) e `docs/importacao-fatura.md` |
| Constantes compartilhadas para as classes do AlertDialog de exclusão (3 cópias) e para o limite de largura do `SelectContent` (2 cópias) | aqui, "Constantes compartilhadas de diálogo e seletor" |
| Tabela de Transações a 1024 px: valor de seis dígitos quebra depois do sinal (célula de 90 px) | aqui, "Valor da tabela de Transações a 1024 px" |
| Fragilidades do `favicon.test.ts` e as duas cópias do desenho da marca | aqui, "Testes do favicon e da marca" |

### 0. "Fixas vs Variáveis" no Dashboard — removido, não implementado

**Decidido em 10/08/2026.** O bloco existia em `index.tsx` com valores inventados
(`R$ 2.205,90 / 71%` vs `R$ 914,60 / 29%`) e **nenhum dado correspondente na API**.
`DashboardSummary` não devolve a divisão fixa/variável das despesas.

Removido na integração do Dashboard. Calcular no front a partir de `recent_transactions`
seria errado — são 7 itens, não o mês.

Se voltar, é **fatia de backend**: dois `func.sum` sobre `Transaction.amount` filtrando por
`is_fixed`, dois campos novos em `DashboardSummary`, com decisão registrada e teste antes.
Não é urgente e não tem consumidor pedindo.

### 0.2. O SSR do frontend não paga o que custa

> ✅ **Decidido em 12/11/2026 (item M): o frontend vira SPA estático.** Decisão D-Vercel-7 em
> `docs/deploy-vercel-neon.md`. O registro original fica abaixo.

**Levantado em 23/08/2026**, ao mapear o deploy. Registrado como débito na D-Deploy-1.

O app é TanStack Start com SSR via Nitro, mas **não há um `loader:` nem um
`createServerFn` em nenhuma rota** — todo dado é buscado client-side por `useQuery`. O
servidor renderiza casca HTML e o browser refaz tudo. Em troca disso o projeto carrega: um
runtime Node em produção onde bastaria um servidor de arquivos, um build por Nitro com
preset que precisa ser fixado à mão, e uma classe inteira de erro (SSR/hidratação) que um
SPA não tem.

Virar SPA estático simplificaria build, deploy e custo. Não foi feito junto do deploy de
propósito: **mudar o modo de renderização de um app que funciona não é trabalho de fatia de
deploy**, e o ganho é operacional, não de produto.

Sem prazo e **sem gatilho definido** — ao contrário do backup e do Alembic, que têm um. Se
for feito, é fatia própria, com o cuidado de que hoje não existe teste de componente para
pegar regressão de renderização (ver o item do Vitest acima).

### 0.1. Não há mecanismo contra teste que depende do mês em que roda

> ✅ **Decidido e implementado em 12/11/2026 (item L, opção "a" escolhida pelo usuário).**
> Dependência só de desenvolvimento: **`time-machine` 3.6.0** (publicada em 25/10/2026),
> que troca o relógio do Python (`date.today()`, `datetime.now()`, `time.time()`) nos testes.
> * **`pytest --today=AAAA-MM-DD`** roda a suíte inteira como se hoje fosse aquela data
>   (`conftest.py`). O CI roda a suíte também em **31/12/2026, 01/01/2027 e 29/02/2028**:
>   uma data literal que dependa do mês fica vermelha no PR, e não semanas depois.
> * **`tests/test_calendar_edges.py`** fixa as viradas que o código tem: mês corrente e
>   janela de 6 meses do dashboard e dos relatórios atravessando o ano, a parcela atual pelo
>   calendário (S-3), o saldo até hoje (S-1) na meia-noite e o ano das linhas da fatura.
> * *Descartada* a opção "b" (fixture que recusa data literal): heurística sobre o código do
>   próprio teste, e não pegaria a virada de ano no código da aplicação.
> * **Limite:** o relógio do **banco** não é trocado. Nenhuma consulta usa `now()` do SQL
>   hoje (verificado por busca); se uma passar a usar, a data viajada não chega lá.
>
> O registro original fica abaixo.

**Levantado em 10/08/2026**, ao introduzir o recorte mensal das agregações.

Data literal num teste que assere `spent`/`txs_count`/`total_expenses` passa no mês em que
foi escrita e fica vermelha na virada, sem ninguém tocar em código. A suíte tinha exatamente
isso (`conftest.create_transaction` com `date="2026-08-07"` fixo, 15 usos em 7 arquivos) e
foi corrigida — mas **a proteção hoje é convenção, não mecanismo**: nada impede o próximo
teste de reintroduzir o problema, e ele passaria por semanas antes de quebrar sozinho.

Duas saídas possíveis, nenhuma decidida:

* **Relógio controlável** (`freezegun`, `time-machine`) e um teste que rode as agregações com
  a data adiantada. Dependência nova.
* **Fixture `autouse`** que rejeite data literal em teste que assere agregação. Sem
  dependência, mas é heurística sobre o código do próprio teste.

> Tentei construir a verificação com um plugin de relógio falso durante a implementação da
> fatia e não fechou — a instrumentação ficou mais frágil que o que ela verificava. A
> auditoria foi feita estaticamente (cruzando "arquivo tem data literal" com "função assere
> campo filtrado por mês"), que funciona uma vez mas não protege o futuro.

---

## 🧭 Candidatos ao dia 5 — **não decididos**

**Isto não é decisão registrada.** São duas observações levantadas ao revisar a lógica de
saldo do dia 4.1 (07/08/2026), deixadas explicitamente em aberto porque são **mudança de
arquitetura, não fix pontual**. Nenhuma das duas é bug: a suíte está verde e o
comportamento atual está correto. Ambas tratam de *exposição a risco futuro*.

Quem for implementar qualquer uma precisa passar pelo processo normal — decisão registrada
primeiro, depois teste vermelho, depois código.

### 1. ✅ `current_balance` armazenado vs. saldo derivado do ledger — **resolvido em 22/08/2026**

> Implementado. O registro abaixo fica como histórico da observação; o contrato em vigor
> está em "🧩 Design Patterns → Saldo é derivado do ledger, não armazenado".

**Observação.** `Account.current_balance` é campo mutável gravado no banco, e cada caminho
de escrita precisa lembrar de ajustá-lo. Até o dia 4.1 havia **um** (`create_transaction`);
agora há **três** (`POST`, `PATCH`, `DELETE` de transação). A superfície de erro triplicou
num único dia.

Os três estão cobertos, mas a proteção é por teste, não por construção: o quarto caminho que
alguém adicionar — um endpoint de importação, um script de seed, uma transferência entre
contas — não herda nada e pode gravar transação sem mexer no saldo. O sintoma é silencioso e
só aparece quando os números já não reconciliam.

**Alternativa a avaliar.** Saldo derivado: `initial_balance + SUM(ENTRADA) − SUM(SAÍDA)`
sobre as transações da conta, calculado na leitura. Torna o drift **estruturalmente
impossível** — não há o que esquecer de atualizar. Custo: uma agregação por leitura de conta
(hoje é um `SELECT` de coluna), e `AccountResponse.current_balance` deixa de vir do ORM
direto, virando exceção legítima do padrão "serialização direta" (mesma natureza do
`spent`/`txs_count` de `categories.py`).

**O que decidir:** vale trocar três pontos de escrita disciplinados por um custo de leitura
recorrente, num app de finanças pessoais onde o volume de transações é baixo.

### 2. ✅ `Float` → `Numeric`/`Decimal` — **resolvido em 08/08/2026**

> Implementado. O registro abaixo fica como histórico da decisão; o contrato em vigor está
> em "🧩 Design Patterns → Dinheiro é `Decimal`".

**Observação.** Todo valor monetário do projeto é `Float` (`models.py`: `amount`,
`current_balance`, `initial_balance`, `budget`, `total_amount`, `installment_amount`, mais
`Investment.current_balance` e `InvestmentHistory.balance` — 8 colunas ao todo) — ou seja,
ponto flutuante binário, que não representa exatamente frações decimais como `0.1`.

Isso é anterior ao dia 4.1, mas o `PATCH` aumentou a exposição: cada edição faz **duas**
operações sobre o saldo (estorno + reaplicação) onde antes havia uma. Erro de arredondamento
não some — acumula na coluna.

⚠️ **Os testes não pegariam isso.** Toda asserção de saldo usa `pytest.approx`, que tolera
justamente a diferença que um erro de centavo produziria. Não é falha da suíte — comparar
`Float` com `==` seria frágil pelo motivo oposto —, mas significa que **a suíte verde não é
evidência de exatidão monetária**.

**Decidido em 08/08/2026: `Numeric(12, 2)` + `Decimal` no Pydantic, nas 8 colunas.**

⚠️ **Correção de uma imprecisão registrada aqui antes.** A versão anterior desta seção dizia
que `Decimal` "eliminaria o risco de erro de centavo acumulado". **Não elimina, no SQLite.**
Apurado à mão em 08/08/2026 (SQLAlchemy 2.0.51 / SQLite 3.40.1): o SQLite não tem tipo decimal
nativo, `NUMERIC` é só afinidade, e o valor é gravado como `REAL` — `typeof()` devolve
`real`. O que o SQLAlchemy faz é **converter float→Decimal na leitura, quantizando na escala
declarada**.

Ou seja, o que se ganha é **arredondamento na leitura absorvendo o epsilon**, não
armazenamento exato. Na prática resolve o problema observável — `0.30000000000000004` nunca
chega ao JSON nem a uma comparação — porque o erro de ponto flutuante é menor que meio
centavo e some no arredondamento para 2 casas. Exatidão real de armazenamento só viria com
**centavos como `Integer`** (apurado do mesmo modo: `typeof=integer`, `SUM` exato), descartado por
contaminar o tipo de todo campo monetário na API e forçar conversão em toda fronteira.

**Impacto no contrato:** o Pydantic v2 serializa `Decimal` como **string** JSON —
`{"amount": "342.50"}`, não `342.5`. Não é configuração, é o default. Restrição registrada
para a integração do front: **toda resposta monetária vem como string e precisa ser parseada
antes de formatar ou somar**. `formatBRL`/`Intl.NumberFormat` e as reduções dos mocks
(`items.reduce((s, i) => s + i.installment, 0)`) não funcionam direto sobre string.

Percentuais e médias (`balance_change_pct`, `expenses_change_pct`,
`savings_pct_of_revenue`, `average_savings`) **continuam `float`** — são razões, não
dinheiro; divisão em `Decimal` gera dízima de 28 dígitos e obrigaria a arredondar
arbitrariamente.

Custo: migração de coluna — e **não há Alembic no projeto**, então isso esbarra na mesma
restrição do checklist (`create_all()` não faz `ALTER TABLE`). Enquanto o banco só tiver
dados de seed, o recreate resolve; depois do primeiro dado real, passaria a exigir
migrations. **Foi o que tornou este item sensível a prazo** e o motivo de ser feito agora.

---

## 🧭 Overflow horizontal em 1280 px — **verificado em 08/10/2026: sem overflow; os prints só estavam cortados**

Levantado nos prints de DevTools em 1280×1024 (`.claude/prints/`, 08/10/2026): nas 5 telas o
conteúdo parecia encostar ou passar da borda direita — o botão "Nova transação"/"Nova
categoria"/"Novo parcelamento", a última coluna de cartões e a legenda "Saídas".

**Conferido pelo usuário no navegador:** `scrollWidth - clientWidth` deu `0` no Dashboard e em
Transações. Não há overflow; o corte era do print. Nada a fazer.

## 🧭 Contrato mobile-first — pontos de revisão adiados (registrado em 09/10/2026)

**Não decidido, sem prazo.** Sobras das revisões dos commits `dc35ba2` e `8e3adbd` em
`frontend/src/lib/mobile-contract.ts` e `mobile-contract.test.ts`. Nenhum deixa violação
passar; ficam registrados em vez de corrigidos.

* **`withHits` depende do texto da mensagem.** Ele relê a frase de `comparePending`
  (`l.split(":")[0]`) para achar a chave `"<regra> <arquivo>"`. Reformular a mensagem faz as
  linhas das violações sumirem do erro em silêncio (a falha continua, só perde o detalhe).
  Saída provável: `comparePending` devolver `{rule, file, n, limit}` e formatar só na asserção.
* **P2 em `cn(...)` com quebra de linha conta 2.** A mesma violação é vista pela tag de
  abertura e pela string, em linhas diferentes. Nada escapa, mas corrigir uma baixa a lista em
  2. A violação real de hoje (`transacoes.tsx`) é de uma linha só e conta 1.
* **Rótulo ✅ em `comparePending: contagem igual à lista não acusa nada`.** O ✅ marca teste que
  já passava contra o código antigo; este testa uma função que nasceu no mesmo commit.
* **Miudezas:** linha ` *` vazia no fim do JSDoc de `comparePending`; `m.index ?? 0` repetido em
  `findViolations`.

**Sobras da revisão do commit `01c0214`** (registradas em 10/10/2026). Também nenhuma deixa
violação real passar hoje:

* **`node:fs` em `src/lib/`.** `mobile-contract.ts` importa `readdirSync`, e `lib/` é descrito
  como "funções puras". Só os testes o importam; um componente que importasse `findViolations`
  quebraria o bundle. Saída provável: varredura (`scanFiles`/`scanDirs`) num módulo só de teste.
* **Duas razões de mudança no mesmo arquivo:** o detector muda com o Tailwind, a varredura com
  a árvore de pastas. Mesma saída do item acima.
* **A guarda de diretórios perdeu independência.** `scanFiles` e `scanDirs` usam o mesmo
  `isExcluded`: uma exclusão errada encolhe as duas listas juntas, e só o piso de 7 pastas
  acusa. Pasta que seja link simbólico é pulada pelas duas sem aviso (já era assim antes).
* **Laço sobre `EXCLUDED_DIRS` é tautológico:** confere a implementação contra a própria
  constante. O teste da árvore temporária atenua, porque escreve `components/ui` por extenso.
* **A árvore temporária dos testes não é apagada:** sobra uma pasta no diretório temporário a
  cada execução. Saída: `after(() => rmSync(..., { recursive: true }))`.
* **`repeat(auto-fill,…)` junto de 5 trilhas fixas passa no P1**, porque qualquer
  `auto-fill`/`auto-fit` torna a grade adaptável. Não aparece em nenhuma tela.
* **P2 assimétrico no `!`:** aceita `!` no lado que revela, não no `opacity-0`
  (`!opacity-0 group-hover:opacity-100` passa).
* **`variants()` divide por `:` sem respeitar colchetes.** Não muda resultado hoje; fica frágil
  para variante arbitrária com `:` dentro.

## 🧭 Relatórios com overflow horizontal a 360 px que o P6 não pegou (registrado em 10/10/2026)

**Não decidido; investigar na fatia 5.** No emulador Android (360×800), visto pelo usuário, o
Relatórios tem overflow horizontal: os cards e o Comparativo passam da largura da página. O
contrato não acusou porque o P6 só vê **classe de largura fixa** (`w-[Npx]`, `w-80`, `w-96`);
overflow por conteúdo (texto que não quebra, `flex` sem `min-w-0`, soma de gaps e paddings)
não é string de classe. A causa não foi investigada. É o caso que o item futuro do Playwright
(`docs/mobile-first.md` → M-7) mediria.

⚠️ **Atualizado em 13/10/2026: causa medida.** As colunas do Comparativo (`sw` 453 contra `cw`
440), que também empurravam a barra inferior para fora da tela. Decisão e correção em
`docs/mobile-first.md` → M-11 (fatia 1d). Os cards de totais não apareceram na medição.

## 🧭 Pendências da validação da fatia 1c (registradas em 13/10/2026)

**Não decidido; cada item tem a fatia indicada.** Saíram da análise da M-11
(`docs/mobile-first.md`) e ficaram fora da 1d de propósito.

* **Linhas nome × valor sem `gap` nem `min-w-0`** — fatias 3 e 5. `CategoryBars.tsx` (nome da
  categoria × valor), "Maiores categorias" em `routes/relatorios.tsx` e
  `components/dashboard/Transactions.tsx` (Transações Recentes) usam `flex justify-between` sem
  `gap`. Nome com espaço quebra linha; nome de **palavra única** longa (mais de ~160 px a 360)
  empurra o valor para fora do card. Por leitura, não medido: conferir com uma categoria chamada,
  por exemplo, "Supermercadoatacadista".
* **Texto alternativo por mês nos gráficos** (`sr-only`, por exemplo "Out: entradas R$ X, saídas
  R$ Y", com `formatBRL` sobre as strings da API, sem aritmética). Hoje as barras não dizem nada ao
  leitor de tela. Ficou fora da 1d para não misturar com a rolagem.
* **Affordance de rolagem horizontal no toque** (ex.: gradiente na borda esquerda) — avaliar
  depois de o usuário ver num aparelho real. A 1d deixa a barra de rolagem visível como aviso de
  que há meses à esquerda, mas no Android ela some sozinha depois de um instante: no toque o
  aviso é mais fraco que no desktop. Fora do escopo da 1d e sem teste possível no container.
* **Rotação de tela não volta a rolagem ao mês mais recente.** Ao girar o aparelho de horizontal
  (≥ 768 px, nada rola) para vertical, o gráfico fica nos meses antigos: o `useLayoutEffect` do
  `MonthScroller` só roda quando `count` muda (M-11). Corrigir pede observar a largura
  (`ResizeObserver`), que é estado novo — fica para depois.
* **Promover o Playwright do M-7.** O defeito da M-11 passou pelas duas camadas automáticas:
  `layout-bars.test.ts` assere as classes das barras, que estavam certas, e o contrato P1–P6 só
  vê string de classe. A causa estava em outro arquivo e no layout calculado. Só uma medição no
  browser (`scrollWidth <= clientWidth` e a borda de baixo da barra dentro do `visualViewport`)
  pegaria — a mesma do procedimento manual da M-11. Continua sem orçamento; o argumento passou a
  ter um defeito real, não uma hipótese.

## 🧭 Cor do valor nos cartões de métrica — ✅ corrigido em 11/11/2026 (registrado em 26/10/2026)

> **Corrigido em 11/11/2026, com a proposta abaixo.** `toneFromDelta(pct, polarity)` em
> `lib/dashboard.ts`: `null`, `undefined` e não finito dão `"neutral"`; zero continua
> `"positive"`, como antes. A ligação no JSX tem teste sobre arquivo
> (`lib/dashboard-state.test.ts`). Teste vermelho antes da implementação; a aprovação foi
> **delegada pelo usuário** nesta data ("siga implementando todas as fases").

**Defeito conhecido; fora da fatia 3 por decisão (M-13).** O `MetricCard` pinta o valor pelo
`tone`, e o `tone` julga a **variação percentual**, não o sinal do valor (`routes/index.tsx`):
Saldo e Economia ficam vermelhos só com o percentual `< 0`, Despesas só com `> 0` (inversão de
propósito: gasto subindo é ruim), e Receitas é `neutral` fixo. O defeito é o `?? 0`: percentual
`null` vira 0, e 0 dá `"positive"` — verde —, enquanto `formatDelta(null)` some com o rodapé. O
verde aparece sem seta nem número que o justifique.

Quando o backend manda `null` (`routers/dashboard.py`): `expenses_change_pct` sem saída no mês
anterior; `balance_change_pct` com saldo zero no fim do mês anterior. O caso visto pelo Thiago
(26/10/2026) — Receitas 0, Despesas 4.500, Saldo −4.500 — dá saldo anterior 0, então os dois
percentuais são `null` e Saldo e Despesas saem verdes (por leitura, não conferido com os dados
dele).

**Proposta:** extrair a escolha do tom para uma função pura em `lib/dashboard.ts`, testável pelo
runner atual, com `null` → `"neutral"`, e ligar o JSX a ela. A ligação em si continua sem teste
(ver "Testes do frontend: runner nativo do Node").

## 🧭 Banner de erro sobre o Dashboard já carregado — ✅ corrigido em 11/11/2026 (registrado em 09/11/2026)

> **Corrigido em 11/11/2026.** Decidido: dado em memória vence o erro. `dashboardView` (função
> pura em `lib/dashboard.ts`) dá `"stale-summary"` quando há `data` e `isError`, e a rota mostra
> o resumo com um aviso em cima ("Não foi possível atualizar — exibindo os últimos dados") e o
> "Tentar novamente". **Descartado:** só esconder o banner quando há dado — o usuário não
> saberia que os números estão velhos. Teste vermelho antes; aprovação delegada pelo usuário.

**Defeito anterior à fatia 3, não corrigido.** `routes/index.tsx` testa `isError` antes de `data`.
Apontado pelo code-review da 3b; texto copiado da saída do review:

> `isError` is checked before cached data, so a failed background refetch replaces an already loaded Dashboard with the error banner. The summary has loaded, then the user saves a transaction or returns to the route and the refetch fails twice (`retry: 1`), for example on a mobile network drop. TanStack keeps `data` but sets `isError`, so all cards and charts disappear behind the banner even though valid data is in memory. Render the banner only when `data` is undefined, or show it alongside the stale `Summary`.

## 🧭 Cabeçalho do Dashboard: `Header` local × `PageHeader` (registrado em 11/10/2026; decidido em 09/11/2026)

**Decidido: a unificação acontece na fatia 3b (M-13).** O Dashboard troca o `Header` local pelo
`PageHeader`, e só mudam o `max-w-xl` da descrição e o contêiner condicional da ação. O registro
original fica abaixo.

`routes/index.tsx` tem uma função `Header` local; as outras
4 telas usam `components/dashboard/PageHeader.tsx`. As classes do `<header>`, do eyebrow, do `h1`
e do invólucro da ação são as mesmas. A diferença visual é uma: o parágrafo de descrição do
`PageHeader` tem `max-w-xl`, o do `Header` local não — no desktop a descrição do Dashboard pode
ficar mais larga. Fora disso, o `Header` local sempre renderiza o eyebrow e o invólucro da ação
(o `PageHeader` só com a prop). Ficou fora da 1b porque unificar mudaria o desktop (M-9).

## 🧭 Fatia 1b — pontos de revisão adiados (registrado em 11/10/2026)

**Não decidido, sem prazo.** Sobras da revisão do commit `ba91e0a` (`AppShell`). Nenhum deixa
mudança de layout passar hoje.

* **`classOf` e o teste (c) de `app-shell.test.ts` são frágeis.** `classOf` pega a **primeira**
  `<div` do arquivo e o (c) localiza as tags por `indexOf`/`lastIndexOf` no texto. Funciona com o
  componente de 16 linhas; uma `<div>` nova antes do wrapper faz o teste quebrar ou comparar a tag
  errada.
* **O teste (b) compara as classes ordenadas.** Uma troca de ordem passaria — não muda a
  renderização, mas o teste não prova "token por token na mesma ordem". Hoje a ordem bate com o
  código de antes da extração.
* **O parágrafo do `min-w-0` mora na M-9** (`docs/mobile-first.md`), mas é decisão da 1c e mapeia
  causas das fatias 3–5. Numa seção própria seria mais fácil de achar.

## 🧭 Pendência de documentação — referências ao CLAUDE.md (registrada em 08/10/2026)

**Não decidido, sem prazo.** Na reorganização de 08/10/2026 as seções foram movidas para
`docs/` sem reescrita. Duas classes de referência ficaram apontando para o lugar antigo; o
índice do `CLAUDE.md` resolve as duas por título, e nada aqui foi reescrito.

1. **Comentários no código que citam o CLAUDE.md** — 81 ocorrências em `backend/`,
   `frontend/` e `.github/` (`grep -rn "CLAUDE.md" backend frontend .github`). Nenhuma é lida
   por código ou teste; são só ponteiros de leitura.
2. **Referências internas entre seções que agora moram em arquivos diferentes.** Linhas do
   `CLAUDE.md` em `3abd382`:
   * do tipo "acima/abaixo": **L1833** (Railway → "🚢 Deploy — Vercel + Neon" *logo abaixo*;
     já estava errada antes, a seção ficava acima).
   * por nome de seção: L67, L84, L193, L309, L348, L363, L484, L516, L533, L538, L574,
     L695, L808, L1086, L1409, L1465, L1585, L1587 (×2), L1588, L1875, L1884, L2066, L2220,
     L2484, L2485, L2486, L2487, L2558, L2583, L2647, L2648, L2659, L2735, L2785, L2803,
     L3045, L3228.
   * ⚠️ L2647–L2659 ("📐 Processo → Onde escrever") mandam registrar decisão "neste arquivo",
     em "🧩 Design Patterns" e "🔌 Status da Integração" — que agora são arquivos em `docs/`.

### 📊 Módulos analíticos da proposta de design (13/11/2026)

A proposta (canvas "Fisco — Proposta de design") traz quatro blocos sem dado hoje. Nenhum entrou
na fatia de tema (`docs/tema.md`): cada um precisa de decisão de backend antes da tela.

* **Projeção de sobra do mês** (entrada − saída − a vencer): soma de dinheiro; tem que vir
  pronta do backend (`Decimal`), o front não soma.
* **Saúde financeira:** taxa de poupança, reserva de emergência (em meses de gasto fixo) e renda
  comprometida (parcelas + assinaturas ÷ renda). Define-se antes o que é "renda" e "gasto fixo".
* **Metas:** modelo novo (valor alvo, prazo, aportes). Não existe hoje.
* **Próximas cobranças:** lista de assinaturas e parcelas dos próximos dias; os dados existem
  (assinaturas e parcelamentos), falta o endpoint que os junta por data.

## 🧭 Constantes compartilhadas de diálogo e seletor (registrado em 13/11/2026)

**Não decidido; fora da 4c (M-16, review).** Constantes compartilhadas para as classes do
`AlertDialog` de exclusão (3 cópias: categoria, transação e parcelamento) e para o limite de
largura do `SelectContent` (2 cópias: `CategorySelect` e a lista de parcelamentos do formulário de
transação), no padrão do `SHEET_DIALOG_CLASS` (`components/shared/sheet-dialog.ts`). **Motivo:** o
próximo ajuste de margem, altura ou breakpoint teria que ser feito em cada cópia, e elas divergem.

## 🧭 Valor da tabela de Transações a 1024 px (registrado em 17/11/2026)

**Não decidido; anterior à 4c, achado no review final dela (M-16).** Medido no Playwright: a
1024 px a célula de valor (`col-span-2`) tem 90 px, e "-R$ 100.000,00" e "-R$ 1.230,00" quebram
em duas linhas, com o sinal separado do número — o que a M-13 proíbe. A 1280 px a célula tem
133 px e cabe. Só `whitespace-nowrap` faria o valor invadir a coluna de ações; a correção pede
redistribuir as colunas (`grid-cols-12`) a partir de `lg`, e isso muda o desktop.

## 🧭 Total do dia nos grupos de Transações (registrado em 18/11/2026)

**Não decidido; fora do Caderno (`docs/tema.md`, fatia C3).** O canvas do Caderno mostra, no
cabeçalho de cada dia, o total líquido do dia ("−R$ 364,40"). É soma de dinheiro, que o front não
faz (`docs/design-patterns.md`, "Dinheiro é `Decimal`"): só entra com o total vindo da API, por
dia e por dono — endpoint ou campo novo, com decisão de backend própria. Até lá, o grupo mostra só
a data.

## 🧭 Testes do favicon e da marca (registrado em 18/11/2026)

**Não decidido; achados do último code-review do favicon (M-17), sem novo ciclo por decisão do
usuário.** Nenhum é defeito do código ou dos ícones; são limites de `lib/favicon.test.ts`:
a comparação do desenho não lê o `viewBox` do `BrandMark` nem atributos `url(…)`/`{…}` além do
`fill` do quadrado; a busca de `c2pa`/`caBX` é por bytes e pode dar falso vermelho num PNG
regerado (o certo é percorrer os chunks); o `headLinks` não pega `<link>` de ícone duplicado e
corta o bloco no primeiro `],`; os testes da árvore do `CLAUDE.md` e da seção M-17 prendem o
`npm test` a texto de documentação. **Alternativa de fundo:** gerar uma cópia do desenho a partir
da outra (por exemplo, `favicon.svg?raw` no `BrandMark`), o que tiraria a duplicação em vez de
vigiá-la.

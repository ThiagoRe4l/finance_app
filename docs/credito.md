## 💳 Débito ou crédito na transação

**Decidido em 22/12/2026, antes da implementação**, com o plano aprovado pelo usuário. Problema: a
compra no cartão sai da conta só no vencimento da fatura, mas o app a contava no dia da compra.

### CR-1: `date` é o dia em que o dinheiro sai; `purchase_date` guarda o dia da compra

`transactions` ganha **`purchase_date`** (date, nula). Nula = débito, como tudo o que já existe.
Preenchida = crédito, e `date` é o vencimento da fatura. As parcelas geradas já tinham `date` no
vencimento (P-2), então a regra fica uma só.
* Saldo, Dashboard, Relatórios, orçamento de categoria e `?period=` continuam somando por `date`:
  **nenhuma agregação muda**.
* *Descartado:* manter `date` como o dia da compra e criar a coluna do vencimento. Toda consulta por
  data teria que escolher entre as duas, e uma esquecida faria duas telas divergirem.
* *Descartado:* coluna `payment_method`. Seria derivável de `purchase_date` e poderia contradizê-la.
* **Custo aceito pelo usuário:** compra de dezembro consome o orçamento de janeiro.

### CR-2: contrato da API

* `POST /transactions` aceita `purchase_date` opcional, em saída e em entrada (estorno na fatura).
  Compra depois do vencimento, ou fora de 1900–2200 → **422**. No mesmo dia vale.
* `PATCH` aceita `purchase_date`; `null` volta para débito. A regra das datas vale sobre o estado
  **mesclado** e dá **400** (B8). Voltar para débito **não** mexe em `date`: quem chama manda as
  duas, senão o gasto continuaria no vencimento.
* **Parcela gerada e cobrança de assinatura → 409** ao receber `purchase_date`: a data delas é do
  cronograma. Despesa compartilhada já é 409 (D-Shared-6).
* `TransactionResponse` ganha `purchase_date`.
* **Ordem da lista** (e dos recentes do Dashboard): `date` desc; no mesmo dia, o dia da compra
  desc; depois `id` desc. Sem isso, a fatura inteira sairia na ordem em que foi lançada.

### CR-3: vencimento sugerido vem do backend

`GET /transactions/credit-due-date?purchase_date=` (padrão: hoje) → `{"due_date"}`: o mês seguinte ao
da compra, no dia da fatura do **último crédito cadastrado** pelo dono; sem nenhum, no mesmo dia da
compra. Dia que não existe no mês vira o último dele (`add_months`). É sugestão: compra depois do
fechamento cai um mês adiante, e o usuário troca. *Descartado por ora:* cadastro de cartão com dia de
fechamento.

### Migration e publicação

Uma revisão depois de `a8d3f5c1b9e7`: só a coluna nula, sem tocar linha. 🔴 **Aplicar no Neon antes de
publicar** (`docs/runbook-migracao-producao.md`): o código novo lê a coluna em toda consulta de
transação. O código atual ignora a coluna, então aplicar antes é seguro.

### Etapas

1. **Banco e API** (esta). 2. **Formulário e lista** (Débito | Crédito; "Compra 22/12 · fatura
10/01"). 3. **Importação:** compra comum entra como crédito, e reimportar a mesma fatura oferece
"Passar para crédito" nas que já estão como débito. Decisão de contrato própria antes da etapa.

✅ **Etapa 1 implementada em 22/12/2026**, com os 19 testes aprovados antes: migration
`c4e8b2d7f135`, `newest_first()` em `routers/transactions.py` (a ordem da lista e dos recentes, uma
fonte só) e a rota da CR-3.
✅ **Migration aplicada em produção em 22/12/2026**, autorizada pelo usuário: branch
`backup-pre-credito-2026-12-22`, ensaio em outro branch, e o SQL do `alembic upgrade --sql` numa
transação só. 133 transações antes e depois, conteúdo idêntico. Sem `pg_dump` (só coluna nula).
Até a etapa 3, a deduplicação da importação compara por `date` e não reconhece uma compra que já
virou crédito; por isso as três etapas são publicadas juntas.

### CR-4: etapa 2 — formulário e lista (decidido em 22/12/2026, antes da implementação)

* **Alternador "Débito | Crédito"** logo antes da data, só em **Saída**, abrindo em Débito. Entrada
  no crédito (estorno) continua possível pela API e, se já for crédito, a edição mostra o alternador.
  Some na parcela gerada, na cobrança de assinatura, na parte de despesa compartilhada, ao criar parcelamento e ao vincular a um: a data é a do vencimento da
  parcela. *Descartado:* pôr em "Mais opções" — é escolha de toda compra no cartão.
* **Débito:** um campo, "Data". **Crédito:** "Data da compra" e "Vencimento da fatura", este
  preenchido pela CR-3 e editável. Ir para crédito leva a data para a compra; voltar para débito
  devolve a data da compra a `date` (a API não faz isso sozinha).
* A sugestão acompanha a data da compra **até o usuário escolher o vencimento**; daí em diante não o
  sobrescreve. Crédito já salvo conta como escolhido. Sem sugestão (rede fora), o campo fica vazio e
  salvar pede a data: nunca se inventa um vencimento.
* **Payload:** `purchase_date` só vai no crédito; na edição, voltar para débito manda `null`. Débito
  que continua débito não manda a chave (a despesa compartilhada só aceita `category_id`).
* **Toast:** "Saída de R$ 50,00 salva na fatura de 10/01.", porque a compra não aparece no mês aberto.
* **Lista e recentes do Dashboard:** a linha do crédito ganha "Compra 22/12 · fatura 10/01"; o grupo
  do dia continua o do vencimento. `sortNewestFirst` repete no navegador a ordem da CR-2: sem isso
  ela desfaria a do backend.

✅ **Etapa 2 implementada em 22/12/2026**, com os 19 testes aprovados antes. Conferida no navegador
(Chromium, 360 e 1280 px, banco local): sem transbordo, e o segundo lançamento já sugere o dia da
fatura do primeiro. Não conferida num aparelho.

### CR-5: etapa 3 — importação da fatura (decidido em 22/12/2026, antes da implementação)

* **`preview`:** compra comum e estorno vêm como crédito: `purchase_date` = dia da linha, `date` =
  vencimento informado. Parcela segue só no vencimento e o pagamento da fatura no dia dele
  (`purchase_date` nulo). Linha **depois** do vencimento informado fica como débito, na data dela.
  ⚠️ Muda o sentido de `date` na resposta: antes era sempre o dia da linha.
* **Duplicada (D-Import-4):** a comparação passa a usar o dia da compra,
  `coalesce(purchase_date, date)`, dos dois lados. Casa com o que já é crédito e com o que ficou débito.
* **`convert_transaction_id`** na linha: a transação que casou e ainda é **débito**. Nulo quando já é
  crédito, parcela, cobrança de assinatura ou parte de despesa compartilhada.
* **`confirm`** aceita `purchase_date` por linha (depois do vencimento, ou junto de parcelamento →
  422) e **`to_credit: {due_date, transaction_ids}`**, na mesma transação de banco das linhas novas:
  a data atual vira `purchase_date` e `due_date` vira `date`. Quem já é crédito é ignorado (clique
  duplo); de outra conta ou dono, 404; compra depois do vencimento, parcela, assinatura ou despesa
  compartilhada, 409. `items` pode vir vazio só com `to_credit`. A resposta ganha `converted`.
* **Tela:** uma opção só, **desmarcada**: "Passar para crédito as N compras já lançadas como débito".
  *Descartados:* converter sem perguntar (mudaria dado já lançado em silêncio) e uma caixa por linha
  (dezenas de toques na fatura inteira).
* Sem migration nova.

✅ **Etapa 3 implementada em 22/12/2026**, com os 24 testes aprovados antes. Conferida no navegador
com a fatura real do Nubank (fora do repositório, banco local): lançada como débito e reimportada,
as 32 compras passaram para crédito, e as 11 parcelas não mudaram.

### CR-7: quanto saiu no crédito e no débito (decidido em 23/12/2026, antes da implementação)

Desenho aprovado pelo usuário sobre protótipo. (A CR-6, listar a compra no mês dela, foi cancelada.)

* **Lugar:** cartão "Crédito e débito" no Dashboard, ao lado de "Distribuição de gastos" (`lg:grid-cols-2`)
  e antes dele no celular; "Últimas movimentações" passa a ocupar a largura toda. Relatórios só
  redireciona. *Descartado:* pôr o cartão numa coluna de 5/12 com as categorias embaixo (sobrava um
  vazio no desktop).
* **Contrato:** `GET /dashboard/summary` ganha `payment_split`, tudo em `Decimal`, no período pedido:
  `credit` = `credit_purchases` + `credit_installments`; `debit`; `credit_later`. Sem migration.
  * `credit_installments`: saída com `installment_id`, mesmo que tenha `purchase_date`.
  * `credit_purchases`: saída com `purchase_date` e sem `installment_id`.
  * `debit`: o resto, isto é, `total_expenses − credit`. Inclui assinatura (lançada e projetada) e
    despesa compartilhada. 🔴 **`credit + debit == total_expenses`, sempre.**
  * `credit_later`: saída com `purchase_date` no período e `date` a partir do fim dele. **Não** entra
    em `credit` nem em `total_expenses`.
* **Parcela conta como crédito** (aprovado): sem isso, a maior parte da fatura sairia como débito.
  Custo aceito: carnê ou boleto parcelado também entra como crédito.
* **Assinatura conta como débito** (aprovado): o app não guarda como ela é paga.
* **Estorno** no crédito é entrada e não abate o crédito, igual a `total_expenses`.
* **Tela:** a regra vive no backend e o front não soma dinheiro. Percentual é apresentação: inteiro,
  os dois fecham em 100, e um lado com valor nunca aparece como 0%. Subtotal zerado some. A frase
  "Você comprou R$ X no crédito em dezembro. Esse valor entra nas próximas faturas." só aparece com
  `credit_later` > 0; fora de um mês único, "neste período". Mês só com `credit_later` **não** cai no
  estado vazio. Crédito em ardósia (`--primary`), débito em azul (`--chart-3`): o âmbar já é "Saídas".

✅ **CR-7 implementada em 23/12/2026**, com os testes escritos e vistos vermelhos antes
(`tests/test_payment_split.py`, `lib/payment-split.test.ts`, `PaymentSplit.test.tsx`).
`payment_split()` em `app/period_aggregates.py`: `debit` é a subtração de `total_expenses`, então a
igualdade vale por construção, e todo teste a confere de novo.
* **Decidido na implementação:** período sem saída nenhuma (só `credit_later`) mostra "Nada saiu da
  conta neste período." no lugar da barra e das linhas, com a frase embaixo; lado zerado continua na
  tela, com R$ 0,00 e 0%. Sem espaço na linha, valor e percentual descem juntos (o padrão do
  `MetricCard` ledger). Em "Últimas movimentações", Entradas e Saídas ficam lado a lado também de
  1024 a 1279 px, porque o cartão ganhou a largura toda.
* **Verificado:** suíte em SQLite (e em 31/12, 01/01 e 29/02) e em Postgres 16; no Chromium, com o
  backend real, banco local e dados inventados de seis dígitos, a 320, 360, 768, 1024 e 1280 px, em
  dezembro, janeiro e um mês só com `credit_later`: sem rolagem lateral e sem valor fora do cartão.
* ⚠️ **Não verificado:** num aparelho real, nem com os dados de produção.

**Fora:** cadastro de cartão (fechamento, limite), tela de fatura com total e "paga", crédito em
despesa compartilhada e em assinatura.

---

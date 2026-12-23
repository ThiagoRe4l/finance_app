/**
 * Derivações puras da tela de Visão Geral.
 *
 * Nada aqui calcula dinheiro: os três percentuais do `MetricCard` já chegam
 * prontos da API (`balance_change_pct`, `expenses_change_pct`,
 * `savings_pct_of_revenue`, todos JSON number), e o total de despesas também.
 * O que falta é formatação e a participação por categoria, que a API não
 * devolve.
 */

import { parseMoney } from "./money.ts";

/** Espelha `CategoryResponse` do backend. Valores monetários são string. */
export interface CategorySummary {
  id: number;
  name: string;
  icon_name: string;
  color: string;
  budget: string;
  spent: string;
  txs_count: number;
}

export interface DistributionRow {
  id: number;
  name: string;
  color: string;
  spent: number;
  /** Participação no total de despesas do mês, em 0–100. */
  percent: number;
}

/**
 * Percentual da API → texto do rodapé do `MetricCard`.
 *
 * Devolve `null` — e não lança — quando não há percentual. `expenses_change_pct`
 * vem `null` sempre que o mês anterior não teve despesa, que é o caso comum em
 * banco novo. Um card sem delta é degradação aceitável; um throw derrubaria o
 * dashboard inteiro por causa do rodapé de um card. É a diferença de postura em
 * relação a `money.ts`, que lança de propósito.
 */
export function formatDelta(
  percentage: number | null | undefined,
  suffix: string,
): string | null {
  if (
    percentage === null ||
    percentage === undefined ||
    !Number.isFinite(percentage)
  ) {
    return null;
  }

  // `toFixed` já traz o "-"; o "+" é acrescentado para o positivo e para o
  // zero. `-0 < 0` é falso, então zero negativo também cai no "+".
  const sign = percentage < 0 ? "" : "+";
  return `${sign}${percentage.toFixed(1).replace(".", ",")}% ${suffix}`;
}

export type Trend = "up" | "down" | "flat";

/**
 * Direção da variação, a partir do **sinal numérico** do percentual.
 *
 * Existe porque `MetricCard` decidia o ícone a partir de `tone`, e `tone`
 * codifica *bom/ruim*, não *subiu/desceu*. Nos cards de saldo e economia os
 * dois coincidem; em Despesas divergem, porque gasto subindo é ruim — e
 * "+325,8%" acabava exibindo seta para baixo.
 *
 * São duas informações diferentes e ambas corretas ao mesmo tempo: a seta
 * reflete a direção real, a cor reflete o julgamento.
 *
 * O sinal vem do número, nunca da string já formatada — que perde precisão no
 * arredondamento. O efeito colateral está fixado em teste: uma alta de 0,04%
 * exibe "+0,0%" ao lado de uma seta de alta. Se um dia incomodar, a saída é um
 * limiar mínimo aqui, não inferir direção de texto.
 */
export function trendFromDelta(percentage: number | null | undefined): Trend {
  if (
    percentage === null ||
    percentage === undefined ||
    !Number.isFinite(percentage)
  ) {
    return "flat";
  }
  if (percentage > 0) return "up";
  if (percentage < 0) return "down";
  // Cobre `0` e `-0`: nenhum dos dois é queda.
  return "flat";
}

/**
 * Categorias da API → linhas do gráfico de distribuição.
 *
 * `percent` é a **participação no total de despesas**, não o uso do orçamento —
 * este é o papel de `categorias.tsx`. A conta só faz sentido porque as duas
 * pontas recortam o mesmo mês: `_aggregated_rows` passou a filtrar o mês
 * corrente, e o backend fixa `soma(spent) == total_expenses` em teste. Antes
 * disso `spent` era acumulado e a participação chegava a 1000%.
 *
 * Sem clamp de propósito. Se aquela igualdade regredir, o número tem que
 * aparecer errado em vez de saturar em 100% e esconder a regressão.
 */
export function toDistribution(
  categories: CategorySummary[],
  totalExpenses: string,
): DistributionRow[] {
  const total = parseMoney(totalExpenses);

  return (
    categories
      .map((category) => ({
        id: category.id,
        name: category.name,
        color: category.color,
        spent: parseMoney(category.spent),
      }))
      // Categoria zerada vira barra vazia sem informação. A API devolve todas
      // porque o join é OUTER — num banco novo são as 7 categorias de seed.
      .filter((row) => row.spent > 0)
      .sort((a, b) => b.spent - a.spent)
      .map((row) => ({
        ...row,
        // `total > 0` guarda a divisão: com a lista já filtrada este ramo não é
        // alcançável hoje, mas deixá-lo implícito convidaria um `Infinity` para
        // dentro do `style={{ width }}`.
        percent: total > 0 ? (row.spent / total) * 100 : 0,
      }))
  );
}

export type Tone = "neutral" | "positive" | "negative";

/**
 * Julgamento (cor) de um percentual do `MetricCard`.
 *
 * `polarity` diz se subir é bom (Saldo, Economia) ou ruim (Despesas). Sem
 * percentual — `null`, `undefined` ou não finito — o tom é **neutro**: antes o
 * JSX fazia `(pct ?? 0) < 0`, e o 0 inventado pintava o valor de verde sem
 * seta nem número que o justificasse (`docs/backlog.md`, "Cor do valor nos
 * cartões de métrica"). Zero real continua positivo, como era.
 */
export function toneFromDelta(
  percentage: number | null | undefined,
  polarity: "higher-is-better" | "lower-is-better",
): Tone {
  if (
    percentage === null ||
    percentage === undefined ||
    !Number.isFinite(percentage)
  ) {
    return "neutral";
  }
  const worse =
    polarity === "higher-is-better" ? percentage < 0 : percentage > 0;
  return worse ? "negative" : "positive";
}

export type DashboardView = "loading" | "error" | "summary" | "stale-summary";

/**
 * O que a Visão Geral mostra, a partir do estado da query.
 *
 * Dado em memória vence o erro: um `refetch` que falha (o TanStack mantém
 * `data` e liga `isError`) não pode trocar o Dashboard já carregado pelo
 * banner — vira `"stale-summary"`, o resumo com o aviso em cima
 * (`docs/backlog.md`, "Banner de erro sobre o Dashboard já carregado").
 */
export function dashboardView(state: {
  hasData: boolean;
  isError: boolean;
}): DashboardView {
  if (state.hasData) return state.isError ? "stale-summary" : "summary";
  return state.isError ? "error" : "loading";
}

/**
 * Quanto do que entrou já saiu, em % (`docs/ux-leis.md`, Q1/Q8). Divisão entre
 * dois valores da API, sem somar dinheiro — o mesmo precedente de
 * `toDistribution`. `null` sem entrada (nada a comparar); sem clamp: passar de
 * 100 é informação, não erro.
 */
export function spendRatio(expenses: string, revenues: string): number | null {
  const spent = parseMoney(expenses);
  const income = parseMoney(revenues);
  if (income <= 0) return null;
  return (spent / income) * 100;
}

/** As `limit` maiores categorias e o resto (Hick/Miller, Q4). Não muta a entrada. */
export function topDistribution<T>(
  rows: readonly T[],
  limit = 5,
): { top: T[]; rest: T[] } {
  return { top: rows.slice(0, limit), rest: rows.slice(limit) };
}

/**
 * Espelha `PaymentSplit` do backend (CR-7, `docs/credito.md`). `credit + debit`
 * é `total_expenses`; `credit_later` fica fora dos dois.
 */
export interface PaymentSplitSummary {
  credit: string;
  credit_purchases: string;
  credit_installments: string;
  debit: string;
  credit_later: string;
}

/**
 * Participação de crédito e débito nas saídas, em inteiros que fecham em 100.
 * `null` sem saída no período. Divisão entre dois valores da API, sem somar
 * dinheiro (o precedente de `toDistribution`). Com os dois lados positivos, cada
 * um fica entre 1 e 99: "0%" ao lado de um valor pareceria erro.
 */
export function paymentShares(
  credit: string,
  totalExpenses: string,
): { credit: number; debit: number } | null {
  const part = parseMoney(credit);
  const total = parseMoney(totalExpenses);
  if (total <= 0) return null;

  let share = Math.round((part / total) * 100);
  if (part > 0 && part < total) share = Math.min(99, Math.max(1, share));
  return { credit: share, debit: 100 - share };
}

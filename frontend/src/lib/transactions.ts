/**
 * Tipos e derivações da transação, compartilhados entre as telas.
 *
 * A API expõe dados crus (`type`, `is_fixed`, `installment`) e **não** duplica
 * lógica de apresentação — decisão registrada no CLAUDE.md. O rótulo
 * Fixa/Variável/Parcelada/Receita é derivado aqui, uma vez só.
 *
 * Antes desta unificação a regra existia em duas versões que discordavam:
 * `routes/transacoes.tsx` usava a grafia final e
 * `components/dashboard/Transactions.tsx` usava slug minúsculo sem acento com
 * uma tabela `typeLabel` própria.
 */

// Extensão explícita: o resolver ESM do Node (usado por `node --test`) não a
// infere. O Vite resolve das duas formas, e `allowImportingTsExtensions` já
// está ligado no tsconfig.
import { formatShortDate } from "./date.ts";
import { parseMoney } from "./money.ts";

export type TransactionType = "ENTRADA" | "SAÍDA";

export interface CategoryRef {
  id: number;
  name: string;
  color: string;
  icon_name: string;
}

export interface InstallmentProgress {
  current_installment: number;
  total_installments: number;
}

/** Espelha `TransactionResponse` do backend. Valores monetários são string. */
export interface Transaction {
  id: number;
  title: string;
  type: TransactionType;
  amount: string;
  /** O dia em que o dinheiro sai ou entra; no crédito, o vencimento da fatura. */
  date: string;
  /** O dia da compra no crédito; `null` = débito (CR-1, `docs/credito.md`). */
  purchase_date?: string | null;
  category: CategoryRef;
  is_fixed: boolean;
  account_id: number;
  installment_id: number | null;
  /** k de N quando a parcela foi gerada pelo parcelamento (P-1). */
  installment_number?: number | null;
  installment: InstallmentProgress | null;
  subscription_id?: number | null;
  shared_expense_id?: number | null;
}

/** "Compra 22/12 · fatura 10/01" no crédito; `null` no débito (CR-4). */
export function creditLabel(
  transaction: Pick<Transaction, "date" | "purchase_date">,
): string | null {
  if (!transaction.purchase_date) return null;
  return `Compra ${formatShortDate(transaction.purchase_date)} · fatura ${formatShortDate(transaction.date)}`;
}

export type TransactionLabel = "Fixa" | "Variável" | "Parcelada" | "Receita";

export interface DerivedLabel {
  label: TransactionLabel;
  /** Progresso da parcela (`"2/12"`), quando houver. */
  meta: string | null;
}

/**
 * Rótulo exibido na badge.
 *
 * A ordem dos testes é a regra (decidida em 10/08/2026):
 *
 * 1. **ENTRADA sempre vence** — entrada fixa ou parcelada colapsa para
 *    "Receita" sem meta. Exibir "Receita 2/12" sugeriria parcela a pagar, que é
 *    o oposto do que uma entrada é.
 * 2. Parcelamento vence `is_fixed` — estado que o backend rejeita, mas o
 *    comportamento aqui é determinístico de propósito, e não fruto da ordem
 *    acidental dos `if`.
 * 3. Quem manda é o objeto `installment`, não `installment_id`: sem o progresso
 *    não há `2/12` para exibir, e "Parcelada" sem meta seria pior que
 *    "Variável".
 * 4. Parcela **gerada** mostra o próprio número (`installment_number`): o
 *    `current_installment` do parcelamento é o mesmo em todas as parcelas
 *    (11/11/2026, issue #3). A ligada à mão segue com o progresso.
 */
export function deriveTransactionLabel(transaction: Transaction): DerivedLabel {
  if (transaction.type === "ENTRADA") {
    return { label: "Receita", meta: null };
  }

  if (transaction.installment) {
    const { current_installment, total_installments } = transaction.installment;
    const number = transaction.installment_number ?? current_installment;
    return {
      label: "Parcelada",
      meta: `${number}/${total_installments}`,
    };
  }

  if (transaction.is_fixed) {
    return { label: "Fixa", meta: null };
  }

  return { label: "Variável", meta: null };
}

/**
 * Valor com sinal, para exibição.
 *
 * A API devolve `amount` **sempre positivo** e o sentido em `type`; os mocks
 * usavam número com sinal (`-2100`). É a ponte entre os dois — por isso não
 * basta trocar `tx.amount` por `parseMoney(tx.amount)` nas telas.
 *
 * O `!== 0` evita `-0`, que o `Intl` formataria como "-R$ 0,00".
 */
export function signedAmount(transaction: Transaction): number {
  const value = parseMoney(transaction.amount);
  return transaction.type === "SAÍDA" && value !== 0 ? -value : value;
}

/**
 * Da mais nova para a mais antiga: `date` decrescente; no mesmo dia, o dia da
 * compra decrescente (a fatura inteira tem a mesma `date`, CR-2) e depois o `id`
 * maior (o lançado por último) primeiro (`docs/periodos.md`, PER-8). O backend já
 * entrega assim; aqui a regra se repete para valer depois da aba e da busca.
 * Devolve cópia — a lista recebida (do cache do TanStack Query) não é mutada.
 *
 * `date` é ISO `AAAA-MM-DD`, então a comparação de texto é a de data.
 */
export function sortNewestFirst<
  T extends { id: number; date: string; purchase_date?: string | null },
>(rows: readonly T[]): T[] {
  return [...rows].sort((a, b) => {
    if (a.date !== b.date) return a.date < b.date ? 1 : -1;
    const boughtA = a.purchase_date ?? a.date;
    const boughtB = b.purchase_date ?? b.date;
    if (boughtA !== boughtB) return boughtA < boughtB ? 1 : -1;
    return b.id - a.id;
  });
}

/**
 * Sinal e rótulo de leitor de tela do sentido da transação (M4): a cor não é a
 * única pista de entrada × saída (WCAG 1.4.1). O menos é U+2212.
 */
export function directionOf(type: TransactionType): {
  sign: "+" | "\u2212";
  srLabel: "Entrada" | "Saída";
} {
  return type === "ENTRADA"
    ? { sign: "+", srLabel: "Entrada" }
    : { sign: "\u2212", srLabel: "Saída" };
}

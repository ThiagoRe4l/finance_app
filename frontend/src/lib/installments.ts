/**
 * Derivações da tela de parcelamentos.
 *
 * Sobrou pouco para o front: `remaining_amount` por item e os três totais do
 * topo vêm prontos do backend desde a fatia de 13/08/2026
 * (`GET /installments/summary`). O que resta é o progresso do card.
 */

/** Espelha `InstallmentResponse` do backend. Valores monetários são string. */
export interface Installment {
  id: number;
  title: string;
  category: { id: number; name: string; color: string; icon_name: string };
  total_amount: string;
  installment_amount: string;
  current_installment: number;
  total_installments: number;
  end_date: string;
  account_id: number;
  /** Data da parcela 1; `null` nos parcelamentos anteriores ao cronograma. */
  first_due_date: string | null;
  /** Com ela, `current_installment` vem do calendário (S-3); `null` = modo antigo. */
  anchor_due_date: string | null;
  remaining_amount: string;
}

/** Espelha `InstallmentSummary`. */
export interface InstallmentsSummary {
  active_count: number;
  monthly_committed_amount: string;
  remaining_total_amount: string;
  /** Saldo até hoje menos as parcelas que ainda vão vencer (S-2). */
  committed_balance: string;
}

export interface InstallmentProgress {
  /** Parcelas efetivamente pagas. */
  paidCount: number;
  /** 0–100, para texto e largura da barra. */
  percent: number;
  isPaidOff: boolean;
}

/**
 * Progresso de pagamento.
 *
 * `current_installment` é a parcela **ainda a pagar** (D13), então pagas =
 * `current - 1`. O mock usava `current / total`, o que contava a parcela
 * corrente como quitada e contradizia o `remaining` exibido no mesmo card:
 * 2/12 aparecia como "17% pago" ao lado de 11 parcelas restantes de 12.
 *
 * Quitado é `current > total`, a mesma fronteira que o backend usa — e o teto
 * em `total` evita "158% pago" quando `current` está muito além do fim.
 */
export function installmentProgress(
  currentInstallment: number,
  totalInstallments: number,
): InstallmentProgress {
  if (totalInstallments <= 0) {
    // Não deveria existir, mas o schema não impede — e `NaN%` iria direto
    // para `style={{ width }}`.
    return { paidCount: 0, percent: 0, isPaidOff: false };
  }

  const paidCount = Math.max(
    0,
    Math.min(currentInstallment - 1, totalInstallments),
  );

  return {
    paidCount,
    percent: (paidCount / totalInstallments) * 100,
    isPaidOff: currentInstallment > totalInstallments,
  };
}

type Progressable = Pick<
  Installment,
  "anchor_due_date" | "current_installment" | "total_installments"
>;

/**
 * "Avançar parcela" (A-1): só passa o número para a seguinte, sem mexer no
 * extrato. Existe nos dois modos enquanto não quitou — com calendário (S-3) o
 * backend re-ancora o parcelamento na parcela seguinte.
 */
export function canAdvance(installment: Progressable): boolean {
  return installment.current_installment <= installment.total_installments;
}

/**
 * "Antecipar parcela" (A-2): puxa para hoje a transação gerada da próxima
 * parcela. Só com calendário (sem cronograma não há transação) e enquanto não
 * quitou.
 */
export function canPrepay(installment: Progressable): boolean {
  return installment.anchor_due_date !== null && canAdvance(installment);
}

export type TrackState = "paid" | "current" | "due";

/**
 * A trilha de parcelas do cartão (Caderno, `docs/tema.md`, D-Cad-8): um estado
 * por parcela, com a mesma regra de `installmentProgress` — pagas = atual − 1,
 * quitado = atual > total (todas pagas, nenhuma atual).
 *
 * `null` acima de 36 parcelas ou com total inválido: segmento estreito demais
 * não se lê, e o cartão fica com a barra contínua.
 */
export const TRACK_MAX = 36;

export function installmentTrack(
  currentInstallment: number,
  totalInstallments: number,
): TrackState[] | null {
  if (totalInstallments <= 0 || totalInstallments > TRACK_MAX) return null;
  const { paidCount, isPaidOff } = installmentProgress(
    currentInstallment,
    totalInstallments,
  );
  return Array.from({ length: totalInstallments }, (_, i) =>
    i < paidCount ? "paid" : i === paidCount && !isPaidOff ? "current" : "due",
  );
}

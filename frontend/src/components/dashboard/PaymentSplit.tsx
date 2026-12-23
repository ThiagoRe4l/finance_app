import { PanelTitle } from "@/components/dashboard/PanelTitle";
import { Leader } from "@/components/shared/Leader";
import { paymentShares, type PaymentSplitSummary } from "@/lib/dashboard";
import { formatBRL } from "@/lib/money";
import { periodLabel, periodPhrase } from "@/lib/period";

/**
 * Linha de um lado. Sem espaço (320 px, seis dígitos), valor e percentual descem
 * juntos para a linha de baixo, como no `MetricCard` ledger: dinheiro não quebra
 * nem é cortado (M-13).
 */
function Side({
  dot,
  label,
  value,
  share,
}: {
  dot: string;
  label: string;
  value: string;
  share: number;
}) {
  return (
    <div className="flex flex-wrap items-baseline gap-x-2 text-[15px]">
      <span
        aria-hidden="true"
        className={`h-2.5 w-2.5 shrink-0 self-center rounded-full ${dot}`}
      />
      <span className="shrink-0">{label}</span>
      <Leader />
      <span className="ml-auto flex shrink-0 items-baseline gap-2 whitespace-nowrap tabular-nums">
        <span className="font-display text-xl">{formatBRL(value)}</span>
        <span className="w-9 text-right text-xs text-muted-foreground">
          {share}%
        </span>
      </span>
    </div>
  );
}

/** Subtotal do crédito; zerado, some. `pr-11` alinha o valor ao da linha de cima. */
function Subtotal({ label, value }: { label: string; value: string }) {
  if (value === "0.00") return null;
  return (
    <div className="flex flex-wrap justify-between gap-x-3 pl-[18px] pr-11 text-[13px] text-muted-foreground">
      <span>{label}</span>
      <span className="ml-auto shrink-0 whitespace-nowrap tabular-nums">
        {formatBRL(value)}
      </span>
    </div>
  );
}

/**
 * Quanto saiu no crédito e no débito no período (CR-7, `docs/credito.md`). A
 * regra e as somas são do backend; aqui só o percentual, que é apresentação.
 */
export function PaymentSplit({
  split,
  totalExpenses,
  periodKey,
}: {
  split: PaymentSplitSummary;
  totalExpenses: string;
  /** Chave do período em vigor (ex.: `2026-12`). */
  periodKey: string;
}) {
  const shares = paymentShares(split.credit, totalExpenses);

  return (
    <section className="bg-card p-6 rounded-2xl border border-border shadow-sm">
      <PanelTitle title="Crédito e débito" subtitle={periodLabel(periodKey)} />
      {shares === null ? (
        <p className="mt-6 text-sm text-muted-foreground">
          Nada saiu da conta neste período.
        </p>
      ) : (
        <>
          <div
            role="img"
            aria-label={`Crédito ${shares.credit}%, débito ${shares.debit}%`}
            className="mt-6 flex h-2 w-full gap-0.5 overflow-hidden rounded-full"
          >
            {shares.credit > 0 && (
              <div
                className="h-full bg-primary"
                style={{ width: `${shares.credit}%` }}
              />
            )}
            {shares.debit > 0 && (
              <div
                className="h-full bg-chart-3"
                style={{ width: `${shares.debit}%` }}
              />
            )}
          </div>
          <div className="mt-5 flex flex-col gap-4">
            <div className="flex flex-col gap-1.5">
              <Side
                dot="bg-primary"
                label="Crédito"
                value={split.credit}
                share={shares.credit}
              />
              <Subtotal
                label="Compras na fatura"
                value={split.credit_purchases}
              />
              <Subtotal label="Parcelas" value={split.credit_installments} />
            </div>
            <Side
              dot="bg-chart-3"
              label="Débito"
              value={split.debit}
              share={shares.debit}
            />
          </div>
        </>
      )}
      {split.credit_later !== "0.00" && (
        <p className="mt-5 border-t border-border pt-4 text-[13px] text-muted-foreground">
          Você comprou{" "}
          <span className="whitespace-nowrap font-medium tabular-nums text-foreground">
            {formatBRL(split.credit_later)}
          </span>{" "}
          no crédito {periodPhrase(periodKey)}. Esse valor entra nas próximas
          faturas.
        </p>
      )}
    </section>
  );
}

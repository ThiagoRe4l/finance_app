/**
 * Cartão "Crédito e débito" (CR-7, `docs/credito.md`). Escrito **antes** da
 * implementação (23/12/2026): hoje o componente não existe.
 */
import { describe, expect, it } from "vitest";
import { render, screen } from "@testing-library/react";

import { PaymentSplit } from "./PaymentSplit";

const ZERO = {
  credit: "0.00",
  credit_purchases: "0.00",
  credit_installments: "0.00",
  debit: "0.00",
  credit_later: "0.00",
};

function show(
  split: Partial<typeof ZERO>,
  totalExpenses: string,
  periodKey = "2026-12",
) {
  const { container } = render(
    <PaymentSplit
      split={{ ...ZERO, ...split }}
      totalExpenses={totalExpenses}
      periodKey={periodKey}
    />,
  );
  // O `Intl` põe espaço inseparável depois de "R$".
  return () => (container.textContent ?? "").replace(/\s+/g, " ");
}

describe("PaymentSplit", () => {
  it("mostra os dois lados, o percentual e os subtotais, com o período", () => {
    const text = show(
      {
        credit: "600.00",
        credit_purchases: "200.00",
        credit_installments: "400.00",
        debit: "1800.00",
      },
      "2400.00",
    );

    expect(screen.getByText("Dezembro de 2026")).toBeTruthy();
    expect(text()).toMatch(/Crédito ?R\$ 600,00 ?25%/);
    expect(text()).toMatch(/Compras na fatura ?R\$ 200,00/);
    expect(text()).toMatch(/Parcelas ?R\$ 400,00/);
    expect(text()).toMatch(/Débito ?R\$ 1\.800,00 ?75%/);
    expect(text()).not.toMatch(/Você comprou/);
  });

  it("a barra diz em texto o que a cor mostra", () => {
    show({ credit: "600.00", debit: "1800.00" }, "2400.00");

    expect(
      screen.getByRole("img", { name: "Crédito 25%, débito 75%" }),
    ).toBeTruthy();
  });

  it("esconde o subtotal zerado", () => {
    const text = show(
      { credit: "600.00", credit_installments: "600.00", debit: "1.00" },
      "601.00",
    );

    expect(text()).toMatch(/Parcelas/);
    expect(text()).not.toMatch(/Compras na fatura/);
  });

  it("só crédito: débito zerado com 0%", () => {
    const text = show(
      { credit: "3000.00", credit_purchases: "3000.00" },
      "3000.00",
    );

    expect(text()).toMatch(/Crédito ?R\$ 3\.000,00 ?100%/);
    expect(text()).toMatch(/Débito ?R\$ 0,00 ?0%/);
    expect(text()).not.toMatch(/Parcelas/);
  });

  it("só débito: crédito zerado com 0% e nenhum subtotal", () => {
    const text = show({ debit: "49.90" }, "49.90");

    expect(text()).toMatch(/Crédito ?R\$ 0,00 ?0%/);
    expect(text()).toMatch(/Débito ?R\$ 49,90 ?100%/);
    expect(text()).not.toMatch(/Parcelas|Compras na fatura/);
  });

  it("compra para a próxima fatura, num mês", () => {
    const text = show({ debit: "10.00", credit_later: "1800.00" }, "10.00");

    expect(text()).toContain(
      "Você comprou R$ 1.800,00 no crédito em dezembro. Esse valor entra nas próximas faturas.",
    );
  });

  it("compra para a próxima fatura, num intervalo", () => {
    const text = show(
      { debit: "10.00", credit_later: "1800.00" },
      "10.00",
      "2026-11..2026-12",
    );

    expect(text()).toContain("no crédito neste período. Esse valor");
  });

  it("só compra para a próxima fatura: sem barra nem percentual, com a frase", () => {
    const text = show({ credit_later: "90.00" }, "0.00");

    expect(screen.queryByRole("img")).toBeNull();
    expect(text()).not.toMatch(/%/);
    expect(text()).toContain("Nada saiu da conta neste período.");
    expect(text()).toContain("Você comprou R$ 90,00 no crédito em dezembro.");
  });
});

/**
 * A lista de Transações com crédito — `docs/credito.md`, CR-6. Escrito antes
 * da implementação. É o defeito que chegou à tela: as compras no crédito
 * sumiram do mês em que foram feitas.
 */
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { render, screen, within } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

vi.mock("@tanstack/react-router", () => ({
  createFileRoute: () => (options: object) => ({
    options,
    useSearch: () => ({ aba: "saidas", periodo: "2026-12" }),
    useNavigate: () => () => {},
  }),
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
}));
vi.mock("@/components/layout/AppShell", () => ({
  AppShell: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));
vi.mock("@/components/shared/PeriodFilter", () => ({
  PeriodFilter: () => null,
}));

import { Route } from "@/routes/transacoes";

const base = {
  type: "SAÍDA",
  amount: "30.00",
  category: { id: 4, name: "Mercado", color: "#0a0", icon_name: "X" },
  is_fixed: false,
  account_id: 9,
  installment_id: null,
  installment: null,
};

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      async (url: string) =>
        new Response(
          JSON.stringify(
            url.includes("/transactions")
              ? [
                  {
                    ...base,
                    id: 1,
                    title: "Farmácia",
                    date: "2027-01-10",
                    purchase_date: "2026-12-20",
                  },
                  {
                    ...base,
                    id: 2,
                    title: "Padaria",
                    date: "2026-12-20",
                    purchase_date: null,
                  },
                ]
              : [],
          ),
        ),
    ),
  );
});
afterEach(() => vi.unstubAllGlobals());

it("crédito e débito do mesmo dia ficam juntos, cada um com a sua etiqueta", async () => {
  const Page = (Route as unknown as { options: { component: React.FC } })
    .options.component;
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Page />
    </QueryClientProvider>,
  );
  // Cartões do celular: a primeira das duas marcações (M-12).
  const cards = (await screen.findAllByText("Farmácia")).map((title) =>
    title.closest("li")!,
  );
  const credit = cards.find(Boolean)!;
  const debit = screen
    .getAllByText("Padaria")
    .map((title) => title.closest("li"))
    .find(Boolean)!;

  // Um dia só: o da compra, não o do vencimento.
  const days = screen
    .getAllByRole("heading", { level: 3 })
    .map((h) => h.textContent);
  expect(days).toHaveLength(1);
  expect(days[0]).toMatch(/20 dez/);

  expect(within(credit).getByText("Crédito")).toBeTruthy();
  expect(within(credit).getByText("Compra 20/12 · fatura 10/01")).toBeTruthy();
  expect(within(debit).getByText("Débito")).toBeTruthy();
});

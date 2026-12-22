/**
 * Débito ou crédito no formulário e na lista de recentes — `docs/credito.md`,
 * CR-4. Escrito antes da implementação, contra um `fetch` simulado.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { TransactionFormDialog } from "./TransactionFormDialog";
import { Transactions } from "@/components/dashboard/Transactions";
import { formatFullDate, toISODate } from "@/lib/date";
import type { Transaction } from "@/lib/transactions";

vi.mock("@tanstack/react-router", () => ({
  Link: ({ children }: { children: React.ReactNode }) => <a>{children}</a>,
}));

afterEach(() => vi.unstubAllGlobals());

const TODAY = toISODate(new Date());
const DUE = "2099-01-10";

function stubApi({ suggestion = true } = {}) {
  const writes: {
    url: string;
    method: string;
    body: Record<string, unknown>;
  }[] = [];
  const suggested: string[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const json = (data: unknown, status = 200) =>
        new Response(JSON.stringify(data), { status });
      if (init?.method === "POST" || init?.method === "PATCH") {
        writes.push({
          url,
          method: init.method,
          body: JSON.parse(String(init.body)),
        });
        return json({ id: 1 });
      }
      if (url.includes("/transactions/credit-due-date")) {
        suggested.push(url);
        return suggestion
          ? json({ due_date: DUE })
          : json({ detail: "fora do ar" }, 500);
      }
      if (url.endsWith("/accounts")) return json([{ id: 9, name: "Conta" }]);
      if (url.endsWith("/categories")) {
        return json([
          { id: 4, name: "Mercado", color: "#0a0", icon_name: "ShoppingCart" },
        ]);
      }
      return json([]);
    }),
  );
  return { writes, suggested };
}

const saved = (extra: Partial<Transaction> = {}): Transaction => ({
  id: 7,
  title: "Farmácia",
  type: "SAÍDA",
  amount: "30.00",
  date: "2027-01-10",
  purchase_date: "2026-12-20",
  category: { id: 4, name: "Mercado", color: "#0a0", icon_name: "X" },
  is_fixed: false,
  account_id: 9,
  installment_id: null,
  installment: null,
  ...extra,
});

function renderForm(props: {
  transaction?: Transaction;
  defaultType?: "ENTRADA" | "SAÍDA";
}) {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <TransactionFormDialog open onOpenChange={() => {}} {...props} />
    </QueryClientProvider>,
  );
  return userEvent.setup();
}

const credit = () => screen.getByRole("tab", { name: "Crédito" });
const debit = () => screen.getByRole("tab", { name: "Débito" });

async function fill(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Valor"), "5000");
  await user.type(screen.getByLabelText("Descrição"), "Supermercado");
  await user.click(await screen.findByRole("combobox", { name: "Categoria" }));
  await user.click(await screen.findByRole("option", { name: "Mercado" }));
}

describe("TransactionFormDialog — débito ou crédito", () => {
  it("abre em Débito, com um campo de data só", () => {
    stubApi();
    renderForm({});
    expect(debit().getAttribute("aria-selected")).toBe("true");
    expect(screen.getByText("Data")).toBeTruthy();
    expect(screen.queryByText("Vencimento da fatura")).toBeNull();
  });

  it("Crédito sugere o vencimento e salva as duas datas", async () => {
    const { writes, suggested } = stubApi();
    const user = renderForm({});
    await fill(user);
    await user.click(credit());

    expect(screen.getByText("Data da compra")).toBeTruthy();
    expect(screen.getByText("Vencimento da fatura")).toBeTruthy();
    expect(await screen.findByText(formatFullDate(DUE))).toBeTruthy();
    expect(suggested[0]).toContain(`purchase_date=${TODAY}`);

    await user.click(screen.getByRole("button", { name: "Criar" }));
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0].body).toMatchObject({ purchase_date: TODAY, date: DUE });
  });

  it("voltar para Débito devolve a data da compra", async () => {
    const { writes } = stubApi();
    const user = renderForm({});
    await fill(user);
    await user.click(credit());
    await screen.findByText(formatFullDate(DUE));
    await user.click(debit());
    await user.click(screen.getByRole("button", { name: "Criar" }));

    await waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0].body.date).toBe(TODAY);
    expect(writes[0].body).not.toHaveProperty("purchase_date");
  });

  it("sem sugestão não inventa vencimento: pede a data", async () => {
    const { writes } = stubApi({ suggestion: false });
    const user = renderForm({});
    await fill(user);
    await user.click(credit());
    await user.click(screen.getByRole("button", { name: "Criar" }));

    expect(await screen.findByText(/Selecione o vencimento/)).toBeTruthy();
    expect(writes).toHaveLength(0);
  });

  it("editar um crédito mantém o vencimento salvo, sem pedir sugestão", async () => {
    const { writes, suggested } = stubApi();
    const user = renderForm({ transaction: saved() });
    expect(credit().getAttribute("aria-selected")).toBe("true");
    expect(screen.getByText("20/12/2026")).toBeTruthy();
    expect(screen.getByText("10/01/2027")).toBeTruthy();
    expect(suggested).toHaveLength(0);

    await user.click(debit());
    await user.click(screen.getByRole("button", { name: "Salvar" }));
    await waitFor(() => expect(writes).toHaveLength(1));
    expect(writes[0].method).toBe("PATCH");
    expect(writes[0].body).toMatchObject({
      date: "2026-12-20",
      purchase_date: null,
    });
  });

  it("não aparece em Entrada", async () => {
    stubApi();
    const user = renderForm({});
    expect(credit()).toBeTruthy();
    await user.click(screen.getByRole("tab", { name: "Entrada" }));
    expect(screen.queryByRole("tab", { name: "Crédito" })).toBeNull();
  });

  it.each([
    [
      "parcela gerada",
      {
        installment_id: 3,
        installment_number: 2,
        installment: { current_installment: 1, total_installments: 5 },
      },
    ],
    ["cobrança de assinatura", { subscription_id: 2 }],
    ["parte de despesa compartilhada", { shared_expense_id: 2 }],
  ])("✅ %s não oferece crédito", (_name, extra) => {
    stubApi();
    renderForm({ transaction: saved({ purchase_date: null, ...extra }) });
    expect(screen.queryByRole("tab", { name: "Crédito" })).toBeNull();
  });
});

describe("Recentes do Dashboard", () => {
  it("o crédito mostra a compra e a fatura; o débito, não", () => {
    render(
      <Transactions
        transactions={[
          saved(),
          saved({ id: 8, title: "Padaria", purchase_date: null }),
        ]}
      />,
    );
    expect(screen.getAllByText("Compra 20/12 · fatura 10/01")).toHaveLength(1);
  });

  it("cada saída diz se é Crédito ou Débito (CR-6)", () => {
    render(
      <Transactions
        transactions={[
          saved(),
          saved({ id: 8, title: "Padaria", purchase_date: null }),
        ]}
      />,
    );
    expect(screen.getAllByText("Crédito")).toHaveLength(1);
    expect(screen.getAllByText("Débito")).toHaveLength(1);
  });
});

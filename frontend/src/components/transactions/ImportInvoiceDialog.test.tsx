/**
 * Revisão de 12/11/2026: "Trocar arquivo" voltava à primeira etapa com o campo
 * vazio, mas o estado guardava o PDF anterior — "Ler fatura" relia o arquivo
 * velho sem avisar. Também confere o fluxo de leitura com a API simulada.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { formatFullDate, toISODate } from "@/lib/date";
import { ImportInvoiceDialog } from "./ImportInvoiceDialog";

const PREVIEW = {
  bank: "itau",
  lines_read: 2,
  items: [
    {
      date: "2026-11-10",
      title: "PADARIA",
      amount: "12.50",
      type: "SAÍDA",
      installment_hint: null,
      is_payment: false,
      duplicate: false,
      selected: true,
      suggested_category_id: null,
      installment_match: null,
    },
  ],
};

function json(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      if (url.includes("/accounts")) return json([{ id: 1, name: "Itaú" }]);
      if (url.includes("/categories")) return json([]);
      if (url.includes("/imports/invoice/preview")) return json(PREVIEW);
      throw new Error(`fetch inesperado: ${url}`);
    }),
  );
});

afterEach(() => vi.unstubAllGlobals());

describe("ImportInvoiceDialog", () => {
  it('"Trocar arquivo" descarta o PDF lido', async () => {
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImportInvoiceDialog open onOpenChange={() => {}} />
      </QueryClientProvider>,
    );
    await waitFor(() =>
      expect(screen.getByText(/Lançado na conta Itaú/)).toBeTruthy(),
    );

    const pdf = new File(["%PDF-1.4"], "fatura.pdf", {
      type: "application/pdf",
    });
    await user.upload(screen.getByLabelText("Arquivo da fatura"), pdf);
    await user.click(screen.getByRole("button", { name: /Ler fatura/ }));

    await waitFor(() => expect(screen.getByText("PADARIA")).toBeTruthy());
    expect(screen.getByText(/Fatura do Itaú/)).toBeTruthy();

    await user.click(screen.getByRole("button", { name: "Trocar arquivo" }));
    const read = screen.getByRole("button", {
      name: /Ler fatura/,
    }) as HTMLButtonElement;
    expect(read.disabled).toBe(true);
  });

  // Fase 3 (22/12/2026), escritos antes da implementação.
  async function openWith(file: File) {
    const user = userEvent.setup();
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImportInvoiceDialog open onOpenChange={() => {}} />
      </QueryClientProvider>,
    );
    await waitFor(() =>
      expect(screen.getByText(/Lançado na conta Itaú/)).toBeTruthy(),
    );
    await user.upload(
      screen.getByLabelText(/fatura/i, { selector: "input" }),
      file,
    );
    return user;
  }

  const CSV = "date,title,amount\n2026-12-21,Padaria,10.00\n";

  it("preenche o vencimento com a data do nome do arquivo (D-Import-11)", async () => {
    await openWith(
      new File([CSV], "Nubank_2027-01-10.csv", { type: "text/csv" }),
    );
    expect(screen.getByRole("button", { name: "10/01/2027" })).toBeTruthy();
  });

  it("data impossível no nome não mexe no vencimento", async () => {
    await openWith(
      new File([CSV], "fatura_2027-13-40.csv", { type: "text/csv" }),
    );
    const today = formatFullDate(toISODate(new Date()));
    expect(screen.getByRole("button", { name: today })).toBeTruthy();
  });

  it("envia o CSV como octet-stream e reconhece o Nubank verificado", async () => {
    const calls: { url: string; init?: RequestInit }[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        calls.push({ url, init });
        if (url.includes("/accounts")) return json([{ id: 1, name: "Itaú" }]);
        if (url.includes("/categories")) return json([]);
        return json({ ...PREVIEW, bank: "nubank", format: "csv" });
      }),
    );
    const user = await openWith(
      new File([CSV], "Nubank_2027-01-10.csv", { type: "text/csv" }),
    );
    await user.click(screen.getByRole("button", { name: /Ler fatura/ }));
    await waitFor(() => expect(screen.getByText("PADARIA")).toBeTruthy());

    const sent = calls.find((c) => c.url.includes("/imports/invoice/preview"))!;
    expect(new Headers(sent.init?.headers).get("Content-Type")).toBe(
      "application/octet-stream",
    );
    expect(sent.url).toContain("due_date=2027-01-10");
    expect(screen.getByText(/Fatura do Nubank/)).toBeTruthy();
    expect(screen.queryByText(/ainda não verificado/)).toBeNull();
  });

  // CR-5 (docs/credito.md), escritos antes da implementação.
  async function review(items: object[]) {
    const confirms: Record<string, unknown>[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string, init?: RequestInit) => {
        if (url.includes("/accounts")) return json([{ id: 1, name: "Itaú" }]);
        if (url.includes("/categories")) return json([]);
        if (url.includes("/invoice/confirm")) {
          confirms.push(JSON.parse(String(init?.body)));
          return json({ created: 0, skipped_duplicates: 0, converted: 1 });
        }
        return json({ ...PREVIEW, bank: "nubank", format: "csv", items });
      }),
    );
    const user = await openWith(new File([CSV], "Nubank_2027-01-10.csv"));
    await user.click(screen.getByRole("button", { name: /Ler fatura/ }));
    await waitFor(() => expect(screen.getByText("PADARIA")).toBeTruthy());
    return { user, confirms };
  }

  const creditItem = {
    ...PREVIEW.items[0],
    date: "2027-01-10",
    purchase_date: "2026-12-21",
    convert_transaction_id: null as number | null,
  };

  it("a linha mostra o dia da compra e a tela diz em que fatura entra", async () => {
    await review([creditItem]);
    expect(screen.getByText("21/12")).toBeTruthy();
    expect(screen.getByText(/crédito, na fatura de 10\/01/)).toBeTruthy();
    expect(screen.queryByLabelText(/Passar para crédito/)).toBeNull();
  });

  it("oferece passar para crédito, desmarcado, e só manda se marcar", async () => {
    const { user, confirms } = await review([
      {
        ...creditItem,
        duplicate: true,
        selected: false,
        convert_transaction_id: 7,
      },
    ]);
    const option = screen.getByLabelText(
      /Passar para crédito a compra já lançada como débito/,
    );
    expect(option.getAttribute("aria-checked")).toBe("false");
    await user.click(option);
    await user.click(
      screen.getByRole("button", { name: "Passar 1 para crédito" }),
    );
    await waitFor(() => expect(confirms).toHaveLength(1));
    expect(confirms[0]).toEqual({
      account_id: 1,
      items: [],
      to_credit: { due_date: "2027-01-10", transaction_ids: [7] },
    });
  });
});

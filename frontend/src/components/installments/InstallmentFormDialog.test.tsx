/**
 * Avançar e antecipar parcela no formulário de edição (A-1, A-2, 18/12/2026;
 * `docs/design-patterns.md` → "Avançar e antecipar parcela com cronograma").
 *
 * Escrito **antes** da implementação. O pedido: "quando aparece para editar,
 * também deve poder avançar a parcela". As duas ações disparam na hora e
 * fecham o formulário; não dependem de "Salvar".
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { InstallmentFormDialog } from "./InstallmentFormDialog";
import type { Installment } from "@/lib/installments";

afterEach(() => vi.unstubAllGlobals());

const anchored: Installment = {
  id: 5,
  title: "Geladeira",
  category: { id: 1, name: "Casa", color: "#000", icon_name: "Home" },
  total_amount: "500.00",
  installment_amount: "100.00",
  current_installment: 2,
  total_installments: 5,
  end_date: "Mai/2027",
  account_id: 1,
  first_due_date: "2026-11-10",
  anchor_due_date: "2026-12-10",
  remaining_amount: "400.00",
};

function json(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

function stubFetch() {
  const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
    json(init?.method && init.method !== "GET" ? anchored : []),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderDialog(installment: Installment | undefined) {
  const onOpenChange = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <InstallmentFormDialog
        open
        onOpenChange={onOpenChange}
        installment={installment}
      />
    </QueryClientProvider>,
  );
  return onOpenChange;
}

function writes(fetchMock: ReturnType<typeof stubFetch>) {
  return fetchMock.mock.calls
    .map(([url, init]) => ({
      url: String(url),
      method: init?.method ?? "GET",
      body: init?.body ? JSON.parse(String(init.body)) : undefined,
    }))
    .filter((call) => call.method !== "GET");
}

describe("InstallmentFormDialog — avançar e antecipar", () => {
  it("com calendário, Avançar manda a parcela seguinte e fecha o formulário", async () => {
    const fetchMock = stubFetch();
    const onOpenChange = renderDialog(anchored);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Avançar parcela" }));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    const [call] = writes(fetchMock);
    expect(call.method).toBe("PATCH");
    expect(call.url).toMatch(/\/installments\/5$/);
    expect(call.body).toEqual({ current_installment: 3 });
  });

  it("com calendário, Antecipar chama o prepay do parcelamento e fecha", async () => {
    const fetchMock = stubFetch();
    const onOpenChange = renderDialog(anchored);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Antecipar parcela" }));

    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false));
    const [call] = writes(fetchMock);
    expect(call.method).toBe("POST");
    expect(call.url).toMatch(/\/installments\/5\/prepay$/);
  });

  it("no modo antigo há Avançar, mas não Antecipar (não há transação a puxar)", () => {
    stubFetch();
    renderDialog({ ...anchored, first_due_date: null, anchor_due_date: null });

    expect(
      screen.getByRole("button", { name: "Avançar parcela" }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Antecipar parcela" }),
    ).toBeNull();
  });

  it("quitado não oferece nenhuma das duas", () => {
    stubFetch();
    renderDialog({ ...anchored, current_installment: 6 });

    expect(
      screen.queryByRole("button", { name: "Avançar parcela" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Antecipar parcela" }),
    ).toBeNull();
  });

  it("no cadastro (sem parcelamento) não há avanço", () => {
    stubFetch();
    renderDialog(undefined);

    expect(
      screen.queryByRole("button", { name: "Avançar parcela" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Antecipar parcela" }),
    ).toBeNull();
  });

  it("um erro do backend não fecha o formulário", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) =>
      init?.method === "POST"
        ? new Response(
            JSON.stringify({ detail: "Não há parcela futura para antecipar." }),
            { status: 409, headers: { "Content-Type": "application/json" } },
          )
        : json([]),
    );
    vi.stubGlobal("fetch", fetchMock);
    const onOpenChange = renderDialog(anchored);
    const user = userEvent.setup();

    await user.click(screen.getByRole("button", { name: "Antecipar parcela" }));

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, i]) => i?.method === "POST")).toBe(
        true,
      ),
    );
    expect(onOpenChange).not.toHaveBeenCalledWith(false);
  });
});

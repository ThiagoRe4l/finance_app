/**
 * Avançar e antecipar parcela nos cartões (A-1, A-2, 18/12/2026;
 * `docs/design-patterns.md` → "Avançar e antecipar parcela com cronograma").
 *
 * Escrito **antes** da implementação. Hoje o "Avançar" do cartão some nos
 * parcelamentos com calendário — todos os criados desde 11/11/2026 — e não há
 * "Antecipar".
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { InstallmentsPanel } from "./InstallmentsPanel";
import type { Installment } from "@/lib/installments";

afterEach(() => vi.unstubAllGlobals());

const base: Installment = {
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
const legacy: Installment = {
  ...base,
  id: 6,
  title: "Notebook",
  first_due_date: null,
  anchor_due_date: null,
};
const paidOff: Installment = {
  ...base,
  id: 7,
  title: "Sofá",
  current_installment: 6,
};

const summary = {
  active_count: 2,
  monthly_committed_amount: "200.00",
  remaining_total_amount: "800.00",
  committed_balance: "1000.00",
};

function json(body: unknown) {
  return new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });
}

function stubFetch() {
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    if (init?.method && init.method !== "GET") return json(base);
    return String(url).endsWith("/installments/summary")
      ? json(summary)
      : json([base, legacy, paidOff]);
  });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

function renderPanel() {
  render(
    <QueryClientProvider client={new QueryClient()}>
      <InstallmentsPanel isCreating={false} onCreatingChange={() => {}} />
    </QueryClientProvider>,
  );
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

describe("InstallmentsPanel — avançar e antecipar no cartão", () => {
  it("o parcelamento com calendário tem Avançar e Antecipar", async () => {
    stubFetch();
    renderPanel();

    expect(
      await screen.findByRole("button", {
        name: "Avançar parcela de Geladeira",
      }),
    ).toBeTruthy();
    expect(
      screen.getByRole("button", { name: "Antecipar parcela de Geladeira" }),
    ).toBeTruthy();
  });

  it("o modo antigo tem Avançar, mas não Antecipar", async () => {
    stubFetch();
    renderPanel();

    expect(
      await screen.findByRole("button", {
        name: "Avançar parcela de Notebook",
      }),
    ).toBeTruthy();
    expect(
      screen.queryByRole("button", { name: "Antecipar parcela de Notebook" }),
    ).toBeNull();
  });

  it("o quitado não tem nenhuma das duas", async () => {
    stubFetch();
    renderPanel();

    await screen.findByText("Sofá");
    expect(
      screen.queryByRole("button", { name: "Avançar parcela de Sofá" }),
    ).toBeNull();
    expect(
      screen.queryByRole("button", { name: "Antecipar parcela de Sofá" }),
    ).toBeNull();
  });

  it("Avançar manda a parcela seguinte do parcelamento certo", async () => {
    const fetchMock = stubFetch();
    renderPanel();
    const user = userEvent.setup();

    await user.click(
      await screen.findByRole("button", {
        name: "Avançar parcela de Geladeira",
      }),
    );

    await waitFor(() => expect(writes(fetchMock)).toHaveLength(1));
    const [call] = writes(fetchMock);
    expect(call.method).toBe("PATCH");
    expect(call.url).toMatch(/\/installments\/5$/);
    expect(call.body).toEqual({ current_installment: 3 });
  });

  it("Antecipar chama o prepay do parcelamento certo", async () => {
    const fetchMock = stubFetch();
    renderPanel();
    const user = userEvent.setup();

    await user.click(
      await screen.findByRole("button", {
        name: "Antecipar parcela de Geladeira",
      }),
    );

    await waitFor(() => expect(writes(fetchMock)).toHaveLength(1));
    const [call] = writes(fetchMock);
    expect(call.method).toBe("POST");
    expect(call.url).toMatch(/\/installments\/5\/prepay$/);
  });
});

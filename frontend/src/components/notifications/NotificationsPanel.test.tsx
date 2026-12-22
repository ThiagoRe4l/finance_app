/**
 * Tela de notificações (`docs/pwa-notificacoes.md` → N-3, N-5 e Parte C).
 * Escrito antes da implementação. O navegador e a API são simulados.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { NotificationsPanel } from "./NotificationsPanel";
import type { NotificationConfig } from "@/lib/notifications";

const initial: NotificationConfig = {
  configured: true,
  public_key: "BAEC",
  month_end: true,
  closing_day: null,
  devices: 0,
};

type Setup = {
  config?: Partial<NotificationConfig>;
  permission?: NotificationPermission;
  answer?: NotificationPermission;
  subscribed?: boolean;
  supported?: boolean;
  userAgent?: string;
  fail?: Record<string, number>;
};

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
  Reflect.deleteProperty(navigator, "userAgent");
});

function setup(o: Setup = {}) {
  let config = { ...initial, ...o.config };
  const requests: { route: string; body: unknown }[] = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init?: RequestInit) => {
      const method = init?.method ?? "GET";
      const route = `${method} ${String(url).replace(/^.*\/api/, "")}`;
      const body = init?.body ? JSON.parse(String(init.body)) : undefined;
      requests.push({ route, body });
      const status = o.fail?.[route];
      if (status)
        return new Response(JSON.stringify({ detail: "falhou" }), { status });
      if (route === "PATCH /notifications") config = { ...config, ...body };
      if (route === "POST /notifications/devices")
        config = { ...config, devices: 1 };
      if (/\/(remove|test)$/.test(route))
        return new Response(null, { status: 204 });
      return new Response(JSON.stringify(config));
    }),
  );

  const requestPermission = vi.fn(async () => {
    notification.permission = o.answer ?? "granted";
    return notification.permission;
  });
  const notification = {
    permission: o.permission ?? "default",
    requestPermission,
  };
  const make = () => ({
    endpoint: "https://push/1",
    options: { applicationServerKey: new Uint8Array([4, 1, 2]).buffer },
    toJSON: () => ({
      endpoint: "https://push/1",
      keys: { p256dh: "p", auth: "a" },
    }),
    unsubscribe: async () => {
      current = null;
      return true;
    },
  });
  let current: ReturnType<typeof make> | null = o.subscribed ? make() : null;
  const registration = {
    pushManager: {
      getSubscription: async () => current,
      subscribe: async () => (current = make()),
    },
  };
  if (o.supported !== false) {
    vi.stubGlobal("Notification", notification);
    vi.stubGlobal("PushManager", class {});
    Object.defineProperty(navigator, "serviceWorker", {
      configurable: true,
      value: {
        ready: Promise.resolve(registration),
        getRegistration: async () => registration,
      },
    });
  }
  if (o.userAgent)
    Object.defineProperty(navigator, "userAgent", {
      configurable: true,
      value: o.userAgent,
    });

  render(
    <QueryClientProvider
      client={
        new QueryClient({ defaultOptions: { queries: { retry: false } } })
      }
    >
      <NotificationsPanel />
    </QueryClientProvider>,
  );
  return {
    requests,
    requestPermission,
    user: userEvent.setup(),
    sent: (route: string) =>
      requests.filter((r) => r.route === route).map((r) => r.body),
  };
}

const button = (name: string | RegExp) => screen.findByRole("button", { name });
const monthEnd = () => screen.findByRole("switch", { name: "Fim do mês" });
const closing = () =>
  screen.findByRole("switch", { name: "Fechamento da fatura" });

describe("este aparelho", () => {
  it("abrir a tela não pede permissão; o toque em Ativar pede e cadastra", async () => {
    const t = setup();
    const activate = await button("Ativar neste aparelho");
    expect(t.requestPermission).not.toHaveBeenCalled();
    await t.user.click(activate);
    await button("Desativar neste aparelho");
    expect(t.requestPermission).toHaveBeenCalledTimes(1);
    expect(t.sent("POST /notifications/devices")).toEqual([
      { endpoint: "https://push/1", keys: { p256dh: "p", auth: "a" } },
    ]);
  });

  it("permissão negada mostra como desbloquear, sem botão de ativar", async () => {
    const t = setup({ answer: "denied" });
    await t.user.click(await button("Ativar neste aparelho"));
    await screen.findByText("Avisos bloqueados");
    expect(screen.queryByRole("button", { name: /^Ativar/ })).toBeNull();
  });

  it("ativo: envia teste e desativa", async () => {
    const t = setup({
      permission: "granted",
      subscribed: true,
      config: { devices: 1 },
    });
    await t.user.click(await button("Enviar teste"));
    await waitFor(() =>
      expect(t.sent("POST /notifications/devices/test")).toEqual([
        { endpoint: "https://push/1" },
      ]),
    );
    await t.user.click(await button("Desativar neste aparelho"));
    await button("Ativar neste aparelho");
    expect(t.sent("POST /notifications/devices/remove")).toEqual([
      { endpoint: "https://push/1" },
    ]);
  });

  it("falha do teste aparece na tela", async () => {
    const t = setup({
      permission: "granted",
      subscribed: true,
      config: { devices: 1 },
      fail: { "POST /notifications/devices/test": 502 },
    });
    await t.user.click(await button("Enviar teste"));
    expect((await screen.findByRole("alert")).textContent).toMatch(/serviço/i);
  });

  it("sem suporte: explica e não oferece ativar", async () => {
    setup({ supported: false });
    await screen.findByText(/não recebe avisos/i);
    expect(screen.queryByRole("button", { name: /Ativar/ })).toBeNull();
  });

  it("iPhone fora da tela de início: ensina a instalar", async () => {
    setup({ supported: false, userAgent: "Mozilla/5.0 (iPhone; CPU)" });
    await screen.findByText(/Adicionar à Tela de Início/i);
  });

  it("servidor sem chaves: avisa e as preferências continuam", async () => {
    setup({ config: { configured: false, public_key: null } });
    await screen.findByText(/ainda não foram ligados no servidor/i);
    expect(screen.queryByRole("button", { name: /Ativar/ })).toBeNull();
    await monthEnd();
  });
});

describe("o que avisar", () => {
  it("fim do mês: desligar envia month_end false", async () => {
    const t = setup();
    const toggle = await monthEnd();
    expect(toggle.getAttribute("aria-checked")).toBe("true");
    await t.user.click(toggle);
    await waitFor(() =>
      expect(toggle.getAttribute("aria-checked")).toBe("false"),
    );
    expect(t.sent("PATCH /notifications")).toEqual([{ month_end: false }]);
  });

  it("fatura: ligar mostra o dia e só grava depois de escolher", async () => {
    const t = setup();
    expect(await closing()).toBeTruthy();
    expect(screen.queryByRole("combobox")).toBeNull();
    await t.user.click(await closing());
    const day = await screen.findByRole("combobox", {
      name: "Dia do fechamento",
    });
    expect(
      screen.getByText(/em mês mais curto, vale o último dia/i),
    ).toBeTruthy();
    expect(t.sent("PATCH /notifications")).toEqual([]);

    await t.user.click(day);
    expect(screen.getAllByRole("option")).toHaveLength(31);
    await t.user.click(screen.getByRole("option", { name: "Dia 31" }));
    await waitFor(() =>
      expect(t.sent("PATCH /notifications")).toEqual([{ closing_day: 31 }]),
    );
  });

  it("fatura: desligar envia closing_day null e esconde o dia", async () => {
    const t = setup({ config: { closing_day: 10 } });
    await t.user.click(await closing());
    await waitFor(() => expect(screen.queryByRole("combobox")).toBeNull());
    expect(t.sent("PATCH /notifications")).toEqual([{ closing_day: null }]);
  });

  it("fatura: desistir antes de escolher o dia não chama o servidor", async () => {
    const t = setup();
    await t.user.click(await closing());
    await screen.findByRole("combobox");
    await t.user.click(await closing());
    expect(screen.queryByRole("combobox")).toBeNull();
    expect(t.sent("PATCH /notifications")).toEqual([]);
  });

  it("falha ao salvar: avisa e o interruptor não muda", async () => {
    const t = setup({ fail: { "PATCH /notifications": 500 } });
    const toggle = await monthEnd();
    await t.user.click(toggle);
    await screen.findByRole("alert");
    expect(toggle.getAttribute("aria-checked")).toBe("true");
  });
});

describe("carregando e erro", () => {
  it("anuncia o carregamento", () => {
    setup();
    expect(screen.getByRole("status").textContent).toMatch(/carregando/i);
  });

  it("erro ao carregar oferece tentar de novo", async () => {
    const fail: Record<string, number> = { "GET /notifications": 500 };
    const t = setup({ fail });
    await screen.findByText(/não foi possível carregar/i);
    delete fail["GET /notifications"];
    await t.user.click(await button("Tentar novamente"));
    await monthEnd();
  });
});

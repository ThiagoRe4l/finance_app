/**
 * Comportamento do `public/sw.js` (PWA-1 e N-3, `docs/pwa-notificacoes.md`).
 *
 * Escrito antes da implementação. O arquivo é carregado como está, com `self`,
 * `caches` e `fetch` falsos, e cada teste dispara o evento que o navegador
 * dispararia. Buscar texto no arquivo não provaria que `/api` fica de fora.
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

const SOURCE = readFileSync(
  fileURLToPath(new URL("../../public/sw.js", import.meta.url)),
  "utf8",
);
const ORIGIN = "https://fisco.test";

type Handler = (event: Record<string, unknown>) => void;
type Sub = {
  endpoint: string;
  options?: { applicationServerKey: unknown };
  toJSON: () => Record<string, unknown>;
};
type Win = { url: string; focus: () => Promise<unknown> };

const subscription = (endpoint: string, key?: unknown): Sub => ({
  endpoint,
  options: { applicationServerKey: key },
  toJSON: () => ({
    endpoint,
    expirationTime: null,
    keys: { p256dh: "p", auth: "a" },
  }),
});

function load({
  online = true,
  windows = [] as Win[],
  cacheNames = [] as string[],
  api = {} as Record<string, { status?: number; body?: unknown }>,
} = {}) {
  const handlers: Record<string, Handler> = {};
  const stores = new Map<string, Map<string, Response>>(
    cacheNames.map((name) => [name, new Map()]),
  );
  const log = {
    fetched: [] as { url: string; init?: RequestInit }[],
    shown: [] as { title: string; options: NotificationOptions }[],
    opened: [] as string[],
    subscribed: [] as unknown[],
    skipped: 0,
    claimed: 0,
  };
  const pathOf = (input: string | { url: string }) =>
    new URL(typeof input === "string" ? input : input.url, ORIGIN).pathname;

  const fetchFake = async (
    input: string | { url: string },
    init?: RequestInit,
  ) => {
    const url = pathOf(input);
    log.fetched.push({ url, init });
    if (!online) throw new TypeError("Failed to fetch");
    const reply = api[url];
    return new Response(
      reply?.body === undefined ? `rede:${url}` : JSON.stringify(reply.body),
      { status: reply?.status ?? 200 },
    );
  };

  const caches = {
    open: async (name: string) => {
      if (!stores.has(name)) stores.set(name, new Map());
      const store = stores.get(name)!;
      return {
        addAll: async (requests: (string | Request)[]) => {
          for (const r of requests) {
            const url = pathOf(r as { url: string });
            store.set(url, new Response(`cache:${url}`));
          }
        },
        put: async (r: string | { url: string }, response: Response) => {
          store.set(pathOf(r), response);
        },
        match: async (r: string | { url: string }) =>
          store.get(pathOf(r))?.clone(),
      };
    },
    match: async (r: string | { url: string }) => {
      for (const store of stores.values()) {
        const hit = store.get(pathOf(r));
        if (hit) return hit.clone();
      }
      return undefined;
    },
    keys: async () => [...stores.keys()],
    delete: async (name: string) => stores.delete(name),
  };

  const self = {
    location: new URL(`${ORIGIN}/sw.js`),
    addEventListener: (type: string, fn: Handler) => (handlers[type] = fn),
    skipWaiting: async () => void log.skipped++,
    clients: {
      claim: async () => void log.claimed++,
      matchAll: async () => windows,
      openWindow: async (url: string) => void log.opened.push(url),
    },
    registration: {
      showNotification: async (title: string, options: NotificationOptions) =>
        void log.shown.push({ title, options }),
      pushManager: {
        subscribe: async (options: unknown) => {
          log.subscribed.push(options);
          return subscription("https://fcm.googleapis.com/novo");
        },
      },
    },
  };

  // `Request` do Node não aceita URL relativa, que no navegador vale.
  class RelativeRequest extends Request {
    constructor(input: string, init?: RequestInit) {
      super(new URL(input, ORIGIN), init);
    }
  }

  new Function("self", "caches", "fetch", "Request", SOURCE)(
    self,
    caches,
    fetchFake,
    RelativeRequest,
  );

  /** Dispara o evento e espera o `waitUntil`/`respondWith`. */
  async function fire(type: string, event: Record<string, unknown> = {}) {
    assert.ok(handlers[type], `sw.js não trata "${type}"`);
    let response: Promise<Response> | undefined;
    const waits: Promise<unknown>[] = [];
    handlers[type]({
      ...event,
      waitUntil: (p: Promise<unknown>) => waits.push(p),
      respondWith: (p: Promise<Response>) => (response = Promise.resolve(p)),
    });
    await Promise.all(waits);
    return response;
  }

  const request = (url: string, init: Record<string, unknown> = {}) =>
    fire("fetch", {
      request: {
        url: new URL(url, ORIGIN).href,
        method: "GET",
        mode: "cors",
        ...init,
      },
    });

  return { fire, request, log, stores };
}

const navigate = { mode: "navigate" };

// ── PWA-1: cache ─────────────────────────────────────────────────────────

test("instalação: guarda só a página sem conexão e o ícone dela", async () => {
  const sw = load();
  await sw.fire("install");
  assert.deepEqual(
    [...sw.stores.values()].map((s) => [...s.keys()].sort()),
    [["/icon-192.png", "/offline.html"]],
  );
});

test("ativação: apaga os caches antigos do Fisco e assume as abas abertas", async () => {
  const sw = load({ cacheNames: ["fisco-offline-antigo", "de-outro"] });
  await sw.fire("install");
  await sw.fire("activate");
  const names = [...sw.stores.keys()];
  assert.ok(!names.includes("fisco-offline-antigo"));
  assert.ok(names.includes("de-outro"));
  assert.equal(names.length, 2);
  assert.equal(sw.log.claimed, 1);
});

for (const [name, url, init] of [
  ["leitura da API", "/api/dashboard/summary", {}],
  ["escrita na API", "/api/transactions", { method: "POST" }],
  ["navegação direta para a API", "/api/docs", navigate],
  ["asset com hash", "/assets/index-abc.js", {}],
  ["outra origem", "https://accounts.google.com/gsi/client", {}],
  ["ícone com o mesmo nome em outra origem", "https://x.test/icon-192.png", {}],
  ["formulário enviado por POST", "/", { method: "POST", mode: "navigate" }],
  ["busca do aviso de versão nova", "/", {}],
] as const) {
  test(`não intercepta: ${name}`, async () => {
    const sw = load();
    await sw.fire("install");
    assert.equal(await sw.request(url, init), undefined);
  });
}

test("navegação com rede: devolve a rede e não guarda a página", async () => {
  const sw = load();
  await sw.fire("install");
  const response = await sw.request("/transacoes", navigate);
  assert.equal(await response?.text(), "rede:/transacoes");
  assert.deepEqual(
    [...sw.stores.values()].flatMap((s) => [...s.keys()]).sort(),
    ["/icon-192.png", "/offline.html"],
  );
});

test("navegação sem rede: mostra a página sem conexão", async () => {
  const sw = load({ online: false });
  await sw.fire("install");
  const response = await sw.request("/transacoes", navigate);
  assert.equal(await response?.text(), "cache:/offline.html");
});

test("sem rede, o ícone da página sem conexão vem do cache", async () => {
  const sw = load({ online: false });
  await sw.fire("install");
  const response = await sw.request("/icon-192.png");
  assert.equal(await response?.text(), "cache:/icon-192.png");
});

// ── push ─────────────────────────────────────────────────────────────────

const push = (value: unknown) => ({
  data: {
    json: () => (typeof value === "string" ? JSON.parse(value) : value),
  },
});

test("push: mostra título, texto, tag e guarda a url", async () => {
  const sw = load();
  await sw.fire(
    "push",
    push({
      title: "Fim do mês",
      body: "Revise.",
      tag: "mes",
      url: "/relatorios",
    }),
  );
  const [{ title, options }] = sw.log.shown;
  assert.equal(title, "Fim do mês");
  assert.equal(options.body, "Revise.");
  assert.equal(options.tag, "mes");
  assert.equal(options.icon, "/icon-192.png");
  assert.equal(options.badge, "/badge-72.png");
  assert.deepEqual(options.data, { url: "/relatorios" });
});

for (const [name, event] of [
  ["sem corpo", { data: null }],
  ["com corpo que não é JSON", push("{quebrado")],
  ["com JSON que não é objeto", push("null")],
] as const) {
  test(`push ${name}: ainda mostra um aviso (o navegador pune push mudo)`, async () => {
    const sw = load();
    await sw.fire("push", event);
    assert.equal(sw.log.shown.length, 1);
    assert.equal(sw.log.shown[0].title, "Fisco");
  });
}

// ── notificationclick ────────────────────────────────────────────────────

function click(url: unknown) {
  const notification = {
    data: { url },
    closed: false,
    close() {
      this.closed = true;
    },
  };
  return { notification };
}

const win = (url: string, onFocus: () => void, fails = false): Win => ({
  url,
  focus: async () => {
    if (fails) throw new TypeError("Not allowed to focus");
    onFocus();
  },
});

test("clique: com o app aberto, foca a janela e não abre outra", async () => {
  let focused = 0;
  const sw = load({ windows: [win(`${ORIGIN}/`, () => focused++)] });
  const event = click("/relatorios");
  await sw.fire("notificationclick", event);
  assert.equal(focused, 1);
  assert.deepEqual(sw.log.opened, []);
  assert.equal(event.notification.closed, true);
});

test("clique: entre várias janelas, prefere a que já está na página do aviso", async () => {
  const focused: string[] = [];
  const sw = load({
    windows: ["/", "/relatorios"].map((p) =>
      win(ORIGIN + p, () => focused.push(p)),
    ),
  });
  await sw.fire("notificationclick", click("/relatorios"));
  assert.deepEqual(focused, ["/relatorios"]);
});

test("clique: com o app fechado, abre a url do aviso", async () => {
  const sw = load();
  await sw.fire("notificationclick", click("/relatorios?period=2026-12"));
  assert.deepEqual(sw.log.opened, [`${ORIGIN}/relatorios?period=2026-12`]);
});

test("clique: se a janela não aceita foco, abre a url", async () => {
  const sw = load({ windows: [win(`${ORIGIN}/`, () => {}, true)] });
  await sw.fire("notificationclick", click("/relatorios"));
  assert.deepEqual(sw.log.opened, [`${ORIGIN}/relatorios`]);
});

for (const url of [
  "https://malicioso.test/",
  "//malicioso.test/",
  "javascript:alert(1)",
  "http://[",
  undefined,
  42,
]) {
  test(`clique: url ${String(url)} nunca sai do site, abre o início`, async () => {
    const sw = load();
    await sw.fire("notificationclick", click(url));
    assert.deepEqual(sw.log.opened, [`${ORIGIN}/`]);
  });
}

// ── pushsubscriptionchange ───────────────────────────────────────────────

const posted = (sw: ReturnType<typeof load>) =>
  sw.log.fetched
    .filter((f) => f.init?.method === "POST")
    .map((f) => ({
      url: f.url,
      credentials: f.init?.credentials,
      type: new Headers(f.init?.headers).get("content-type"),
      body: JSON.parse(String(f.init?.body)),
    }));

const device = (endpoint: string) => [
  {
    url: "/api/notifications/devices",
    credentials: "same-origin",
    type: "application/json",
    body: { endpoint, keys: { p256dh: "p", auth: "a" } },
  },
];

test("inscrição trocada: inscreve com a mesma chave e avisa o servidor com o cookie", async () => {
  const sw = load();
  await sw.fire("pushsubscriptionchange", {
    oldSubscription: subscription("https://fcm.googleapis.com/velho", "CHAVE"),
    newSubscription: null,
  });
  assert.deepEqual(sw.log.subscribed, [
    { userVisibleOnly: true, applicationServerKey: "CHAVE" },
  ]);
  assert.deepEqual(posted(sw), device("https://fcm.googleapis.com/novo"));
});

test("inscrição trocada: se o navegador já inscreveu de novo, só avisa o servidor", async () => {
  const sw = load();
  await sw.fire("pushsubscriptionchange", {
    oldSubscription: null,
    newSubscription: subscription("https://fcm.googleapis.com/pronto"),
  });
  assert.deepEqual(sw.log.subscribed, []);
  assert.deepEqual(posted(sw), device("https://fcm.googleapis.com/pronto"));
});

test("inscrição trocada sem a antiga: pega a chave pública no servidor", async () => {
  const sw = load({
    api: { "/api/notifications": { body: { public_key: "DO-SERVIDOR" } } },
  });
  await sw.fire("pushsubscriptionchange", {});
  assert.deepEqual(sw.log.subscribed, [
    { userVisibleOnly: true, applicationServerKey: "DO-SERVIDOR" },
  ]);
  assert.equal(posted(sw).length, 1);
});

test("inscrição trocada sem sessão: não inscreve sem chave", async () => {
  const sw = load({
    api: { "/api/notifications": { status: 401, body: { detail: "x" } } },
  });
  await sw.fire("pushsubscriptionchange", {});
  assert.deepEqual(sw.log.subscribed, []);
  assert.deepEqual(posted(sw), []);
});

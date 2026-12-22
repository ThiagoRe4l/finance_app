/**
 * Inscrição de push do aparelho (`docs/pwa-notificacoes.md` → N-5 e Parte C).
 * Escrito antes da implementação.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { ApiError } from "./api-error.ts";
import type { NotificationConfig } from "./notifications.ts";
import {
  PushError,
  devicePayload,
  disableDevice,
  enableDevice,
  isSameKey,
  pushSupport,
  readDevice,
  sendTest,
  vapidKeyToBytes,
  workerReady,
  type PushErrorCode,
  type SupportEnv,
  type WorkerContainer,
} from "./push.ts";

const KEY = "BAEC_-8"; // base64url sem preenchimento: 04 01 02 ff ef
const KEY_BYTES = [4, 1, 2, 255, 239];
const OTHER_KEY = "BAEC";

const config: NotificationConfig = {
  configured: true,
  public_key: KEY,
  month_end: true,
  closing_day: null,
  devices: 1,
};

/** Navegador e servidor de mentira, que anotam a ordem do que foi chamado. */
function world(
  opts: {
    subscribedWith?: string;
    registerError?: Error;
    removeError?: Error;
    testErrors?: Error[];
    subscribeError?: Error;
    unsubscribeResult?: boolean;
  } = {},
) {
  const calls: string[] = [];
  let count = 0;
  let current: PushSubscription | null = null;
  const make = (bytes: Uint8Array<ArrayBuffer>) => {
    const endpoint = `https://push/${++count}`;
    return {
      endpoint,
      options: { applicationServerKey: bytes.buffer },
      toJSON: () => ({ endpoint, keys: { p256dh: "p", auth: "a" } }),
      unsubscribe: async () => {
        calls.push(`unsubscribe ${endpoint}`);
        if (opts.unsubscribeResult === false) return false;
        current = null;
        return true;
      },
    } as unknown as PushSubscription;
  };
  if (opts.subscribedWith)
    current = make(
      new Uint8Array(Buffer.from(opts.subscribedWith, "base64url")),
    );
  const registration = {
    pushManager: {
      getSubscription: async () => current,
      subscribe: async (o: PushSubscriptionOptionsInit) => {
        calls.push(`subscribe visible=${o.userVisibleOnly}`);
        if (opts.subscribeError) throw opts.subscribeError;
        current = make(o.applicationServerKey as Uint8Array<ArrayBuffer>);
        return current;
      },
    },
  } as unknown as ServiceWorkerRegistration;
  const container: WorkerContainer = {
    ready: Promise.resolve(registration),
    getRegistration: async () => registration,
  };
  const testErrors = [...(opts.testErrors ?? [])];
  const server = {
    register: async (d: { endpoint: string }) => {
      calls.push(`register ${d.endpoint}`);
      if (opts.registerError) throw opts.registerError;
      return { ...config, devices: 1 };
    },
    remove: async (endpoint: string) => {
      calls.push(`remove ${endpoint}`);
      if (opts.removeError) throw opts.removeError;
    },
    test: async (endpoint: string) => {
      calls.push(`test ${endpoint}`);
      const error = testErrors.shift();
      if (error) throw error;
    },
  };
  return { calls, container, server, subscription: () => current };
}

const code = (expected: PushErrorCode) => (error: unknown) =>
  error instanceof PushError && error.code === expected;

const granted = () => Promise.resolve<NotificationPermission>("granted");

// ── Suporte ──────────────────────────────────────────────────────────────

const env: SupportEnv = {
  hasServiceWorker: true,
  hasPushManager: true,
  hasNotification: true,
  userAgent: "Mozilla/5.0 (Linux; Android 15) Chrome/140",
  maxTouchPoints: 5,
  standalone: false,
};
const none = {
  hasServiceWorker: true,
  hasPushManager: false,
  hasNotification: false,
};
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)";
const MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)";

test("suporte: com as três APIs, funciona", () => {
  assert.equal(pushSupport(env), "ok");
});

test("suporte: falta qualquer uma das APIs, não funciona", () => {
  for (const key of [
    "hasServiceWorker",
    "hasPushManager",
    "hasNotification",
  ] as const)
    assert.equal(pushSupport({ ...env, [key]: false }), "unsupported", key);
});

test("suporte: iPhone na aba do navegador pede para instalar", () => {
  assert.equal(
    pushSupport({ ...env, ...none, userAgent: IPHONE }),
    "ios-install",
  );
});

test("suporte: iPad se apresenta como Mac, mas tem toque", () => {
  const ipad = { ...env, ...none, userAgent: MAC };
  assert.equal(pushSupport({ ...ipad, maxTouchPoints: 5 }), "ios-install");
  assert.equal(pushSupport({ ...ipad, maxTouchPoints: 0 }), "unsupported");
});

test("suporte: iPhone já instalado e sem push é versão antiga, não falta instalar", () => {
  assert.equal(
    pushSupport({ ...env, ...none, userAgent: IPHONE, standalone: true }),
    "unsupported",
  );
});

// ── Chave ────────────────────────────────────────────────────────────────

test("chave VAPID: base64url sem preenchimento vira bytes", () => {
  assert.deepEqual([...vapidKeyToBytes(KEY)], KEY_BYTES);
});

test("mesma chave: compara os bytes; navegador que não informa conta como igual", () => {
  const bytes = new Uint8Array(KEY_BYTES).buffer;
  assert.equal(isSameKey(bytes, KEY), true);
  assert.equal(isSameKey(bytes, OTHER_KEY), false);
  assert.equal(isSameKey(new Uint8Array([4, 1, 2, 255, 0]).buffer, KEY), false);
  assert.equal(isSameKey(null, KEY), true);
});

// ── Service worker e corpo ───────────────────────────────────────────────

test("service worker que nunca fica pronto desiste no tempo limite", async () => {
  const container = {
    ready: new Promise<ServiceWorkerRegistration>(() => {}),
    getRegistration: async () => undefined,
  };
  await assert.rejects(workerReady(container, 10), code("no-worker"));
});

test("corpo do cadastro: só endpoint e as duas chaves", () => {
  const sub = {
    toJSON: () => ({
      endpoint: "https://push/1",
      expirationTime: null,
      keys: { p256dh: "p", auth: "a" },
    }),
  } as unknown as PushSubscription;
  assert.deepEqual(devicePayload(sub), {
    endpoint: "https://push/1",
    keys: { p256dh: "p", auth: "a" },
  });
});

test("corpo do cadastro: inscrição sem chaves é recusada", () => {
  const sub = {
    toJSON: () => ({ endpoint: "https://push/1" }),
  } as unknown as PushSubscription;
  assert.throws(() => devicePayload(sub), code("subscribe-failed"));
});

// ── Ativar ───────────────────────────────────────────────────────────────

test("ativar: inscreve no navegador e cadastra no servidor", async () => {
  const w = world();
  const result = await enableDevice({
    ...w,
    permission: granted(),
    publicKey: KEY,
  });
  assert.deepEqual(w.calls, [
    "subscribe visible=true",
    "register https://push/1",
  ]);
  assert.equal(result.devices, 1);
});

test("ativar: permissão negada ou ignorada não inscreve nada", async () => {
  for (const [answer, expected] of [
    ["denied", "denied"],
    ["default", "dismissed"],
  ] as const) {
    const w = world();
    await assert.rejects(
      enableDevice({
        ...w,
        permission: Promise.resolve<NotificationPermission>(answer),
        publicKey: KEY,
      }),
      code(expected),
    );
    assert.deepEqual(w.calls, []);
  }
});

test("ativar: falha no servidor desfaz a inscrição do navegador", async () => {
  const w = world({ registerError: new Error("fora do ar") });
  await assert.rejects(
    enableDevice({ ...w, permission: granted(), publicKey: KEY }),
    /fora do ar/,
  );
  assert.equal(w.subscription(), null);
});

test("ativar: recusa do navegador vira erro próprio", async () => {
  const w = world({ subscribeError: new Error("AbortError") });
  await assert.rejects(
    enableDevice({ ...w, permission: granted(), publicKey: KEY }),
    code("subscribe-failed"),
  );
});

// ── Desativar ────────────────────────────────────────────────────────────

test("desativar: navegador primeiro, servidor depois", async () => {
  const w = world({ subscribedWith: KEY });
  await disableDevice(w);
  assert.deepEqual(w.calls, [
    "unsubscribe https://push/1",
    "remove https://push/1",
  ]);
});

test("desativar: falha do servidor não é erro, os avisos já pararam", async () => {
  const w = world({ subscribedWith: KEY, removeError: new Error("x") });
  await disableDevice(w);
  assert.equal(w.subscription(), null);
});

test("desativar: se o navegador não cancelar, avisa e não mexe no servidor", async () => {
  const w = world({ subscribedWith: KEY, unsubscribeResult: false });
  await assert.rejects(disableDevice(w), code("unsubscribe-failed"));
  assert.deepEqual(w.calls, ["unsubscribe https://push/1"]);
});

// ── Enviar teste ─────────────────────────────────────────────────────────

const http = (status: number) => new ApiError("x", status);

test("teste: 404 reenvia a inscrição e tenta mais uma vez", async () => {
  const w = world({ subscribedWith: KEY, testErrors: [http(404)] });
  await sendTest(w);
  assert.deepEqual(w.calls, [
    "test https://push/1",
    "register https://push/1",
    "test https://push/1",
  ]);
});

test("teste: 404 de novo para por aí", async () => {
  const w = world({ subscribedWith: KEY, testErrors: [http(404), http(404)] });
  await assert.rejects(sendTest(w), ApiError);
  assert.equal(w.calls.length, 3);
});

test("teste: 410 cancela a inscrição vencida do navegador", async () => {
  const w = world({ subscribedWith: KEY, testErrors: [http(410)] });
  await assert.rejects(sendTest(w), code("expired"));
  assert.equal(w.subscription(), null);
});

test("teste: 502 mantém a inscrição", async () => {
  const w = world({ subscribedWith: KEY, testErrors: [http(502)] });
  await assert.rejects(sendTest(w), ApiError);
  assert.notEqual(w.subscription(), null);
});

// ── Estado do aparelho ───────────────────────────────────────────────────

const base = {
  config,
  support: "ok" as const,
  permission: "granted" as const,
};

test("estado: servidor sem chaves vence todos os outros", async () => {
  const w = world();
  for (const c of [
    { ...config, configured: false },
    { ...config, public_key: null },
  ]) {
    const r = await readDevice({
      ...w,
      config: c,
      support: "ios-install",
      permission: "denied",
    });
    assert.equal(r.device, "not-configured");
  }
});

test("estado: suporte, bloqueio, desativado e ativo", async () => {
  const off = world();
  const on = world({ subscribedWith: KEY });
  const read = async (o: Partial<Parameters<typeof readDevice>[0]>, w = off) =>
    (await readDevice({ ...base, ...w, ...o })).device;
  assert.equal(await read({ support: "unsupported" }), "unsupported");
  assert.equal(await read({ support: "ios-install" }), "ios-install");
  assert.equal(await read({ permission: "denied" }), "blocked");
  assert.equal(await read({ permission: "default" }), "off");
  assert.equal(await read({}), "off");
  assert.equal(await read({}, on), "on");
  assert.deepEqual(off.calls, []);
});

test("estado: sem service worker registrado é desativado, sem esperar", async () => {
  const container = {
    ready: new Promise<ServiceWorkerRegistration>(() => {}),
    getRegistration: async () => undefined,
  };
  const r = await readDevice({ ...base, ...world(), container });
  assert.equal(r.device, "off");
});

// O servidor pode ter este aparelho no nome de outra pessoa (troca de conta) ou
// ter perdido o reenvio do service worker; `devices` não diz qual é qual.
test("estado: inscrito aqui sempre reenvia, mesmo com aparelhos no servidor", async () => {
  const w = world({ subscribedWith: KEY });
  const r = await readDevice({ ...base, ...w });
  assert.deepEqual(w.calls, ["register https://push/1"]);
  assert.equal(r.device, "on");
  assert.equal(r.config.devices, 1);
});

test("estado: chave do servidor mudou, refaz a inscrição e tira a antiga", async () => {
  const w = world({ subscribedWith: OTHER_KEY });
  const r = await readDevice({ ...base, ...w });
  assert.equal(r.device, "on");
  assert.deepEqual(w.calls, [
    "unsubscribe https://push/1",
    "remove https://push/1",
    "subscribe visible=true",
    "register https://push/2",
  ]);
});

test("estado: reenvio que falha não derruba a tela nem cancela a inscrição", async () => {
  const w = world({ subscribedWith: KEY, registerError: new Error("x") });
  const r = await readDevice({ ...base, ...w });
  assert.equal(r.device, "error");
  assert.notEqual(w.subscription(), null);
});

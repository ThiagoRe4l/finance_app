/**
 * Inscrição de push deste aparelho (`docs/pwa-notificacoes.md` → Parte C).
 *
 * Navegador e servidor chegam por parâmetro: é o que deixa a regra testável no
 * runner do Node. Só `readSupportEnv` toca em `window`.
 */
import { ApiError } from "./api-error.ts";
import type { NotificationConfig } from "./notifications.ts";

export type PushSupport = "ok" | "ios-install" | "unsupported";

export type SupportEnv = {
  hasServiceWorker: boolean;
  hasPushManager: boolean;
  hasNotification: boolean;
  userAgent: string;
  maxTouchPoints: number;
  standalone: boolean;
};

export type DeviceState =
  | "not-configured"
  | "unsupported"
  | "ios-install"
  | "blocked"
  | "off"
  | "on"
  | "error";

export type PushErrorCode =
  | "denied"
  | "dismissed"
  | "no-worker"
  | "subscribe-failed"
  | "unsubscribe-failed"
  | "expired";

export class PushError extends Error {
  code: PushErrorCode;
  constructor(code: PushErrorCode) {
    super(code);
    this.name = "PushError";
    this.code = code;
  }
}

export type DevicePayload = {
  endpoint: string;
  keys: { p256dh: string; auth: string };
};

export type PushServer = {
  register: (device: DevicePayload) => Promise<NotificationConfig>;
  remove: (endpoint: string) => Promise<void>;
  test: (endpoint: string) => Promise<void>;
};

export type WorkerContainer = Pick<
  ServiceWorkerContainer,
  "ready" | "getRegistration"
>;

const WORKER_TIMEOUT_MS = 10_000;

// ── Suporte ──────────────────────────────────────────────────────────────

/**
 * No iPhone e no iPad o push só existe com o app na tela de início: na aba do
 * navegador as APIs faltam. O iPad se apresenta como Mac; o toque o denuncia.
 */
export function pushSupport(env: SupportEnv): PushSupport {
  if (env.hasServiceWorker && env.hasPushManager && env.hasNotification)
    return "ok";
  const isIos =
    /iPhone|iPad|iPod/.test(env.userAgent) ||
    (env.userAgent.includes("Macintosh") && env.maxTouchPoints > 1);
  return isIos && !env.standalone ? "ios-install" : "unsupported";
}

export function readSupportEnv(): SupportEnv {
  return {
    hasServiceWorker: "serviceWorker" in navigator,
    hasPushManager: "PushManager" in window,
    hasNotification: "Notification" in window,
    userAgent: navigator.userAgent,
    maxTouchPoints: navigator.maxTouchPoints ?? 0,
    standalone:
      window.matchMedia("(display-mode: standalone)").matches ||
      (navigator as { standalone?: boolean }).standalone === true,
  };
}

// ── Chave do servidor (VAPID) ────────────────────────────────────────────

/** Base64url (como a API manda) para os bytes que o `subscribe` pede. */
export function vapidKeyToBytes(key: string): Uint8Array<ArrayBuffer> {
  const binary = atob(key.replace(/-/g, "+").replace(/_/g, "/"));
  return Uint8Array.from(binary, (ch) => ch.charCodeAt(0));
}

/**
 * Navegador que não informa a chave da inscrição conta como igual: tratar como
 * diferente refaria a inscrição a cada abertura da tela.
 */
export function isSameKey(
  current: ArrayBuffer | null | undefined,
  publicKey: string,
): boolean {
  if (!current) return true;
  const a = new Uint8Array(current);
  const b = vapidKeyToBytes(publicKey);
  return a.length === b.length && a.every((byte, i) => byte === b[i]);
}

// ── Inscrição ────────────────────────────────────────────────────────────

/** `ready` nunca rejeita: sem service worker registrado, espera para sempre. */
export async function workerReady(
  container: WorkerContainer,
  timeoutMs = WORKER_TIMEOUT_MS,
): Promise<ServiceWorkerRegistration> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  const timeout = new Promise<never>((_, reject) => {
    timer = setTimeout(() => reject(new PushError("no-worker")), timeoutMs);
  });
  try {
    return await Promise.race([container.ready, timeout]);
  } finally {
    clearTimeout(timer);
  }
}

export function devicePayload(sub: PushSubscription): DevicePayload {
  const { endpoint, keys } = sub.toJSON();
  if (!endpoint || !keys?.p256dh || !keys.auth)
    throw new PushError("subscribe-failed");
  return { endpoint, keys: { p256dh: keys.p256dh, auth: keys.auth } };
}

/** `getRegistration` responde na hora; `ready` esperaria o que talvez não venha. */
async function currentSubscription(
  container: WorkerContainer,
): Promise<PushSubscription | null> {
  const registration = await container.getRegistration();
  return (await registration?.pushManager.getSubscription()) ?? null;
}

async function cancel(sub: PushSubscription): Promise<void> {
  const cancelled = await sub.unsubscribe().catch(() => false);
  if (!cancelled) throw new PushError("unsubscribe-failed");
}

/** Cancela no navegador e, como cortesia, no servidor (ver `disableDevice`). */
async function drop(sub: PushSubscription, server: PushServer) {
  const { endpoint } = sub;
  await cancel(sub);
  await server.remove(endpoint).catch(() => {});
}

async function subscribeAndRegister(
  publicKey: string,
  container: WorkerContainer,
  server: PushServer,
  timeoutMs?: number,
): Promise<NotificationConfig> {
  const { pushManager } = await workerReady(container, timeoutMs);
  // O navegador recusa inscrever com outra chave por cima de uma inscrição.
  const previous = await pushManager.getSubscription();
  if (previous && !isSameKey(previous.options.applicationServerKey, publicKey))
    await drop(previous, server);

  const sub = await pushManager
    .subscribe({
      userVisibleOnly: true,
      applicationServerKey: vapidKeyToBytes(publicKey),
    })
    .catch(() => {
      throw new PushError("subscribe-failed");
    });
  try {
    return await server.register(devicePayload(sub));
  } catch (error) {
    // Inscrito só no navegador, a tela diria "ativo" sem o servidor saber.
    await sub.unsubscribe().catch(() => false);
    throw error;
  }
}

/**
 * `permission` já vem pedida: o Safari exige `requestPermission()` direto no
 * toque, antes de qualquer `await`.
 */
export async function enableDevice({
  permission,
  publicKey,
  container,
  server,
  timeoutMs,
}: {
  permission: Promise<NotificationPermission>;
  publicKey: string;
  container: WorkerContainer;
  server: PushServer;
  timeoutMs?: number;
}): Promise<NotificationConfig> {
  const answer = await permission;
  if (answer !== "granted")
    throw new PushError(answer === "denied" ? "denied" : "dismissed");
  return subscribeAndRegister(publicKey, container, server, timeoutMs);
}

/**
 * Navegador primeiro: os avisos param mesmo com o servidor fora. A inscrição
 * que sobrar lá responde 410 no próximo envio e é apagada (N-2).
 */
export async function disableDevice({
  container,
  server,
}: {
  container: WorkerContainer;
  server: PushServer;
}): Promise<void> {
  const sub = await currentSubscription(container);
  if (sub) await drop(sub, server);
}

export async function sendTest({
  container,
  server,
}: {
  container: WorkerContainer;
  server: PushServer;
}): Promise<void> {
  const sub = await currentSubscription(container);
  if (!sub) throw new PushError("expired");
  try {
    await server.test(sub.endpoint);
  } catch (error) {
    const status = error instanceof ApiError ? error.status : undefined;
    if (status === 410) {
      await sub.unsubscribe().catch(() => false);
      throw new PushError("expired");
    }
    if (status !== 404) throw error;
    // O servidor não conhece este aparelho: cadastra e tenta uma vez mais.
    await server.register(devicePayload(sub));
    await server.test(sub.endpoint);
  }
}

// ── Estado do aparelho ───────────────────────────────────────────────────

/**
 * O que a tela mostra, consertando o que dá sem perguntar nada: a permissão já
 * foi dada, então refazer ou reenviar a inscrição não abre pedido.
 */
export async function readDevice({
  config,
  support,
  permission,
  container,
  server,
  timeoutMs,
}: {
  config: NotificationConfig;
  support: PushSupport;
  permission: NotificationPermission;
  container: WorkerContainer | undefined;
  server: PushServer;
  timeoutMs?: number;
}): Promise<{ config: NotificationConfig; device: DeviceState }> {
  if (!config.configured || !config.public_key)
    return { config, device: "not-configured" };
  if (support !== "ok") return { config, device: support };
  if (permission === "denied") return { config, device: "blocked" };
  if (permission !== "granted" || !container) return { config, device: "off" };

  try {
    const sub = await currentSubscription(container);
    if (!sub) return { config, device: "off" };
    if (!isSameKey(sub.options.applicationServerKey, config.public_key))
      return {
        config: await subscribeAndRegister(
          config.public_key,
          container,
          server,
          timeoutMs,
        ),
        device: "on",
      };
    // Sempre: a inscrição pode estar no nome de quem usou o app antes, e o
    // contrato não diz se *este* aparelho está cadastrado. É idempotente.
    return { config: await server.register(devicePayload(sub)), device: "on" };
  } catch {
    return { config, device: "error" };
  }
}

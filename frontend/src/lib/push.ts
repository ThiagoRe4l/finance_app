/** Inscrição de push deste aparelho (`docs/pwa-notificacoes.md` → Parte C). */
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

const todo = (): never => {
  throw new Error("não implementado");
};

export const pushSupport = (_env: SupportEnv): PushSupport => todo();
export const vapidKeyToBytes = (_key: string): Uint8Array<ArrayBuffer> =>
  todo();
export const isSameKey = (
  _current: ArrayBuffer | null | undefined,
  _publicKey: string,
): boolean => todo();
export const workerReady = async (
  _container: WorkerContainer,
  _timeoutMs?: number,
): Promise<ServiceWorkerRegistration> => todo();
export const devicePayload = (_sub: PushSubscription): DevicePayload => todo();
export const enableDevice = async (_deps: {
  permission: Promise<NotificationPermission>;
  publicKey: string;
  container: WorkerContainer;
  server: PushServer;
  timeoutMs?: number;
}): Promise<NotificationConfig> => todo();
export const disableDevice = async (_deps: {
  container: WorkerContainer;
  server: PushServer;
}): Promise<void> => todo();
export const sendTest = async (_deps: {
  container: WorkerContainer;
  server: PushServer;
}): Promise<void> => todo();
export const readDevice = async (_deps: {
  config: NotificationConfig;
  support: PushSupport;
  permission: NotificationPermission;
  container: WorkerContainer | undefined;
  server: PushServer;
  timeoutMs?: number;
}): Promise<{ config: NotificationConfig; device: DeviceState }> => todo();

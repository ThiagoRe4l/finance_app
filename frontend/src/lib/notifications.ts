/**
 * Contrato das notificações (`docs/pwa-notificacoes.md` → N-3) e os textos de
 * erro da tela.
 */
export type NotificationConfig = {
  configured: boolean;
  public_key: string | null;
  month_end: boolean;
  closing_day: number | null;
  devices: number;
};

export type NotificationPatch = {
  month_end?: boolean;
  closing_day?: number | null;
};

export function notificationErrorMessage(_error: unknown): string {
  throw new Error("não implementado");
}

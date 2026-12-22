/**
 * Contrato das notificações (`docs/pwa-notificacoes.md` → N-3) e os textos de
 * erro da tela.
 */
import { ApiError } from "./api-error.ts";
import { PushError, type PushErrorCode } from "./push.ts";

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

const PUSH_MESSAGES: Record<PushErrorCode, string> = {
  denied: "Os avisos estão bloqueados neste aparelho.",
  dismissed:
    "O pedido foi fechado sem resposta. Toque em Ativar de novo e escolha Permitir.",
  "no-worker":
    "O app ainda está se preparando neste aparelho. Recarregue a página e tente de novo.",
  "subscribe-failed":
    "O navegador não conseguiu ativar os avisos. Confira a internet e tente de novo.",
  "unsubscribe-failed":
    "O navegador não conseguiu desativar os avisos. Tente de novo.",
  expired:
    "A ativação deste aparelho venceu. Ative de novo para voltar a receber.",
};

export function notificationErrorMessage(error: unknown): string {
  if (error instanceof PushError) return PUSH_MESSAGES[error.code];
  if (error instanceof ApiError) {
    if (error.status === 502)
      return "O serviço de avisos está fora do ar. Tente de novo mais tarde.";
    if (error.status === 503)
      return "Os avisos ainda não foram ligados no servidor.";
    return error.message;
  }
  // O `fetch` sem rede rejeita com TypeError e um texto em inglês.
  if (error instanceof TypeError)
    return "Sem conexão com o servidor. Confira a internet e tente de novo.";
  return "Algo deu errado. Tente de novo.";
}

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { api } from "@/lib/api";
import type { Installment } from "@/lib/installments";
import { INSTALLMENT_QUERY_KEYS } from "./query-keys";

/**
 * Avançar e antecipar a parcela (A-1, A-2), compartilhados pelo cartão e pelo
 * formulário de edição — o mesmo botão em dois lugares não pode ter duas
 * implementações.
 *
 * * **Avançar** é `PATCH current_installment + 1`: a parcela atual passa para
 *   a seguinte e o extrato não é tocado. Nunca dá 409 — `current_installment`
 *   não está na lista travada pela D15.
 * * **Antecipar** é `POST /installments/{id}/prepay`: puxa para hoje a
 *   transação gerada da próxima parcela. Dá 409 quando não há parcela futura;
 *   a mensagem do backend vai no toast.
 *
 * As duas mexem no extrato e no saldo (Antecipar) ou na parcela exibida
 * (Avançar), então invalidam as mesmas queries do formulário.
 */
export function useInstallmentActions(
  installment: Installment | undefined,
  onDone?: () => void,
) {
  const queryClient = useQueryClient();

  function onSuccess(message: string) {
    for (const key of INSTALLMENT_QUERY_KEYS) {
      queryClient.invalidateQueries({ queryKey: key });
    }
    toast.success(message);
    onDone?.();
  }

  const advance = useMutation({
    mutationFn: () =>
      api.patch(`/installments/${installment!.id}`, {
        current_installment: installment!.current_installment + 1,
      }),
    onSuccess: () => onSuccess(`${installment!.title}: parcela avançada.`),
    onError: (error: Error) => toast.error(error.message),
  });

  const prepay = useMutation({
    mutationFn: () => api.post(`/installments/${installment!.id}/prepay`, {}),
    onSuccess: () => onSuccess(`${installment!.title}: parcela antecipada.`),
    onError: (error: Error) => toast.error(error.message),
  });

  return { advance, prepay };
}

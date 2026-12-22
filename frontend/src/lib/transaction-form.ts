/**
 * Validação dos formulários de transação.
 *
 * Segue o padrão de `category-form.ts`: o schema **transforma**, entrando o que
 * o formulário coleta (tudo string) e saindo o payload da API.
 *
 * São **dois schemas** porque criar e editar têm contratos diferentes:
 *
 * | Campo            | POST              | PATCH                      |
 * |------------------|-------------------|----------------------------|
 * | `account_id`     | obrigatório       | **422** (`extra="forbid"`) |
 * | `installment_id` | opcional, vincula | só `null` (decisão B6)     |
 *
 * Um schema só serviria aos dois apenas ignorando essas regras — e o resultado
 * seria 422 depois do submit, ou pior, um `account_id` que o cliente acha que
 * funcionou.
 *
 * Vincular a parcelamento **só existe na criação**: registrar a parcela do mês
 * é uso corrente, mas depois de criada a transação o vínculo só pode ser
 * desfeito. Criar a transação **não** avança `current_installment` — isso é
 * ação explícita e isolada na tela de Parcelamentos, para não acoplar duas
 * mudanças de estado numa só.
 */

import { z } from "zod";

import type { AmountMode, InstallmentFormInput } from "./installment-form.ts";
import { formatShortDate } from "./date.ts";
import { formatBRL, parseMoneyInput } from "./money.ts";

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

export type PaymentMode = "debit" | "credit";

/** O que os campos do formulário produzem. */
export interface TransactionFormInput {
  title: string;
  type: string;
  amount: string;
  date: string;
  category_id: string;
  is_fixed?: boolean;
  /** Só na criação. `""` = "Nenhum". */
  installment_id?: string;
  /** Só na edição. Pedido explícito de desvínculo. */
  unlink_installment?: boolean;
  /** Débito ou crédito (CR-4, `docs/credito.md`). Só do formulário. */
  payment?: PaymentMode;
  /** O dia da compra, no crédito; `date` é então o vencimento da fatura. */
  purchase_date?: string;
  /** Só na edição: a transação salva era crédito. */
  was_credit?: boolean;
  /** Ignorado na edição — ver o schema. */
  account_id?: number;
}

/**
 * Valor do seletor de parcelamento para "Criar novo parcelamento" (T-2).
 * Nunca é um id: o `transactionCreateSchema` não o aceita, porque esse caminho
 * não cria transação — vai para `POST /installments`.
 */
export const NEW_INSTALLMENT = "__new__";

/** O que "Criar novo parcelamento" acrescenta ao formulário da saída. */
export interface InlineInstallmentFields {
  amount_mode: AmountMode;
  current_installment: string;
  total_installments: string;
}

/**
 * Entrada de `installmentCreateSchema` a partir da saída que o usuário está
 * preenchendo (T-2): descrição, categoria e valor são os da transação, e a data
 * é o vencimento da parcela atual. O `POST /installments` grava as parcelas
 * como transações (P-1) — por isso é a **única** chamada, e o front não divide
 * dinheiro.
 */
export function inlineInstallmentInput(
  values: TransactionFormInput,
  fields: InlineInstallmentFields,
  accountId: number | undefined,
): InstallmentFormInput {
  return {
    title: values.title,
    category_id: values.category_id,
    amount_mode: fields.amount_mode,
    amount: values.amount,
    current_installment: fields.current_installment,
    total_installments: fields.total_installments,
    current_due_date: values.date,
    account_id: accountId,
  };
}

const amountField = z
  .string()
  .transform((raw) => parseMoneyInput(raw))
  .refine(
    (parsed) => parsed !== null,
    "Informe um valor válido, como 1.500,00.",
  )
  // `amount` tem `gt=0` no backend. O sinal da transação vem de `type`, não do
  // valor — zero e negativo não têm significado aqui.
  .refine(
    (parsed) => parsed === null || Number(parsed) > 0,
    "O valor deve ser maior que zero.",
  )
  .transform((parsed) => parsed as string);

const commonFields = {
  title: z
    .string()
    .trim()
    .min(1, "Informe a descrição.")
    .max(150, "A descrição deve ter no máximo 150 caracteres."),

  // Lista fechada no formulário: minúsculo aqui indicaria bug de ligação, não
  // digitação do usuário — por isso não se normaliza.
  type: z.enum(["ENTRADA", "SAÍDA"], { message: "Selecione o tipo." }),

  amount: amountField,

  // O picker sempre entrega ISO via `toISODate`. Um "07/08/2026" aqui seria
  // sintoma de o componente ter mandado o texto exibido em vez do valor.
  // No crédito a falta chega como `null` (`markMissingDueDate`), com a frase dela.
  date: z
    .string({ invalid_type_error: "Selecione o vencimento da fatura." })
    .regex(ISO_DATE, "Selecione uma data."),

  payment: z.enum(["debit", "credit"]).optional(),
  purchase_date: z.string().optional(),

  // O `Select` devolve string; o backend espera `integer` e rejeita "3".
  category_id: z
    .string()
    .min(1, "Selecione a categoria.")
    .refine((raw) => /^\d+$/.test(raw), "Selecione a categoria.")
    .transform(Number),

  is_fixed: z.boolean().default(false),
};

/**
 * No crédito, `date` é o vencimento, e a frase de erro muda. Um `refine` no
 * objeto não serviria: ele não roda quando outro campo (o valor) já falhou.
 */
function markMissingDueDate(raw: unknown): unknown {
  const input = raw as Partial<TransactionFormInput> | null;
  return input?.payment === "credit" && !input.date
    ? { ...input, date: null }
    : raw;
}

type CreditFields = {
  date: string;
  payment?: PaymentMode;
  purchase_date?: string;
};

/** Espelha a regra da API (CR-2); as datas são ISO, então o texto compara. */
const purchaseBeforeDue = (data: CreditFields) =>
  data.payment !== "credit" ||
  !data.purchase_date ||
  data.purchase_date <= data.date;

const PURCHASE_AFTER_DUE = {
  message: "O vencimento não pode ser antes da compra.",
  path: ["date"],
};

/** Tira o que é só do formulário; `purchase_date` só vai no crédito. */
function withPurchaseDate<T extends CreditFields>({
  payment,
  purchase_date,
  ...rest
}: T) {
  return payment === "credit" && purchase_date
    ? { ...rest, purchase_date }
    : rest;
}

const createObject = z
  .object({
    ...commonFields,
    account_id: z.number({ message: "Conta não encontrada." }).int().positive(),
    // `""` é a opção "Nenhum" do seletor; mandá-la ao backend daria 422.
    installment_id: z
      .string()
      .optional()
      .refine(
        (raw) => raw === undefined || raw === "" || /^\d+$/.test(raw),
        "Parcelamento inválido.",
      )
      .transform((raw) =>
        raw === undefined || raw === "" ? undefined : Number(raw),
      ),
  })
  .refine(
    (data) => !(data.type === "ENTRADA" && data.installment_id !== undefined),
    {
      // Decisão de produto (T-1): entrada não se parcela. A tela nem mostra o
      // campo; a regra vive aqui para não depender só do JSX.
      message: "Uma entrada não pode ser parcelada.",
      path: ["installment_id"],
    },
  )
  .refine((data) => !(data.is_fixed && data.installment_id !== undefined), {
    // Espelha `check_fixed_and_installment_exclusive`, que devolve 422. O
    // formulário também desabilita um controle quando o outro está ativo, mas
    // a regra vive aqui para não depender só do JSX.
    message: "Uma transação não pode ser fixa e parcelada ao mesmo tempo.",
    path: ["installment_id"],
  })
  .refine(purchaseBeforeDue, PURCHASE_AFTER_DUE)
  .transform(({ installment_id, ...rest }) =>
    // Ausência ≠ `null`: o backend trata a chave ausente como "não vincular".
    withPurchaseDate(
      installment_id === undefined ? rest : { ...rest, installment_id },
    ),
  );

export const transactionCreateSchema = z.preprocess(
  markMissingDueDate,
  createObject,
);

const editObject = z
  .object({
    ...commonFields,
    unlink_installment: z.boolean().optional(),
    was_credit: z.boolean().optional(),
  })
  .refine(purchaseBeforeDue, PURCHASE_AFTER_DUE)
  .transform(({ unlink_installment, was_credit, ...data }) => {
    // Voltar para débito é `null` explícito; débito que continua débito não
    // manda a chave (CR-4).
    const rest = {
      ...withPurchaseDate(data),
      ...(was_credit && data.payment !== "credit"
        ? { purchase_date: null }
        : {}),
    };
    /*
     * `PATCH` é parcial: omitir `installment_id` significa "não toca". Mandar
     * `null` sem o usuário ter pedido desvincularia a parcela em silêncio.
     *
     * Só existe `null` — decisão B6. Note que não há caminho para produzir um
     * id aqui: a entrada é um booleano, então "vincular na edição" é
     * estruturalmente impossível, não apenas validado.
     */
    return unlink_installment ? { ...rest, installment_id: null } : rest;
  });

export const transactionEditSchema = z.preprocess(
  markMissingDueDate,
  editObject,
);

export type TransactionCreatePayload = z.infer<typeof transactionCreateSchema>;
export type TransactionEditPayload = z.infer<typeof transactionEditSchema>;

/** Final do fluxo (Q5): diz o que foi salvo, com o valor em pt-BR. */
export function savedToastMessage({
  type,
  amount,
  isEditing,
  invoiceDate,
}: {
  type: "ENTRADA" | "SAÍDA";
  amount: string;
  isEditing: boolean;
  /** Vencimento, no crédito: a compra não aparece no mês aberto (CR-4). */
  invoiceDate?: string;
}): string {
  if (isEditing) return "Transação atualizada.";
  const invoice = invoiceDate
    ? ` na fatura de ${formatShortDate(invoiceDate)}`
    : "";
  return `${type === "ENTRADA" ? "Entrada" : "Saída"} de ${formatBRL(amount)} salva${invoice}.`;
}

/** "Mais opções" abre sozinho quando o raro já está em uso (M2). */
export function shouldOpenMoreOptions(state: {
  isEditing: boolean;
  is_fixed?: boolean;
  installment_id?: string;
  linkedToInstallment?: boolean;
}): boolean {
  return (
    state.is_fixed === true ||
    (state.installment_id ?? "") !== "" ||
    state.linkedToInstallment === true
  );
}

/** Foco ao abrir (M1): no valor com ponteiro fino; no toque, no diálogo (M-12). */
export function initialFocusTarget({
  coarsePointer,
}: {
  coarsePointer: boolean;
}): "amount" | "dialog" {
  return coarsePointer ? "dialog" : "amount";
}

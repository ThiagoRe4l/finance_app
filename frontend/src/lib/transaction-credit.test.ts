/**
 * Débito ou crédito — `docs/credito.md`, CR-4 (etapa 2). Escrito **antes** da
 * implementação: as funções e o campo ainda não existem.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import * as form from "./transaction-form.ts";
import * as list from "./transactions.ts";
import { formatBRL } from "./money.ts";

const base = {
  title: "Mercado",
  type: "SAÍDA",
  amount: "50,00",
  date: "2027-01-10",
  category_id: "4",
  is_fixed: false,
};
const create = (extra: object) =>
  form.transactionCreateSchema.safeParse({ ...base, account_id: 9, ...extra });
const edit = (extra: object) =>
  form.transactionEditSchema.safeParse({ ...base, ...extra });

const row = (id: number, date: string, purchase_date: string | null) => ({
  id,
  date,
  purchase_date,
});

test("criar no crédito manda a data da compra e o vencimento", () => {
  const parsed = create({ payment: "credit", purchase_date: "2026-12-22" });
  assert.ok(parsed.success);
  const data = parsed.data as Record<string, unknown>;
  assert.equal(data.purchase_date, "2026-12-22");
  assert.equal(data.date, "2027-01-10");
  assert.ok(!("payment" in data), "`payment` é só do formulário");
});

test("✅ criar no débito não manda purchase_date", () => {
  const parsed = create({ payment: "debit", purchase_date: "" });
  assert.ok(parsed.success);
  assert.ok(!("purchase_date" in parsed.data));
});

test("compra depois do vencimento é erro no campo do vencimento", () => {
  const parsed = create({ payment: "credit", purchase_date: "2027-01-11" });
  assert.ok(!parsed.success);
  assert.deepEqual(parsed.error.issues[0].path, ["date"]);
  assert.match(parsed.error.issues[0].message, /vencimento/i);
});

test("crédito sem vencimento pede o vencimento da fatura", () => {
  const parsed = create({
    payment: "credit",
    purchase_date: "2026-12-22",
    date: "",
  });
  assert.ok(!parsed.success);
  assert.ok(
    parsed.error.issues.some(
      (issue) => issue.path[0] === "date" && /vencimento/i.test(issue.message),
    ),
  );
});

test("editar: crédito manda as duas datas; voltar para débito manda null", () => {
  const credit = edit({ payment: "credit", purchase_date: "2026-12-22" });
  assert.ok(credit.success);
  assert.equal(
    (credit.data as Record<string, unknown>).purchase_date,
    "2026-12-22",
  );

  const debit = edit({ payment: "debit", was_credit: true });
  assert.ok(debit.success);
  assert.equal((debit.data as Record<string, unknown>).purchase_date, null);
  assert.ok(!("was_credit" in debit.data));
});

test("✅ editar débito que continua débito não manda a chave", () => {
  const parsed = edit({ payment: "debit", was_credit: false });
  assert.ok(parsed.success);
  assert.ok(!("purchase_date" in parsed.data));
});

test("toast do crédito diz a fatura", () => {
  assert.equal(
    form.savedToastMessage({
      type: "SAÍDA",
      amount: "50.00",
      isEditing: false,
      invoiceDate: "2027-01-10",
    } as Parameters<typeof form.savedToastMessage>[0]),
    `Saída de ${formatBRL("50.00")} salva na fatura de 10/01.`,
  );
});

test("creditLabel: compra e fatura; débito não tem rótulo", () => {
  const { creditLabel } = list as unknown as {
    creditLabel?: (t: object) => string | null;
  };
  assert.ok(creditLabel, "creditLabel ainda não existe");
  assert.equal(
    creditLabel(row(1, "2027-01-10", "2026-12-22")),
    "Compra 22/12 · fatura 10/01",
  );
  assert.equal(creditLabel(row(1, "2026-12-22", null)), null);
});

test("a lista ordena pelo dia da compra, não pelo vencimento (CR-6)", () => {
  const rows = [
    row(3, "2027-01-10", "2026-12-20"),
    row(1, "2027-01-10", "2026-12-22"),
    row(2, "2027-01-10", "2026-12-21"),
    // Débito no dia do vencimento: vale a própria data.
    row(4, "2027-01-10", null),
    row(5, "2027-01-11", "2026-12-01"),
  ];
  assert.deepEqual(
    list.sortNewestFirst(rows).map((t) => t.id),
    [4, 1, 2, 3, 5],
  );
});

// CR-6, escritos antes da implementação.
const { listDay, paymentLabel } = list as unknown as {
  listDay?: (t: object) => string;
  paymentLabel?: (t: object) => string | null;
};

test("listDay: o dia da compra no crédito, a data no débito", () => {
  assert.ok(listDay, "listDay ainda não existe");
  assert.equal(listDay(row(1, "2027-01-10", "2026-12-22")), "2026-12-22");
  assert.equal(listDay(row(1, "2026-12-21", null)), "2026-12-21");
});

test("paymentLabel: Crédito, Débito, ou nada quando o app não sabe", () => {
  assert.ok(paymentLabel, "paymentLabel ainda não existe");
  const out = { type: "SAÍDA", purchase_date: null };
  assert.equal(
    paymentLabel({ ...out, purchase_date: "2026-12-22" }),
    "Crédito",
  );
  assert.equal(
    paymentLabel({ type: "ENTRADA", purchase_date: "2026-12-08" }),
    "Crédito",
  );
  assert.equal(paymentLabel(out), "Débito");
  assert.equal(paymentLabel({ ...out, type: "ENTRADA" }), null);
  assert.equal(paymentLabel({ ...out, installment_number: 2 }), null);
  assert.equal(paymentLabel({ ...out, subscription_id: 3 }), null);
  assert.equal(paymentLabel({ ...out, shared_expense_id: 3 }), null);
});

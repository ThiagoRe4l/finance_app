/**
 * Importação como crédito — `docs/credito.md`, CR-5. Escrito **antes** da
 * implementação.
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import * as lib from "./invoice-import.ts";

const item = (over: object = {}) =>
  ({
    date: "2027-01-10",
    purchase_date: "2026-12-21",
    title: "PADARIA",
    amount: "12.50",
    type: "SAÍDA",
    installment_hint: null,
    is_payment: false,
    duplicate: false,
    selected: true,
    suggested_category_id: 4,
    installment_match: null,
    convert_transaction_id: null,
    ...over,
  }) as unknown as lib.InvoicePreviewItem;

const debit = (id: number) =>
  item({ duplicate: true, selected: false, convert_transaction_id: id });

const build = lib.buildConfirmPayload as unknown as (
  accountId: number,
  rows: lib.ReviewRow[],
  creditDueDate?: string,
) => { ok: boolean; empty?: boolean; payload?: Record<string, unknown> };

test("o confirm leva a data da compra junto do vencimento", () => {
  const result = build(1, lib.initialRows([item()]));
  const [sent] = result.payload!.items as Record<string, unknown>[];
  assert.equal(sent.purchase_date, "2026-12-21");
  assert.equal(sent.date, "2027-01-10");
});

test("✅ linha sem data de compra não manda a chave", () => {
  const result = build(1, lib.initialRows([item({ purchase_date: null })]));
  assert.ok(!("purchase_date" in (result.payload!.items as object[])[0]));
});

test("passar para crédito vai com o vencimento, mesmo sem linha nova", () => {
  const result = build(1, lib.initialRows([debit(7), debit(8)]), "2027-01-10");
  assert.equal(result.ok, true);
  assert.deepEqual(result.payload!.items, []);
  assert.deepEqual(result.payload!.to_credit, {
    due_date: "2027-01-10",
    transaction_ids: [7, 8],
  });
});

test("a que o usuário marcou para importar de novo não é convertida", () => {
  const rows = lib.initialRows([debit(7), debit(8)]);
  rows[0].selected = true;
  const result = build(1, rows, "2027-01-10");
  assert.deepEqual(
    (result.payload!.to_credit as { transaction_ids: number[] })
      .transaction_ids,
    [8],
  );
});

test("✅ opção desligada: não converte, e nada marcado continua sendo erro", () => {
  const result = build(1, lib.initialRows([debit(7)]));
  assert.equal(result.ok, false);
  assert.equal(result.empty, true);
});

test("mensagem final conta as que passaram para crédito", () => {
  const message = (created: number, skipped: number, converted: number) =>
    lib.importResultMessage({
      created,
      skipped_duplicates: skipped,
      converted,
    } as lib.InvoiceConfirmResult);
  assert.equal(message(0, 0, 1), "1 compra passou para crédito.");
  assert.equal(message(0, 0, 12), "12 compras passaram para crédito.");
  assert.equal(
    message(3, 0, 2),
    "3 transações importadas. 2 compras passaram para crédito.",
  );
});

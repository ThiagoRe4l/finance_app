/**
 * Crédito e débito no Dashboard (CR-7, `docs/credito.md`): percentuais, a frase
 * do período e o que conta como período com dados. Escrito **antes** da
 * implementação (23/12/2026).
 */
import { test } from "node:test";
import assert from "node:assert/strict";

import { paymentShares } from "./dashboard.ts";
import { periodHasData, periodPhrase } from "./period.ts";

test("paymentShares: percentuais inteiros que fecham em 100", () => {
  assert.deepEqual(paymentShares("600.00", "2400.00"), {
    credit: 25,
    debit: 75,
  });
  for (const credit of ["1.00", "1.50", "2.00"]) {
    const shares = paymentShares(credit, "3.00");
    assert.ok(shares);
    assert.ok(Number.isInteger(shares.credit), String(shares.credit));
    assert.equal(shares.credit + shares.debit, 100);
  }
});

test("paymentShares: lado com valor nunca aparece como 0%", () => {
  assert.deepEqual(paymentShares("0.01", "100000.00"), {
    credit: 1,
    debit: 99,
  });
  assert.deepEqual(paymentShares("99999.99", "100000.00"), {
    credit: 99,
    debit: 1,
  });
});

test("paymentShares: um lado só fica com os 100%", () => {
  assert.deepEqual(paymentShares("3000.00", "3000.00"), {
    credit: 100,
    debit: 0,
  });
  assert.deepEqual(paymentShares("0.00", "49.90"), { credit: 0, debit: 100 });
});

test("paymentShares: sem saída no período não há percentual", () => {
  assert.equal(paymentShares("0.00", "0.00"), null);
});

test("periodHasData: período só com compra para a próxima fatura não é vazio", () => {
  const zero = { revenues: "0.00", expenses: "0.00", itemCount: 0 };
  assert.equal(periodHasData({ ...zero, creditLater: "0.00" }), false);
  assert.equal(periodHasData({ ...zero, creditLater: "90.00" }), true);
});

test("periodPhrase: o nome do mês; fora de um mês único, 'neste período'", () => {
  assert.equal(periodPhrase("2026-12"), "em dezembro");
  assert.equal(periodPhrase("2027-03"), "em março");
  for (const key of ["2026", "3m", "12m", "all", "2026-11..2026-12"]) {
    assert.equal(periodPhrase(key), "neste período", key);
  }
});

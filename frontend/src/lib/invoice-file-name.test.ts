/** D-Import-11. O comportamento na tela está em `ImportInvoiceDialog.test.tsx`,
 * escrito antes; estes casos de borda vieram depois do código (22/12/2026). */
import { test } from "node:test";
import assert from "node:assert/strict";

import { dueDateFromFileName } from "./invoice-import.ts";

test("lê a data do nome e recusa a que não existe", () => {
  assert.equal(dueDateFromFileName("Nubank_2027-01-10.csv"), "2027-01-10");
  assert.equal(dueDateFromFileName("2027-01-10 (1).ofx"), "2027-01-10");
  assert.equal(dueDateFromFileName("fatura_2027-02-31.csv"), null);
  assert.equal(dueDateFromFileName("120270-01-105.csv"), null);
  assert.equal(dueDateFromFileName("fatura.pdf"), null);
});

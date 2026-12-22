/** Textos de erro da tela de notificações. Escrito antes da implementação. */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

import { ApiError } from "./api-error.ts";
import { notificationErrorMessage } from "./notifications.ts";
import { PushError } from "./push.ts";

test("cada falha do aparelho tem texto próprio, sem o código cru", () => {
  const codes = [
    "denied",
    "dismissed",
    "no-worker",
    "subscribe-failed",
    "unsubscribe-failed",
    "expired",
  ] as const;
  const texts = codes.map((c) => notificationErrorMessage(new PushError(c)));
  assert.equal(new Set(texts).size, codes.length);
  texts.forEach((t, i) => assert.ok(!t.includes(codes[i]), t));
});

test("502 e 503 dizem que o problema é do serviço", () => {
  assert.match(notificationErrorMessage(new ApiError("x", 502)), /serviço/i);
  assert.match(notificationErrorMessage(new ApiError("x", 503)), /servidor/i);
});

test("outro erro da API mostra o texto do backend", () => {
  assert.equal(
    notificationErrorMessage(new ApiError("Dia inválido", 422)),
    "Dia inválido",
  );
});

test("queda de rede não mostra 'Failed to fetch'", () => {
  assert.match(
    notificationErrorMessage(new TypeError("Failed to fetch")),
    /conexão/i,
  );
});

test("integração: a tela oferece instalar o app e o texto fala em cadastrar", () => {
  const read = (path: string) =>
    readFileSync(new URL(path, import.meta.url), "utf8");
  assert.match(read("../routes/notificacoes.tsx"), /<InstallButton \/>/);
  assert.match(
    read("../components/notifications/NotificationsPanel.tsx"),
    /último dia do mês, um lembrete para cadastrar o que falta/,
  );
});

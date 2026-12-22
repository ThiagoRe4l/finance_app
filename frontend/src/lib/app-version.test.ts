/**
 * Versão nova publicada (PWA-2): comparação dos scripts de `/assets/`.
 * Escrito antes da implementação.
 */

import { test } from "node:test";
import assert from "node:assert/strict";

import { assetScripts, isNewVersion } from "./app-version.ts";

const page = (hash: string) =>
  `<head><link rel="modulepreload" href="/assets/outro-${hash}.js"/></head>` +
  `<script>self.x="/assets/inline-${hash}.js"</script>` +
  `<script type="module" async="" src="/assets/index-${hash}.js"></script>`;

test("assetScripts: só o src dos <script> de /assets/", () => {
  assert.deepEqual(assetScripts(page("aaa")), ["/assets/index-aaa.js"]);
  assert.deepEqual(
    assetScripts(`<script src="https://accounts.google.com/gsi/client">`),
    [],
  );
});

test("isNewVersion: script diferente é versão nova; igual não é", () => {
  const current = assetScripts(page("aaa"));
  assert.equal(isNewVersion(current, assetScripts(page("bbb"))), true);
  assert.equal(isNewVersion(current, assetScripts(page("aaa"))), false);
});

test("isNewVersion: página sem script (Wi-Fi de hotel, erro) não é versão nova", () => {
  assert.equal(isNewVersion(["/assets/index-aaa.js"], []), false);
});

test("isNewVersion: sem saber o que carregou, não avisa", () => {
  assert.equal(isNewVersion([], ["/assets/index-aaa.js"]), false);
});

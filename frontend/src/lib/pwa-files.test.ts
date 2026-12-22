/**
 * Arquivos do app instalável: manifesto, ícones, `<head>` e cabeçalhos da
 * Vercel (PWA-1 a PWA-3, `docs/pwa-notificacoes.md`).
 *
 * Escrito antes da implementação. É contrato sobre arquivo: o comportamento do
 * service worker está em `service-worker.test.ts`.
 */

import { test } from "node:test";
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { contrastRatio, hexToOklchText, hexToRgb } from "./color.ts";

const path = (rel: string) => fileURLToPath(new URL(rel, import.meta.url));

function bytes(rel: string): Buffer {
  assert.ok(
    existsSync(path(rel)),
    `${rel.replace(/^(\.\.\/)+/, "")} não existe`,
  );
  return readFileSync(path(rel));
}

const read = (rel: string) => bytes(rel).toString("utf8");
const publicFile = (url: string) => `../../public${url}`;

type Icon = { src: string; sizes: string; type: string; purpose?: string };
type Manifest = Record<string, unknown> & { icons: Icon[] };

const manifest = () =>
  JSON.parse(read(publicFile("/manifest.webmanifest"))) as Manifest;

/** Largura, altura e tipo de cor do IHDR (2 = RGB, sem transparência; 6 = RGBA). */
function png(url: string) {
  const file = bytes(publicFile(url));
  assert.equal(file.toString("latin1", 12, 16), "IHDR", `${url} não é PNG`);
  return {
    size: `${file.readUInt32BE(16)}x${file.readUInt32BE(20)}`,
    colorType: file[25],
  };
}

// ── Manifesto ────────────────────────────────────────────────────────────

test("manifesto: identidade, início e escopo na raiz, janela própria e pt-BR", () => {
  const { id, start_url, scope, display, lang, short_name } = manifest();
  assert.deepEqual(
    { id, start_url, scope, display, lang, short_name },
    {
      id: "/",
      start_url: "/",
      scope: "/",
      display: "standalone",
      lang: "pt-BR",
      short_name: "Fisco",
    },
  );
});

test("manifesto: ícones de 192 e 512, mais um maskable de 512", () => {
  assert.deepEqual(
    manifest()
      .icons.map((i) => `${i.sizes} ${i.purpose ?? "any"} ${i.type}`)
      .sort(),
    [
      "192x192 any image/png",
      "512x512 any image/png",
      "512x512 maskable image/png",
    ],
  );
});

test("manifesto: cada ícone existe e tem o tamanho que declara", () => {
  const icons = manifest().icons;
  assert.deepEqual(
    icons.map((i) => png(i.src).size),
    icons.map((i) => i.sizes),
  );
});

test("manifesto: as cores são as do Caderno (fundo papel, barra do menu)", () => {
  const css = read("../styles.css");
  const token = (name: string) =>
    new RegExp(`--${name}:\\s*(oklch\\([^)]*\\))`).exec(css)?.[1];
  const { background_color, theme_color } = manifest();
  assert.deepEqual(
    [
      hexToOklchText(background_color as string),
      hexToOklchText(theme_color as string),
    ],
    [token("background"), token("sidebar")],
  );
});

test("maskable sem transparência: o sistema recorta, e canto vazio apareceria", () => {
  const icon = manifest().icons.find((i) => i.purpose === "maskable");
  assert.equal(png(icon!.src).colorType, 2);
});

test("badge de 72 × 72 com transparência (o Android pinta só a silhueta)", () => {
  assert.deepEqual(png("/badge-72.png"), { size: "72x72", colorType: 6 });
});

// ── <head> ───────────────────────────────────────────────────────────────

const root = read("../routes/__root.tsx");

test("__root: aponta para o manifesto", () => {
  assert.match(
    root,
    /\{\s*rel:\s*"manifest",\s*href:\s*"\/manifest\.webmanifest"\s*\}/,
  );
});

test("__root: theme-color igual ao do manifesto", () => {
  const color = /name:\s*"theme-color",\s*content:\s*"([^"]+)"/.exec(root)?.[1];
  assert.equal(color, manifest().theme_color);
});

test("__root: abre em janela própria no iPhone, com o nome Fisco", () => {
  assert.match(
    root,
    /name:\s*"apple-mobile-web-app-capable",\s*content:\s*"yes"/,
  );
  assert.match(
    root,
    /name:\s*"apple-mobile-web-app-title",\s*content:\s*"Fisco"/,
  );
});

test("__root: o PWA só liga em build de produção", () => {
  assert.match(
    root,
    /<PwaLifecycle\s+enabled=\{import\.meta\.env\.PROD\}\s*\/>/,
  );
});

// ── Vercel ───────────────────────────────────────────────────────────────

for (const source of ["/sw.js", "/manifest.webmanifest"]) {
  test(`vercel.json: ${source} sai com Cache-Control: no-cache`, () => {
    const { headers } = JSON.parse(read("../../vercel.json")) as {
      headers: { source: string; headers: unknown[] }[];
    };
    assert.deepEqual(headers.find((h) => h.source === source)?.headers, [
      { key: "Cache-Control", value: "no-cache" },
    ]);
  });
}

// ── Tela sem conexão ─────────────────────────────────────────────────────

/** Os arquivos que o `sw.js` guarda, lidos da lista dele. */
function offlineFiles(): string[] {
  const list = /const OFFLINE_FILES = \[([^\]]*)\]/.exec(
    read(publicFile("/sw.js")),
  );
  assert.ok(list, "sw.js sem a lista OFFLINE_FILES");
  return [...list[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
}

test("offline.html só usa arquivos que o service worker guarda", () => {
  const html = read(publicFile("/offline.html"));
  const used = [...html.matchAll(/(?:src|href)="([^"#]+)"/g)].map((m) => m[1]);
  assert.ok(used.length > 0, "a página não usa nem o ícone");
  assert.deepEqual(
    used.filter((url) => !offlineFiles().includes(url)),
    [],
  );
});

test("offline.html: pt-BR e botão de tentar de novo com 44 px", () => {
  const html = read(publicFile("/offline.html"));
  assert.match(html, /<html lang="pt-BR">/);
  assert.match(html, /<button[^>]*>\s*Tentar de novo\s*<\/button>/);
  assert.match(html, /min-height:\s*44px/);
});

test("o nome do cache muda quando um arquivo guardado muda", () => {
  // Sem isto, mexer no offline.html e esquecer o sw.js deixaria a página velha
  // no aparelho para sempre: o navegador só reinstala se o sw.js mudar.
  const hash = createHash("sha256");
  for (const url of offlineFiles()) {
    const file = bytes(publicFile(url));
    // O git no Windows pode trocar a quebra de linha; o publicado é sempre LF.
    hash.update(
      url.endsWith(".html")
        ? file.toString("utf8").replaceAll("\r\n", "\n")
        : file,
    );
  }
  const expected = `fisco-offline-${hash.digest("hex").slice(0, 8)}`;
  assert.equal(
    /const CACHE = "([^"]+)"/.exec(read(publicFile("/sw.js")))?.[1],
    expected,
  );
});

test("offline.html: contraste do texto e do botão (WCAG AA)", () => {
  const html = read(publicFile("/offline.html"));
  for (const [text, background] of [
    ["#5B6670", "#F6F3EC"],
    ["#FAF8F5", "#26404F"],
  ]) {
    assert.ok(
      html.includes(text.toLowerCase()) &&
        html.includes(background.toLowerCase()),
      text,
    );
    assert.ok(contrastRatio(hexToRgb(text), hexToRgb(background)) >= 4.5);
  }
});

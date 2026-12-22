/**
 * Gera os PNG do app instalável a partir de `public/favicon.svg` (M-17).
 *
 *   node scripts/generate-pwa-icons.mjs
 *
 * Usa o Chromium do Playwright, que não é dependência do projeto: precisa
 * estar instalado na máquina (na sessão da nuvem, já vem). Só se roda quando o
 * desenho muda. Depois, atualizar o nome do cache em `public/sw.js`: o teste
 * `pwa-files.test.ts` diz qual é.
 */
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

// `require`, e não `import`: só ele enxerga pacote instalado fora do projeto.
const { chromium } = createRequire(import.meta.url)("playwright");

const file = (name) =>
  fileURLToPath(new URL(`../public/${name}`, import.meta.url));

const mark = readFileSync(file("favicon.svg"), "utf8");

/** Troca que precisa acontecer: se o desenho mudou, falha em vez de seguir. */
function swap(svg, from, to) {
  const out = svg.replaceAll(from, to);
  if (out === svg) throw new Error(`favicon.svg não tem mais ${from}`);
  return out;
}

// Maskable: o sistema recorta, então o fundo vai até a borda (sem canto
// arredondado) e a letra encolhe para caber no círculo central de 80%.
const maskable = swap(
  swap(
    swap(mark, ' rx="15"', ""),
    '<path d="M22 47',
    '<g transform="translate(32 32) scale(.88) translate(-32 -32)"><path d="M22 47',
  ),
  "</svg>",
  "</g></svg>",
);

// Badge: o Android usa só a transparência, então é a letra em branco, maior.
const badge = swap(
  swap(mark, /<rect[^>]*\/>/g, ""),
  /stroke="#[0-9a-f]{6}"/g,
  'stroke="#ffffff"',
).replace('viewBox="0 0 64 64"', 'viewBox="8 8 48 48"');

const ICONS = [
  { name: "icon-192.png", size: 192, svg: mark, transparent: true },
  { name: "icon-512.png", size: 512, svg: mark, transparent: true },
  { name: "icon-maskable-512.png", size: 512, svg: maskable },
  { name: "badge-72.png", size: 72, svg: badge, transparent: true },
];

const browser = await chromium.launch();
try {
  for (const { name, size, svg, transparent = false } of ICONS) {
    const page = await browser.newPage({
      viewport: { width: size, height: size },
    });
    await page.setContent(
      `<style>body{margin:0}svg{display:block;width:100vw;height:100vh}</style>${svg}`,
    );
    await page.screenshot({ path: file(name), omitBackground: transparent });
    await page.close();
    console.log(`${name} (${size} × ${size})`);
  }
} finally {
  await browser.close();
}

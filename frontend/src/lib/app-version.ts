/**
 * Versão nova publicada (PWA-2, `docs/pwa-notificacoes.md`).
 *
 * O nome do script de entrada leva o hash do conteúdo, e ele cita os outros:
 * publicou algo diferente, o nome muda.
 */

/** Os `<script src="/assets/…">` de uma página. Ignora preload e texto. */
export function assetScripts(html: string): string[] {
  return [...html.matchAll(/<script\b[^>]*?\ssrc="(\/assets\/[^"]+)"/g)].map(
    (match) => match[1],
  );
}

/**
 * `latest` traz algum script que a página aberta não carregou? Lista vazia de
 * um dos lados não prova nada (página de login do Wi-Fi, desenvolvimento).
 */
export function isNewVersion(current: string[], latest: string[]): boolean {
  return (
    current.length > 0 && latest.some((script) => !current.includes(script))
  );
}

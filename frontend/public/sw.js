/*
 * Service worker do Fisco — docs/pwa-notificacoes.md (PWA-1 e N-3).
 *
 * Não guarda dado nenhum: só a página "sem conexão" e o ícone dela. `/api/`
 * nunca passa por aqui. O registro e o aviso de versão nova ficam na página
 * (src/components/pwa/PwaLifecycle.tsx).
 */

const OFFLINE_PAGE = "/offline.html";
const ICON = "/icon-192.png";
const OFFLINE_FILES = ["/offline.html", "/icon-192.png"];

// O final é o hash dos arquivos acima. Mudou algum deles, muda aqui: é a troca
// deste arquivo que faz o navegador guardar os novos. O teste
// src/lib/pwa-files.test.ts confere e mostra o valor certo.
const CACHE = "fisco-offline-2fc80043";

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      // `reload`: direto do servidor, sem passar pelo cache HTTP.
      await cache.addAll(
        OFFLINE_FILES.map((url) => new Request(url, { cache: "reload" })),
      );
      // Pode trocar na hora: nenhuma tela depende da versão do service worker.
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const names = await caches.keys();
      await Promise.all(
        names
          .filter((name) => name.startsWith("fisco-") && name !== CACHE)
          .map((name) => caches.delete(name)),
      );
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);

  if (request.method !== "GET") return;
  if (url.origin !== self.location.origin) return;
  if (url.pathname.startsWith("/api/")) return;

  if (request.mode === "navigate") {
    event.respondWith(networkOr(request, OFFLINE_PAGE));
  } else if (OFFLINE_FILES.includes(url.pathname)) {
    event.respondWith(networkOr(request, url.pathname));
  }
  // O resto segue direto para a rede, sem respondWith.
});

/** A rede sempre primeiro; o arquivo guardado só se ela falhar. */
async function networkOr(request, fallback) {
  try {
    return await fetch(request);
  } catch (error) {
    const cached = await caches.match(fallback);
    if (cached) return cached;
    throw error;
  }
}

// ── Notificações ──────────────────────────────────────────────────────────

self.addEventListener("push", (event) => {
  const message = readMessage(event.data);
  const tag = message.tag || "fisco";
  event.waitUntil(
    // Todo push mostra um aviso, mesmo com mensagem estragada: o navegador
    // pune (e o iPhone cancela) a inscrição que recebe push sem mostrar nada.
    self.registration.showNotification(message.title || "Fisco", {
      body: message.body || "Você tem um lembrete.",
      icon: ICON,
      badge: "/badge-72.png",
      lang: "pt-BR",
      tag,
      // Mesma tag substitui o aviso anterior; sem isto, trocaria em silêncio.
      renotify: true,
      data: { url: message.url },
    }),
  );
});

/** `{title, body, tag, url}` do servidor; `{}` se não der para ler. */
function readMessage(data) {
  try {
    return (data && data.json()) || {};
  } catch {
    return {};
  }
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  event.waitUntil(openApp(siteUrl(event.notification.data?.url)));
});

/** Endereço completo, sempre deste site; qualquer outra coisa vira o início. */
function siteUrl(path) {
  const home = new URL("/", self.location.origin);
  if (typeof path !== "string") return home.href;
  try {
    const url = new URL(path, home);
    return url.origin === home.origin ? url.href : home.href;
  } catch {
    return home.href;
  }
}

/**
 * Foca o app se ele já está aberto; senão abre `url`. Não troca a página da
 * janela aberta: pode haver um formulário pela metade.
 */
async function openApp(url) {
  const windows = await self.clients.matchAll({
    type: "window",
    includeUncontrolled: true,
  });
  const target = windows.find((w) => w.url === url) || windows[0];
  if (target) {
    try {
      await target.focus();
      return;
    } catch {
      // Janela que não aceita foco: abre outra.
    }
  }
  await self.clients.openWindow(url);
}

self.addEventListener("pushsubscriptionchange", (event) => {
  event.waitUntil(renewSubscription(event));
});

/** O navegador trocou a inscrição: refaz com a mesma chave e avisa o servidor. */
async function renewSubscription({ oldSubscription, newSubscription }) {
  let subscription = newSubscription;
  if (!subscription) {
    // Nem todo navegador entrega a inscrição antiga; a chave é a do servidor.
    const applicationServerKey =
      oldSubscription?.options?.applicationServerKey || (await serverKey());
    if (!applicationServerKey) return;
    subscription = await self.registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey,
    });
  }
  const { endpoint, keys } = subscription.toJSON();
  await fetch("/api/notifications/devices", {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ endpoint, keys }),
  });
}

async function serverKey() {
  const response = await fetch("/api/notifications", {
    credentials: "same-origin",
  });
  return response.ok ? (await response.json()).public_key : null;
}

/**
 * Oferta de instalação do navegador (`beforeinstallprompt`).
 *
 * O evento vem uma vez, logo na abertura, e a tela com o botão pode abrir bem
 * depois: por isso a oferta fica guardada aqui, fora dos componentes. Só o
 * Chrome, o Edge e parentes a mandam; no iPhone ela não existe.
 */

type InstallPromptEvent = Event & {
  prompt: () => Promise<unknown>;
};

let offer: InstallPromptEvent | null = null;
const listeners = new Set<() => void>();

function setOffer(next: InstallPromptEvent | null) {
  offer = next;
  listeners.forEach((notify) => notify());
}

/** Começa a escutar. Chamado uma vez, na carga do app (`PwaLifecycle`). */
export function listenForInstallOffer(target: EventTarget) {
  target.addEventListener("beforeinstallprompt", (event) => {
    // Troca a faixa automática do Chrome pelo botão do app.
    event.preventDefault();
    setOffer(event as InstallPromptEvent);
  });
  target.addEventListener("appinstalled", () => setOffer(null));
}

export function subscribeInstallOffer(notify: () => void) {
  listeners.add(notify);
  return () => void listeners.delete(notify);
}

export const canInstall = () => offer !== null;

/** Abre o pedido do navegador. A oferta vale um uso só, aceita ou não. */
export function promptInstall() {
  const current = offer;
  setOffer(null);
  void current?.prompt().catch(() => {});
}

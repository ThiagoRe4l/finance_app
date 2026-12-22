import { useEffect } from "react";
import { toast } from "sonner";

import { assetScripts, isNewVersion } from "@/lib/app-version.ts";
import { listenForInstallOffer } from "@/lib/install-prompt.ts";

// Na carga do módulo, e não num efeito: o navegador pode oferecer a instalação
// antes de o React montar.
if (typeof window !== "undefined") listenForInstallOffer(window);

/**
 * Registro do service worker (PWA-1) e aviso de versão nova (PWA-2,
 * `docs/pwa-notificacoes.md`). Mora no `__root.tsx` e não desenha nada: o aviso
 * sai pelo `Toaster`. `enabled` é falso fora do build de produção.
 */
export function PwaLifecycle({
  enabled,
  reload = () => window.location.reload(),
}: {
  enabled: boolean;
  reload?: () => void;
}) {
  useEffect(() => {
    if (!enabled || !("serviceWorker" in navigator)) return;
    navigator.serviceWorker
      .register("/sw.js", { scope: "/", updateViaCache: "none" })
      // Sem ele o app funciona igual, só não instala nem avisa.
      .catch((error) => console.warn("Service worker não registrado", error));
  }, [enabled]);

  useEffect(() => {
    if (!enabled) return;
    const current = assetScripts(
      [...document.scripts].map((script) => script.outerHTML).join(""),
    );

    async function check() {
      if (document.visibilityState !== "visible") return;
      try {
        const response = await fetch("/", { cache: "no-store" });
        if (!response.ok) return;
        if (!isNewVersion(current, assetScripts(await response.text()))) return;
      } catch {
        return; // Sem rede: tenta de novo na próxima volta.
      }
      // Só oferece: recarregar sozinho perderia um formulário aberto.
      toast("Há uma versão nova do Fisco.", {
        id: "app-update",
        duration: Infinity,
        action: { label: "Atualizar", onClick: () => reload() },
        cancel: { label: "Depois", onClick: () => {} },
        classNames: { actionButton: "min-h-11", cancelButton: "min-h-11" },
      });
    }

    document.addEventListener("visibilitychange", check);
    return () => document.removeEventListener("visibilitychange", check);
    // `reload` fica de fora: só o teste a passa.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [enabled]);

  return null;
}

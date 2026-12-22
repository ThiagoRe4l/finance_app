import { useSyncExternalStore } from "react";
import { Download } from "lucide-react";

import {
  canInstall,
  promptInstall,
  subscribeInstallOffer,
} from "@/lib/install-prompt.ts";

/**
 * "Instalar app", só enquanto o navegador oferece a instalação; fora disso
 * (já instalado, iPhone, Firefox) não renderiza nada.
 */
export function InstallButton() {
  const available = useSyncExternalStore(
    subscribeInstallOffer,
    canInstall,
    () => false,
  );
  if (!available) return null;

  return (
    <button
      type="button"
      onClick={promptInstall}
      className="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border border-border bg-card px-4 text-sm font-medium text-foreground transition-colors hover:bg-accent"
    >
      <Download className="h-4 w-4" aria-hidden="true" />
      Instalar app
    </button>
  );
}

import { Link } from "@tanstack/react-router";
import { Bell } from "lucide-react";

/**
 * Sino que abre `/notificacoes` (`docs/pwa-notificacoes.md` → N-5), ao lado da
 * conta. Na barra superior é só o ícone, com 44 px; na Sidebar, uma linha igual
 * à do "Sair".
 */
export function NotificationBell({
  variant = "sidebar",
}: {
  variant?: "sidebar" | "topbar";
}) {
  if (variant === "topbar") {
    return (
      <Link
        to="/notificacoes"
        activeOptions={{ exact: true }}
        aria-label="Notificações"
        className="grid h-11 w-11 shrink-0 place-items-center rounded-lg text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent hover:text-sidebar-foreground aria-[current=page]:bg-sidebar-accent aria-[current=page]:text-sidebar-foreground"
      >
        <Bell className="h-5 w-5" />
      </Link>
    );
  }

  return (
    <Link
      to="/notificacoes"
      activeOptions={{ exact: true }}
      className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-sidebar-foreground/80 transition-colors hover:bg-sidebar-accent hover:text-sidebar-foreground pointer-coarse:min-h-11 aria-[current=page]:bg-sidebar-primary aria-[current=page]:font-medium aria-[current=page]:text-sidebar-primary-foreground aria-[current=page]:shadow-[inset_0_0_0_1px_var(--sidebar-border)]"
    >
      <Bell className="h-4 w-4" />
      Notificações
    </Link>
  );
}

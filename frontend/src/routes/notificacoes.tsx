import { createFileRoute } from "@tanstack/react-router";

import { AppShell } from "@/components/layout/AppShell";
import { PageHeader } from "@/components/dashboard/PageHeader";
import { NotificationsPanel } from "@/components/notifications/NotificationsPanel";
import { InstallButton } from "@/components/pwa/InstallButton";

export const Route = createFileRoute("/notificacoes")({
  head: () => ({
    meta: [
      { title: "Notificações — Fisco" },
      {
        name: "description",
        content: "Escolha os lembretes do mês e os aparelhos que os recebem.",
      },
    ],
  }),
  component: NotificacoesPage,
});

function NotificacoesPage() {
  return (
    <AppShell>
      <PageHeader
        title="Notificações"
        description="Lembretes para fechar o mês em dia. Nenhum valor aparece no aviso."
      />
      <div className="max-w-2xl space-y-6">
        <InstallButton />
        <NotificationsPanel />
      </div>
    </AppShell>
  );
}

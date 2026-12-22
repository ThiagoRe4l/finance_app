import {
  Outlet,
  Link,
  createRootRoute,
  HeadContent,
  Scripts,
} from "@tanstack/react-router";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState } from "react";

import { Toaster } from "@/components/ui/sonner";
import { AuthGate } from "@/components/auth/AuthGate.tsx";
import { PwaLifecycle } from "@/components/pwa/PwaLifecycle.tsx";

import appCss from "../styles.css?url";

function NotFoundComponent() {
  return (
    <div className="flex min-h-dvh items-center justify-center bg-background px-4">
      <div className="max-w-md text-center">
        <h1 className="text-7xl font-bold text-foreground">404</h1>
        <h2 className="mt-4 text-xl font-semibold text-foreground">
          Page not found
        </h2>
        <p className="mt-2 text-sm text-muted-foreground">
          The page you're looking for doesn't exist or has been moved.
        </p>
        <div className="mt-6">
          <Link
            to="/"
            className="inline-flex items-center justify-center rounded-md bg-primary px-4 py-2 text-sm font-medium text-primary-foreground transition-colors hover:bg-primary/90"
          >
            Go home
          </Link>
        </div>
      </div>
    </div>
  );
}

export const Route = createRootRoute({
  head: () => ({
    meta: [
      { charSet: "utf-8" },
      // `viewport-fit=cover`: pré-requisito da barra inferior (M-1), para
      // `env(safe-area-inset-*)` valer algo. `interactive-widget`: o teclado
      // do Android encolhe o layout viewport, e não só o visual — sem isso o
      // `dvh` não enxerga o teclado e o rodapé do formulário fica embaixo
      // dele (Chrome 108+; o Safari do iOS ignora). Ver docs/mobile-first.md.
      {
        name: "viewport",
        content:
          "width=device-width, initial-scale=1, viewport-fit=cover, interactive-widget=resizes-content",
      },
      { title: "Fisco — Organizador Financeiro Pessoal" },
      {
        name: "description",
        content:
          "Organize suas finanças pessoais com clareza: dashboard, categorias, parcelamentos e fluxo mensal.",
      },
      { name: "author", content: "Fisco" },
      // App instalado (PWA-3): a barra do sistema na cor da barra superior e,
      // no iPhone, janela própria com o nome curto embaixo do ícone.
      { name: "theme-color", content: "#F1EDE3" },
      { name: "mobile-web-app-capable", content: "yes" },
      { name: "apple-mobile-web-app-capable", content: "yes" },
      { name: "apple-mobile-web-app-title", content: "Fisco" },
      {
        property: "og:title",
        content: "Fisco — Organizador Financeiro Pessoal",
      },
      {
        property: "og:description",
        content: "Dashboard minimalista para finanças pessoais.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary" },
    ],
    links: [
      { rel: "stylesheet", href: appCss },
      // Ícones da aba e do atalho do iOS (M-17; substitui o ícone da fatia 4 de
      // docs/periodos.md). Em `public/`, servidos na raiz: a Vercel serve o
      // arquivo antes do rewrite para o shell. O `.ico` declara "32x32", não
      // "any": com "any" o Chrome e o Edge o preferem ao SVG. Assim o SVG vence
      // onde é suportado, e o `.ico` fica para quem não lê SVG.
      { rel: "icon", href: "/favicon.ico", sizes: "32x32" },
      { rel: "icon", href: "/favicon.svg", type: "image/svg+xml" },
      { rel: "apple-touch-icon", href: "/apple-touch-icon.png" },
      { rel: "manifest", href: "/manifest.webmanifest" },
      { rel: "preconnect", href: "https://fonts.googleapis.com" },
      {
        rel: "preconnect",
        href: "https://fonts.gstatic.com",
        crossOrigin: "anonymous",
      },
      {
        rel: "stylesheet",
        href: "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&family=Fraunces:opsz,wght@9..144,400..600&display=swap",
      },
    ],
  }),
  shellComponent: RootShell,
  component: RootComponent,
  notFoundComponent: NotFoundComponent,
});

function RootShell({ children }: { children: React.ReactNode }) {
  return (
    <html lang="pt-BR">
      <head>
        <HeadContent />
      </head>
      <body>
        {children}
        <Scripts />
      </body>
    </html>
  );
}

function RootComponent() {
  /*
   * O `QueryClient` nasce dentro do componente, não em escopo de módulo. Isto
   * roda em TanStack Start, que renderiza no servidor: um cliente em escopo de
   * módulo seria compartilhado entre requisições e vazaria o cache de um
   * usuário para outro.
   */
  const [queryClient] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            // O backend é local e os dados mudam por ação do próprio usuário;
            // refetch a cada foco de janela só geraria requisição à toa.
            refetchOnWindowFocus: false,
            retry: 1,
          },
        },
      }),
  );

  return (
    <QueryClientProvider client={queryClient}>
      {/*
        Feedback de sucesso das ações de escrita. Fica no root porque toda tela
        vai precisar — sem ele, um POST bem-sucedido não dá sinal nenhum ao
        usuário além da lista mudando.

        No topo, nunca embaixo: abaixo de 600 px o sonner estica o toast na
        largura toda, e embaixo ele cobriria a barra inferior e o botão
        flutuante (M-1, M-2). No celular desce a área segura e a barra
        superior, cuja altura a fatia 1c define em `--app-topbar-height`.
        Os 16px são o deslocamento padrão do sonner no celular.

        `offset` vale acima de 600 px (`mobileOffset` só até lá): de 601 a
        1023 px a barra superior ainda existe e precisa ser descontada. A
        partir de `lg` a variável é 0 e sobram os 24px padrão (M-10).
      */}
      <Toaster
        position="top-right"
        richColors
        offset={{
          top: "calc(env(safe-area-inset-top) + var(--app-topbar-height, 0px) + 24px)",
        }}
        mobileOffset={{
          top: "calc(env(safe-area-inset-top) + var(--app-topbar-height, 0px) + 16px)",
        }}
      />
      {/* Fora do AuthGate: vale também na tela de login. */}
      <PwaLifecycle enabled={import.meta.env.PROD} />
      {/*
        Gate de autenticação (D-Auth-6). Envolve o `Outlet`, então as 5 telas
        herdam a proteção sem cada rota precisar lembrar — adicionar uma rota
        nova não cria um buraco.

        ⚠️ É UX, não segurança: a proteção real é a dependency `current_user`
        no backend. Ver o comentário no próprio AuthGate.
      */}
      <AuthGate>
        <Outlet />
      </AuthGate>
    </QueryClientProvider>
  );
}

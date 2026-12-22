/**
 * O sino da Sidebar e da barra superior (N-5). Escrito antes da implementação.
 */
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  RouterProvider,
  createMemoryHistory,
  createRootRoute,
  createRouter,
} from "@tanstack/react-router";
import type { FunctionComponent } from "react";

import { Sidebar } from "@/components/dashboard/Sidebar";
import { BottomNav } from "@/components/layout/BottomNav";
import { TopBar } from "@/components/layout/TopBar";

beforeEach(() => {
  vi.stubGlobal("scrollTo", () => {});
  vi.stubGlobal(
    "fetch",
    vi.fn(async () => new Response(JSON.stringify({ email: "a@b.c" }))),
  );
});
afterEach(() => vi.unstubAllGlobals());

async function renderAt(component: FunctionComponent, path = "/") {
  const router = createRouter({
    routeTree: createRootRoute({ component }),
    history: createMemoryHistory({ initialEntries: [path] }),
  });
  render(
    <QueryClientProvider client={new QueryClient()}>
      <RouterProvider router={router as never} />
    </QueryClientProvider>,
  );
  await screen.findAllByRole("link");
}

it.each([
  ["Sidebar", Sidebar],
  ["barra superior", TopBar],
])("%s: o sino leva a /notificacoes", async (_name, component) => {
  await renderAt(component);
  const bell = screen.getByRole("link", { name: "Notificações" });
  expect(bell.getAttribute("href")).toBe("/notificacoes");
});

it("barra superior: alvo de 44 px e marca a tela atual", async () => {
  await renderAt(TopBar, "/notificacoes");
  const bell = screen.getByRole("link", { name: "Notificações" });
  expect(bell.className.split(" ")).toEqual(
    expect.arrayContaining(["h-11", "w-11", "shrink-0"]),
  );
  expect(bell.getAttribute("aria-current")).toBe("page");
});

// ✅ Regressão: já passa antes da implementação.
it("barra inferior: não ganha o sino", async () => {
  await renderAt(BottomNav);
  expect(screen.queryByRole("link", { name: "Notificações" })).toBeNull();
});

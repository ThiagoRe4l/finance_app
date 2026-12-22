/**
 * Registro do service worker e aviso de versão nova (PWA-1 e PWA-2).
 * Escrito antes da implementação.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { toast } from "sonner";

import { Toaster } from "@/components/ui/sonner";
import { PwaLifecycle } from "./PwaLifecycle";

const page = (hash: string) =>
  `<script type="module" src="/assets/index-${hash}.js"></script>`;

let register: ReturnType<typeof vi.fn>;
let fetchMock: ReturnType<typeof vi.fn>;
let visibility: DocumentVisibilityState;

beforeEach(() => {
  register = vi.fn().mockResolvedValue({});
  Object.defineProperty(navigator, "serviceWorker", {
    configurable: true,
    value: { register },
  });
  visibility = "visible";
  Object.defineProperty(document, "visibilityState", {
    configurable: true,
    get: () => visibility,
  });
  fetchMock = vi.fn(async () => new Response(page("bbb")));
  vi.stubGlobal("fetch", fetchMock);

  const script = document.createElement("script");
  script.type = "text/plain"; // o jsdom não deve tentar baixá-lo
  script.setAttribute("src", "/assets/index-aaa.js");
  script.id = "entry";
  document.head.append(script);
});

afterEach(() => {
  act(() => void toast.dismiss());
  document.getElementById("entry")?.remove();
  vi.unstubAllGlobals();
  Reflect.deleteProperty(navigator, "serviceWorker");
  Reflect.deleteProperty(document, "visibilityState");
});

function setup(enabled = true) {
  const reload = vi.fn();
  const view = render(
    <>
      <Toaster />
      <PwaLifecycle enabled={enabled} reload={reload} />
    </>,
  );
  return { reload, ...view };
}

async function comeBack(state: DocumentVisibilityState = "visible") {
  visibility = state;
  await act(async () => {
    document.dispatchEvent(new Event("visibilitychange"));
    await new Promise((r) => setTimeout(r, 20));
  });
}

const notice = () => screen.queryByText("Há uma versão nova do Fisco.");

describe("PwaLifecycle", () => {
  it("registra o service worker na raiz", () => {
    setup();
    expect(register).toHaveBeenCalledWith("/sw.js", {
      scope: "/",
      updateViaCache: "none",
    });
  });

  it("fora de produção não registra nem procura versão", async () => {
    setup(false);
    await comeBack();
    expect(register).not.toHaveBeenCalled();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("navegador sem service worker não quebra a tela", () => {
    Reflect.deleteProperty(navigator, "serviceWorker");
    expect(() => setup()).not.toThrow();
  });

  it("ao voltar, busca / sem cache e oferece Atualizar, sem recarregar sozinho", async () => {
    const { reload } = setup();
    await comeBack();
    expect(fetchMock).toHaveBeenCalledWith("/", { cache: "no-store" });
    await waitFor(() => expect(notice()).not.toBeNull());
    expect(reload).not.toHaveBeenCalled();

    await userEvent.click(screen.getByRole("button", { name: "Atualizar" }));
    expect(reload).toHaveBeenCalledTimes(1);
  });

  it("voltar duas vezes mostra um aviso só", async () => {
    setup();
    await comeBack();
    await comeBack();
    await waitFor(() =>
      expect(screen.getAllByText("Há uma versão nova do Fisco.")).toHaveLength(
        1,
      ),
    );
  });

  it("a mesma versão não gera aviso", async () => {
    fetchMock.mockImplementation(async () => new Response(page("aaa")));
    setup();
    await comeBack();
    expect(fetchMock).toHaveBeenCalled();
    expect(notice()).toBeNull();
  });

  it("indo para segundo plano, não busca nada", async () => {
    setup();
    await comeBack("hidden");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sem rede ou com erro do servidor, fica quieto", async () => {
    setup();
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await comeBack();
    fetchMock.mockResolvedValueOnce(new Response(page("bbb"), { status: 503 }));
    await comeBack();
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(notice()).toBeNull();
  });

  it("desmontado, para de procurar", async () => {
    const { unmount } = setup();
    unmount();
    await comeBack();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

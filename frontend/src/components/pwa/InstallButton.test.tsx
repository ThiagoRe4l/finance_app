/**
 * Botão "Instalar app": só aparece quando o navegador oferece.
 * Escrito antes da implementação.
 */
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";

import "./PwaLifecycle"; // é quem começa a escutar, já na abertura do app
import { InstallButton } from "./InstallButton";

function offer(outcome: "accepted" | "dismissed" = "accepted") {
  const event = Object.assign(
    new Event("beforeinstallprompt", { cancelable: true }),
    {
      prompt: vi.fn().mockResolvedValue(undefined),
      userChoice: Promise.resolve({ outcome }),
    },
  );
  act(() => void window.dispatchEvent(event));
  return event;
}

const button = () => screen.queryByRole("button", { name: "Instalar app" });

afterEach(() => {
  act(() => void window.dispatchEvent(new Event("appinstalled")));
});

describe("InstallButton", () => {
  it("sem oferta do navegador, não renderiza nada", () => {
    const { container } = render(<InstallButton />);
    expect(container.innerHTML).toBe("");
  });

  it("aparece mesmo se a oferta veio antes de a tela abrir", () => {
    const event = offer();
    render(<InstallButton />);
    expect(button()).not.toBeNull();
    expect(event.defaultPrevented).toBe(true);
  });

  it("aparece se a oferta vem com a tela aberta, e some ao instalar", () => {
    render(<InstallButton />);
    offer();
    expect(button()).not.toBeNull();
    act(() => void window.dispatchEvent(new Event("appinstalled")));
    expect(button()).toBeNull();
  });

  it.each(["accepted", "dismissed"] as const)(
    "o toque abre o pedido uma vez e o botão some (%s): a oferta vale um uso",
    async (outcome) => {
      const event = offer(outcome);
      render(<InstallButton />);
      await userEvent.click(button()!);
      expect(event.prompt).toHaveBeenCalledTimes(1);
      expect(button()).toBeNull();
    },
  );

  it("alvo de toque de 44 px", () => {
    offer();
    render(<InstallButton />);
    expect(button()!.className).toMatch(/\bmin-h-11\b/);
  });
});

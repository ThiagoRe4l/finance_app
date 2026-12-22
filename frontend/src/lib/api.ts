import { resolveApiBaseUrl } from "./config.ts";
import { ApiError, errorMessage } from "./api-error.ts";

// Resolvida em build (ver config.ts). `import.meta.env` é substituído pelo
// Vite em tempo de compilação; em dev, sem a variável, cai no localhost:8000.
const API_BASE_URL = resolveApiBaseUrl(
  import.meta.env as Record<string, string | undefined>,
);

export async function apiFetch<T>(
  endpoint: string,
  options?: RequestInit,
): Promise<T> {
  const response = await fetch(`${API_BASE_URL}${endpoint}`, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...options?.headers,
    },
  });

  if (!response.ok) {
    const errorData = await response.json().catch(() => null);
    // `detail` vem como texto ou, no 422 do Pydantic, como lista de erros.
    throw new ApiError(
      errorMessage(errorData, response.statusText || "Erro desconhecido."),
      response.status,
    );
  }

  // Os DELETE do backend respondem 204 sem corpo. Chamar .json() num corpo
  // vazio rejeita a promise — ou seja, a exclusão dava certo e o cliente
  // enxergava erro. Ver "Operações de escrita" no CLAUDE.md.
  if (response.status === 204) {
    return undefined as T;
  }

  return response.json();
}

export const api = {
  get: <T>(endpoint: string) => apiFetch<T>(endpoint, { method: "GET" }),
  post: <T>(endpoint: string, data: unknown) =>
    apiFetch<T>(endpoint, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  // Só PATCH: toda edição de tela é parcial e cada verbo custa um método aqui.
  patch: <T>(endpoint: string, data: unknown) =>
    apiFetch<T>(endpoint, {
      method: "PATCH",
      body: JSON.stringify(data),
    }),
  delete: (endpoint: string) => apiFetch<void>(endpoint, { method: "DELETE" }),
};

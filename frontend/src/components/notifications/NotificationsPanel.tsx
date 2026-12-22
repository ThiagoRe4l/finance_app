/**
 * Notificações: este aparelho e o que avisar (`docs/pwa-notificacoes.md` → N-5
 * e Parte C). A regra do push mora em `lib/push.ts`; aqui, só a ligação.
 */
import { useId, useState, type ReactNode } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertCircle,
  BellOff,
  BellRing,
  RotateCw,
  Send,
  Share,
} from "lucide-react";
import { toast } from "sonner";

import { PanelTitle } from "@/components/dashboard/PanelTitle";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { Switch } from "@/components/ui/switch";
import { api } from "@/lib/api";
import {
  notificationErrorMessage,
  type NotificationConfig,
  type NotificationPatch,
} from "@/lib/notifications";
import {
  PushError,
  disableDevice,
  enableDevice,
  pushSupport,
  readDevice,
  readSupportEnv,
  sendTest,
  type DeviceState,
  type PushServer,
} from "@/lib/push";

const QUERY_KEY = ["notifications"] as const;
const DAYS = Array.from({ length: 31 }, (_, i) => i + 1);

const server: PushServer = {
  register: (device) =>
    api.post<NotificationConfig>("/notifications/devices", device),
  remove: (endpoint) =>
    api.post<void>("/notifications/devices/remove", { endpoint }),
  test: (endpoint) =>
    api.post<void>("/notifications/devices/test", { endpoint }),
};

type Loaded = { config: NotificationConfig; device: DeviceState };

async function load(): Promise<Loaded> {
  const config = await api.get<NotificationConfig>("/notifications");
  const support = pushSupport(readSupportEnv());
  return readDevice({
    config,
    support,
    permission: support === "ok" ? Notification.permission : "default",
    container: navigator.serviceWorker,
    server,
  });
}

function Panel({ children }: { children: ReactNode }) {
  return (
    <section className="rounded-2xl border border-border bg-card p-6 shadow-sm">
      {children}
    </section>
  );
}

function ErrorText({ error }: { error: unknown }) {
  return (
    <p role="alert" className="mt-4 flex gap-2 text-sm text-destructive">
      <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
      {notificationErrorMessage(error)}
    </p>
  );
}

function LoadingState() {
  return (
    <div role="status" className="space-y-6">
      <span className="sr-only">Carregando as notificações…</span>
      {[0, 1].map((i) => (
        <Panel key={i}>
          <Skeleton className="h-6 w-40" />
          <Skeleton className="mt-3 h-4 w-full" />
          <Skeleton className="mt-6 h-11 w-48" />
        </Panel>
      ))}
    </div>
  );
}

function LoadError({
  error,
  onRetry,
  isRetrying,
}: {
  error: unknown;
  onRetry: () => void;
  isRetrying: boolean;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col justify-between gap-4 rounded-2xl border border-destructive/30 bg-destructive/5 p-6 md:flex-row md:items-center"
    >
      <div className="flex items-start gap-3">
        <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-destructive" />
        <div>
          <p className="text-sm font-medium">
            Não foi possível carregar as notificações
          </p>
          <p className="mt-1 text-xs text-muted-foreground">
            {notificationErrorMessage(error)}
          </p>
        </div>
      </div>
      <Button
        variant="outline"
        onClick={onRetry}
        disabled={isRetrying}
        className="h-11 lg:h-9"
      >
        <RotateCw className={isRetrying ? "animate-spin" : ""} />
        {isRetrying ? "Tentando…" : "Tentar novamente"}
      </Button>
    </div>
  );
}

const DEVICE_TEXT: Record<DeviceState, { title: string; text: string }> = {
  "not-configured": {
    title: "Avisos indisponíveis por enquanto",
    text: "Os avisos ainda não foram ligados no servidor. Você já pode deixar suas escolhas prontas abaixo.",
  },
  unsupported: {
    title: "Este navegador não recebe avisos",
    text: "Tente com o Chrome, Edge ou Firefox atualizado. No iPhone, é preciso o iOS 16.4 ou mais novo.",
  },
  "ios-install": {
    title: "Falta instalar o Fisco",
    text: "No iPhone e no iPad, os avisos só chegam com o Fisco na tela de início.",
  },
  blocked: {
    title: "Avisos bloqueados",
    text: "Os avisos do Fisco estão bloqueados neste aparelho. Abra as configurações do site no navegador (ou do app, se instalou), permita as notificações e volte aqui.",
  },
  off: {
    title: "Desativado",
    text: "Este aparelho não recebe os avisos do Fisco.",
  },
  on: { title: "Ativo", text: "Este aparelho recebe os avisos do Fisco." },
  error: {
    title: "Não foi possível confirmar este aparelho",
    text: "Ele pode não receber os avisos. Confira a internet e tente de novo.",
  },
};

/** Aparelhos da pessoa além deste; a API conta todos. */
function otherDevices(device: DeviceState, total: number): string | null {
  const others = device === "on" ? total - 1 : total;
  if (others < 1 || (device !== "on" && device !== "off")) return null;
  return others === 1
    ? "Outro aparelho seu também está ativado."
    : `Outros ${others} aparelhos seus também estão ativados.`;
}

function DevicePanel({
  config,
  device,
  onRetry,
  isRetrying,
}: Loaded & { onRetry: () => void; isRetrying: boolean }) {
  const queryClient = useQueryClient();
  const refresh = () => queryClient.invalidateQueries({ queryKey: QUERY_KEY });
  // Uma leitura iniciada antes da ação traria o estado antigo por cima.
  const show = async (next: (old: Loaded) => Loaded) => {
    await queryClient.cancelQueries({ queryKey: QUERY_KEY });
    queryClient.setQueryData<Loaded>(QUERY_KEY, (old) => old && next(old));
  };

  const enable = useMutation({
    mutationFn: (permission: Promise<NotificationPermission>) =>
      enableDevice({
        permission,
        publicKey: config.public_key ?? "",
        container: navigator.serviceWorker,
        server,
      }),
    onSuccess: async (next) => {
      await show(() => ({ config: next, device: "on" }));
      toast.success("Avisos ativados neste aparelho.");
    },
    onError: refresh,
  });
  const disable = useMutation({
    mutationFn: () =>
      disableDevice({ container: navigator.serviceWorker, server }),
    onSuccess: async () => {
      await show((old) => ({ ...old, device: "off" }));
      toast.success("Avisos desativados neste aparelho.");
      void refresh();
    },
  });
  const test = useMutation({
    mutationFn: () => sendTest({ container: navigator.serviceWorker, server }),
    onSuccess: () =>
      toast.success("Teste enviado. Deve chegar em alguns segundos."),
    onError: refresh,
  });

  const busy = enable.isPending || disable.isPending || test.isPending;
  const start = (action: () => void) => {
    // Só o erro da última ação fica na tela.
    enable.reset();
    disable.reset();
    test.reset();
    action();
  };
  const error = enable.error ?? disable.error ?? test.error;
  // Negado já é o estado "bloqueado", que explica melhor do que o erro.
  const isDenied = error instanceof PushError && error.code === "denied";
  const { title, text } = DEVICE_TEXT[device];
  const others = otherDevices(device, config.devices);
  const Icon = device === "on" ? BellRing : BellOff;

  return (
    <Panel>
      <PanelTitle title="Este aparelho" />
      <div className="mt-5 flex items-start gap-3">
        <span
          className={`grid h-10 w-10 shrink-0 place-items-center rounded-full ${
            device === "on"
              ? "bg-primary text-primary-foreground"
              : "bg-secondary text-muted-foreground"
          }`}
        >
          <Icon className="h-5 w-5" />
        </span>
        <div className="min-w-0">
          <p className="text-sm font-medium">{title}</p>
          <p className="mt-1 text-sm text-muted-foreground">{text}</p>
          {others && (
            <p className="mt-1 text-sm text-muted-foreground">{others}</p>
          )}
        </div>
      </div>

      {device === "ios-install" && (
        <ol className="mt-4 list-decimal space-y-2 pl-5 text-sm">
          <li>
            Toque em Compartilhar{" "}
            <Share aria-hidden className="inline h-4 w-4 align-text-bottom" />.
          </li>
          <li>Escolha “Adicionar à Tela de Início”.</li>
          <li>Abra o Fisco pelo novo ícone e volte a esta tela.</li>
        </ol>
      )}

      {device === "off" && (
        <Button
          className="mt-5 h-11 w-full sm:w-auto lg:h-9"
          disabled={busy}
          onClick={() =>
            start(() => enable.mutate(Notification.requestPermission()))
          }
        >
          <BellRing />
          {enable.isPending ? "Ativando…" : "Ativar neste aparelho"}
        </Button>
      )}
      {device === "on" && (
        <div className="mt-5 flex flex-col gap-3 sm:flex-row">
          <Button
            className="h-11 lg:h-9"
            disabled={busy}
            onClick={() => start(() => test.mutate())}
          >
            <Send />
            {test.isPending ? "Enviando…" : "Enviar teste"}
          </Button>
          <Button
            variant="outline"
            className="h-11 lg:h-9"
            disabled={busy}
            onClick={() => start(() => disable.mutate())}
          >
            {disable.isPending ? "Desativando…" : "Desativar neste aparelho"}
          </Button>
        </div>
      )}
      {(device === "error" || device === "blocked") && (
        <Button
          variant="outline"
          className="mt-5 h-11 w-full sm:w-auto lg:h-9"
          disabled={isRetrying}
          onClick={onRetry}
        >
          <RotateCw className={isRetrying ? "animate-spin" : ""} />
          Verificar de novo
        </Button>
      )}
      {error && !isDenied && <ErrorText error={error} />}
    </Panel>
  );
}

/** A linha inteira é o alvo de toque: o rótulo se estica sobre ela (M-12). */
function PreferenceRow({
  label,
  description,
  checked,
  disabled,
  onChange,
}: {
  label: string;
  description: string;
  checked: boolean;
  disabled: boolean;
  onChange: (checked: boolean) => void;
}) {
  const id = useId();
  return (
    <div className="relative flex min-h-11 items-start justify-between gap-4">
      <div className="min-w-0">
        <Label
          htmlFor={id}
          className="block leading-5 after:absolute after:inset-0"
        >
          {label}
        </Label>
        <p id={`${id}-text`} className="mt-1 text-sm text-muted-foreground">
          {description}
        </p>
      </div>
      <Switch
        id={id}
        aria-describedby={`${id}-text`}
        checked={checked}
        disabled={disabled}
        onCheckedChange={onChange}
      />
    </div>
  );
}

function PreferencesPanel({ config }: { config: NotificationConfig }) {
  const queryClient = useQueryClient();
  const dayId = useId();
  // Ligado sem dia escolhido só existe na tela: o servidor precisa do dia.
  const [choosingDay, setChoosingDay] = useState(false);

  const save = useMutation({
    mutationFn: (patch: NotificationPatch) =>
      api.patch<NotificationConfig>("/notifications", patch),
    onSuccess: async (next) => {
      await queryClient.cancelQueries({ queryKey: QUERY_KEY });
      queryClient.setQueryData<Loaded>(
        QUERY_KEY,
        (old) => old && { ...old, config: next },
      );
      setChoosingDay(false);
    },
  });

  const { closing_day: closingDay } = config;
  const closingOn = closingDay !== null || choosingDay;

  return (
    <Panel>
      <PanelTitle
        title="O que avisar"
        subtitle="Vale para todos os seus aparelhos ativados. Os avisos saem entre 19h e 20h."
      />
      <div className="mt-5 space-y-5">
        <PreferenceRow
          label="Fim do mês"
          description="No último dia do mês, um lembrete para conferir como ele fechou."
          checked={config.month_end}
          disabled={save.isPending}
          onChange={(month_end) => save.mutate({ month_end })}
        />
        <div className="border-t border-border pt-5">
          <PreferenceRow
            label="Fechamento da fatura"
            description="No dia em que a fatura do cartão fecha."
            checked={closingOn}
            disabled={save.isPending}
            onChange={(on) => {
              if (on) setChoosingDay(true);
              else if (closingDay === null) setChoosingDay(false);
              else save.mutate({ closing_day: null });
            }}
          />
          {closingOn && (
            <div className="mt-4 space-y-2">
              <Label htmlFor={dayId} className="block">
                Dia do fechamento
              </Label>
              <Select
                value={closingDay === null ? "" : String(closingDay)}
                disabled={save.isPending}
                onValueChange={(day) =>
                  save.mutate({ closing_day: Number(day) })
                }
              >
                <SelectTrigger id={dayId} className="h-11 sm:max-w-56 lg:h-9">
                  <SelectValue placeholder="Escolha o dia" />
                </SelectTrigger>
                <SelectContent>
                  {DAYS.map((day) => (
                    <SelectItem
                      key={day}
                      value={String(day)}
                      className="max-lg:min-h-11"
                    >
                      Dia {day}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <p className="text-[13px] text-muted-foreground">
                {closingDay === null && "O aviso liga quando você escolher. "}
                Em mês mais curto, vale o último dia.
              </p>
            </div>
          )}
        </div>
      </div>
      {save.isPending && (
        <p role="status" className="mt-4 text-[13px] text-muted-foreground">
          Salvando…
        </p>
      )}
      {save.error && <ErrorText error={save.error} />}
    </Panel>
  );
}

export function NotificationsPanel() {
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: QUERY_KEY,
    queryFn: load,
    // Voltar dos ajustes do aparelho pode ter mudado a permissão.
    refetchOnWindowFocus: true,
  });

  if (!data && !error) return <LoadingState />;
  return (
    <div className="space-y-6">
      {error && (
        <LoadError
          error={error}
          onRetry={() => void refetch()}
          isRetrying={isFetching}
        />
      )}
      {data && (
        <>
          <DevicePanel
            {...data}
            onRetry={() => void refetch()}
            isRetrying={isFetching}
          />
          <PreferencesPanel config={data.config} />
        </>
      )}
    </div>
  );
}

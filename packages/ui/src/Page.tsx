import type { ReactNode } from "react";

/* O enquadramento de uma página: a largura de leitura e o cabeçalho.
 *
 * Saiu de `apps/web/src/components/AppShell.tsx` em 22/12/2026, quando o painel do dono
 * virou aplicativo próprio — ver docs/adr/0028-painel-do-dono-em-app-proprio.md. O
 * `AppShell` em si ficou lá, e não veio junto de propósito: ele monta a navegação a
 * partir dos módulos contratados, e a navegação do dono não é a do cliente. Isto aqui,
 * sim, é o mesmo dos dois lados — e precisa ser, senão o título da mesma seção sentaria
 * em alturas diferentes em cada app.
 */

/* Largura de leitura. Formulário fica estreito; listagem respira mais. */
export function Page({
  children,
  wide = false,
}: {
  children: ReactNode;
  wide?: boolean;
}) {
  return (
    <div
      className={
        "mx-auto w-full px-5 py-8 sm:px-8 sm:py-10 " + (wide ? "max-w-5xl" : "max-w-2xl")
      }
    >
      {children}
    </div>
  );
}

export function PageHeader({
  title,
  description,
  action,
  onBack,
}: {
  title: string;
  description?: string;
  action?: ReactNode;
  onBack?: () => void;
}) {
  return (
    <header className="mb-8">
      {onBack && (
        <button
          type="button"
          onClick={onBack}
          className="mb-3 inline-flex min-h-touch items-center gap-1.5 text-sm font-medium text-brand-link hover:underline"
        >
          <span aria-hidden="true">←</span> Voltar
        </button>
      )}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="min-w-0">
          <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">{title}</h1>
          {description && (
            <p className="mt-2 max-w-prose text-base text-ink-muted">{description}</p>
          )}
        </div>
        {action && <div className="shrink-0">{action}</div>}
      </div>
    </header>
  );
}

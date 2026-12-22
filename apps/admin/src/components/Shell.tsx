import { useState, type ReactNode } from "react";

import { theme } from "@decko/base";

/* Exportado porque o `App` tambem precisa dele para despachar a tela. Duas copias deste
 * tipo, uma em cada arquivo, compilavam sem erro ate alguem acrescentar uma area num so
 * lado — e o compilador entao reclamava de "dois tipos com o mesmo nome", que nao e a
 * frase que explica o que houve. */
export type View = "home" | "leads" | "meusClientes" | "assinaturas";

const AREAS: { chave: Exclude<View, "home">; titulo: string; descricao: string }[] = [
  /* Primeiro na lista de proposito: e o unico que tem gente esperando do outro lado. */
  {
    chave: "leads",
    titulo: "Pedidos de contato",
    descricao: "Quem pediu para falar com um consultor pela página pública.",
  },
  {
    chave: "meusClientes",
    titulo: "Meus clientes",
    descricao: "As empresas que usam o Decko, e em qual contato cada uma é cobrada.",
  },
  {
    chave: "assinaturas",
    titulo: "Assinaturas",
    descricao: "Planos, assinantes e a cobrança de cada mês — quem está em dia e quem não.",
  },
];

/* O enquadramento do painel do dono.
 *
 * Deliberadamente mais magro que o `AppShell` do app do cliente: aquele monta a navegação
 * a partir dos módulos contratados, porque cada empresa tem um conjunto diferente. Aqui há
 * uma pessoa e duas áreas, e as duas sempre existem — uma barra lateral que nunca muda
 * seria moldura sem função. Ver docs/adr/0028-painel-do-dono-em-app-proprio.md.
 */
export function Shell({
  nome,
  onSair,
  children,
}: {
  nome: string;
  onSair: () => void;
  children: (view: View, irPara: (destino: View) => void) => ReactNode;
}) {
  const [view, setView] = useState<View>("home");
  const [escuro, setEscuro] = useState(() => theme.get() === "dark");

  function alternarTema() {
    // `apply` ja grava a escolha; nao ha `set` separado.
    const novo = escuro ? "light" : "dark";
    theme.apply(novo);
    setEscuro(!escuro);
  }

  return (
    <div className="min-h-dvh bg-bg">
      <header className="flex items-center justify-between gap-4 border-b border-line bg-nav-bg px-5 py-3 sm:px-8">
        <button
          type="button"
          onClick={() => setView("home")}
          className="text-left text-sm font-bold tracking-tight text-nav-text"
        >
          Decko <span className="font-normal text-nav-text/60">plataforma</span>
        </button>
        <div className="flex items-center gap-4 text-sm">
          <span className="hidden text-nav-text/70 sm:inline">{nome}</span>
          <button
            type="button"
            onClick={alternarTema}
            className="min-h-touch text-nav-text/70 hover:text-nav-text"
          >
            {escuro ? "Modo claro" : "Modo escuro"}
          </button>
          <button
            type="button"
            onClick={onSair}
            className="min-h-touch text-nav-text/70 hover:text-nav-text"
          >
            Sair
          </button>
        </div>
      </header>

      <main>
        {view === "home" ? (
          <div className="mx-auto w-full max-w-2xl px-5 py-8 sm:px-8 sm:py-10">
            <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">
              Olá, {nome.split(" ")[0]}
            </h1>
            <p className="mt-2 text-base text-ink-muted">O que você quer acompanhar.</p>
            <div className="mt-7 grid gap-4 sm:grid-cols-2">
              {AREAS.map((area) => (
                <button
                  key={area.chave}
                  type="button"
                  onClick={() => setView(area.chave)}
                  className="rounded-xl border border-line bg-surface p-5 text-left shadow-xs transition hover:border-ink-faint/40 hover:shadow-md"
                >
                  <span className="block text-base font-semibold text-ink">{area.titulo}</span>
                  <span className="mt-1 block text-sm text-ink-muted">{area.descricao}</span>
                </button>
              ))}
            </div>
          </div>
        ) : (
          children(view, setView)
        )}
      </main>
    </div>
  );
}

import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { AppShell } from "./AppShell";

/* A marca leva para a página inicial.
 *
 * Este teste nasceu de um relato: "clico no nome do Decko, no canto esquerdo, e não
 * acontece nada; o nome está estático". A ligação do clique estava certa o tempo todo —
 * o que faltava era o aplicativo *parecer* clicável. O Tailwind 4 deixou de pôr a
 * mãozinha em `button`, e a marca não tinha nenhum estado de hover, então passar o mouse
 * nela era idêntico a passar em texto comum.
 *
 * O cursor em si é regra de CSS e o jsdom não o calcula, então ele é conferido no
 * navegador, não aqui. O que este teste tranca é o resto: a marca é um controle de
 * verdade, acessível pelo nome, e clicá-la chama `onHome` — nos dois tamanhos de tela,
 * porque são dois elementos distintos e já aconteceu de só um ser ligado. */

function montar(onHome = vi.fn()) {
  render(
    <AppShell
      tenantName="Prestadora de Teste"
      userName="Dono"
      items={[]}
      activeKey="home"
      onHome={onHome}
      onSignOut={() => {}}
    >
      <p>conteúdo</p>
    </AppShell>,
  );
  return onHome;
}

describe("a marca do Decko", () => {
  it("é um controle acessível pelo nome, e não texto solto", () => {
    montar();

    const marcas = screen.getAllByRole("button", { name: /Decko, voltar para a página inicial/i });
    // Dois: a lateral do computador e a barra do celular. Ambas ficam no documento; qual
    // delas aparece é decisão do CSS, que o jsdom não aplica.
    expect(marcas).toHaveLength(2);
    for (const marca of marcas) {
      expect(marca.tagName).toBe("BUTTON");
    }
  });

  it("leva para a página inicial quando clicada, em qualquer tamanho de tela", async () => {
    const onHome = montar();
    const usuario = userEvent.setup();

    const marcas = screen.getAllByRole("button", { name: /Decko, voltar para a página inicial/i });
    for (const marca of marcas) {
      await usuario.click(marca);
    }

    expect(onHome).toHaveBeenCalledTimes(marcas.length);
  });

  it("dá retorno visual de que clica", () => {
    montar();

    // Sem isto, passar o mouse na marca é indistinguível de passar em texto comum — que
    // foi exatamente o relato.
    for (const marca of screen.getAllByRole("button", {
      name: /Decko, voltar para a página inicial/i,
    })) {
      expect(marca.className).toMatch(/hover:/);
    }
  });
});

import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

/* O caso que importa aqui é de **ordem**, não de aparência: o anúncio de versão nova sai
 * ao avaliar o módulo, antes de a árvore React existir, e o aviso precisa aparecer mesmo
 * assim. Por isso cada teste recarrega os módulos — o estado que guarda "há versão
 * esperando" mora no módulo, e sobreviveria de um teste para o outro.
 *
 * As asserções são sobre `textContent` cru, e não com os matchers do jest-dom:
 * `vi.resetModules()` desfaz o registro que o `setupTests` faz uma vez, e `toHaveTextContent`
 * deixaria de existir no meio do arquivo. */
describe("AtualizacaoDisponivel", () => {
  beforeEach(() => {
    vi.resetModules();
  });

  it("aparece quando o anúncio saiu antes da tela montar", async () => {
    const pwa = await import("../lib/pwa");
    pwa.anunciarAtualizacao(async () => undefined);

    const { AtualizacaoDisponivel } = await import("./AtualizacaoDisponivel");
    render(<AtualizacaoDisponivel />);

    expect(screen.getByRole("status").textContent).toContain("versão nova");
  });

  it("aparece quando o anúncio sai com a tela já montada", async () => {
    const pwa = await import("../lib/pwa");
    const { AtualizacaoDisponivel } = await import("./AtualizacaoDisponivel");
    render(<AtualizacaoDisponivel />);

    expect(screen.queryByRole("status")).toBeNull();
    pwa.anunciarAtualizacao(async () => undefined);

    expect((await screen.findByRole("status")).textContent).toContain("versão nova");
  });

  it("fica calado enquanto não há versão esperando", async () => {
    const { AtualizacaoDisponivel } = await import("./AtualizacaoDisponivel");
    render(<AtualizacaoDisponivel />);

    expect(screen.queryByRole("status")).toBeNull();
  });
});

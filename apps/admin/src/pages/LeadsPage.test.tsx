import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, it, vi } from "vitest";

import type { LeadDaPlataforma } from "@decko/base";
import { LeadsPage } from "./LeadsPage";

/* A tela que existe para a landing não ser buraco negro.
 *
 * O que estes testes guardam:
 *
 * - a tela abre em **pendentes**, porque a pergunta da manhã é "com quem eu ainda não
 *   falei" — abrir em "todos" esconde quem espera atrás de quem já foi atendido;
 * - atender manda `atendido: true` **e** a observação, porque a conversa sem o que ficou
 *   combinado obriga a lembrar de cabeça na semana seguinte;
 * - e a lista é relida depois de marcar, senão quem acabou de ser atendido continua na
 *   tela como pendente e é respondido duas vezes. */

vi.mock("@decko/base", async (original) => ({
  ...(await original<typeof import("@decko/base")>()),
  plataforma: { leads: vi.fn(), marcarLead: vi.fn(), baixarLeadsCsv: vi.fn() },
}));

const { plataforma } = await import("@decko/base");

function lead(ajustes: Partial<LeadDaPlataforma> = {}): LeadDaPlataforma {
  return {
    id: "11111111-1111-1111-1111-111111111111",
    nome: "Nathan",
    empresa: "Fazenda Boa Vista",
    email: "nathan@exemplo.com.br",
    telefone: null,
    segmento: "Agro",
    mensagem: "Quero ver o pdv",
    origem: null,
    created_at: "2026-12-22T12:00:00Z",
    consentimento_em: "2026-12-22T12:00:00Z",
    atendido_em: null,
    observacao: null,
    ...ajustes,
  };
}

beforeEach(() => {
  vi.mocked(plataforma.leads).mockReset().mockResolvedValue([lead()]);
  vi.mocked(plataforma.marcarLead).mockReset().mockResolvedValue(lead());
});

it("abre pedindo só quem ainda espera resposta", async () => {
  render(<LeadsPage onBack={() => undefined} />);

  await screen.findByText(/Nathan/);
  expect(plataforma.leads).toHaveBeenCalledWith(true);
});

it("atender manda a marca e o que ficou combinado, e relê a lista", async () => {
  const usuario = userEvent.setup();
  render(<LeadsPage onBack={() => undefined} />);

  await usuario.click(await screen.findByText(/Nathan/));
  await usuario.type(screen.getByRole("textbox"), "Ligou, quer ver na quinta");
  await usuario.click(screen.getByRole("button", { name: /Marcar como atendido/ }));

  await waitFor(() =>
    expect(plataforma.marcarLead).toHaveBeenCalledWith("11111111-1111-1111-1111-111111111111", {
      atendido: true,
      observacao: "Ligou, quer ver na quinta",
    }),
  );
  // Duas leituras: a da abertura e a de depois de marcar.
  await waitFor(() => expect(vi.mocked(plataforma.leads).mock.calls.length).toBe(2));
});

it("mostra a data do consentimento, que é a prova que a LGPD pede", async () => {
  const usuario = userEvent.setup();
  render(<LeadsPage onBack={() => undefined} />);

  await usuario.click(await screen.findByText(/Nathan/));

  expect(screen.getByText("Consentiu em")).not.toBeNull();
});

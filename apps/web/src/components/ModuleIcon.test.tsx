import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ModuleIcon } from "./ModuleIcon";

/* Os ícones do Decko.
 *
 * Até 22/12/2026 eram PNGs. Viraram traço em SVG por dois motivos que estes testes
 * guardam: peso, num alvo que inclui PC antigo de caixa, e cor herdada, que é o que faz o
 * mesmo desenho servir o tema claro, o escuro e o acento do módulo sem segunda arte. */

describe("ModuleIcon", () => {
  it("desenha em SVG, e não em imagem", () => {
    const { container } = render(<ModuleIcon name="store" />);

    const svg = container.querySelector("svg");
    expect(svg).toBeTruthy();
    expect(container.querySelector("img")).toBeNull();
  });

  it("herda a cor de quem o contém", () => {
    // É isto que o PNG não fazia. Sem `currentColor` o ícone precisaria de uma arte por
    // tema e por acento de módulo — e foi assim que a pasta chegou a 720 kB.
    const { container } = render(<ModuleIcon name="store" />);

    expect(container.querySelector("svg")?.getAttribute("stroke")).toBe("currentColor");
    expect(container.querySelector("svg")?.getAttribute("fill")).toBe("none");
  });

  it("não se anuncia ao leitor de tela", () => {
    // Quem nomeia o módulo é o título ao lado; o ícone repetiria o nome.
    const { container } = render(<ModuleIcon name="store" />);

    expect(container.querySelector("svg")?.getAttribute("aria-hidden")).toBe("true");
  });

  it("cai no genérico quando o módulo pede um nome que não existe", () => {
    // Módulo novo declara o ícone dele no module.toml antes de alguém desenhá-lo. Sem a
    // volta, a vitrine quebraria por causa de uma linha de manifesto.
    const { container } = render(<ModuleIcon name="modulo-que-ainda-nao-tem-arte" />);

    expect(container.querySelector("svg")).toBeTruthy();
    expect(container.querySelector("svg")?.innerHTML.trim()).not.toBe("");
  });

  it("mantém a espessura do traço quando muda de tamanho", () => {
    // 22 no menu e 32 na placa. Se a espessura acompanhasse o tamanho, o menor pareceria
    // apagado ao lado do maior, e o conjunto deixaria de parecer um sistema.
    const menu = render(<ModuleIcon name="store" size={22} />).container.querySelector("svg");
    const placa = render(<ModuleIcon name="store" size={32} />).container.querySelector("svg");

    expect(menu?.getAttribute("stroke-width")).toBe(placa?.getAttribute("stroke-width"));
    expect(menu?.getAttribute("width")).toBe("22");
    expect(placa?.getAttribute("width")).toBe("32");
  });

  it("desenha todo ícone que algum módulo ou tela declara", () => {
    // A lista é a união do que os module.toml pedem e do que App.tsx e a vitrine usam.
    // Faltar um aqui não quebra a tela — ela cai no genérico —, mas deixa dois módulos
    // com o mesmo desenho, que é pior do que o erro: parece de propósito.
    const declarados = [
      "apps",
      "bank",
      "boxes",
      "card",
      "chart",
      "drone",
      "home",
      "people",
      "register",
      "settings",
      "shield",
      "store",
      "truck",
    ];

    const generico = render(<ModuleIcon name="apps" />).container.querySelector("svg")?.innerHTML;

    for (const nome of declarados) {
      const desenho = render(<ModuleIcon name={nome} />).container.querySelector("svg")?.innerHTML;
      expect(desenho, `'${nome}' não tem desenho próprio`).toBeTruthy();
      if (nome !== "apps") {
        expect(desenho, `'${nome}' está caindo no ícone genérico`).not.toBe(generico);
      }
    }
  });
});

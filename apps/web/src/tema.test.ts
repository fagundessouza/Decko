import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { describe, expect, it } from "vitest";

/* Lido do disco, e nao por `import ... ?raw`: o plugin do Tailwind intercepta todo `.css`
 * e devolve string vazia para o import cru, o que faria este arquivo medir o nada e passar
 * sem afirmar coisa alguma. Por usar Node, ele e compilado pelo tsconfig.node.json. */
const TOKENS = readFileSync(resolve(process.cwd(), "../../packages/tokens/tokens.css"), "utf8");

/* O contraste da paleta, medido contra o arquivo de tokens de verdade.
 *
 * Isto existe porque contraste é o tipo de coisa que regride em silêncio: alguém clareia
 * um cinza para a tela ficar "mais leve", ninguém vê diferença na própria tela, e quem
 * enxerga mal deixa de ler o rótulo. Nenhum teste de componente pega isso.
 *
 * Em 22/12/2026, quando a paleta foi refeita, a medição achou três reprovações que já
 * estavam no ar — entre elas o verde do botão principal, que dava 3,70 com o rótulo claro
 * em cima, abaixo do mínimo para texto de tamanho normal.
 *
 * Alvos da WCAG 2.1 AA: 4,5 para texto normal, 3,0 para texto grande, ícone e borda. */

/** Lê um token dentro de um bloco. `escopo` vazio é o `:root` do tema claro. */
function cor(nome: string, escopo: "claro" | "escuro"): string {
  const bloco =
    escopo === "claro"
      ? TOKENS.slice(0, TOKENS.indexOf('[data-theme="dark"]'))
      : TOKENS.slice(TOKENS.indexOf('[data-theme="dark"]'));

  // O último vence: no CSS, a redeclaração dentro do mesmo bloco sobrescreve.
  const achados = [...bloco.matchAll(new RegExp(`--${nome}:\\s*([^;]+);`, "g"))];

  // O tema escuro redeclara só o que muda; o resto continua valendo do `:root`. Sem esta
  // volta, o teste mediria a ausência de um token em vez do valor que a tela usa.
  if (achados.length === 0 && escopo === "escuro") return cor(nome, "claro");
  expect(achados.length, `token --${nome} não existe no tema ${escopo}`).toBeGreaterThan(0);

  const valor = achados[achados.length - 1][1].trim();
  const alias = valor.match(/^var\(--([a-z0-9-]+)\)$/);
  return alias ? cor(alias[1], escopo) : valor;
}

function canal(c: number): number {
  const v = c / 255;
  return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
}

function luminancia(hex: string): number {
  const h = hex.replace("#", "");
  expect(h, `'${hex}' não é um hexadecimal de 6 dígitos`).toMatch(/^[0-9a-fA-F]{6}$/);
  const [r, g, b] = [0, 2, 4].map((i) => canal(parseInt(h.slice(i, i + 2), 16)));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function razao(a: string, b: string): number {
  const [maior, menor] = [luminancia(a), luminancia(b)].sort((x, y) => y - x);
  return (maior + 0.05) / (menor + 0.05);
}

const SUPERFICIES = ["dk-bg", "dk-surface", "dk-surface-sunken"] as const;

describe.each(["claro", "escuro"] as const)("tema %s", (tema) => {
  it.each([
    ["dk-text", 4.5],
    ["dk-text-muted", 4.5],
    ["dk-text-faint", 3.0],
    ["dk-brand-500", 4.5],
    ["dk-action-text", 4.5],
    ["dk-warn-600", 4.5],
    ["dk-danger-600", 4.5],
  ])("%s passa em todas as superfícies", (token, minimo) => {
    for (const fundo of SUPERFICIES) {
      const r = razao(cor(token, tema), cor(fundo, tema));
      expect(r, `--${token} sobre --${fundo}: ${r.toFixed(2)}, mínimo ${minimo}`).toBeGreaterThanOrEqual(
        minimo,
      );
    }
  });

  it.each([
    ["dk-action-600", "botão principal"],
    ["dk-danger-600", "botão destrutivo"],
  ])("o rótulo em cima do %s passa", (preenchimento, qual) => {
    // Dois defeitos achados aqui, e nenhum aparecia em teste de componente: no claro, o
    // verde era claro demais para o rótulo (3,70); no escuro, o verde clareia para
    // aparecer e o rótulo claro em cima dele dava 2,31 — ilegível. Daí `--dk-on-fill`,
    // que é claro num tema e escuro no outro.
    const r = razao(cor("dk-on-fill", tema), cor(preenchimento, tema));
    expect(r, `rótulo sobre o ${qual}: ${r.toFixed(2)}`).toBeGreaterThanOrEqual(4.5);
  });

  it("a superfície se separa do fundo sem estourar", () => {
    // Precisa dar para ver que o cartão está em cima; não precisa dar um salto.
    const r = razao(cor("dk-surface", tema), cor("dk-bg", tema));
    expect(r).toBeGreaterThan(1.02);
    expect(r).toBeLessThan(1.6);
  });
});

describe("a regra que a BRAND.md fixa", () => {
  it("não usa branco puro como superfície", () => {
    // Cartão em #ffffff sobre fundo claro é o que faz a tela estourar e cansar em turno
    // de oito horas. A BRAND.md proibia desde o início; o código não seguia.
    expect(cor("dk-surface", "claro").toLowerCase()).not.toBe("#ffffff");
    expect(cor("dk-neutral-0", "claro").toLowerCase()).not.toBe("#ffffff");
  });

  it("não usa preto puro no tema escuro", () => {
    for (const papel of [...SUPERFICIES, "dk-nav-bg"]) {
      expect(cor(papel, "escuro").toLowerCase()).not.toBe("#000000");
    }
  });
});

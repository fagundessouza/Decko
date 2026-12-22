/* Os ícones do Decko, desenhados para o projeto.
 *
 * Até 22/12/2026 isto eram 12 PNGs, 720 kB na pasta e cerca de 240 kB dentro do pacote —
 * mais do que todo o JavaScript da aplicação, que é 82 kB comprimido. Num alvo que inclui
 * PC antigo de caixa e celular fraco, isso é defeito, não acabamento (regra 5 do
 * CLAUDE.md). Agora são traços em SVG: o conjunto inteiro pesa menos de 4 kB.
 *
 * E há um ganho que o PNG não dava de jeito nenhum: traço em `currentColor` herda a cor de
 * quem o contém. O mesmo ícone serve o tema claro e o escuro sem segunda arte, e acompanha
 * o acento do módulo sem recorte novo.
 *
 * Desenho: malha de 24, traço de 1,5, ponta e junta arredondadas, nada preenchido. É um
 * sistema, não uma coleção — ícone novo respeita a malha e a espessura, senão destoa.
 */

/** O traço de cada ícone, na malha de 24. */
const TRACOS: Record<string, React.ReactNode> = {
  // Quatro placas: a vitrine de módulos.
  apps: (
    <>
      <rect x="3" y="3" width="7.5" height="7.5" rx="2" />
      <rect x="13.5" y="3" width="7.5" height="7.5" rx="2" />
      <rect x="3" y="13.5" width="7.5" height="7.5" rx="2" />
      <rect x="13.5" y="13.5" width="7.5" height="7.5" rx="2" />
    </>
  ),
  // Frontão e colunas. É o desenho que o Brasil inteiro lê como banco.
  bank: (
    <>
      <path d="M3 9.5 12 4l9 5.5" />
      <path d="M5.5 10.5v8M9.8 10.5v8M14.2 10.5v8M18.5 10.5v8" />
      <path d="M3 20.5h18" />
    </>
  ),
  // Caixas empilhadas: estoque.
  boxes: (
    <>
      <rect x="8" y="3.5" width="8" height="7.5" rx="1.6" />
      <rect x="2.5" y="13" width="8" height="7.5" rx="1.6" />
      <rect x="13.5" y="13" width="8" height="7.5" rx="1.6" />
    </>
  ),
  // Cartão com tarja. A linha curta embaixo é o número, sem virar ruído.
  card: (
    <>
      <rect x="2.5" y="5" width="19" height="14" rx="2.5" />
      <path d="M2.5 9.8h19" />
      <path d="M6 15.2h4" />
    </>
  ),
  // Barras sobre a linha de base: relatório.
  chart: (
    <>
      <path d="M3.5 20.5h17" />
      <path d="M7.2 20.5v-5.8M12 20.5v-11M16.8 20.5v-7.6" />
    </>
  ),
  // Quatro rotores, braços em X e o corpo no meio.
  drone: (
    <>
      <circle cx="5.8" cy="5.8" r="2.6" />
      <circle cx="18.2" cy="5.8" r="2.6" />
      <circle cx="5.8" cy="18.2" r="2.6" />
      <circle cx="18.2" cy="18.2" r="2.6" />
      <rect x="9.2" y="9.2" width="5.6" height="5.6" rx="1.8" />
      <path d="m7.7 7.7 1.8 1.8M16.3 7.7l-1.8 1.8M7.7 16.3l1.8-1.8M16.3 16.3l-1.8-1.8" />
    </>
  ),
  home: (
    <>
      <path d="M3.5 10.3 12 3.5l8.5 6.8" />
      <path d="M5.6 9.6V20.5h12.8V9.6" />
      <path d="M9.6 20.5v-5.8h4.8v5.8" />
    </>
  ),
  // Duas pessoas: a de trás pela metade, que é o que dá profundidade sem poluir.
  people: (
    <>
      <circle cx="9.2" cy="8.2" r="3.3" />
      <path d="M3.4 20.4c0-3.2 2.6-5.8 5.8-5.8s5.8 2.6 5.8 5.8" />
      <path d="M16.2 5.3a3.3 3.3 0 0 1 0 5.8" />
      <path d="M17.6 15c1.8.8 3 2.6 3 4.7" />
    </>
  ),
  // O caixa: cabeça com visor, corpo e a gaveta.
  register: (
    <>
      <rect x="6.5" y="3.5" width="11" height="6.2" rx="1.6" />
      <path d="M9.2 6.6h5.6" />
      <path d="M3.5 12.2h17a1.5 1.5 0 0 1 1.5 1.5v5.3a1.5 1.5 0 0 1-1.5 1.5h-17A1.5 1.5 0 0 1 2 19V13.7a1.5 1.5 0 0 1 1.5-1.5Z" />
      <path d="M9 16.4h6" />
    </>
  ),
  // Controles deslizantes, e não a engrenagem: a engrenagem virou clichê de 2014, e o
  // deslizante diz o que a tela faz — ajustar.
  settings: (
    <>
      <path d="M3.5 7.5h9.3M18.6 7.5h1.9" />
      <circle cx="15.7" cy="7.5" r="2.4" />
      <path d="M3.5 16.5h2.2M11.6 16.5h8.9" />
      <circle cx="8.7" cy="16.5" r="2.4" />
    </>
  ),
  shield: (
    <>
      <path d="M12 3.2 4.6 6v6.1c0 4.3 3 7.8 7.4 9.1 4.4-1.3 7.4-4.8 7.4-9.1V6z" />
      <path d="m9.2 12.2 2 2 3.6-3.9" />
    </>
  ),
  // A loja: toldo, vitrine e a porta.
  store: (
    <>
      <path d="M3 9.6 4.7 4.5h14.6L21 9.6" />
      <path d="M3 9.6h18" />
      <path d="M4.9 9.6v10.9h14.2V9.6" />
      <path d="M9.6 20.5v-5.6h4.8v5.6" />
    </>
  ),
  truck: (
    <>
      <rect x="2" y="6.2" width="11.4" height="10" rx="1.6" />
      <path d="M13.4 9.8h3.5l3.3 3.3v3.1h-6.8" />
      <circle cx="6.8" cy="18.4" r="2.1" />
      <circle cx="17" cy="18.4" r="2.1" />
      <path d="M8.9 18.4h6" />
    </>
  ),
};

/** Para módulo que declare um nome que esta versão ainda não desenhou. */
const PADRAO = "apps";

interface Props {
  /** Nome declarado no module.toml do módulo, ou escolhido pela tela. */
  name: string;
  /** Lado em pixels. 32 dentro da placa de 48, 22 no menu lateral. */
  size?: number;
  className?: string;
}

export function ModuleIcon({ name, size = 32, className = "" }: Props) {
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      fill="none"
      stroke="currentColor"
      // A espessura não acompanha o tamanho: ícone de 22 no menu e de 32 na placa precisam
      // do mesmo peso de traço, senão o menor parece apagado ao lado do maior.
      strokeWidth={1.5}
      strokeLinecap="round"
      strokeLinejoin="round"
      vectorEffect="non-scaling-stroke"
      // Decorativo: quem nomeia o módulo é o título ao lado. Sem rótulo aqui, o leitor de
      // tela não diz o nome duas vezes.
      aria-hidden="true"
      focusable="false"
      className={`select-none ${className}`}
      style={{ width: size, height: size }}
    >
      {TRACOS[name] ?? TRACOS[PADRAO]}
    </svg>
  );
}

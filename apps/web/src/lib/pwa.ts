/* O pacote guardado no aparelho, e como ele é trocado.
 *
 * O registro mora aqui, e não num componente, por dois motivos. Primeiro, ele precisa
 * acontecer uma vez por carregamento, e não por montagem. Segundo, o módulo virtual
 * `virtual:pwa-register` só existe quando o plugin está no build — importá-lo de dentro
 * de um componente arrastaria essa dependência para todo teste que montasse a tela.
 *
 * A atualização é **oferecida**, nunca aplicada sozinha: o alvo inclui PDV, e recarregar
 * a página no meio de uma venda perde o que está na tela.
 */

export const EVENTO_ATUALIZACAO = "decko:atualizacao-disponivel";

let aplicar: ((recarregar?: boolean) => Promise<void>) | null = null;
let esperando = false;

/* Existe versão esperando? Pergunta-se isto na montagem, além de escutar o evento.
 *
 * O registro acontece no `main.tsx`, ao avaliar o módulo — antes de `createRoot` montar
 * qualquer componente. Quando o aparelho já tinha versão nova guardada de uma visita
 * anterior, o aviso sai nesse instante, com a tela ainda vazia, e um evento sem estado
 * não deixa rastro: quem monta depois nunca fica sabendo. O resultado era a pessoa rodar
 * a versão antiga indefinidamente, sem nada na tela dizendo que havia outra pronta.
 *
 * Visto em produção em 22/12/2026, com um service worker em `waiting` e nenhum aviso. */
export function haAtualizacaoEsperando(): boolean {
  return esperando;
}

/** Guarda a função que troca a versão, e avisa a interface que existe uma esperando. */
export function anunciarAtualizacao(trocar: (recarregar?: boolean) => Promise<void>): void {
  aplicar = trocar;
  esperando = true;
  window.dispatchEvent(new CustomEvent(EVENTO_ATUALIZACAO));
}

/** Aplica a versão nova e recarrega. Só é chamada por quem está operando. */
export async function aplicarAtualizacao(): Promise<void> {
  await aplicar?.(true);
}

/* A base sobre a qual os dois aplicativos do Decko ficam de pe.
 *
 * Saiu de `apps/web/src/lib` em 22/12/2026, quando o painel do dono virou aplicativo
 * próprio — docs/adr/0028-painel-do-dono-em-app-proprio.md.
 *
 * Três arquivos, e o critério foi quem os usa dos dois lados:
 *
 * - `api`: entrar, renovar, sair e o cabeçalho de autorização. Duplicar isto seria manter
 *   duas cópias da renovação de token, que é justamente onde um descompasso não aparece
 *   em teste e aparece no usuário, uma vez a cada quinze minutos.
 * - `format`: dinheiro, data e número em português. Mesmo formato dos dois lados ou o
 *   dono vê um valor diferente do que o cliente vê.
 * - `clientes`: o painel escolhe o assinante nessa lista; o app do cliente cadastra nela.
 * - `session` e `sessaoGuardada`: onde o token mora e como ele sobrevive a recarregar a
 *   página. Vieram porque `api` depende deles, e porque entrar é a mesma operação nos
 *   dois lados.
 * - `local`: o armazenamento do aparelho, em IndexedDB. Veio arrastado por
 *   `sessaoGuardada`, que grava a sessão nele. É também o chão do modo offline do app do
 *   cliente, e por isso o pacote se chama `base` e não `api` — guardar coisa no aparelho
 *   não é falar com servidor, e um arquivo de IndexedDB dentro de um pacote chamado
 *   "api" é o tipo de nome que engana quem chega depois.
 *
 * O que **não** veio: `comercial`, `financeiro`, `custos`, `sincronia` e os demais. São do
 * app do cliente e só dele, e trazê-los para cá seria compartilhar por antecipação.
 *
 * Os espaços de nome que sobram para o outro lado (`equipe` e `tenant` para o painel,
 * `plataforma` para o app do cliente) ficam: são funções soltas, o empacotador descarta o
 * que ninguém chama, e quem recusa de verdade é o servidor — nível de plataforma é
 * conferido no banco a cada chamada, não escondendo a função do pacote.
 */
export * from "./api";
export * from "./format";
// `export *` e nao `export * as clientes`: o arquivo ja exporta o objeto `clientes`
// junto com os tipos soltos (`Cliente`, `ClienteIn`, `TipoPessoa`), e o apelido de
// namespace esconderia esses tipos de quem importa daqui.
export * from "./clientes";
export * from "./session";
export * from "./sessaoGuardada";

/* `local` **não** entra no índice achatado, e não é descuido: ele exporta `ler`, `gravar`
 * e `apagar`, nomes genéricos que chocam com os de `sessaoGuardada`. Quem precisa dele
 * importa de `@decko/base/local`, e aí fica dito na própria linha de importação de que
 * armazenamento se está falando. */

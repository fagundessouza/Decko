/* O kit base do Decko: os componentes que não sabem nada do domínio.
 *
 * Saíram de `apps/web/src/components` em 22/12/2026, quando o painel do dono virou
 * aplicativo próprio (docs/adr/0028-painel-do-dono-em-app-proprio.md) e passaram a existir
 * dois consumidores. Enquanto havia um só, morar dentro do app era o certo — a regra do
 * CLAUDE.md é não criar abstração para caso hipotético, e este deixou de ser.
 *
 * O que entra aqui é o que não conhece regra de negócio nem rota: botão, campo, cartão,
 * etiqueta, diálogo. `AppShell` fica de fora de propósito, porque ele monta a navegação —
 * e a do dono não é a do cliente.
 *
 * Consumido por apelido `@decko/ui`, resolvido no `vite.config.ts` e no `tsconfig` de cada
 * app. Caminho relativo funcionaria, mas muda com a profundidade da pasta de quem importa,
 * e aí o mesmo componente apareceria com três grafias diferentes.
 */
/* `export *` e nao lista explicita: o Card exporta tres coisas, o TextField exporta um
 * tipo junto, e uma lista escrita a mao sai de sincronia no dia em que alguem acrescenta
 * uma variante e esquece daqui — sem erro, so com a importacao falhando do outro lado. */
export * from "./Alert";
export * from "./Badge";
export * from "./Button";
export * from "./Card";
export * from "./Modal";
export * from "./Page";
export * from "./Select";
export * from "./TextField";

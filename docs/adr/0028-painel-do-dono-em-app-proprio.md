# ADR 0028 — O painel do dono sai do app do cliente

Data: 22/12/2026
Situação: aceita

## Contexto

A ADR 0021 criou o nível de plataforma e respondeu à pergunta que a entrada da Agrodrone
levantou: quem usa o Decko e quem o Decko cobra são universos diferentes, e `tenant` é
tabela da plataforma, fora de qualquer empresa.

O que ela não decidiu foi **onde esse nível aparece**. Ele foi aparecendo dentro do mesmo
aplicativo que o cliente usa, e hoje são duas telas:

| Tela | O que é | Como é escondida do cliente |
|---|---|---|
| `MeusClientesPage` | as empresas que usam o Decko | `is_platform_admin`, marca de pessoa |
| `AssinaturasPage` | planos, assinaturas e cobranças do Decko | módulo `assinaturas` com `interno = true` |

**São duas cercas diferentes para a mesma ideia**, e é isso que dá a sensação de bagunça.
Pior: a segunda é mais fraca do que parece. `interno = true` só faz o módulo não aparecer
na vitrine de instalação (`router.py`, na listagem de módulos). As rotas de cobrança
exigem `assinaturas.plano.write`, `assinaturas.cobranca.gerar` e companhia — permissões
comuns de empresa. Se o módulo chegasse a uma empresa cliente por qualquer caminho que não
seja a vitrine (linha de comando, semeadura errada, bug futuro), **a API entregaria a ela
a régua de cobrança da plataforma**. A fronteira hoje é de interface, não de servidor.

Há ainda o custo que a regra 5 do CLAUDE.md torna funcional: as duas telas somam 832
linhas que vão no pacote de **todo** cliente, incluindo o PC antigo de caixa que nunca vai
abri-las.

## Decisões

### 1. O painel do dono vira aplicativo próprio, `apps/admin`

Publicado em **`admin.decko.app.br`**, separado de `decko.app.br`, que é o sistema que o
cliente usa. Subdomínio e não caminho (`decko.app.br/admin`) porque é o endereço que faz a
separação valer: caminho na mesma origem compartilha cookie, `localStorage` e service
worker, e a sessão do dono voltaria a morar no mesmo lugar que a do cliente — que é
exatamente o que esta ADR desfaz.

A alternativa era mantê-lo no mesmo app, atrás de `is_platform_admin` — mais barata de
operar, porque é um pacote e um deploy só. Foi recusada por escolha do dono do projeto, e
a razão que pesou é que as duas coisas crescem em direções opostas: o app do cliente é
multiempresa, isolado por RLS, e precisa ser leve; o painel do dono é monousuário, olha
**através** do isolamento, e vai receber coisas que não fazem sentido do outro lado —
cobrança, suporte, uso por empresa, provisionamento.

O custo aceito é explícito: dois pacotes, dois deploys, e componentes compartilhados que
agora precisam morar em `packages/` para não serem copiados.

### 2. Uma cerca só, e ela é do servidor: `is_platform_admin`

`interno = true` continua existindo, mas deixa de ser o que protege: vira apenas o que
tira o módulo da vitrine. Quem passa a recusar é a API.

As rotas de `assinaturas` passam a exigir `require_platform_admin` **além** da permissão
que já exigem. Permissão de empresa não é suficiente para mexer na cobrança da plataforma,
e nenhuma combinação de papéis concede o nível de plataforma — a ADR 0021, decisão 1, já
diz que ele é marca de pessoa, posta pela linha de comando do servidor.

### 3. A API não é duplicada

`apps/admin` fala com a mesma API, pelas mesmas rotas. Não há servidor novo, não há banco
novo, não há módulo novo. O que muda é quem pode chamar, e isso é a decisão 2.

Duplicar a API seria a resposta se o painel precisasse de um modelo de dados próprio. Não
precisa: `tenant`, `assinatura` e `cobranca` já existem e já estão do lado certo da
fronteira.

### 4. O app do cliente perde as duas telas

Saem do `apps/web` as páginas, as rotas de navegação e o `is_platform_admin` da montagem
do menu. O campo continua vindo no `/auth/me`, porque é o `apps/admin` que o consome.

### 5. A entrada é a mesma, e a recusa é explícita

`apps/admin` usa o mesmo `POST /core/auth/login`. Quem entra sem ser nível de plataforma é
recusado com mensagem que diz isso, e não com tela vazia — tela vazia é o sintoma que faz
alguém achar que o sistema quebrou.

## O que fica de fora, de propósito

- **Gestão de usuários da plataforma pelo painel.** Continua na linha de comando do
  servidor, como a ADR 0021 decidiu. Conceder nível de plataforma pela tela é o tipo de
  botão que só precisa existir quando houver mais de uma pessoa operando a plataforma, e
  hoje há uma.
- **Suporte, uso por empresa, provisionamento.** São o motivo de existir do painel, mas
  não entram nesta mudança: ela move o que já existe e fecha a fronteira. Funcionalidade
  nova vem depois, e com requisito escrito.
- **Painel para os outros projetos** (Medusa, sniper). Decidido pelo dono que não entram:
  este painel é do Decko.

## Consequências

Depois desta mudança, "o que é meu" e "o que é do cliente" passam a ser separáveis por
endereço, e não por condicional dentro de uma tela. O pacote do cliente encolhe. E a
fronteira que hoje depende de uma tela não ser renderizada passa a depender de o servidor
recusar — que é a única forma que sobrevive a um erro de configuração.

O preço é operacional e recai inteiro sobre o dono: dois deploys para acompanhar, e um
segundo lugar onde um defeito de build pode aparecer.

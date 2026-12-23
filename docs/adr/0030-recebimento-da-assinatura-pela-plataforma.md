# ADR 0030 — Recebimento da assinatura: o Decko cobrando dos clientes dele

- **Data:** 2026-12-22
- **Status:** aceito
- **Depende de:** ADR 0013 (assinatura recorrente), ADR 0021 (lead fora do RLS),
  ADR 0007 (dependência entre módulos)
- **Não confundir com:** ADR 0017 (meios de pagamento), que trata da **loja** recebendo do
  comprador dela. Esta trata do **Decko** recebendo de quem assina o Decko. São duas pontas
  diferentes, com donos de conta diferentes, e a seção "Por que não segue a ADR 0017"
  explica por que a forma também é diferente.

## Contexto

O módulo `assinaturas` modela plano, assinante, cobrança mensal e a régua de inadimplência
inteira. O que ele não tem é **dinheiro entrando**: `baixar()` é uma função que alguém chama
à mão depois de olhar o extrato. Enquanto for assim, cada cliente novo é trabalho manual
mensal, e o produto não cobra sozinho.

Uma auditoria do projeto em 22/12/2026 listou isto como o item que bloqueia receita.

### O bloqueio que não é técnico, e que fica registrado aqui

O `docs/NEGOCIO.md`, seção 5.3, já registra: o CNPJ atual é MEI, e nenhuma das ocupações
dele cobre licenciamento ou desenvolvimento de software — essas caem na família 6201–6203 e
no 6209-1/00, indisponíveis ao MEI. O caminho apontado é ME no Simples Nacional.

**Isto não é detalhe de implementação: é a diferença entre poder e não poder faturar o que
esta integração vai receber.** Fica escrito no ADR porque quem ler o código daqui a um ano
precisa saber que a máquina foi construída antes da permissão para usá-la, e por decisão
consciente do dono do projeto: a troca de enquadramento leva semanas, o código não precisa
esperar por ela, e a chave de produção não entra enquanto ela não sair.

## Decisão

**1. Asaas, e a escolha é do dono do projeto.**

Entre os agregadores levantados, o Asaas foi escolhido por ter **assinatura recorrente
nativa** — ciclo, vencimento, régua de cobrança e webhook — que é a forma do módulo que já
existe. Mercado Pago e Pagar.me também fazem recorrência, mas são descritos nas fontes como
mais voltados a e-commerce, o que jogaria para o nosso lado a parte que o Asaas já resolve.

A taxa foi ponderada e **não** decidiu: o Asaas cobra fixo por cobrança Pix e os outros
cobram percentual, o que inverte conforme o valor da mensalidade. Está anotado em
`docs/NEGOCIO.md` para entrar na conta do preço.

**2. Mora dentro de `assinaturas`, não num módulo `pagamentos_asaas`.**

### Por que não segue a ADR 0017

A ADR 0017 manda o provedor morar em módulo próprio, instalável por empresa. Ela está certa
**para o caso dela**: no PDV, cada loja recebe na conta dela, com a credencial dela, e quem
não contratou não deve carregar o peso.

Aqui nada disso vale. Quem recebe é **a plataforma** — uma conta só, uma credencial só, a do
dono do projeto. Não há empresa para ativar, não há credencial por empresa para guardar, e o
módulo `assinaturas` já é `interno = true` justamente porque é a régua com que os clientes
são medidos, não um produto oferecido a eles.

Criar um módulo para um consumidor único e um provedor único seria abstração para caso
hipotético, que o `CLAUDE.md` proíbe. Quando houver um segundo provedor **desta ponta**, a
separação se paga e se faz então — com o custo já conhecido, porque o código estará escrito.

**3. Duas tabelas de plataforma, fora do RLS, e isso é o centro da decisão.**

O webhook chega **sem empresa**: é o Asaas batendo na porta, não um usuário autenticado. Mas
`assinaturas_assinatura` e `assinaturas_cobranca` têm RLS com FORCE, e consultar qualquer uma
delas exige saber de antemão qual é a empresa. O problema é circular: para achar a empresa
preciso consultar, e para consultar preciso da empresa.

A saída é a mesma que a ADR 0021 deu ao lead, pelo mesmo motivo: **o que é da plataforma
fica fora do RLS**.

- `assinaturas_vinculo_asaas` guarda `asaas_subscription_id` → `tenant_id` + `assinatura_id`.
  É a chave que o webhook usa para descobrir de quem é a assinatura antes de poder perguntar
  qualquer coisa ao banco.
- `assinaturas_evento_asaas` guarda o `id` do evento (`evt_…`) que o Asaas mandou.

Nenhuma das duas guarda valor, nome, documento ou qualquer dado do assinante: são ponteiros.
O que é do cliente continua dentro do RLS, e o webhook só chega lá **depois** de amarrar a
empresa e abrir a sessão com `bind_tenant`.

**4. Idempotência é requisito, não cuidado extra.**

A documentação do Asaas afirma entrega **pelo menos uma vez**: o mesmo evento pode chegar
mais de uma vez, e ele reenvia em caso de falha. Sem trava, um `PAYMENT_RECEIVED` repetido
baixaria a mesma cobrança duas vezes.

A trava é o `id` do evento, com unicidade no banco. Evento já visto responde 200 e não
reexecuta — 200 porque o Asaas para a fila após 15 falhas consecutivas, e fila parada é pior
que evento repetido.

**5. O webhook se autentica por token estático, e isso limita o que ele pode fazer.**

O Asaas manda o token configurado no cabeçalho `asaas-access-token`. A documentação lida não
menciona assinatura HMAC do corpo, então **não há como provar que o corpo não foi
adulterado** — só que quem chamou conhece o token. A comparação é feita com
`hmac.compare_digest`, para não vazar o token pelo tempo de resposta.

A consequência é deliberada: o webhook **não cria nem altera valor**. Ele só baixa uma
cobrança que o próprio Decko já tinha emitido, pelo valor que o próprio Decko já tinha
definido. Um corpo forjado consegue, no máximo, marcar como paga uma cobrança que existe — o
que é ruim, e é bem menos ruim que deixar o corpo definir quanto se recebeu.

**6. A cobrança é casada pelo vencimento, e não se adivinha.**

O pagamento que chega traz `dueDate`. A cobrança nossa tem `vencimento`. O casamento é por
esse campo, dentro da assinatura já identificada.

Não achou cobrança com aquele vencimento: o evento é **gravado como não casado** e nada é
baixado. A tentação era baixar "a mais antiga em aberto", e ela foi recusada — num módulo que
decide quem perde acesso por inadimplência, errar a cobrança é errar o bloqueio.

**7. `CONFIRMED` e `RECEIVED` não são a mesma coisa, e só um deles baixa.**

A documentação distingue: `PAYMENT_CONFIRMED` é "pagamento efetuado, mas com saldo ainda não
disponibilizado"; `PAYMENT_RECEIVED` é "cobrança recebida, com valor disponível na conta".
No cartão de crédito, o segundo vem 32 dias depois do primeiro.

**Baixa no `RECEIVED`.** Baixar no `CONFIRMED` é afirmar que o dinheiro chegou quando ele
ainda pode não chegar — e a doc avisa que Pix de pessoa física pode ficar em `CONFIRMED`
temporário por até 72 horas de bloqueio cautelar. `CONFIRMED` é registrado e não baixa.

**8. Sem chave, a rota não existe.**

As três variáveis (`DECKO_ASAAS_API_URL`, `DECKO_ASAAS_API_KEY`,
`DECKO_ASAAS_WEBHOOK_TOKEN`) nascem vazias. Vazias, o webhook responde 503 e o cliente HTTP
recusa chamar. É o que permite subir este código para produção hoje, com o CNPJ ainda
pendente, sem ligar nada.

## Consequências

- **A URL de produção não está no código.** A documentação lida só publica o servidor de
  sandbox (`https://api-sandbox.asaas.com`); a página de ambientes deu 404. Em vez de chutar,
  a URL é configuração. Quem ligar em produção confere na conta e preenche.
- **Cartão não entra agora.** A criação de assinatura com cartão tem endpoint próprio e
  envolve dado de cartão, que traz PCI para dentro. Fica para quando houver cliente pedindo.
- **Nota fiscal não entra agora,** e o motivo é o CNPJ, não o código.
- **Campo desconhecido é ignorado.** A doc pede explicitamente que a integração não quebre
  quando o Asaas acrescentar atributo novo.
- **O estorno não é tratado.** `PAYMENT_REFUNDED` e a família de chargeback são registrados
  como evento e não mexem na cobrança. Desfazer baixa mexe na régua de acesso, e isso merece
  decisão própria — não um `else` nesta leva.

## Alternativas consideradas

**Guardar o `asaas_payment_id` na própria `assinaturas_cobranca`.** Seria o lugar natural, e
não funciona: a tabela tem RLS com FORCE, e o webhook não sabe a empresa para poder ler. A
tabela de plataforma não é duplicação — é a única que responde a pergunta que o webhook faz.

**Casar pagamento e cobrança por `externalReference`.** Daria casamento exato. O campo existe
na assinatura, mas as cobranças são geradas pelo Asaas ao longo da recorrência, e a doc lida
não mostra como carimbar referência em cada uma. Fica como melhoria se a doc de eventos de
assinatura mostrar o caminho.

**Polling do extrato em vez de webhook.** Não depende de o Asaas alcançar nossa porta e
dispensa token. Custa latência, consome limite de requisição e, principalmente, troca um
problema que a doc já resolveu (reentrega, com id de evento) por um que teríamos de resolver
sozinhos (saber o que já foi visto).

## Questões em aberto

1. **Qual o preço da mensalidade.** A escolha entre taxa fixa e percentual depende dele, e
   ele não está decidido. Anotado em `docs/NEGOCIO.md`, não aqui.
2. **O que acontece com o acesso quando um estorno chega.** Ver consequências.
3. **Se a URL de produção é a que se supõe.** Confirmar na conta antes de ligar.

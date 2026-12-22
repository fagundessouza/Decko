# Discovery — Prestação de serviço em campo

**Pedido:** 22/12/2026. Um módulo para quem vende **mão de obra que se desloca**:
encanador, construção civil, ar-condicionado, limpeza de piscina, manutenção predial.
**Usuários reais: dois prestadores de Goiânia**, do ramo de encanamento, com operação em
condomínio. É o terceiro módulo do Decko com gente de verdade do lado — depois da
pulverização e da gestão da fazenda.

> Este documento fala de **prestadores** e não das pessoas. O repositório é público, e
> grau de parentesco e situação de família são dado de pessoa física que não é parte do
> projeto — regra 2 do `CLAUDE.md`. Nada disso muda uma linha de código.

**Status:** requisito colhido de conversa, **não validado em entrevista estruturada**. O
que está aqui como pergunta continua valendo como pergunta, não como requisito.

---

## 1. A descoberta que organiza o módulo: isto não é um ramo novo

O módulo `agro` **já foi construído para uma prestadora de serviço**. Está escrito no
modelo dele:

| No `agro` | O que é, no fundo |
|---|---|
| `agro_client` | quem contrata o serviço |
| `agro_property` | o **local** onde o serviço acontece |
| `agro_operational_plan` | a **ordem de serviço**: status, cliente, local, executor, data, coordenada, tempo de serviço |
| `agro_pilot` | o **executor** em campo |
| `agro_signature` | o aceite de quem recebeu, assinado no local |
| `agro_prescription` | o documento técnico que a lei exige daquele serviço |

Troque "piloto" por "encanador", "propriedade" por "condomínio" e "receituário" por
"laudo", e a planta é a mesma. O encanador tem ordem de serviço, local, executor,
material aplicado, tempo gasto e aceite do cliente — exatamente a mesma lista.

**Constatação:** o Decko não precisa de um módulo de serviço do zero. Precisa de uma
**ordem de serviço genérica**, da qual a pulverização agrícola e a dedetização sejam
especializações.

**Recomendação:** nasce `servicos` com o núcleo genérico, e `agro` passa a depender dele
em vez de carregar sua própria ordem. Isto é mudança de arquitetura e **exige ADR antes de
implementar** — ver seção 9. Enquanto o ADR não existe, nada disso é decisão tomada.

---

## 2. O que o Decko já tem e serve sem mudar nada

| Necessidade do prestador | O que já existe | Serve como está? |
|---|---|---|
| Cadastro do cliente (condomínio) | `clientes_cliente` | Sim |
| Catálogo de material (cano, cola, conexão) | `comercial_produto`, `comercial_lote` | Sim |
| Estoque e sua movimentação | `comercial_movimento` | Sim |
| **Material da própria loja consumido num serviço** | `custos_consumo` liga um movimento de estoque a um centro de custo | **Sim — é exatamente o caso da ferragista de apoio** |
| Despesa avulsa com comprovante | `financeiro_despesa` | Provavelmente; confirmar se aceita anexo e reembolso |
| Centro de custo por obra | `financeiro_centro_custo` | Sim |
| Equipe, papéis e permissão | `core` (RBAC no banco) | Sim |
| Trilha de auditoria | `core` (`audit_log`) | Sim |
| Loja física de balcão da ferragista | `pdv` | Sim |

**Isto é muito.** O prestador que entrar no Decko hoje já tem cliente, produto, estoque,
despesa, centro de custo, equipe e auditoria. O que falta é o que liga tudo numa ordem de
serviço e o que acontece **fora do escritório**.

---

## 3. O que falta, e por que nenhum atalho resolve

### 3.1 A ordem de serviço, com as duas naturezas

O prestador tem dois tipos de trabalho, e confundi-los é o erro clássico do setor:

- **Serviço recorrente contratado.** Limpeza de caixa d'água e de caixa de gordura em
  condomínio, com periodicidade combinada em contrato. Não depende de ninguém pedir: a
  data chega e o serviço tem que acontecer. Esquecer é quebra de contrato, e em caixa
  d'água há implicação sanitária.
- **Chamado.** O condomínio liga porque vazou. Nasce da demanda, tem urgência, e é onde
  mora a maior parte da perda de dinheiro descrita na seção 3.2.

**Pergunta aberta:** o serviço recorrente deve **gerar sozinho** a ordem quando a data
chega, ou só avisar que está na hora? Gerar sozinho enche a lista de ordem que ninguém
executou; só avisar depende de alguém olhar. (**a confirmar**)

### 3.2 O material que some — a dor que paga o módulo

Esta é a dor que os dois prestadores descreveram, e é a que justifica o módulo
economicamente.

O que acontece hoje:

1. O funcionário está num condomínio, no meio do serviço, e falta uma peça.
2. Ele vai na ferragista **mais próxima do local** — não na loja do patrão.
3. Compra, e a nota fica no bolso, no porta-luvas, ou se perde.
4. O serviço se arrasta por **meses**, em visitas espaçadas.
5. Na hora de faturar, ninguém lembra do que foi comprado.
6. O prestador cobra menos do que gastou. **O prejuízo é silencioso e recorrente.**

O que o módulo precisa fazer, e a ordem importa:

- O lançamento tem que acontecer **no momento da compra, em campo, pelo funcionário**. Se
  depender de digitar no escritório depois, o módulo reproduz o problema que veio
  resolver — porque o problema **é** o "depois".
- Tem que ser mais rápido do que guardar a nota no bolso. Foto do cupom, valor, e para
  qual ordem de serviço. Três toques, não um formulário.
- Tem que separar **duas origens de material**, que têm consequência contábil diferente:
  - **Da ferragista do próprio dono** → é consumo de estoque próprio, e já existe
    caminho: `comercial_movimento` + `custos_consumo`.
  - **De terceiro, comprado na rua** → é despesa com comprovante, e provavelmente
    reembolso ao funcionário. Caminho pelo `financeiro_despesa`.
- Na hora de faturar, a ordem de serviço apresenta **mão de obra + material das duas
  origens**, já somados. É este número que vira a nota para o condomínio.

> **Fora de escopo, por ora:** a emissão da nota em si. O módulo fiscal não existe (ver
> `docs/ROADMAP.md`), e serviço emite **NFS-e municipal**, que é prefeitura por
> prefeitura. O módulo entrega o **valor correto e a memória de cálculo**; quem emite,
> hoje, é o contador.

### 3.3 O aplicativo de campo

Nada acima funciona se o funcionário precisar de um computador. O que ele precisa, no
celular, em ordem de uso:

1. **Minhas ordens de hoje**, em lista curta.
2. **Como chegar** — um toque abre o mapa na localização do cliente. O segundo prestador
   descreveu isto como necessidade explícita: funcionário que não conhece Goiânia perde
   tempo e combustível procurando endereço.
3. **Iniciar e encerrar** o atendimento, o que carimba a hora e dá o tempo de serviço.
4. **Lançar material**, nas duas origens da seção 3.2.
5. **Foto** do antes e do depois, que é prova contra reclamação.
6. **Assinatura do síndico ou do zelador** na tela, que é o aceite.

O `agro` já tem assinatura em tela (`agro_signature`) e a venda do `pdv` já funciona com a
rede caída. **A conexão em campo é ruim por definição** — subsolo de condomínio, casa de
máquinas, telhado. O aplicativo de campo tem que compor offline e subir depois, como a
venda de balcão faz (ADR 0022).

### 3.4 Onde está o carro — e o limite técnico que precisa ser dito

O segundo prestador pediu **rastreamento dos veículos em tempo real**.

**Constatação técnica, e ela muda o plano:** um aplicativo web, mesmo instalado como PWA,
**não acompanha posição com o celular no bolso e a tela apagada**. O navegador suspende
o rastreamento em segundo plano; é limitação de plataforma, não de implementação.
Prometer "tempo real" sem aplicativo nativo é prometer o que não se cumpre.

Três caminhos, com o preço de cada um:

| Caminho | O que entrega | O que custa |
|---|---|---|
| **Posição nos marcos do serviço** | onde o funcionário estava ao iniciar, lançar material e encerrar | já dá para fazer com o que existe; não é tempo real |
| **Rastreador no veículo** | tempo real de verdade, independe do celular | hardware e mensalidade por veículo; integração com API de terceiro |
| **Aplicativo nativo** | tempo real pelo celular | sai do React/PWA; é outra frente de produto |

**Recomendação:** começar pelo primeiro. Ele responde "o funcionário esteve no local e a
que horas", que é o que sustenta cobrança e resolve discussão com cliente. Tempo real
contínuo é pedido de controle de pessoal, e tem peso de LGPD próprio — ver seção 8.

---

## 4. A ferragista como base de apoio: um caso de duas operações

Um dos prestadores tem **ferragista própria**, que abastece a empresa de serviço.

São duas operações com naturezas diferentes: a ferragista vende no balcão para o público
(é `pdv` + `comercial`), e a empresa de serviço consome dela. A saída para a obra **não é
venda** — é transferência ou consumo interno, e tratá-la como venda inflaria o faturamento
da loja com dinheiro que não entrou.

**Pergunta aberta, e é a que mais muda o modelo:** são duas empresas com CNPJ diferente,
ou uma só? (**a confirmar**)

- **Dois CNPJs** → são dois `tenant` no Decko, e a saída de material é venda de um para o
  outro, com nota. O "consumo interno" vira compra, e o barato acaba.
- **Um CNPJ** → é a mesma empresa com dois estabelecimentos, e `custos_consumo` resolve
  como está.

Não dá para escolher pelo cliente. É pergunta de entrevista, e a resposta decide se o
módulo precisa de transferência entre empresas.

---

## 5. O que o pedido não citou e a área exige

Levantado por comparação com o que o setor costuma precisar. **Nada aqui é requisito até
ser confirmado** — está na lista para virar pergunta, não código.

- **Orçamento antes do serviço.** Em obra e em reparo grande, o cliente aprova um valor
  antes. Orçamento aprovado deveria virar ordem de serviço sem redigitação.
- **Garantia do serviço.** Se o cano vaza de novo em 30 dias, o retorno é gratuito. Sem
  marcar isso, o retorno entra como chamado novo e some do custo real daquele trabalho.
- **Contrato com reajuste.** Serviço recorrente de condomínio costuma ter contrato anual
  com índice. Sem isso, o valor envelhece.
- **Síndico muda.** Condomínio troca síndico e administradora. O contato não é o cliente.
- **Hidrojateamento e espaço confinado.** Limpeza de caixa d'água e de reservatório de
  gordura pode envolver espaço confinado, que tem norma de segurança do trabalho própria
  (NR-33, **a confirmar**) e exige registro de quem entrou, por quanto tempo e com que
  equipamento. Se for o caso, isto não é enfeite: é documento de defesa do empregador.
- **Potabilidade.** Limpeza de caixa d'água em condomínio costuma gerar **certificado**
  para a administração apresentar à vigilância. Precisa confirmar o que a norma local
  manda constar (**a confirmar**).

---

## 6. O que seria redundante construir

Listado para que ninguém o construa por engano:

- **Outro cadastro de cliente.** `clientes_cliente` existe.
- **Outro catálogo de produto ou controle de estoque.** `comercial` existe.
- **Outro mecanismo de consumo contra centro de custo.** `custos_consumo` existe e foi
  feito para isto.
- **Outra tela de equipe, papel ou permissão.** O `core` resolve, e duplicar RBAC é como
  se abre brecha de segurança.
- **Outra ordem de serviço, separada da do `agro`.** É o ponto da seção 1: o certo é
  generalizar a que existe, não criar a segunda.

---

## 7. A experiência que o pedido exige

O dono pediu, com estas palavras, que o módulo seja profissional, moderno, rápido e de bom
entendimento, usando modais, submodais, wizard e pop-up. Traduzindo para regra de tela, e
alinhado ao `docs/BRAND.md`:

- **Assunto que é de um lugar não vira tela nova.** Abre em modal sobre o contexto, e o
  detalhe do detalhe abre em submodal. É regra já estabelecida neste projeto.
- **Wizard onde há ordem obrigatória**: abrir ordem de serviço, encerrar atendimento em
  campo. Passo a passo impede o campo esquecido que trava o faturamento depois.
- **Regra dos três cliques** para o que o funcionário faz todo dia: ver a ordem, abrir o
  mapa, lançar material.
- **Alvo de toque grande.** Quem usa isto está de luva, no sol, segurando ferramenta.
- **Leveza é requisito.** Celular fraco e 3G ruim no subsolo são o ambiente real, não o
  pior caso.

---

## 8. O que é regulado ou sensível e **não pode ser inventado**

- **Rastreamento de funcionário é dado pessoal sensível de trabalhador.** Monitorar
  localização exige finalidade declarada, ciência do empregado e proporcionalidade. Fora
  da jornada não se rastreia. Precisa de base legal escrita no sistema, retenção definida
  e trilha de quem consultou — regra 2 do `CLAUDE.md`. **A confirmar com quem entenda de
  direito do trabalho**, porque errar aqui vira processo trabalhista, não defeito.
- **NFS-e é municipal.** Código de serviço, alíquota de ISS e retenção mudam por
  prefeitura. Nada disso se adivinha.
- **Espaço confinado e potabilidade**, seção 5.

---

## 9. Decisões de arquitetura que precisam de ADR antes do código

1. **`servicos` vira a base e `agro` passa a depender dele?** Mexe num módulo que já está
   em produção e tem usuário. Alternativa: `servicos` nasce separado e a unificação fica
   para depois, aceitando a duplicação por um tempo.
2. **Como o material de terceiro entra**, e se há reembolso ao funcionário.
3. **Aplicativo de campo é o mesmo `apps/web` ou um aplicativo próprio?** O painel do dono
   virou aplicativo próprio por motivo parecido (ADR 0028), e o uso aqui é completamente
   diferente do uso de escritório.
4. **Transferência entre empresas**, se a resposta da seção 4 for "dois CNPJs".

---

## 10. Perguntas para a entrevista

Em ordem de quanto a resposta muda o código.

1. Ferragista e empresa de serviço são **um CNPJ ou dois**? (seção 4)
2. Quando o funcionário compra material na rua, hoje ele **adianta do próprio bolso** e é
   reembolsado, ou usa dinheiro da empresa?
3. O serviço recorrente deve **gerar a ordem sozinho** na data, ou só avisar?
4. O cliente aprova **orçamento** antes do serviço? Em que casos?
5. A limpeza de caixa d'água gera **certificado** para o condomínio? O que ele precisa
   dizer?
6. Há serviço que exige **espaço confinado** e registro de segurança?
7. Quem assina o aceite no local: síndico, zelador, qualquer morador?
8. Quanto tempo, em média, um serviço fica aberto? Meses foi o que se descreveu — isso é o
   normal ou a exceção?
9. Quantos funcionários em campo ao mesmo tempo, e quantos veículos?
10. Para o rastreamento: o que ele precisa **responder** — onde o carro está agora, ou se
    o funcionário esteve no cliente e por quanto tempo? (seção 3.4)
11. O contrato de condomínio tem **reajuste anual**? Por qual índice?
12. Existe **garantia** de serviço? De quantos dias?

---

## 11. O que **não** entra

- Emissão de NFS-e. Fora enquanto o módulo fiscal não existir.
- Folha de pagamento e ponto eletrônico. É outro produto, com norma própria.
- Rastreamento contínuo por aplicativo nativo, na primeira fatia (seção 3.4).
- Marketplace de prestador. O Decko é ferramenta de quem presta, não vitrine.

---

## 12. Por que isto é bom para o produto, e não só para estes prestadores

O `agro` provou que ordem de serviço, executor em campo, documento técnico e aceite do
cliente são o esqueleto de um ramo inteiro. Este documento mostra que o mesmo esqueleto
atende encanador, ar-condicionado, piscina e manutenção predial — e a seção 1 indica que
a dedetização entra no mesmo lugar (ver `detetizacao-controle-de-pragas.md`).

Três verticais sobre **um** núcleo de serviço é o que faz a segunda e a terceira custarem
pouco. É exatamente a tese do `docs/NEGOCIO.md`, seção 6: a plataforma é destino, a dor
é ponto de partida — e aqui a dor tem nome e número, que é o material que some entre a
ferragista da esquina e a hora de faturar.

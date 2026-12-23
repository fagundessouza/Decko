# ADR 0033 — Ordem de serviço vira núcleo próprio, e `agro` passa a ser vertical dele

- **Data:** 2026-12-23
- **Status:** aceito
- **Depende de:** ADR 0001 (isolamento por RLS), ADR 0007 (dependência entre módulos),
  ADR 0029 (trilha fora do núcleo), ADR 0031 (documento de pessoa cifrado)
- **Mexe em:** cria `modules/servicos`; `agro` **não muda agora**; abre caminho para
  `pragas` e `reservatorios`
- **Desenho que o originou:** `docs/design/pragas-e-reservatorios.md`

## Contexto

O Decko tem três frentes de serviço prestado fora do escritório — pulverização agrícola
(pronta e em uso), serviço em campo e controle de pragas — e nas três o trabalho termina num
documento que alguém vai cobrar e que algum órgão pode fiscalizar.

O módulo `agro` já foi construído para uma prestadora de serviço. Está escrito no modelo dele:

| No `agro` | O que é, no fundo |
|---|---|
| `agro_client` | quem contrata |
| `agro_property` | o **local** onde o serviço acontece |
| `agro_operational_plan` | a **ordem de serviço**: status, cliente, local, executor, data, coordenada |
| `agro_pilot` | o **executor** em campo |
| `agro_signature` | o aceite de quem recebeu, assinado no local |
| `agro_prescription` | o documento técnico que a lei exige daquele serviço |

Troque "piloto" por "aplicador", "propriedade" por "condomínio" e "receituário" por
"comprovante de execução", e a planta é a mesma.

Em 23/12/2026, a leitura da **Resolução CFBio nº 627/2022** fechou o argumento: os arts. 2º e
4º põem, sob a mesma resolução, o mesmo conselho e a mesma responsável técnica, o controle de
vetores e pragas **e** a limpeza e desinfecção de reservatório de água potável **e** a limpeza
de caixa de gordura. Não são dois módulos; são duas verticais do mesmo trabalho.

**O problema concreto:** sem decisão, o módulo de pragas nasceria com a **terceira cópia** da
mesma ordem de serviço — a terceira tabela de local, a terceira de executor, a terceira de
assinatura, a terceira máquina de estados. E a quarta viria com serviço em campo.

## Decisão

### 1. Nasce `modules/servicos`, com o que é comum a toda ordem de serviço

Entram no núcleo, e só no núcleo: **local** do serviço, **ordem**, **execução**, **evidência**,
**equipe**, **documento emitido**, **contrato e recorrência**, **POP**, **responsável técnico**
com seu conselho, **vínculo (TRT)**, **ART** e **licença da empresa**.

Entram na vertical: o que **só aquele ofício** tem. Praga-alvo e diluição são de `pragas`.
Reservatório e PET de espaço confinado são de `reservatorios`. Aeronave, croqui e leitura
meteorológica são de `agro`.

**O critério de fronteira, para não virar discussão caso a caso:** se um segundo ofício
precisaria do mesmo campo com o mesmo significado, é núcleo. Se precisaria de um campo
parecido mas com outra regra, é vertical — **e não se generaliza "por garantia"**, pela regra
do `CLAUDE.md` de não criar abstração para caso hipotético.

### 2. O `agro` **não** migra agora

Esta é a parte da decisão que custa mais caro explicar e é a que mais protege o projeto.

O `agro` está **em uso, com documento real, conferido por engenheiro agrônomo**. Mexer nele
para acomodar um módulo que ainda não existe inverte o risco: põe em perigo o que funciona
para favorecer o que é hipótese. O núcleo nasce **sendo usado pela vertical nova**, que não
tem usuário em produção e por isso pode errar barato.

**A migração do `agro` é fatia própria, na Fase 3**, e só começa quando:

1. a vertical `pragas` estiver em operação real, com documento emitido por pelo menos um ciclo
   completo de visita; **e**
2. o núcleo não tiver recebido mudança de contrato por um período de estabilidade; **e**
3. existir cobertura de teste do `agro` suficiente para provar que a migração não mudou nada
   do que ele faz hoje — incluindo o receituário e o relatório do MAPA.

Enquanto isso, **há duplicação deliberada** entre `agro` e `servicos`. Está registrada aqui
como dívida consciente, com data e condição de quitação, e não como descuido.

### 3. As verticais não escrevem na tabela do núcleo

Vale o ADR 0007 sem exceção: a vertical declara `servicos` em `depends`, chama o **serviço** do
núcleo e nunca escreve na tabela dele. O teste de fronteira
(`apps/api/tests/test_module_boundaries.py`) recusa import não declarado.

### 4. O núcleo não conhece as verticais

`servicos` não importa `pragas`, `reservatorios` nem `agro`, e não tem enum com a lista delas.
O tipo de serviço é **dado**, não código — senão cada vertical nova exigiria alterar o núcleo,
que é exatamente o acoplamento que esta decisão existe para evitar.

### 5. Documento emitido é imutável

`servico_documento` não se edita depois de emitido. Correção gera documento novo, com o
anterior preservado e o motivo registrado. Isto é do núcleo porque vale para os três ofícios:
nenhum deles pode reescrever um documento que já foi entregue a um cliente ou mostrado a um
fiscal.

### 6. Toda tabela do núcleo nasce com RLS FORCE e GUC de tenant

ADR 0001, sem exceção. E as migrações de dado percorrem as empresas pondo o GUC, em vez de
tentar `row_security = off` — o papel de migração não é superusuário e enxergaria zero linhas.

## Alternativas recusadas

### A. Construir `pragas` isolado, copiando o `agro`

**Recusada.** Seria a terceira cópia da mesma ordem de serviço, com a quarta já encomendada. O
custo não é o espaço: é que uma correção de regra de OS passaria a precisar de três
implementações, e a divergência entre elas é questão de tempo. O discovery de prestação em
campo já tinha apontado isso.

### B. Generalizar o `agro` no lugar, renomeando as tabelas

**Recusada**, e é a tentação mais forte, porque parece economia.

Seria mexer no único módulo com usuário real e documento conferido, **antes** de saber qual é
a forma certa do núcleo — que só a segunda vertical revela. Se a forma estiver errada, o erro
nasce já em produção, no módulo que não pode quebrar. Pior: a renomeação é irreversível na
prática, porque o dado vai junto.

### C. Um módulo "serviços" que também contenha pragas e reservatórios

**Recusada.** Caberia hoje, e deixaria de caber na terceira vertical. Além disso, o modelo do
Decko é vender por módulo instalável: uma empresa de dedetização não deve receber pulverização
agrícola junto, e um pacote único reduz módulo a tela escondida — que é precisamente a
divergência deliberada em relação ao Odoo registrada no benchmark.

### D. Esperar o `agro` migrar primeiro, e só depois construir `pragas`

**Recusada.** Prende a vertical nova a uma migração arriscada que não traz valor para ela, e
adia o único jeito honesto de descobrir a forma do núcleo, que é construí-lo servindo dois
ofícios diferentes.

### E. Deixar o tipo de serviço como enum no núcleo

**Recusada.** Cada vertical nova exigiria alterar o núcleo — o acoplamento invertido que a
decisão 4 evita.

## Consequências

### Boas

- O módulo de pragas nasce sem copiar nada, e a vertical de reservatórios custa pouco mais
  que o documento dela, porque a 627/2022 já as une no mesmo conselho.
- Serviço em campo — encanamento, ar-condicionado, manutenção predial — vira vertical fina
  sobre o mesmo núcleo, sem decisão nova.
- Regra de ordem de serviço passa a ter **um** lugar: estado, evidência, imutabilidade do
  documento, idempotência da sincronização.
- Responsável técnico deixa de ser conceito preso ao CREA e passa a aceitar qualquer conselho,
  o que o `agro` também vai querer quando migrar.

### Ruins, e assumidas

- **Duplicação entre `agro` e `servicos` enquanto a migração não acontece.** É a decisão 2, com
  condição de quitação escrita.
- **O núcleo vai mudar de forma enquanto a primeira vertical o usa.** É esperado: por isso ele
  nasce servindo quem não tem usuário em produção.
- Mais um módulo para instalar, e mais uma fronteira para o teste conferir.
- O risco de o núcleo virar depósito de tudo. O critério da decisão 1 existe contra isso, e a
  revisão é por ADR, não por hábito.

### Riscos, e o que os contém

| Risco | Contenção |
|---|---|
| O núcleo fica genérico demais e não serve bem a nenhum ofício | Critério de fronteira da decisão 1; nada entra "por garantia" |
| A migração do `agro` nunca acontece e a dívida vira permanente | Condição de quitação escrita na decisão 2, e a fatia está na Fase 3 do desenho |
| A vertical de pragas acopla ao `agro` por engano | Teste de fronteira do ADR 0007, que já recusa import não declarado |
| Uma mudança no núcleo quebra o `agro` depois da migração | A migração só começa com cobertura que prove equivalência (condição 3) |
| A forma do núcleo ser decidida por um ofício só | `pragas` e `reservatorios` entram quase juntos, e são ofícios diferentes o bastante — um aplica produto, o outro entra em espaço confinado |

## O que esta decisão **não** decide

- **Não decide que o `agro` vai migrar**, e sim **quando** a decisão será reavaliada. Se na
  Fase 3 as condições não estiverem satisfeitas, a reavaliação é outro ADR.
- Não decide o modelo de cobrança nem o preço por módulo.
- Não decide nada sobre caixa de gordura, que o desenho deixa fora da Fase 1 de propósito.
- **Não promete conformidade legal.** O sistema ajuda a cumprir e a provar; quem responde
  tecnicamente é a responsável técnica.

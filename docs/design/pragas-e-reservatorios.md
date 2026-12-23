# Desenho — Controle de pragas e limpeza de reservatórios

**Data:** 23/12/2026. **Status: proposta, aguardando aprovação.** Nada aqui foi implementado.

Este documento responde ao pedido de desenho antes do código. Quando for aprovado, as decisões
das seções 2 a 5 viram ADR em `docs/adr/`, as fatias da seção 7 entram em `docs/ROADMAP.md`, e
as perguntas da seção 8 voltam para `docs/discovery/`.

> **Sobre pessoas.** O repositório é público. Este documento fala da **responsável técnica** e
> dos **clientes**, nunca de parentesco ou de pessoa nomeada — mesma regra que o discovery já
> adotou, e regra 2 do `CLAUDE.md`.

---

## 1. Fontes conferidas, e o que cada uma sustenta

Lidas em 23/12/2026. A separação abaixo é o ponto mais importante deste documento: **num domínio
regulado, confundir prática de mercado com lei é o erro que interdita a empresa de quem usa.**

### 1.1 Fato legal — conferido no texto oficial

**RDC ANVISA nº 622/2022** (lida em `anvisalegis.datalegis.net`, marcada como vigente;
publicada no DOU de 16/03/2022, em vigor desde 1º/04/2022; o art. 24 revogou a RDC nº 52/2009
**e** a RDC nº 20/2010):

| Artigo | O que fixa | O que o software precisa fazer |
|---|---|---|
| **Art. 19** | O comprovante de execução tem **11 incisos obrigatórios** (I a XI, sem parágrafos) | é o modelo do documento — seção 5 |
| Art. 4º | A empresa só funciona licenciada pela autoridade **sanitária e ambiental** | cadastro de licença com validade, e bloqueio |
| Art. 6º | Só saneante desinfestante **registrado na ANVISA** | número de registro obrigatório no produto |
| Art. 7º | RT habilitado; a **empresa** também se registra no conselho do RT; a habilitação é por comprovação oficial de competência emitida pelo conselho | dois registros distintos, não um |
| Art. 3º, X | RT pode ser de **nível superior ou médio profissionalizante** | não presumir curso superior no cadastro |
| Art. 8º | Instalações de **uso exclusivo**; vedado funcionar em prédio de uso coletivo | ver seção 8 — isto é pergunta prática, não de software |
| Art. 9º | Áreas específicas para armazenamento e diluição, e vestiário | idem |
| Arts. 10 e 11 | Licença afixada visível ao público; letreiro na fachada com o número da licença | idem |
| Art. 12 | Os POPs precisam estar **descritos e disponíveis** | POP versionado e aprovado pela RT |
| Arts. 14 a 18 | Embalagem vazia volta ao estabelecimento logo após o uso; devolução em até um ano da compra; tríplice lavagem nas laváveis; guardar o comprovante de destinação quando a devolução não ocorrer | controle de embalagem vazia com prazo |

**Resolução CFBio nº 627/2022** (lida no PDF do CRBio-01; publicada no DOU, Seção 1, de
16/09/2022; o art. 6º **revogou expressamente** a Resolução nº 384/2015; vigora desde a
publicação):

- **O achado que reorganiza o módulo.** O art. 2º e o art. 4º põem, sob a mesma resolução e o
  mesmo conselho: controle de vetores e pragas sinantrópicas, **limpeza e desinfecção de
  reservatório de água potável** (ou de água para diálise, § 2º) e **limpeza, saneamento e
  desentupimento de caixa de gordura e esgotamento** (art. 3º, XXII).
  **Consequência:** os dois serviços não são dois módulos. São duas verticais sobre o mesmo
  núcleo, com a mesma RT e o mesmo conselho — e a empresa que faz um já está habilitada ao outro.
- Art. 4º, § 1º, VIII: cabe ao RT **assinar** o Comprovante de Execução de Serviços, o
  Certificado de Assistência Técnica, o PGRS, o PGRSS, e os relatórios e laudos técnicos.
  O sistema **prepara**; quem assina é a pessoa inscrita no conselho.
- Art. 5º: a educação continuada é uma faculdade (`poderá`), **não** uma obrigação com validade.
- Os considerandos remetem a duas outras resoluções que valem leitura antes da Fase 1:
  **CFBio nº 11/2003** (Anotação de Responsabilidade Técnica — ART) e **CFBio nº 570/2020**
  (inscrição e registro de pessoa jurídica, e certidão de **TRT**).

### 1.2 Exigência local — Goiás

**Resolução SES-GO nº 25, de 30/03/2022.** Lida em **fonte secundária** (LegisWeb), não no
Diário Oficial do Estado. **Confira no DOE antes de virar bloqueio no sistema.**

O art. 35 repete **exatamente os mesmos 11 itens** do art. 19 da RDC — o que é uma boa notícia:
um único modelo de comprovante atende federal e estadual. O que Goiás exige **a mais**:

| Artigo | Exigência que não está na RDC |
|---|---|
| Art. 8º, II | **Alvará de funcionamento, licença ambiental e certificado do Corpo de Bombeiros**, atualizados, como condição para liberar a licença sanitária |
| Art. 8º, V | Projeto arquitetônico **aprovado pela Vigilância Sanitária** |
| Art. 8º, VII | Uniformes e EPI de **uso exclusivo** |
| Art. 8º, VIII | **Manual de Boas Práticas Operacionais datado e assinado pelo RT** |
| Art. 10, I a XVIII | Instalação detalhada: vestiário separado por sexo com chuveiro e armário, depósito isolado para praguicida com símbolo de tóxico, área de diluição com ralo sifonado e tratamento de efluentes, tanque de lavagem ligado a tratamento |
| Art. 18 | Transporte de produto químico **só em veículo de uso exclusivo**, com compartimento isolado dos ocupantes e identificação de produto perigoso; vedado veículo coletivo |
| Art. 16 | Cumprimento das NRs **1, 6, 7, 9, 17, 24, 33 e 35** — a **NR-33 (espaço confinado)** e a **NR-35 (altura)** são exatamente o trabalho em reservatório |
| Art. 16, IV | Capacitar os funcionários **ao menos uma vez por ano** |
| Art. 36 | **Cartaz** em prédio de uso coletivo, com data, produto, grupo químico, telefone do CIT e números das licenças |
| Art. 38 | Publicidade: **vedado** usar "seguro", "atóxico", "Aprovado" |
| Art. 37 | Nota fiscal de serviço só vale emitida por pessoa jurídica de direito privado |

### 1.3 Prática de mercado — **não é lei**, e o sistema não pode tratar como se fosse

- **A limpeza semestral de caixa d'água não tem norma federal que a imponha.** A Portaria
  GM/MS nº 888/2021 obriga **quem opera o sistema de abastecimento** a manter registro das
  limpezas de reservatório. Para o condomínio ligado à rede pública, o prazo, quando existe,
  vem de lei estadual ou municipal. O "a cada seis meses" difundido no setor é, nas fontes que
  li, material de prestador.
  **Decisão de projeto que decorre disso:** a periodicidade é **do contrato**, não do código.
  O sistema guarda o prazo e **de onde ele veio** (cláusula de contrato, exigência da
  vigilância local, recomendação da RT) e avisa com base nisso. Nenhum "semestral" embutido.
- Os dois documentos usuais do reservatório — **certificado de limpeza** e **laudo de análise
  da água** — são prática, não exigência expressa das fontes que li. O segundo depende de
  laboratório, que a empresa não é.

### 1.4 Inferência minha — marcada como tal

- O comprovante do art. 19 **não serve inteiro** para reservatório: não há "praga-alvo" nem
  "grupo químico" no sentido do inciso VI quando o serviço é lavagem e desinfecção. Por isso a
  seção 5 propõe **dois modelos**, e não um com campos vazios. Isto é leitura minha da norma,
  e é um dos pontos da seção 8.

### 1.5 O que eu não consegui confirmar

| Pergunta | Situação |
|---|---|
| **Prazo de guarda** dos registros de serviço | Nenhuma das duas normas fixa. O único prazo que encontrei é da **NR-33: cinco anos** para a Permissão de Entrada e Trabalho |
| O CRBio-04 emite comprovação de competência **com validade**? | Não está na 627/2022. Pergunta para o conselho |
| **Limite** de empresas por RT, e carga horária mínima | Não encontrei em nenhuma das três normas. Pode estar na Res. CFBio 570/2020 |
| **Relatório periódico** a vigilância ou meio ambiente | Nenhuma das duas exige. Pode haver exigência municipal |
| Periodicidade obrigatória de reservatório **em Goiânia** | Não encontrei. Pergunta para a vigilância municipal |

> **Nenhuma linha deste documento promete conformidade legal automática.** O sistema ajuda a
> cumprir e a provar. Quem responde tecnicamente é a RT, e quem responde pela empresa é a
> empresa.

---

## 2. Entidades e relacionamentos

### 2.1 A decisão que vem antes de tudo: nasce `servicos`, e `agro` passa a depender dele

O discovery de prestação em campo já tinha constatado que o `agro` **é** uma ordem de serviço
com outro nome. A 627/2022 fecha o argumento: pragas e reservatórios são o mesmo conselho, a
mesma RT e o mesmo tipo de documento. Construir `pragas` isolado seria a **terceira cópia** da
mesma ordem de serviço.

```
          modules/servicos   (núcleo: OS, local, executor, evidência, documento, recorrência)
                 ▲
     ┌───────────┼───────────┐
  agro        pragas    reservatorios
(pulverização)          (e caixa de gordura)
```

Isto é mudança de arquitetura, e **exige ADR antes de implementar** — regra do `CLAUDE.md`.
A migração do `agro` para o núcleo é fatia própria, e **não** entra na Fase 1: o `agro` está em
uso com documento real, e mexer nele para acomodar um módulo que ainda não existe é inverter o
risco. A Fase 1 nasce sobre o núcleo; o `agro` migra depois, quando o núcleo já tiver provado.

### 2.2 O que já existe e **não** se reconstrói

| Precisa de | Já existe em | Observação |
|---|---|---|
| Cliente, CPF/CNPJ conferido e cifrado | `clientes` | ADR 0031; nada a fazer |
| Produto, lote, validade, estoque | `comercial` | `comercial_lote` já tem lote e validade |
| Saída de estoque por centro de custo | `custos` | `custos_consumo` |
| Permissão por papel | `core` | RBAC já restringe quem retira produto |
| Trilha de auditoria | `core` | ADR 0029 |
| Contas a pagar e a receber | `financeiro` | contrato recorrente gera título |
| Assinatura de aceite no local | `agro_signature` | **sobe para o núcleo** |

### 2.3 Entidades novas, e por que cada uma existe

**No núcleo `servicos`:**

| Entidade | Por que existe |
|---|---|
| `servico_local` | O serviço acontece num **endereço**, que não é o endereço do cliente. Condomínio tem várias unidades; a unidade é o local. Guarda acesso, responsável no local, horário permitido e restrição |
| `servico_ordem` | A OS: cliente, local, tipo de serviço, janela, executor, estados da seção 3 |
| `servico_execucao` | O que **de fato** aconteceu: chegada, início, fim, coordenada, quem executou |
| `servico_evidencia` | Foto com momento (antes / durante / depois), legenda e carimbo de hora. É a prova |
| `servico_equipe` | Quem foi, em que função, com qual EPI, e o treinamento válido na data |
| `servico_documento` | O documento emitido, **imutável depois de emitido**, com o código de verificação |
| `servico_contrato` | Recorrência, periodicidade, **e a origem da periodicidade** (seção 1.3) |
| `servico_pop` | Procedimento versionado, aprovado pela RT, que vira checklist executável |
| `responsavel_tecnico` | Generalização do `agro_pilot`/RT: **conselho** (CRBio, CREA, outro), número, e os vínculos |
| `rt_vinculo` | O TRT: liga **uma RT a uma empresa**, com validade. Não é por serviço |
| `empresa_licenca` | Licença sanitária, ambiental, alvará, bombeiros: tipo, número, órgão, validade |

**Na vertical `pragas`:**

| Entidade | Por que existe |
|---|---|
| `praga_alvo` | Inciso III do art. 19. Com **prazo de assistência técnica por praga** (inciso V) — o prazo é por praga, não por serviço |
| `pragas_area` | Ambiente tratado dentro do local, e o método aplicado |
| `pragas_ponto` | Ponto de isca ou armadilha, com foto e histórico. É o que transforma visita solta em monitoramento |
| `pragas_aplicacao` | Produto, **diluição**, quantidade, área, quem aplicou. A diluição não existe em lugar nenhum hoje e é a decisão da RT no momento |

**Na vertical `reservatorios`:**

| Entidade | Por que existe |
|---|---|
| `reservatorio` | Tipo, material, capacidade, localização, tampa, acesso, estado, foto, histórico |
| `reservatorio_servico` | Esvaziamento, remoção de sedimento, lavagem, desinfecção com **produto, concentração e tempo de contato**, enxágue, vedação |
| `reservatorio_irregularidade` | O que foi encontrado e precisa de obra. É o que vira recomendação no laudo |
| `entrada_confinado` | A **PET da NR-33**: supervisor, vigia, autorizados, medição, horário. Guardada cinco anos |

**Produto** ganha, no `comercial`: número de **registro na ANVISA**, grupo químico, concentração
de uso e o controle de **embalagem vazia** (devolvida, em até um ano, com comprovante).

---

## 3. Estados da ordem de serviço

O `agro` hoje tem quatro (`rascunho`, `concluido`, `assinado`, `enviado`). Para este módulo
faltam dois momentos que a norma e a operação cobram:

```
  agendada ──► em_execucao ──► executada ──► documento_emitido ──► entregue
      │             │               │
      └─ cancelada  └─ interrompida └─ (volta para em_execucao)
```

| Estado | O que significa | O que trava aqui |
|---|---|---|
| `agendada` | Existe compromisso, nada aconteceu | nada |
| `em_execucao` | Houve registro de chegada | a OS passa a aceitar evidência |
| `interrompida` | Não deu para fazer: sem acesso, sem água, local ocupado | **não gera documento**, e vira motivo registrado |
| `executada` | Checklist completo, evidência mínima presente | ainda **não** há documento |
| `documento_emitido` | O comprovante existe e está congelado | o conteúdo não muda mais |
| `entregue` | Enviado ao cliente, com data e canal | nada |
| `cancelada` | Antes de executar | nada |

**O estado `executada` separado de `documento_emitido` é deliberado:** é o que permite a regra
"não existe certificado de serviço não executado" ser estrutural, e não uma validação que
alguém pode contornar.

---

## 4. Regras de bloqueio

Divididas pelo que elas protegem. Toda regra bloqueia **a emissão do documento**, não o registro
do trabalho — quem está em campo precisa conseguir registrar o que aconteceu mesmo quando algo
está irregular; o que não pode é sair documento.

### 4.1 Bloqueiam porque a norma manda

| Bloqueio | Fonte |
|---|---|
| Falta qualquer dos **11 itens** do comprovante | RDC 622, art. 19 / SES-GO 25, art. 35 |
| **Licença sanitária ou ambiental vencida** na data da execução | RDC 622, art. 4º |
| Produto **sem registro na ANVISA** | RDC 622, art. 6º |
| Produto **vencido** na data da aplicação | decorrência: aplicar vencido é infração |
| **Vínculo da RT (TRT) inválido** na data | RDC 622, art. 7º |
| Em Goiás: **alvará ou certificado do Corpo de Bombeiros vencido** | SES-GO 25, art. 8º, II |
| Prazo de assistência técnica **ausente para alguma praga-alvo** | art. 19, V — é por praga |
| Documento de reservatório **sem a PET** quando houve entrada em espaço confinado | NR-33 |
| Executor **sem treinamento válido** na data, para o que exigiu treinamento | SES-GO 25, art. 16 |

### 4.2 Bloqueiam porque sem isso o documento não prova nada

| Bloqueio | Por quê |
|---|---|
| OS que não passou por `executada` | não existe certificado de serviço não executado |
| **Evidência mínima ausente** (foto de antes e de depois, no reservatório) | o laudo diz que limpou; a foto é o que mostra |
| Aplicação **sem diluição registrada** | a dose errada é o acidente mais comum, e o inciso VII pede a concentração |
| Lote **sem rastreio** até a saída de estoque | é a defesa da empresa se alguém adoecer |

### 4.3 Nunca silenciosos

| Regra |
|---|
| Trocar data, produto, responsável ou prazo de garantia **depois de emitido** exige **novo documento**, com o anterior preservado e o motivo registrado — não se edita documento assinado |
| Toda emissão grava **quem criou, quem aprovou e quem emitiu** |
| O QR Code de verificação pública mostra **o mínimo**: que o serviço existiu, quando, por qual empresa e sob qual RT. **Não** expõe endereço completo, CPF nem telefone do cliente |
| Alertas, sempre antes do vencimento: licença, TRT, treinamento, validade de produto, garantia por praga, recorrência de contrato e embalagem a devolver dentro do ano |

---

## 5. Modelos dos documentos

### 5.1 Comprovante de execução — pragas

**Os 11 incisos, na ordem da norma.** Esta lista é o teste: se o PDF não tem os onze, não sai.

| # | Item | De onde vem no sistema |
|---|---|---|
| I | Nome do cliente | `clientes` |
| II | Endereço do imóvel | `servico_local` — o do **local**, não o do cliente |
| III | Praga(s) alvo | `praga_alvo` da OS |
| IV | Data de execução | `servico_execucao` |
| V | **Prazo de assistência técnica, por extenso, por praga-alvo** | `praga_alvo.prazo` — por praga, escrito por extenso |
| VI | Grupo(s) químico(s) | `produto.grupo_quimico` |
| VII | Nome e **concentração de uso** dos produtos | `pragas_aplicacao.diluicao` |
| VIII | Orientações pertinentes | do POP aplicado, revisáveis pela RT |
| IX | Nome do RT **e número do registro no conselho** | `responsavel_tecnico` |
| X | Telefone do **Centro de Informação Toxicológica** | cadastro da empresa |
| XI | Razão social, nome fantasia, endereço, telefone e **números das licenças sanitária e ambiental com seus prazos de validade** | `empresa_licenca` |

> O inciso XI pede os **prazos de validade** impressos. Isso só é possível se as licenças
> estiverem cadastradas com data — e é por isso que o cadastro de licença não é burocracia
> opcional, é pré-requisito de emissão.

### 5.2 Certificado de limpeza e desinfecção — reservatório

Aqui **não existe lista legal fechada** nas fontes que li. O modelo abaixo é proposta, montada
a partir do que a 627/2022 atribui ao biólogo e do que o cliente precisa para provar à
fiscalização dele:

cliente · endereço do imóvel · identificação de **cada** reservatório (tipo, material,
capacidade, localização) · data · procedimento executado, etapa por etapa · produto saneante
com registro ANVISA, **concentração e tempo de contato** · equipe · RT e registro no conselho ·
**irregularidades encontradas e recomendações** · próxima limpeza recomendada **com a origem do
prazo** · telefone do CIT · empresa e licenças com validade.

Dois cuidados que entram no modelo desde já:

1. **O certificado não afirma potabilidade.** Potabilidade se prova com análise de laboratório,
   e a empresa que limpa não é laboratório. O documento diz o que foi feito.
2. **A próxima limpeza é recomendação, e diz de onde veio** — seção 1.3.

### 5.3 Relatório técnico

Documento separado, mais longo, com fotos, achados e recomendações. **Gerado como rascunho para
a RT revisar e assinar** — nunca emitido sozinho. Laudo que o sistema assina sozinho transfere
para o software uma responsabilidade que é da pessoa inscrita no conselho.

---

## 6. Telas mínimas, e o fluxo no celular

Segue a regra do projeto: **modal e submodal, não tela nova para cada assunto**.

### 6.1 A tela inicial da RT

Quatro blocos, nesta ordem, e quatro botões grandes:

```
  HOJE                      │  PRECISA DA MINHA ATENÇÃO
  3 serviços, 2 clientes    │  • Licença ambiental vence em 12 dias
                            │  • 1 visita interrompida sem motivo
  ─────────────────────────┼──────────────────────────────
  VENCIMENTOS               │  [ Novo serviço ]  [ Continuar visita ]
  • Garantia de 2 contratos │  [ Gerar documento ] [ Ver vencimentos ]
```

### 6.2 O fluxo em campo, passo a passo

Seis passos, cada um uma folha que desliza — não seis telas:

1. **Chegada** — confirma local, responsável no local, acesso. Botão único: *Cheguei*.
2. **Antes** — foto obrigatória, condições encontradas. No reservatório: estado inicial de cada
   reservatório.
3. **Segurança** — EPI conferido; se houver entrada em reservatório, **a PET abre aqui** e sem
   ela o passo não avança.
4. **Execução** — o POP vira checklist. Produto, diluição e quantidade entram com o leitor de
   código de barras do lote, não digitados.
5. **Depois** — foto obrigatória, orientações ao cliente, prazo de garantia por praga.
6. **Aceite** — assinatura no vidro, ou ciência registrada quando não houver quem assine.

**Offline:** os seis passos funcionam sem rede e sincronizam depois. O que **não** funciona
offline é a emissão do documento — ela depende de conferir licença, TRT e validade, e documento
emitido sobre dado velho é pior que documento atrasado.

### 6.3 Regra dos três cliques

Da tela inicial até registrar chegada numa visita do dia: *Continuar visita* → a visita →
*Cheguei*. Três.

---

## 7. Plano em fatias testáveis

Cada fatia é entregável e tem critério de aceite verificável. Mutação é o padrão do projeto:
quebrar a fonte e exigir que um teste falhe.

### Fase 1 — a RT consegue operar

| # | Fatia | Critério de aceite |
|---|---|---|
| 1.1 | **ADR do núcleo `servicos`** | O ADR existe, com a decisão, as alternativas recusadas e o motivo. Nenhuma linha de código antes dele |
| 1.2 | Núcleo `servicos`: local, OS, estados, execução, evidência | Teste de fronteira passa; a máquina de estados recusa transição inválida; migração Alembic sobe e desce |
| 1.3 | Cadastro de empresa, licenças com validade, RT e vínculo (TRT) | Licença vencida é visível na listagem; um teste prova que o alerta dispara antes do vencimento |
| 1.4 | Produto com registro ANVISA, grupo químico, diluição, e embalagem vazia | Produto sem registro não pode ser escolhido numa aplicação; embalagem com mais de um ano aparece em vencimentos |
| 1.5 | Vertical `pragas`: praga-alvo com prazo por praga, área, aplicação | Uma OS com duas pragas e prazos diferentes produz os dois prazos, por extenso |
| 1.6 | **Comprovante do art. 19 em PDF** | **A fatia decisiva.** Onze testes, um por inciso: remover cada item faz a emissão falhar. Mutação: tirar o prazo de uma praga → bloqueia |
| 1.7 | Bloqueios da seção 4.1 e 4.2 | Um teste por bloqueio, com mutação. Nenhum deles passa por engano |
| 1.8 | Fluxo mobile dos seis passos, com offline | A visita completa roda com a rede cortada e sincroniza; a emissão recusa-se a rodar offline |
| 1.9 | Vertical `reservatorios` + PET da NR-33 + certificado | Entrada em confinado sem PET não emite; a PET fica arquivada |
| 1.10 | Vencimentos e alertas | Licença, TRT, treinamento, validade, garantia, recorrência e embalagem — cada um com teste de data de corte |

**Fim da Fase 1:** a RT faz uma visita de ponta a ponta no celular, sai o comprovante com os
onze itens, e nenhum dos bloqueios pode ser contornado pela interface.

### Fase 2 — operação recorrente
Contrato e recorrência com origem do prazo · proposta e preço por área, reservatório,
deslocamento e produto · financeiro ligado ao contrato · rota do dia · envio por WhatsApp e
e-mail · portal do cliente com QR Code · POP vivo virando checklist · mapa de pontos críticos
com histórico.

### Fase 3 — vendável
Multiempresa com modelos por estado (o de Goiás já nasce pronto, pela seção 1.2) · indicadores
de retorno e garantia — onde a praga volta, qual área falha · auditoria avançada · **migração do
`agro` para o núcleo** · integração contábil.

---

## 8. Perguntas que só a RT, o CRBio-04, a Vigilância, o órgão ambiental ou o contador respondem

Em ordem de quanto a resposta muda o código.

**Travam a Fase 1**

1. **O art. 8º da RDC 622 e o art. 9º da SES-GO 25 exigem instalação de uso exclusivo, vedada
   em prédio de uso coletivo, com projeto aprovado pela Vigilância.** Isto não é software: é
   condição para a empresa existir. A empresa já tem esse endereço? *(Vigilância Sanitária de
   Goiânia)*
2. O CRBio-04 emite **comprovação de competência** específica para controle de vetores, e ela
   tem validade? Se tiver, vira alerta de vencimento. *(CRBio-04)*
3. A **ART** é exigida por serviço, por contrato ou por período? A 627/2022 não diz; a Res.
   CFBio 11/2003 deve dizer. Isto muda o modelo de dados: ART por OS é uma coisa, por contrato
   é outra. *(CRBio-04)*
4. Um mesmo RT pode assumir **quantas empresas**, e com que carga horária? *(CRBio-04)*
5. **Por quanto tempo** a empresa guarda o registro de cada serviço? Nenhuma das duas normas
   fixa; a NR-33 fixa cinco anos só para a PET. *(Vigilância Sanitária)*

**Mudam o modelo, mas não travam**

6. O comprovante do art. 19 é aceito **também** para o serviço de reservatório, ou a vigilância
   espera outro documento? É a inferência da seção 1.4. *(Vigilância Sanitária)*
7. Goiânia tem **periodicidade obrigatória** para limpeza de reservatório predial? *(Vigilância
   Sanitária de Goiânia)*
8. Há **relatório periódico** devido a algum órgão? Nenhuma das duas normas exige, mas pode ser
   exigência municipal. *(Vigilância e órgão ambiental)*
9. A limpeza de **caixa de gordura** — que a 627/2022 põe no mesmo artigo — gera documento
   próprio, ou entra no mesmo certificado? *(RT)*

**Operação — só a RT responde**

10. Como o serviço é **orçado**: metro quadrado, ponto de isca, visita, contrato mensal, ou
    capacidade do reservatório?
11. **Quem pode aplicar**: só a RT, ou aplicador treinado sob supervisão dela? Isso define o
    RBAC.
12. A **diluição** varia por praga e por ambiente? Quem decide, e precisa ficar registrado a
    cada vez ou basta estar no POP?
13. Existe **monitoramento com ponto fixo** conferido periodicamente? Se sim, o módulo precisa
    de ponto com histórico, não de visita solta.
14. Qual o **prazo de assistência técnica** usual por praga? O inciso V obriga a ter, mas o
    número é decisão técnica dela.
15. Que **clientes** serão atendidos: condomínio, restaurante, indústria de alimento,
    residência? Alimento costuma exigir mais documento.

**Contador**

16. O CNAE e o enquadramento cobrem **as duas atividades** — controle de pragas e limpeza de
    reservatório? O art. 37 da SES-GO 25 condiciona a nota fiscal à pessoa jurídica de direito
    privado.

---

## 9. O que este módulo **não** vai fazer

- **Não emite NFS-e.** O fiscal é municipal e não existe no Decko.
- **Não gera laudo assinado sozinho.** Prepara; a RT revisa e assina.
- **Não promete conformidade.** Ajuda a cumprir e a provar.
- **Não embute periodicidade de reservatório**, pelo motivo da seção 1.3.
- **Não afirma potabilidade** em certificado de limpeza.
- Não usa, em texto gerado, as palavras que o art. 38 da SES-GO 25 veda em publicidade.

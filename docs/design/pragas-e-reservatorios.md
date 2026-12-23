# Desenho — Controle de pragas e limpeza de reservatórios

**Versão 2, de 23/12/2026.** Aprovado como base, com onze correções, e revisado para incorporá-las.
**Status: aprovado como base. Nada implementado.** A primeira fatia é o ADR do núcleo
`servicos` (`docs/adr/0033-nucleo-de-ordem-de-servico.md`), **sem migrar o `agro` agora**.

> **Sobre pessoas.** O repositório é público. Este documento fala da **responsável técnica**
> e dos **clientes**, nunca de parentesco ou de pessoa nomeada — regra 2 do `CLAUDE.md`.

> **Este sistema não promete conformidade legal.** Ele ajuda a cumprir e a provar. Quem
> responde tecnicamente é a RT; quem responde pela empresa é a empresa.

---

## 0. O que mudou da versão 1 para esta

Duas normas que a versão 1 citava **já não estavam vigentes**, e a leitura das vigentes mudou
decisões de modelo de dados:

| A versão 1 dizia | O texto oficial diz |
|---|---|
| Periodicidade de reservatório não tem norma; é só contrato | **Goiânia tem lei**: LC nº 368/2023, art. 14, IV — higienização **no mínimo a cada 6 meses ou sempre que necessário** |
| Ver a Resolução CFBio nº 570/2020 para TRT | A **570/2020 foi revogada** pelo art. 19 da **Resolução CFBio nº 724/2025** |
| Ver a Resolução CFBio nº 11/2003 para ART | A regra atual de ART é a **Resolução CFBio nº 699/2024** |
| Elegibilidade da RT era pergunta lateral | É **portão**: o art. 5º, § 1º da 724/2025 lista cinco condições, e o CRBio confere |

---

## 1. Fontes conferidas, e o que cada uma sustenta

A separação abaixo é o ponto mais importante deste documento: **num domínio regulado, confundir
prática de mercado com lei é o erro que interdita a empresa de quem usa.**

### 1.1 Fato legal — conferido no texto oficial

#### RDC ANVISA nº 622/2022
Lida em `anvisalegis.datalegis.net`, marcada vigente. Publicada no DOU de 16/03/2022, em vigor
desde 1º/04/2022. O art. 24 revogou a RDC nº 52/2009 **e** a RDC nº 20/2010.

| Artigo | O que fixa |
|---|---|
| **Art. 19** | O comprovante de execução tem **11 incisos obrigatórios** (I a XI, sem parágrafos) |
| Art. 4º | A empresa só funciona licenciada pela autoridade **sanitária e ambiental** |
| Art. 6º | Só saneante desinfestante **registrado na ANVISA** |
| Art. 7º | RT habilitado; a **empresa** também se registra no conselho do RT; habilitação por comprovação oficial de competência emitida pelo conselho |
| Art. 3º, X | RT pode ser de **nível superior ou médio profissionalizante** |
| Art. 8º | Instalações de **uso exclusivo**; vedado prédio de uso coletivo |
| Art. 9º | Áreas específicas para armazenamento e diluição, e vestiário |
| Arts. 10 e 11 | Licença afixada visível; letreiro na fachada com o número da licença |
| Art. 12 | POPs **descritos e disponíveis** |
| Arts. 14 a 18 | Embalagem vazia volta ao estabelecimento logo após o uso; devolução **em até um ano** da compra; tríplice lavagem nas laváveis; guardar comprovante de destinação quando a devolução não ocorrer |

#### Resolução CFBio nº 627/2022
PDF do CRBio-01, lido integralmente. DOU, Seção 1, de 16/09/2022. O art. 6º **revogou
expressamente** a Resolução nº 384/2015; vigora desde a publicação.

- **O achado que reorganiza o módulo.** Os arts. 2º e 4º põem, sob a mesma resolução e o mesmo
  conselho: controle de vetores e pragas sinantrópicas, **limpeza e desinfecção de reservatório
  de água potável** (ou de água para diálise, § 2º) e **limpeza, saneamento e desentupimento de
  caixa de gordura e esgotamento** (art. 3º, XXII).
- Art. 4º, § 1º, VIII: cabe ao RT **assinar** o Comprovante de Execução de Serviços, o
  Certificado de Assistência Técnica, o **PGRS**, o **PGRSS**, e os relatórios e laudos técnicos.
- Art. 5º: a educação continuada é faculdade (`poderá`), **não** obrigação com validade.

#### Resolução CFBio nº 724/2025 — **a norma vigente do TRT**
PDF do CRBio-01, lido integralmente. **Art. 19: revoga a Resolução nº 570/2020.**

| Artigo | O que fixa | Consequência no software |
|---|---|---|
| **Art. 5º, § 1º** | O biólogo só pode figurar como RT se **se enquadrar em uma de cinco condições**: I pós-graduação na área; II título de especialista na área; III currículo com conteúdo correlato **e 360 h de experiência comprovada**; IV estágio supervisionado de **360 h** na área; V **TRT prévio** nas áreas solicitadas | o cadastro de RT guarda **qual** das cinco sustenta o vínculo, e o documento que a prova |
| Art. 5º, § 2º | A experiência do inciso III se prova por **CAT** (Certidão de Acervo Técnico) **ou ART** | entidades próprias; a ART alimenta o acervo que habilita a RT depois |
| Art. 5º, § 3º | Em área regulamentada por resolução específica, **vale também aquela norma** | a 627/2022 se soma, não substitui |
| Art. 5º, § 4º | Quem já tem TRT prévio na área **fica dispensado** dos demais documentos | o primeiro TRT é o caro; os seguintes não |
| **Art. 6º** | Em cada PJ contratante, o biólogo assume a RT **respeitado o limite semanal de 44 horas**, consideradas complexidade e dimensão | carga horária por vínculo, somada, com teto |
| Art. 6º, § 1º | Para conceder o TRT, o CRBio **considera as ARTs ativas** do profissional, para respeitar o limite | ART ativa e carga horária são o mesmo controle |
| Art. 15 | Deveres do RT: garantir cumprimento legal e controle de qualidade, **comunicar irregularidades** aos órgãos | o relatório de irregularidade não é cortesia, é dever dela |
| **Art. 16** | É **obrigatória** a emissão de **ART** pelo RT e pelos demais biólogos vinculados à atividade, para composição de Acervo Técnico | ART não é opcional |

#### Resolução CFBio nº 699/2024 — **a norma vigente da ART**
Apurada por busca em páginas de CRBios regionais; **não li o PDF oficial** (o site do CFBio
responde com desafio de segurança). Tratar como **a confirmar no texto oficial**, embora
vários CRBios convirjam:

- **ART de cargo ou função:** para atividade contínua, por vínculo empregatício ou equivalente,
  por prazo indeterminado. **Uma ART**, válida enquanto o vínculo não mudar.
- **ART de prestação de serviços:** para trabalho autônomo ou de prazo determinado. **Cada
  serviço tem a sua**, com duração igual à declarada.
- Quem está em cargo/função **pode também** registrar projetos separadamente — é faculdade.
- **Prazo: até 30 dias do início das atividades**, improrrogável. Fora do prazo, multa.
- **Mudança em qualquer campo depois do prazo exige ART nova** — não se edita ART vencida.
- Ter registro no conselho **não garante** elegibilidade para emitir ART (CRBio-04), que
  também se sujeita à Resolução CFBio nº 300/2012.

#### Lei Complementar municipal nº 368/2023 — Código de Posturas de Goiânia
**Lido no Diário Oficial do Município de 15/12/2023**, no PDF da própria Prefeitura — fonte
oficial, não base comercial.

> **Art. 14.** Os reservatórios de água para consumo humano deverão atender às normas
> específicas e satisfazer às seguintes exigências: I — absoluta impossibilidade de acesso, ao
> seu interior, de elementos que possam contaminar ou poluir a água; II — existência de tampa
> removível ou abertura para inspeção e limpeza; III — existência de extravasor com telas ou
> outros dispositivos que impeçam a entrada de animais, inclusive roedores e vetores;
> **IV — higienização, no mínimo, a cada 6 (seis) meses ou sempre que necessário**; e
> V — instalação e manutenção segundo as normas regulamentares pertinentes.

- **Art. 303: entra em vigor 45 dias após a publicação** — ou seja, desde o fim de janeiro de
  2024.
- **Alcance:** o art. 14 **não distingue** residência, condomínio, comércio ou indústria, e não
  fixa limiar de capacidade. O art. 2º, parágrafo único, obriga todas as pessoas físicas e
  jurídicas; o art. 9º põe a obrigação no proprietário ou possuidor.
- **A lei não exige certificado.** Procurei: não há "certificado", "comprovante de
  higienização", prazo de guarda, nem exigência de empresa especializada para o art. 14. O
  inciso V remete a "normas regulamentares pertinentes", que a lei não nomeia.
- **O Decreto nº 419/2024, que regulamenta o Código, foi lido na íntegra e não menciona
  reservatório nem higienização.** Então o detalhamento que o inciso V promete **não está** ali.
- Sanção: não há penalidade específica do art. 14. Vale a regra geral (art. 251 e seguintes:
  multa, apreensão, interdição, cassação).

#### Resolução SES-GO nº 25/2022
Lida em **fonte secundária** (LegisWeb), **não** no Diário Oficial do Estado. **Confira no DOE
antes de virar bloqueio.** O art. 35 repete **exatamente os mesmos 11 itens** do art. 19 da
RDC — um único modelo de comprovante atende federal e estadual. O que Goiás exige a mais:

| Artigo | Exigência que não está na RDC |
|---|---|
| Art. 8º, II | **Alvará, licença ambiental e certificado do Corpo de Bombeiros** atualizados, como condição da licença sanitária |
| Art. 8º, V | Projeto arquitetônico **aprovado pela Vigilância Sanitária** |
| Art. 8º, VII | Uniformes e EPI de **uso exclusivo** |
| Art. 8º, VIII | **Manual de Boas Práticas Operacionais datado e assinado pelo RT** |
| Art. 10, I a XVIII | Instalação detalhada: vestiário por sexo com chuveiro, depósito isolado com símbolo de tóxico, área de diluição com ralo sifonado e tratamento de efluentes |
| Art. 18 | Produto químico **só em veículo de uso exclusivo**, compartimento isolado, identificação de produto perigoso; vedado veículo coletivo |
| Art. 16 | NRs **1, 6, 7, 9, 17, 24, 33 e 35** — a **NR-33 (espaço confinado)** e a **NR-35 (altura)** são o trabalho em reservatório |
| Art. 16, IV | Capacitar os funcionários **ao menos uma vez por ano** |
| **Art. 36** | **Cartaz** em prédio de uso coletivo, com data, produto, grupo químico, telefone do CIT e números das licenças |
| Art. 38 | Publicidade: **vedado** "seguro", "atóxico", "Aprovado" |
| Art. 37 | Nota fiscal de serviço só vale emitida por pessoa jurídica de direito privado |

### 1.2 Prática de mercado — **não é lei**

- **Fora de Goiânia, a periodicidade semestral continua sem base federal.** A Portaria GM/MS nº
  888/2021 obriga **quem opera o sistema de abastecimento** a manter registro das limpezas de
  reservatório; para o imóvel ligado à rede pública, o prazo vem de lei local **quando existe**.
  Em Goiânia existe (acima). Em outro município, pode não existir.
- O **laudo de análise da água** como par do certificado é prática. Depende de laboratório, que
  a empresa não é.

### 1.3 Inferência minha — marcada como tal

- O comprovante do art. 19 **não serve inteiro** para reservatório: não há "praga-alvo" nem
  "grupo químico" no sentido do inciso VI quando o serviço é lavagem e desinfecção. Por isso a
  seção 5 propõe **dois modelos**. É leitura minha, e está na seção 8.

### 1.4 O que ainda não consegui confirmar

| Pergunta | Situação |
|---|---|
| Texto oficial da **Resolução CFBio nº 699/2024** | não lido; o site do CFBio responde com desafio de segurança. A regra de ART acima vem de páginas de CRBios regionais |
| Texto oficial da **Resolução SES-GO nº 25/2022** | lido só em base comercial |
| **Prazo de guarda** dos registros de serviço | nenhuma norma sanitária fixa. O único prazo achado é da **NR-33: cinco anos** para a PET |
| **Relatório periódico** a vigilância ou meio ambiente | nenhuma das normas lidas exige |
| Periodicidade de reservatório **fora de Goiânia** | caso a caso, por município |

---

## 2. O portão que vem antes do software

**A elegibilidade da RT não é pergunta lateral: é condição de existência da operação.**

O art. 5º, § 1º da Resolução CFBio nº 724/2025 é explícito: o biólogo figura como RT **desde
que se enquadre em uma** das cinco condições, **na área solicitada**. E o § 3º manda observar
também a resolução específica da área — aqui, a 627/2022.

Disso decorrem três fatos que precisam estar escritos:

1. **CRBio ativo não é TRT automático.** Registro no conselho prova que a pessoa é bióloga.
   O TRT prova que ela pode responder tecnicamente **por aquela atividade, naquela empresa**.
   São coisas diferentes, e o conselho analisa a segunda.
2. **Formação em uma subárea não prova competência em outra.** Currículo de biocarga,
   microbiologia ou análise clínica pode **não** satisfazer o art. 5º, § 1º para manejo
   integrado de pragas sinantrópicas — e quem decide é o CRBio, não a empresa nem este sistema.
3. **A prova de experiência é CAT ou ART** (§ 2º). Quem nunca emitiu ART na área não tem como
   provar as 360 horas do inciso III por esse caminho, e precisa de um dos outros quatro.

**Regra de projeto que decorre disso:**

> **MVP interno e dados simulados podem nascer antes.** Operação real com cliente pagante só
> depois de o CRBio-04 confirmar **por escrito** que a profissional, com o currículo e a
> experiência que consegue comprovar hoje, pode assumir TRT naquele campo e subcampo, naquela
> empresa, com aquela carga horária e aquele escopo.

O sistema registra essa confirmação como documento, com data e órgão, e **o piloto real fica
bloqueado enquanto ela não existir**. Não é zelo excessivo: operar sem RT habilitado expõe a
profissional a processo no conselho, e a empresa a interdição.

---

## 3. Entidades e relacionamentos

### 3.1 A decisão que vem antes de tudo: nasce `servicos`, e o `agro` **não** migra agora

```
          modules/servicos   (núcleo: OS, local, executor, evidência, documento, recorrência)
                 ▲
     ┌───────────┼───────────┐
  agro        pragas    reservatorios
(pulverização)          (e caixa de gordura — ver 3.5)
   ▲
   └── migra depois, em fatia própria, quando o núcleo tiver provado
```

Decisão, alternativas recusadas, fronteiras, riscos e o plano de migração futura do `agro`
estão em **`docs/adr/0033-nucleo-de-ordem-de-servico.md`**.

### 3.2 O que já existe e **não** se reconstrói

| Precisa de | Já existe em |
|---|---|
| Cliente, CPF/CNPJ conferido e cifrado | `clientes` (ADR 0031) |
| Produto, lote, validade, estoque | `comercial` (`comercial_lote`) |
| Saída de estoque por centro de custo | `custos` (`custos_consumo`) |
| Permissão por papel | `core` (RBAC) |
| Trilha de auditoria | `core` (ADR 0029) |
| Contas a pagar e a receber | `financeiro` |
| Assinatura de aceite no local | `agro_signature` → **sobe para o núcleo** |

### 3.3 Núcleo `servicos`

| Entidade | Por que existe |
|---|---|
| `servico_local` | O serviço acontece num **endereço**, que não é o do cliente. Guarda acesso, responsável no local, horário e restrição |
| `servico_ordem` | A OS: cliente, local, tipo, janela, executor, estados da seção 4 |
| `servico_execucao` | O que de fato aconteceu: chegada, início, fim, coordenada, quem executou |
| `servico_evidencia` | Foto com momento (antes / durante / depois), legenda e carimbo de hora |
| `servico_equipe` | Quem foi, em que função, com qual EPI, e o treinamento válido **na data** |
| `servico_documento` | O documento emitido, **imutável**, com código de verificação |
| `servico_contrato` | Recorrência, periodicidade **e a origem dela** (seção 3.6) |
| `servico_pop` | Procedimento versionado, aprovado pela RT, que vira checklist |
| `responsavel_tecnico` | Conselho (CRBio, CREA, outro), número, situação |
| `rt_habilitacao` | **Qual dos cinco incisos** do art. 5º, § 1º sustenta a RT naquela área, e o documento que prova |
| `rt_vinculo` (TRT) | Liga RT a empresa, por área, **com carga horária** e validade |
| `rt_art` | ART: **tipo** (`cargo_funcao` ou `prestacao_servico`), área, início, fim, situação, número |
| `empresa_licenca` | Licença sanitária, ambiental, alvará, bombeiros: tipo, número, órgão, validade |

**Por que `rt_art` tem tipo, e por que isso importa:** se a RT é empregada ou sócia da empresa,
é **uma** ART de cargo/função, válida enquanto o vínculo durar — e não há ART por OS. Se ela
atende como autônoma, é **uma ART por serviço**. O modelo precisa dos dois, porque a mesma
profissional pode estar nas duas situações ao mesmo tempo, em empresas diferentes. E o art. 6º,
§ 1º da 724/2025 liga as duas pontas: **as ARTs ativas entram na conta das 44 horas**.

### 3.4 Vertical `pragas`

| Entidade | Por que existe |
|---|---|
| `praga_alvo` | Inciso III, com **prazo de assistência técnica por praga** (inciso V) |
| `pragas_area` | Ambiente tratado dentro do local, e o método |
| `pragas_ponto` | Ponto de isca ou armadilha, com foto e histórico — vira monitoramento |
| `pragas_aplicacao` | Produto, **diluição**, quantidade, área, quem aplicou |
| `pragas_cartaz` | **Correção 4.** O cartaz do art. 36 da SES-GO 25 é **documento operacional**, não enfeite: data, produto, grupo químico, telefone do CIT e licenças. Entra na **Fase 1**, pela mesma fatia do comprovante — é o mesmo dado, outro formato, e esquecê-lo é infração em prédio coletivo |

### 3.5 Vertical `reservatorios` — e a caixa de gordura

| Entidade | Por que existe |
|---|---|
| `reservatorio` | Tipo, material, capacidade, localização, tampa, acesso, estado, foto, histórico |
| `reservatorio_servico` | Esvaziamento, remoção de sedimento, lavagem, desinfecção com **produto, concentração e tempo de contato**, enxágue, vedação |
| `reservatorio_irregularidade` | O que foi encontrado e precisa de obra — vira recomendação no laudo, e é o dever do art. 15, IV da 724/2025 |
| `entrada_confinado` | A **PET da NR-33**: supervisor, vigia, autorizados, medição, horário. **Guardada cinco anos** |
| `analise_agua` | **Correção 7.** Entidade **separada** do certificado: laboratório, data da coleta, ponto de coleta, parâmetros, resultado, não conformidade aberta e ação corretiva |

**Caixa de gordura — correção 6. Decisão: fica FORA do escopo da Fase 1, e isso está escrito.**

A Resolução CFBio 627/2022 a põe no mesmo artigo, e a atividade é legítima para a RT. Mas ela
tem **outro regime de resíduo** — o que sai de uma caixa de gordura é resíduo que precisa de
destinação e de transportador licenciado, e isso é um fluxo inteiro que o reservatório de água
potável não tem. Entra na **Fase 2**, com documento, destinação e periodicidade próprios, e
**só depois** de a pergunta 9 da seção 9 ser respondida. Até lá, o sistema **não oferece** o
serviço — não fica implícito nem meio pronto.

### 3.6 Periodicidade: o prazo e a **origem** do prazo — correção 1

`servico_contrato` guarda `periodicidade_dias` **e** `periodicidade_origem`, que é um enum:

| Origem | Exemplo |
|---|---|
| `lei_municipal` | **Goiânia, LC 368/2023, art. 14, IV — 6 meses.** O campo guarda a referência da norma |
| `exigencia_sanitaria` | exigência da vigilância local, fora de lei publicada |
| `cliente_regulado` | o cliente é indústria de alimento e o programa dele é mais apertado |
| `contrato` | o que foi acordado, sem exigência externa |
| `recomendacao_rt` | decisão técnica dela |

**O sistema não embute "semestral".** Ele carrega um **catálogo de regras locais** — e Goiânia
já nasce nele, porque está conferida. Quando o local do serviço fica num município com regra
cadastrada, o sistema **propõe** aquela periodicidade e diz de onde ela vem. Em município sem
regra cadastrada, não propõe nada e exige escolha explícita.

### 3.7 Resíduo, embalagem e os planos — correção 5

A 627/2022 atribui à RT **assinar o PGRS e o PGRSS**. Isso vira entidade, não observação:

| Entidade | Por que existe |
|---|---|
| `residuo_plano` | PGRS e PGRSS: versão, data, **RT que assinou**, vigência |
| `embalagem_vazia` | Por lote: quando saiu, quando voltou, **prazo de um ano** da compra (RDC 622, art. 16), situação |
| `residuo_destinacao` | Para onde foi, quem recebeu, **comprovante** (RDC 622, art. 16, §§ 1º e 2º), responsável |

**Regra:** embalagem vazia sem devolução dentro de um ano, ou destinação sem comprovante,
aparece em **Vencimentos** — e o relatório anual de resíduo não fecha sem elas.

### 3.8 Produto

Ganha, no `comercial`: **registro na ANVISA**, grupo químico, concentração de uso, e o vínculo
com o controle de embalagem vazia.

---

## 4. Estados da ordem de serviço

```
  agendada ──► em_execucao ──► executada ──► documento_emitido ──► entregue
      │             │               │
      └─ cancelada  └─ interrompida └─ (volta para em_execucao)
```

| Estado | O que significa | O que trava aqui |
|---|---|---|
| `agendada` | Existe compromisso, nada aconteceu | nada |
| `em_execucao` | Houve registro de chegada | a OS passa a aceitar evidência |
| `interrompida` | Não deu para fazer: sem acesso, sem água, local ocupado | **não gera documento**; o motivo fica registrado |
| `executada` | Checklist completo, evidência mínima presente | ainda **não** há documento |
| `documento_emitido` | O comprovante existe e está congelado | o conteúdo não muda mais |
| `entregue` | Enviado, com data e canal | nada |
| `cancelada` | Antes de executar | nada |

**`executada` separado de `documento_emitido` é deliberado:** é o que torna "não existe
certificado de serviço não executado" uma regra estrutural, e não uma validação contornável.

---

## 5. Regras de bloqueio

Toda regra bloqueia **a emissão do documento**, não o registro do trabalho. Quem está em campo
precisa conseguir registrar o que aconteceu mesmo com algo irregular; o que não pode é sair
documento.

### 5.1 Bloqueiam porque a norma manda

| Bloqueio | Fonte |
|---|---|
| Falta qualquer dos **11 itens** do comprovante | RDC 622, art. 19 / SES-GO 25, art. 35 |
| **Licença sanitária ou ambiental vencida** na data da execução | RDC 622, art. 4º |
| Produto **sem registro na ANVISA** | RDC 622, art. 6º |
| Produto **vencido** na data da aplicação | decorrência |
| **TRT inválido** na data, ou sem habilitação na área | CFBio 724/2025, arts. 5º e 6º |
| **Carga horária somada acima de 44 h semanais** | CFBio 724/2025, art. 6º |
| **ART ausente** para o vínculo ou para o serviço, conforme o tipo | CFBio 724/2025, art. 16 |
| Em Goiás: **alvará ou certificado do Corpo de Bombeiros vencido** | SES-GO 25, art. 8º, II |
| Prazo de assistência técnica **ausente para alguma praga-alvo** | art. 19, V |
| Documento de reservatório **sem PET** quando houve entrada em espaço confinado | NR-33 |
| Executor **sem treinamento válido** na data | SES-GO 25, art. 16 |
| Em prédio de uso coletivo: **cartaz não emitido** | SES-GO 25, art. 36 |

### 5.2 Bloqueiam porque sem isso o documento não prova nada

| Bloqueio | Por quê |
|---|---|
| OS que não passou por `executada` | não existe certificado de serviço não executado |
| **Evidência mínima ausente** (antes e depois, no reservatório) | o laudo diz que limpou; a foto é o que mostra |
| Aplicação **sem diluição registrada** | a dose errada é o acidente mais comum, e o inciso VII pede a concentração |
| Lote **sem rastreio** até a saída de estoque | é a defesa da empresa se alguém adoecer |
| **Texto afirmando potabilidade sem `analise_agua` vinculada** | correção 7: a empresa que limpa não é laboratório |

### 5.3 A exceção nominal da RT — correção 8

Há casos legítimos de exceção: um dado faltando por motivo real, um prazo que ela assume
tecnicamente. A regra:

- **Só a RT** pode abrir exceção, com a permissão própria. Ninguém mais, em nenhum papel.
- Exige **motivo escrito**, **prazo** e **assinatura dela**. Sem os três, não abre.
- Vai inteira para a **trilha de auditoria**, e aparece impressa no documento gerado.
- Expira no prazo, e expirada volta a bloquear.
- **Nunca se aplica a:** serviço não executado · licença vencida · TRT inválido ou sem
  habilitação na área · carga horária acima do teto · produto sem registro ou vencido · PET
  ausente em espaço confinado · afirmação de potabilidade sem laudo.

Esses sete são **inegociáveis**: são exatamente aqueles em que a exceção transferiria para o
software uma responsabilidade que é da lei.

### 5.4 Nunca silenciosos

| Regra |
|---|
| Trocar data, produto, responsável ou garantia **depois de emitido** exige **documento novo**, com o anterior preservado e o motivo registrado |
| Toda emissão grava **quem criou, quem aprovou e quem emitiu** |
| O QR Code mostra **o mínimo**: que o serviço existiu, quando, por qual empresa e sob qual RT. **Não** expõe endereço completo, CPF nem telefone |
| Alertas antes do vencimento: licença, TRT, **ART (inclusive o prazo de 30 dias para registrar)**, treinamento, validade de produto, garantia por praga, recorrência, embalagem a devolver e plano de resíduo |

---

## 6. Modelos dos documentos

### 6.1 Comprovante de execução — pragas

| # | Item | De onde vem |
|---|---|---|
| I | Nome do cliente | `clientes` |
| II | Endereço do imóvel | `servico_local` — o do **local** |
| III | Praga(s) alvo | `praga_alvo` |
| IV | Data de execução | `servico_execucao` |
| V | **Prazo de assistência técnica, por extenso, por praga-alvo** | `praga_alvo.prazo` |
| VI | Grupo(s) químico(s) | `produto.grupo_quimico` |
| VII | Nome e **concentração de uso** | `pragas_aplicacao.diluicao` |
| VIII | Orientações pertinentes | do POP aplicado |
| IX | Nome do RT **e registro no conselho** | `responsavel_tecnico` |
| X | Telefone do **Centro de Informação Toxicológica** | cadastro da empresa |
| XI | Razão social, nome fantasia, endereço, telefone e **licenças com prazos de validade** | `empresa_licenca` |

### 6.2 Cartaz de prédio de uso coletivo — correção 4

Documento próprio, gerado da mesma OS: data, produto, grupo químico, telefone do CIT e números
das licenças. **Fase 1.** Sai junto com o comprovante quando o local for de uso coletivo, e a
sua ausência bloqueia a emissão (seção 5.1).

### 6.3 Certificado de limpeza e desinfecção — reservatório

Não há lista legal fechada. Proposta, a partir do que a 627/2022 atribui ao biólogo e do que o
cliente precisa para provar à fiscalização dele:

cliente · endereço · identificação de **cada** reservatório · data · procedimento etapa por
etapa · produto com registro ANVISA, **concentração e tempo de contato** · equipe · RT e
registro · **irregularidades e recomendações** · próxima higienização **com a origem do
prazo** · telefone do CIT · empresa e licenças com validade.

Dois cuidados no modelo:

1. **O certificado não afirma potabilidade.** O gerador **recusa** texto que afirme potabilidade
   sem `analise_agua` vinculada (seção 5.2).
2. **A próxima higienização diz de onde veio o prazo.** Em Goiânia, cita a LC 368/2023, art. 14,
   IV.

### 6.4 Laudo de análise de água — documento separado

Entidade `analise_agua`, documento próprio: laboratório, data e ponto de coleta, parâmetros,
resultado, **não conformidade aberta** e **ação corretiva**. Nunca embutido no certificado de
limpeza — são fatos diferentes, com responsáveis diferentes.

### 6.5 Relatório técnico

Rascunho para a RT revisar e assinar. **Nunca emitido sozinho**: laudo que o sistema assina
sozinho transfere para o software uma responsabilidade da pessoa inscrita no conselho.

---

## 7. Telas mínimas e fluxo no celular

**Modal e submodal, não tela nova por assunto** — regra do projeto.

### 7.1 Tela inicial da RT

```
  HOJE                      │  PRECISA DA MINHA ATENÇÃO
  3 serviços, 2 clientes    │  • Licença ambiental vence em 12 dias
                            │  • ART de serviço: 4 dias para registrar
  ─────────────────────────┼──────────────────────────────
  VENCIMENTOS               │  [ Novo serviço ]  [ Continuar visita ]
  • Garantia de 2 contratos │  [ Gerar documento ] [ Ver vencimentos ]
```

### 7.2 O fluxo em campo

Seis folhas que deslizam, não seis telas:

1. **Chegada** — confirma local, responsável, acesso. Botão único: *Cheguei*.
2. **Antes** — foto obrigatória, condições encontradas.
3. **Segurança** — EPI conferido; havendo entrada em reservatório, **a PET abre aqui** e sem ela
   o passo não avança.
4. **Execução** — o POP vira checklist. Produto, diluição e quantidade entram pelo leitor de
   código de barras do lote.
5. **Depois** — foto obrigatória, orientações, prazo de garantia por praga.
6. **Aceite** — assinatura no vidro, ou ciência registrada.

### 7.3 Offline: idempotência e conflito — correção 9

| Questão | Decisão |
|---|---|
| Duplicar OS ou documento | Cada visita carrega uma **chave de idempotência** gerada no aparelho, na criação. O servidor rejeita a segunda chegada da mesma chave e devolve o registro já gravado. Reenvio é seguro por construção |
| Duas sincronizações da mesma visita | Vence a **primeira** a chegar; a segunda é registrada como tentativa duplicada, com o diff, e aparece para a RT se divergir |
| Edição concorrente da mesma OS | A OS tem **versão**; sincronização com versão velha é recusada e vira conflito explícito para a RT resolver — nunca sobrescrita silenciosa |
| **Emissão do documento** | **Continua online.** Ela depende de conferir licença, TRT, carga horária, ART e validade, e documento emitido sobre dado velho é pior que documento atrasado |
| E se a RT precisar emitir em campo? | Só com **snapshot de validade** colhido antes de sair, com menos de 24 h, e **apenas** quando nenhum dos sete bloqueios inegociáveis (seção 5.3) dependeria de dado mais novo. Fora disso, espera |

### 7.4 Regra dos três cliques

*Continuar visita* → a visita → *Cheguei*.

---

## 8. Plano da primeira fatia, depois do ADR

Cada fatia é entregável, com critério de aceite verificável e **mutação**: quebrar a fonte e
exigir que um teste falhe.

### Fatia 1.1 — o ADR do núcleo `servicos` *(é a fatia atual)*

**Aceite:** `docs/adr/0033-nucleo-de-ordem-de-servico.md` existe, com decisão, alternativas
recusadas e o motivo de cada recusa, fronteiras do módulo, plano de migração futura do `agro` e
riscos. Nenhuma linha de código de módulo antes dele.

### Fatia 1.2 — o núcleo: local, OS, estados, execução, evidência

**Aceite:**
- `modules/servicos/module.toml` declara `depends` e o teste de fronteira
  (`apps/api/tests/test_module_boundaries.py`) passa.
- A máquina de estados recusa toda transição fora do diagrama da seção 4.
- Migração Alembic sobe e desce, com RLS **FORCE** e GUC de tenant (ADR 0001), e a migração
  percorre as empresas em vez de confiar em `row_security = off`.
- Evidência guarda momento e carimbo de hora.

**Mutações exigidas — cada uma tem de quebrar um teste:**
1. Permitir `agendada → documento_emitido` direto → teste de estado falha.
2. Aceitar evidência em OS `agendada` → falha.
3. Tirar o `FORCE` da RLS → teste de isolamento entre empresas falha.
4. Deixar a transição para `executada` sem exigir evidência mínima → falha.
5. Remover a chave de idempotência da chegada → o teste de reenvio duplica a OS e falha.

**Fora desta fatia, de propósito:** documento, PDF, verticais, e qualquer toque no `agro`.

#### Resultado real das mutações, e uma correção na mutação 3

As seis foram rodadas de fato ao implementar a fatia. As cinco previstas quebram teste. A
mutação 3, porém, **estava prevista errada**, e o engano importa porque ele é fácil de
repetir em qualquer módulo novo:

> Tirar o `FORCE` da migração **não** quebra o teste de isolamento comum.

O motivo: a aplicação conecta como `decko_app`, que não é dono das tabelas — o dono é
`decko_owner`, o papel que roda migração e manutenção. Para quem não é dono, a RLS simples
já basta; o `FORCE` só muda o comportamento **do dono**. Medido: sem `FORCE`, o teste de
isolamento entre empresas continuava verde, e só o teste que confere a estrutura acusava.

Um teste que só confere estrutura (`relforcerowsecurity = true`) prova que a linha existe na
migração, não que ela protege. Então foi escrito o teste que faltava — ele conecta **como
dono**, põe o GUC de uma empresa e lê a tabela. Sem o `FORCE`, o dono enxerga a ordem da
outra empresa e o teste falha; com ele, não enxerga. Agora a mutação 3 quebra dois testes,
e um deles descreve vazamento de verdade.

Vale para toda tabela nova com RLS: **medir o isolamento com o papel dono**, não só com o da
aplicação. O do aplicativo passa mesmo com o `FORCE` ausente.

A idempotência também foi medida em duas camadas separadas, e as duas carregam peso:
cegar só a verificação do código já quebra o teste de reenvio, e remover só o índice único
do banco quebra o teste que insere por fora do serviço.

### Fatias seguintes da Fase 1 (resumo; cada uma ganha critério próprio quando chegar a vez)

1.3 empresa, licenças com validade, RT, **habilitação pelo art. 5º § 1º**, TRT com carga
horária e ART com tipo · 1.4 produto com registro ANVISA, diluição, embalagem vazia e
destinação · 1.5 vertical `pragas` com prazo por praga · **1.6 comprovante do art. 19 + cartaz
do art. 36** (onze testes, um por inciso) · 1.7 os bloqueios da seção 5, com a exceção nominal
da 5.3 · 1.8 fluxo mobile com offline idempotente · 1.9 vertical `reservatorios`, PET da NR-33,
certificado e `analise_agua` · 1.10 vencimentos e alertas.

**Fim da Fase 1:** a RT faz uma visita de ponta a ponta no celular, sai o comprovante com os
onze itens e o cartaz quando couber, e nenhum dos sete bloqueios inegociáveis pode ser
contornado pela interface.

### Fase 2
Contrato e recorrência com origem do prazo · **caixa de gordura, com documento, destinação e
periodicidade próprios** · proposta e preço · financeiro ligado ao contrato · rota do dia ·
envio por WhatsApp e e-mail · portal do cliente com QR Code · POP vivo · mapa de pontos
críticos.

### Fase 3
Multiempresa com modelos por município e estado (Goiânia e Goiás já nascem conferidos) ·
indicadores de retorno e garantia · auditoria avançada · **migração do `agro` para o núcleo** ·
integração contábil.

---

## 9. Perguntas, por quem responde e em ordem de impacto

### Portões — travam a operação real, não o MVP interno

| # | Pergunta | Quem responde |
|---|---|---|
| 1 | A profissional, com o currículo e a experiência comprováveis hoje, **pode assumir TRT** em controle de vetores e pragas sinantrópicas? Em qual dos cinco incisos do art. 5º, § 1º ela se enquadra? **Por escrito.** | **CRBio-04** |
| 2 | O mesmo TRT cobre **limpeza e desinfecção de reservatório**, ou é outra área/subárea com análise própria? | **CRBio-04** |
| 3 | Que **carga horária** declarar por empresa, e como o conselho verifica o teto de 44 h? | **CRBio-04** |
| 4 | A empresa tem endereço que satisfaz o **uso exclusivo** do art. 8º da RDC e do art. 9º da SES-GO 25, com projeto aprovado? | **Vigilância Sanitária de Goiânia** |
| 5 | **Alvará, licença ambiental e certificado do Corpo de Bombeiros**: qual o caminho e o prazo em Goiânia? | **Vigilância, órgão ambiental e Corpo de Bombeiros** |

### Mudam o modelo de dados

| # | Pergunta | Quem responde |
|---|---|---|
| 6 | A ART da RT será de **cargo/função** (vínculo com a empresa) ou de **prestação de serviço** (uma por serviço)? | **CRBio-04** e a RT |
| 7 | Confirmar no texto oficial a **Resolução CFBio nº 699/2024** — prazo de 30 dias, tipos de ART, efeito da mudança após o prazo | **CRBio-04** |
| 8 | O comprovante do art. 19 é aceito **também** para reservatório, ou a vigilância espera outro documento? | **Vigilância Sanitária** |
| 9 | **Caixa de gordura**: documento próprio, destinação de resíduo e transportador licenciado — o que Goiânia exige? | **Vigilância e órgão ambiental** |
| 10 | **Por quanto tempo** guardar o registro de cada serviço? | **Vigilância Sanitária** |
| 11 | Há **relatório periódico** devido a algum órgão? | **Vigilância e órgão ambiental** |

### Operação — só a RT responde

| # | Pergunta |
|---|---|
| 12 | Como o serviço é **orçado**: metro quadrado, ponto de isca, visita, contrato mensal, capacidade do reservatório? |
| 13 | **Quem pode aplicar**: só a RT, ou aplicador treinado sob supervisão? Define o RBAC |
| 14 | A **diluição** varia por praga e ambiente? Registra a cada vez, ou basta estar no POP? |
| 15 | Existe **monitoramento com ponto fixo**? Muda visita solta em ponto com histórico |
| 16 | Qual o **prazo de assistência técnica** usual por praga? |
| 17 | Que **clientes**: condomínio, restaurante, indústria de alimento, residência? |
| 18 | Qual **laboratório** para análise de água, e em que casos ela é pedida? |

### Contador

| # | Pergunta |
|---|---|
| 19 | O CNAE e o enquadramento cobrem **as duas atividades**? O art. 37 da SES-GO 25 condiciona a nota fiscal à pessoa jurídica de direito privado |

---

## 10. O que este módulo **não** vai fazer

- **Não emite NFS-e.** O fiscal é municipal e não existe no Decko.
- **Não gera laudo assinado sozinho.** Prepara; a RT revisa e assina.
- **Não promete conformidade.** Ajuda a cumprir e a provar.
- **Não embute periodicidade.** Carrega catálogo de regra local, e diz de onde o prazo veio.
- **Não afirma potabilidade** sem laudo vinculado.
- **Não oferece caixa de gordura** até a Fase 2 e a pergunta 9 respondida.
- Não usa, em texto gerado, as palavras que o art. 38 da SES-GO 25 veda em publicidade.

# Discovery — Controle de vetores e pragas urbanas (dedetização)

**Pedido:** 22/12/2026. Um módulo para empresa especializada em controle de pragas
urbanas. A usuária pretendida é uma **bióloga com CRBio**.

> **Ressalva de 23/12/2026, depois de ler as normas.** A versão original deste arquivo dizia
> que ela estava "abrindo a empresa neste momento". Isso é **intenção a revalidar**, não fato
> dado, porque há **portões legais** antes da operação real, e nenhum deles depende de
> software: o CRBio-04 precisa confirmar a habilitação dela naquele campo (Resolução CFBio nº
> 724/2025, art. 5º, § 1º — **CRBio ativo não é TRT automático**), e a empresa precisa de
> instalação de uso exclusivo aprovada pela Vigilância, alvará, licença ambiental e
> certificado do Corpo de Bombeiros. O desenho trata disso na seção 2; as perguntas estão na
> seção 9, separadas por órgão.

> Este documento fala da **profissional** e não da pessoa. O repositório é público, e
> situação de família é dado de pessoa física que não é parte do projeto — regra 2 do
> `CLAUDE.md`.

**Status: parcialmente confirmado em 23/12/2026.** Nasceu como rascunho de perguntas. Em
23/12/2026 as três normas centrais foram lidas no texto oficial, e boa parte do que estava
marcado **a confirmar** passou a ser **fato conferido** — inclusive a lista exata do documento
entregue ao cliente. O que sobrou de pergunta está em
`docs/design/pragas-e-reservatorios.md`, seção 8, com o órgão que responde cada uma.

> **O desenho do módulo saiu deste discovery e está em
> `docs/design/pragas-e-reservatorios.md`.** Lá estão as entidades, os estados da ordem de
> serviço, as regras de bloqueio, os modelos de documento e o plano em fatias. Este arquivo
> continua sendo o lugar do **requisito**; aquele é o lugar do **desenho**.

> Regra 6 do `CLAUDE.md`: o domínio é regulado, e aqui ele é regulado **três vezes** —
> vigilância sanitária, conselho profissional e meio ambiente. Toda norma citada abaixo
> está marcada **a confirmar**, porque a redação muda por estado e por município, e errar
> aqui não é defeito de software: é interdição da empresa de quem usa.

---

## 1. A descoberta que organiza o módulo: isto já existe no Decko, com outro nome

Dedetização é, estruturalmente, **a mesma coisa que a pulverização agrícola**:

| O que a norma exige | Na pulverização (módulo `agro`, pronto) | Na dedetização |
|---|---|---|
| Profissional habilitado assinando | engenheiro agrônomo com CREA | responsável técnico com registro no conselho (CRBio, no caso) |
| Documento técnico que autoriza a aplicação | receituário agronômico | ordem/laudo técnico (**a confirmar**) |
| Produto controlado, com registro de órgão federal | defensivo registrado no MAPA | saneante registrado na ANVISA |
| Registro do que foi aplicado, onde e quanto | planejamento operacional | ficha do serviço |
| Documento entregue a quem contratou | relatório de aplicação | **comprovante de execução de serviço**, com 11 itens obrigatórios (RDC 622/2022, art. 19 — **conferido**) |
| Classe toxicológica e precaução | `classe_toxicologica` no produto | idem |

**Constatação:** o módulo `agro` já tem responsável técnico, produto controlado com classe
toxicológica, receituário, ordem de serviço com local e executor, e assinatura de aceite.
A planta está construída.

**Recomendação:** a dedetização **não** nasce como módulo isolado. Ela nasce como terceira
vertical sobre o núcleo de serviço descrito em `servicos-prestacao-em-campo.md`, seção 1 —
junto com a pulverização. Construir do zero seria a terceira cópia da mesma ordem de
serviço. Isto depende do ADR citado naquele documento.

---

## 2. O que a norma parece exigir — tudo **a confirmar**

Levantado em 22/12/2026 por pesquisa pública. **Nenhuma linha abaixo vale como requisito
antes de a responsável técnica confirmar**, e várias precisam ser conferidas no texto
oficial publicado no Diário Oficial, não em resumo de terceiro.

### 2.1 A empresa

- A atividade é regida pela **RDC ANVISA nº 622/2022**, que **substituiu a RDC nº
  52/2009** — a norma antiga ainda é a que mais aparece em busca, e citar a revogada num
  documento do sistema seria erro grosseiro. (**conferir o texto oficial**)
- A empresa precisa de **licença da autoridade sanitária** local e, conforme o caso,
  ambiental. Quem licencia é estado ou município, então a exigência de Goiânia é a que
  vale aqui. (**a confirmar**)

### 2.2 O responsável técnico

- Exige **profissional habilitado com registro no conselho** correspondente.
- Para biólogo, a atuação em controle de vetores e pragas sinantrópicas está na
  **Resolução CFBio nº 627/2022** (**conferida no texto oficial** em 23/12/2026; publicada no
  DOU, Seção 1, de 16/09/2022). O **art. 6º revoga expressamente** a Resolução nº 384/2015, e o
  art. 7º põe a norma em vigor na data da publicação.
- **O mesmo artigo que habilita a bióloga ao controle de pragas a habilita à limpeza e
  desinfecção de reservatório de água potável e de caixa de gordura** (art. 2º e art. 4º,
  § 2º). Os dois serviços são o mesmo conselho e a mesma RT — o que muda o módulo, e está
  tratado no desenho.
- **Pergunta direta para a RT:** o conselho emite alguma comprovação específica de
  competência para a função, e ela tem validade? Se tiver, o sistema precisa avisar antes
  de vencer — RT vencido para a operação.

### 2.3 O produto

- Só **saneante registrado ou notificado na ANVISA**. O número de registro é o que prova
  isso, e ele precisa estar no cadastro do produto, como o registro do MAPA está no
  `agro`.
- Produto vencido não pode ser aplicado, e provavelmente há regra de **descarte** de
  embalagem e de sobra. (**a confirmar**)

### 2.4 O documento do cliente

- O serviço gera um comprovante para quem contratou. O conteúdo exigido é o que precisa
  ser confirmado: tipicamente produto aplicado, concentração, praga alvo, data, prazo de
  validade do serviço, orientação em caso de intoxicação e identificação do RT. (**a
  confirmar, item por item**)
- Em alguns estados há **relatório periódico ao órgão ambiental**. (**a confirmar se
  Goiás exige**)

---

## 3. O controle de produto nocivo — o ponto que o dono levantou

O pedido citou nominalmente o controle dos venenos. É o requisito mais sensível do módulo,
e o que separa um sistema sério de uma planilha.

O que precisa ser rastreável, e o motivo de cada um:

| O quê | Por quê |
|---|---|
| Estoque por **lote e validade** | aplicar vencido é infração, e lote é o que se rastreia numa intoxicação |
| **Quanto saiu, para qual serviço, aplicado por quem** | é a defesa da empresa se alguém adoecer |
| **Diluição usada** | o certificado do cliente pede concentração, e a dose errada é o acidente mais comum |
| **Quem tem permissão** de retirar produto | não é qualquer funcionário |
| **Sobra e descarte** | embalagem de saneante tem destinação própria |
| **Onde está guardado** | armazenamento tem exigência de local |

**Constatação:** `comercial_lote` já existe e controla lote e validade. `agro_product` já
guarda classe toxicológica e registro de órgão federal. `custos_consumo` já liga saída de
estoque a um centro de custo. O RBAC do `core` já restringe quem faz o quê.

**O que falta de verdade:** a **diluição**, que não existe em lugar nenhum hoje — no
`agro` a dose vem do receituário, aqui ela é decisão do RT no momento. E o **bloqueio de
aplicação com produto vencido**, que precisa ser regra do sistema, não lembrança de quem
está com o pulverizador na mão.

---

## 4. O que seria redundante construir

- Outro cadastro de cliente, produto, lote ou estoque.
- Outro controle de equipe e permissão.
- Outra ordem de serviço — é o ponto da seção 1.
- Outro cadastro de responsável técnico: `agro` já tem o conceito, hoje amarrado ao CREA.
  O que ele precisa é aceitar **outros conselhos**, não um gêmeo.

---

## 5. Perguntas — **separadas por quem responde**

> **A lista canônica, em ordem de impacto e com o órgão ao lado de cada pergunta, está em
> `docs/design/pragas-e-reservatorios.md`, seção 9.** Lá elas estão divididas em quatro grupos:
> **portões** (travam a operação real), **as que mudam o modelo de dados**, **operação** e
> **contador**. Várias das perguntas abaixo já foram respondidas pela leitura das normas em
> 23/12/2026 — o que sobrou está naquela seção.
>
> Esta lista fica aqui como registro de como a conversa começou, e porque algumas delas são
> para a RT e não para órgão nenhum.

Em ordem de quanto a resposta muda o código.

**Sobre a norma**
1. Qual norma a vigilância de Goiânia cobra na prática, e o que ela pede no licenciamento?
2. O certificado de execução entregue ao cliente — **quais campos são obrigatórios**?
   Existe modelo publicado?
3. Há relatório periódico a algum órgão? Com que frequência?
4. A comprovação de competência do CRBio tem validade? Precisa renovar?

**Sobre a operação**
5. Como o serviço é orçado: por metro quadrado, por ponto de isca, por visita, por
   contrato mensal?
6. Contrato recorrente com cliente fixo é o normal do setor, ou serviço avulso?
7. Quanto tempo depois da aplicação o serviço "vale"? É isso que vira garantia?
8. Quem pode aplicar: só o RT, ou aplicador treinado sob supervisão dele?
9. Qual o registro mínimo de uma visita: praga alvo, produto, diluição, área tratada,
   pontos de isca?
10. Existe **monitoramento** com pontos fixos de isca conferidos periodicamente? Isso muda
    o modelo: vira ponto georreferenciado com histórico, não visita solta.

**Sobre o produto**
11. Como o produto é comprado e guardado hoje? Há exigência de local?
12. A diluição varia por praga e por ambiente? Quem decide, e isso fica registrado?
13. O que acontece com sobra e embalagem vazia?

**Sobre o cliente**
14. Quem são: condomínio, restaurante, indústria de alimento, residência? A exigência
    documental muda conforme o cliente — alimento costuma ser mais exigente.
15. O cliente precisa apresentar o certificado para alguma fiscalização dele?

---

## 6. O que **não** entra

- Emissão de NFS-e, pelo mesmo motivo do outro módulo: o fiscal não existe e é municipal.
- Qualquer afirmação sobre norma que não tenha sido confirmada no texto oficial.
- Laudo técnico gerado automaticamente sem o RT revisar. O documento é assinado por
  profissional, e sistema que gera laudo sozinho transfere para o software uma
  responsabilidade que é da pessoa inscrita no conselho.

---

## 7. Por que este módulo vale a pena

Três motivos, nesta ordem:

1. **Tem usuária real desde o dia zero da empresa.** O `agro` ficou bom porque nasceu de
   um talão em uso. Aqui dá para fazer melhor: acompanhar a operação nascendo.
2. **Reaproveita quase tudo.** Pela seção 1, o custo marginal é baixo — é vertical sobre
   núcleo pronto, que é exatamente a tese do `docs/NEGOCIO.md`, seção 6.
3. **É mercado mal atendido — com ressalva.** Quem controla praga hoje costuma viver de
   planilha e caderno, e tem obrigação documental que planilha não cumpre. Mas **já existe
   software barato e transparente para o setor**, e dizer "ninguém atende" seria propaganda,
   não diagnóstico. A brecha real é mais estreita e mais defensável: **pragas e reservatório no
   mesmo sistema** (o que a Resolução CFBio nº 627/2022 une e o mercado separa), **ligados a
   água, licenças e RT com vencimento**, com **verificação por QR Code**, **calculadora de
   preço** e **conformidade guiada para RT iniciante** — o sistema ensinando no fluxo por que
   cada campo existe. É aí que o Decko tem o que outro não tem; não em "ser o primeiro".

---

## Fontes consultadas em 22/12/2026

Para conferência posterior no texto oficial. Nenhuma delas substitui a leitura do Diário
Oficial nem a palavra da responsável técnica.

- [RDC ANVISA nº 622/2022 — cópia hospedada pela Vigilância Sanitária de Jundiaí](https://visa.jundiai.sp.gov.br/wp-content/uploads/2023/03/RDC_622_2022-controle-de-pragas-produtos.pdf)
- [RDC ANVISA nº 52/2009 — norma anterior, para comparação](https://bvsms.saude.gov.br/bvs/saudelegis/anvisa/2009/rdc0052_22_10_2009.html)
- [Resolução CFBio nº 627/2022 — atuação do biólogo no controle de vetores e pragas sinantrópicas](https://crbio01.gov.br/media/view/2022/09/res627_2022_2706.pdf)
- [Resolução CFBio nº 384/2015 — norma anterior](https://crbio04.gov.br/wp-content/uploads/2020/09/res_384_15.pdf)

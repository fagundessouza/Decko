# O negócio do Decko — posicionamento, estado e o que falta para vender

**Para que serve este documento.** O `ROADMAP.md` responde *o que construir e em que ordem*.
Ele não responde *o que isto é, para quem, e o que falta para alguém pagar* — e essa é
justamente a linha que se perde depois de meses dentro do código. Este arquivo existe para
ela ser reencontrada sem precisar reconstituí-la de memória.

**Última revisão:** 22/12/2026 — auditoria do que existe contra o que falta para o
cliente usar sozinho. A revisão anterior é de 30/10/2026.

> **Como ler.** As seções 1 a 3 são **o que foi decidido** e vêm do `README.md` e do
> `CLAUDE.md`. A seção 4 é **fato conferido no repositório**. As seções 5 e 6 separam
> **bloqueio** de **recomendação** — a primeira é constatação, a segunda é opinião, e elas
> não valem a mesma coisa.

---

## 1. O que o Decko é

Plataforma ERP/PDV modular, no modelo do Odoo: o cliente escolhe o perfil da empresa e o
sistema instala e configura os módulos daquele segmento.

### Mudança de modelo — 30/10/2026

**O Open Core foi abandonado.** A decisão é do dono do projeto:

> *"Não vou mais manter isso aberto, a ideia vai ser realmente oferecer por assinatura
> fechada."*

O produto passa a ser vendido por **assinatura**, com o código fechado. O que isso custa e
o que **não** custa:

- **Não há licença aberta a revogar.** O repositório está público no GitHub, mas **sem
  arquivo de licença** — e sem licença o padrão é "todos os direitos reservados": ver o
  código nunca deu a ninguém o direito de usar, copiar ou derivar. Fechar é, na prática,
  trocar a visibilidade para privado. Quem já clonou tem a cópia, e nunca teve o direito.
- **O portfólio perde.** O `CLAUDE.md` registra a segunda intenção do projeto: servir de
  portfólio para vagas no mercado internacional. Repositório privado não se mostra a
  recrutador. As duas intenções agora brigam, e a escolha precisa ser consciente — uma
  saída é manter público um recorte que sirva de vitrine técnica, sem o produto inteiro.
- **O argumento de Open Core some da venda.** "O núcleo é aberto, você não fica refém"
  era parte do posicionamento contra o software legado. Sem ele, a confiança precisa vir de
  outro lugar: contrato, exportação dos próprios dados, e o que acontece se a Decko parar.

A monetização passa a ser **assinatura do produto**, e o controle dela roda no próprio
Decko — ver `docs/discovery/assinaturas-dois-modulos.md`, seção 3.

Uma segunda intenção está registrada no `CLAUDE.md` e não deve ser esquecida na hora de
priorizar: o projeto também serve de **portfólio** para vagas no mercado internacional. Isso
às vezes empurra para o lado oposto do que o negócio pediria — profundidade de arquitetura
contra largura de funcionalidade. Quando as duas coisas brigarem, a escolha precisa ser
consciente, e não acidental.

## 2. Quem é o cliente, e qual é a dor

Pequeno e médio comércio brasileiro, preso em software de gestão legado: lento, difícil de
ler, penoso de operar. Fila de caixa parada esperando QR code, entrada de estoque digitada
item a item, papelada de conformidade ainda em talão carbonado.

Duas características do público viraram regra de produto, e não preferência de design:

- **Dono de loja frequentemente idoso** — daí o modo claro como padrão, o contraste
  calibrado e a proibição de preto puro sobre branco puro (`BRAND.md`).
- **Equipamento fraco** — PC antigo de caixa e celular ruim. Peso de bundle e consulta
  lenta são defeitos, não detalhes (regra 5 do `CLAUDE.md`).

## 3. Como se ganha dinheiro

| Fonte | O que é |
|---|---|
| Hospedagem gerenciada | O cliente não quer servidor; quer que funcione e que alguém responda quando não funcionar |
| Módulos avançados | O núcleo resolve; o que é específico e caro de fazer é pago |
| Serviço de implantação | Não está escrito em lugar nenhum, e é a receita que costuma aparecer primeiro neste mercado |

## 4. Onde o produto está — fato, não impressão

**O mecanismo está pronto; o conteúdo é que é fino.** É a constatação mais importante deste
documento, e ela é contraintuitiva de dentro do código, onde o que se vê é sempre o que
falta.

| A promessa | Estado em 29/10/2026 |
|---|---|
| Escolher o segmento e o sistema se configurar | **Existe.** Perfis, vitrine de aplicativos, instalar e desinstalar a qualquer momento, dependências resolvidas, dado-semente com identidade estável |
| Empresas isoladas umas das outras | **Existe.** Row Level Security no banco, provado por teste contra PostgreSQL real — não filtro na aplicação |
| Núcleo aberto, módulos instaláveis | **Existe.** 6 módulos com manifesto, migrações ramificadas por módulo, fronteira entre módulos cobrada por teste |
| Leveza | **Existe.** Pacote de abertura de 258 kB, 80 kB comprimido, com cada tela carregada sob demanda — empresa não baixa o código de módulo que não contratou |
| Trilha de auditoria e LGPD técnica | **Existe.** Escrita nos fluxos de autenticação e contratação, e legível por tela |
| Verticais sobre a base | **Uma e meia.** Agro quase completo; "comércio" é genérico; distribuidora é uma pasta vazia |
| Validação em operação real | **Nenhuma.** A Fase 3 nunca começou |

Doze ADRs, 570 testes contra banco real, integração contínua verde. A parte difícil de
construir um Odoo — **ser** um Odoo — está feita.

## 4.1 Dois meses depois — auditoria de 22/12/2026

A tabela acima é de 29/10. Desde então o produto andou muito, e a lista do que falta mudou
de natureza: **não falta mais mecanismo, falta o que cerca um cliente de verdade.**

| | Em 29/10 | Em 22/12 |
|---|---|---|
| Módulos instaláveis | 6 | **9** — entraram `financeiro` completo, `custos` e o perfil de produtor rural |
| Testes contra banco real | 570 | **992**, mais 264 no front |
| ADRs | 12 | **26** |
| Verticais | "uma e meia" | Agro **completo**; base comercial de pé; gestão rural decidida e por construir |
| Validação em operação real | Nenhuma | **Continua nenhuma.** A infraestrutura existe desde 13/11 — caixa própria, túnel nomeado, backup cifrado fora da máquina, religamento automático — e a empresa do cliente foi criada. Mas o banco dela está vazio: zero planos, zero clientes, zero vendas. Ninguém usou ainda |

> **Conferido no banco em 22/12/2026**, e a correção importa porque muda a prioridade:
> a empresa do cliente existe e está **vazia**. O que há de dado é 1 plano e 2 vendas de
> teste, na empresa do próprio projeto. Infraestrutura de pé não é uso — e era isso que a
> linha acima estava afirmando sem base.

**O agro está pronto como produto.** Planejamento, clima com registro probatório, croqui,
receituário, assinatura, PDF do documento, relatório mensal consolidado com CSV, importação
do registro de voo do equipamento com baixa de estoque e horímetro. A Fase 2 do roadmap tem
um item aberto, e é cache de consulta meteorológica — otimização, não função.

### A lacuna que a auditoria achou, e que não estava em lista nenhuma

**Ninguém recupera o próprio acesso.**

Não existe "esqueci minha senha", não existe redefinição por administrador, e não existe
e-mail saindo do sistema. As rotas de autenticação são entrar, renovar, sair, trocar a
própria senha (já logado) e o PIN do balcão.

Enquanto o único usuário é quem construiu o sistema, isso não aparece. **Na primeira vez que
um funcionário do cliente esquecer a senha, a única saída é o mantenedor abrir um terminal
na máquina.** Para software vendido a terceiro isso não é um incômodo, é um impedimento — e
é barato de resolver perto de tudo o mais desta lista.

Ela puxa uma segunda: **nada sai do sistema por e-mail.** O pedido de contato do site cai no
banco e ninguém é avisado; a recuperação de acesso precisa de e-mail; a cobrança do mês
também. É uma peça só que destrava três coisas.

### O que está decidido e não construído

Vale separar, porque "tem ADR" soa como "tem produto", e não é o caso:

| Assunto | Decisão | Código |
|---|---|---|
| Captura de pagamento no caixa | `docs/adr/0017` — agregador único, módulo próprio, porta invertida | **Nenhum.** Nem o módulo, nem o provedor escolhido |
| Documento fiscal | `docs/adr/0018` — entidade própria, tributo como linha, guarda o que foi autorizado | **Nenhum** |
| Gestão rural | `docs/adr/0023`, `0025`, `0026` — três módulos, estoque reaproveitado, custo por centro | `custos` existe; `fazenda`, `pecuaria` e `frota` não |

### Duas coisas que se confundem, e são diferentes

**Cobrar do cliente** (ele paga a assinatura do Decko) é o módulo `assinaturas`, que já tem
plano, assinante, competência, baixa e a régua de inadimplência inteira. Falta só por onde
o dinheiro entra.

**Capturar o pagamento do cliente dele** (o freguês paga na maquininha) é o ADR 0017, e é
outro problema, com outro risco e outro custo.

Automatizar a primeira com ferramenta de fluxo — n8n ou equivalente — é caminho legítimo e
rápido, porque o volume é baixo e a régua já existe aqui dentro. A segunda não: ela vive no
caminho crítico do caixa, e orquestrador externo no meio de uma venda é latência e um ponto
a mais que cai.

## 5. O que falta para comercializar

Nada desta seção está no `ROADMAP.md`, porque o roadmap é de produto e isto é de operação.
Essa ausência é a razão de este documento existir.

### 5.1 Bloqueios de operação — a diferença entre "funciona" e "tem cliente"

| Bloqueio | O que há hoje | O que falta |
|---|---|---|
| **Cadastro de empresa** | `decko-admin bootstrap`, no terminal de quem mantém o sistema | Ninguém assina sozinho. Para SaaS isso é bloqueio absoluto. A ausência da rota é **deliberada** (`CONTRIBUTING.md`: não deixar cadastro aberto na internet), então o que falta é o fluxo de assinatura com dono responsável, não só a rota |
| **Implantação** | **Resolvido.** `infra/tvbox/` instala tudo num comando, com túnel nomeado em `api.decko.app.br` desde 13/11/2026 | O domínio deixou de ser bloqueio. Falta decidir **onde produção mora**: a caixa é de casa, e uma queda de energia ou de internet dela é uma queda do cliente |
| **Backup e restauração** | **Resolvido em 13/11/2026.** Cópia diária que recusa dump ilegível, restauração conferida, e a cópia sai da máquina cifrada com AES256 | Conferir que o destino remoto está de fato configurado na caixa, e não só disponível no script |
| **Cobrança** | Módulo `assinaturas` existe: plano, assinante, cobrança mensal e a regra de inadimplência inteira | Falta meio de pagamento. O **como** está decidido na `docs/adr/0017-meios-de-pagamento.md`; o **com quem**, não |
| **Suporte** | Nada | Canal, horário e o que acontece quando o caixa para às 18h de sábado |
| **Recuperar acesso** | Nada | "Esqueci minha senha", redefinição por administrador, e o e-mail que as duas exigem. Ver 4.1 — é a lacuna mais barata e a que bate primeiro |

### 5.2 Bloqueio de produto — só para o lado comércio

**Emissão fiscal (NFC-e/SAT).** Sem ela o PDV registra a venda e **não emite o cupom**:
nenhuma loja brasileira pode usá-lo como caixa. Exige certificado digital, homologação na
SEFAZ do estado, contingência e layout versionado — e é o item mais caro da lista inteira.

É este bloqueio, mais que qualquer outro, que decide **qual produto vai ao mercado
primeiro**.

### 5.3 Jurídico

Contrato e termos de uso, política de privacidade, e os direitos do titular pela LGPD:
exportar e apagar os dados dele mediante pedido.

#### O CNPJ: o que ele cobre, e o que não cobre

MEI ativo desde maio de 2026 — `66.711.850/0001-06`, conferido pelo dígito verificador em
30/10/2026. Em 30/10/2026 as ocupações foram alteradas, e a lista passou a ser:

| Ocupação | CNAE | O que é |
|---|---|---|
| Técnico de manutenção de computador (principal) | 9511-8/00 | **Hardware**: conserto e manutenção de computador e periférico |
| Comerciante de equipamentos e suprimentos de informática | 4751-2/01 | Venda de equipamento |
| Instalador de rede de computadores | 6190-6/99 | Cabeamento e montagem de rede |
| Instrutor de informática | 8599-6/03 | Treinamento |
| Instrutor de cursos preparatórios | 8599-6/05 | Cursos |
| Promotor de vendas | 7319-0/02 | Promoção de vendas |

**O que isso destrava, e é real:** a receita de serviço em volta do Decko. Treinar a equipe
do lojista para usar o sistema, vender a impressora térmica e o leitor de código de barras,
montar a rede da loja, dar manutenção no PC do caixa. Numa implantação de ERP pequeno isso
é boa parte do trabalho, e pode ser faturado hoje.

**O que continua fora é exatamente a assinatura.** O 9511-8/00 é hardware — as fontes são
consistentes em dizer que reparo e manutenção de computadores e periféricos não abrange
software, e que suporte e manutenção de **software** caem em outro CNAE (6209-1/00 e a
família 6201–6203), nenhum deles disponível ao MEI. Licenciamento e desenvolvimento não
aparecem em ocupação nenhuma da lista.

> **E não dá para faturar a assinatura como "suporte" ou "treinamento" porque é o que cabe
> no CNPJ.** Se o treinamento acontece, é treinamento e se fatura; se o que o cliente paga
> é o acesso ao sistema, é licença com outro nome. A diferença não é de rótulo, é de o
> serviço existir. Está escrito aqui porque é a saída tentadora, e porque o risco apontado
> para CNAE incompatível é cancelamento do CNPJ com débitos atrelados.

**O teto vale para a soma de tudo:** R$ 81.000 por ano, cerca de R$ 6.750 por mês,
serviço e assinatura juntos. Há projetos para elevar (PLP 67/2025 fala em R$ 150 mil; outro
texto em R$ 130 mil), nenhum sancionado até esta revisão.

O caminho que as fontes apontam para a assinatura é **ME no Simples Nacional**, com CNAE de
software. Custa contador mensal e muda o imposto — e entra na conta do preço, não depois
dele.

> **Nada disto é parecer contábil.** As fontes consultadas foram blogs de contabilidade,
> não o Anexo XI da Resolução CGSN. Serve para saber o que perguntar ao contador, não para
> substituí-lo.

A parte técnica da LGPD está **à frente** da papelada: isolamento por RLS, trilha de
auditoria e cadastro que desativa em vez de apagar já existem.

### 5.4 O que não é bloqueio

Registrado para não consumir tempo antes da hora: as Fases 6 (OCR, LLM local, busca
semântica) e 7 (PWA, Android, desktop, observabilidade) **não bloqueiam a primeira venda**.
São ampliação, e ampliar antes de validar é como se constrói o produto errado com capricho.

## 6. Recomendação — opinião, não constatação

**O Agro vai ao mercado primeiro, e não o comércio.**

1. **Não precisa de emissão fiscal.** Contorna o item mais caro da seção 5.2.
2. **Tem cliente identificado**, e o documento regulatório já foi modelado a partir do
   formulário real em uso.
3. **O valor é dinheiro, não conveniência.** Prova defensável contra reclamação de deriva,
   e o relatório que o MAPA exige — hoje preenchido em talão de papel.

"ERP genérico para todo tipo de empresa" continua sendo a ideia certa. Mas é **destino, não
ponto de partida**: ninguém compra plataforma, compra solução de uma dor. A plataforma é o
que faz a segunda e a terceira dor custarem pouco — e é exatamente ela que já está
construída.

### O próximo passo não é código

**O Nathan usar por um mês, em operação real.** É a Fase 3 do roadmap, custa quase nada, e
responde se o produto está certo **antes** de haver gasto com hospedagem, CNPJ e suporte.

O que esse mês devolve, e nenhuma quantidade de código substitui: se o wizard aguenta o
campo, se o PDF passa no que o fiscal pede, quanto tempo economiza de verdade, e quanto
disso alguém pagaria.

---

## Perguntas em aberto — decisão do dono do projeto

1. **Vender como SaaS ou implantar na casa do cliente?** Muda tudo da seção 5.1. Implantação
   local adianta a primeira venda e cria custo de suporte que não escala.
2. **Preço.** Por empresa, por usuário, por módulo? Nenhuma hipótese foi testada.
3. **Agro é produto ou é o primeiro cliente?** Vender para uma operação de drone é diferente
   de vender para o setor.
4. ~~Até onde o núcleo fica aberto?~~ Respondido em 30/10/2026: **nada fica aberto**. Em
   aberto agora é outra coisa — se sobra alguma vitrine pública para o portfólio, e qual.
5. **Qual CNPJ fatura a assinatura?** O MEI cobre o serviço em volta — treinamento,
   equipamento, rede, manutenção de hardware — e **não** a assinatura do software. Ver 5.3.
6. **Vale começar pela receita de serviço?** Implantação e treinamento já são faturáveis
   hoje, e pagam enquanto a decisão sobre a ME não é tomada. É opção, não recomendação:
   serviço não escala como assinatura, e pode virar a armadilha de nunca sair dele.

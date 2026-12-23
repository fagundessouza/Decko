# ADR 0031 — CPF e CNPJ guardados cifrados, procuráveis por índice cego

- **Data:** 2026-12-23
- **Status:** aceito
- **Depende de:** ADR 0001 (isolamento por RLS), ADR 0029 (trilha fora do núcleo),
  ADR 0007 (dependência entre módulos)
- **Mexe em:** `clientes`, `agro`, `financeiro`, e acrescenta `decko/crypto.py`

## Contexto

A regra 2 do `CLAUDE.md` é explícita: *"O sistema guarda CPF/CNPJ, dados fiscais, registros
profissionais e informação de clientes. LGPD não é etapa final: criptografia, RBAC e trilha de
auditoria entram junto com a funcionalidade, não depois."*

Das três, duas foram feitas. **A criptografia não.** Uma auditoria em 22/12/2026 encontrou
sete colunas de CPF/CNPJ, todas em texto puro, sem `pgcrypto`, sem tipo cifrado, sem nada.

O que o isolamento por RLS protege é empresa contra empresa. Ele não protege nada contra quem
tem a credencial do banco, contra um dump de backup que vaze, nem contra um funcionário da
empresa cliente que exporte a base inteira. Dado pessoal em texto puro é legível por todos
esses caminhos.

### O que a decisão aproveita, e que não vai se repetir

Em 23/12/2026 a produção tinha **zero linhas** com CPF ou CNPJ gravado — só a própria conta
do dono. É o momento mais barato que vai existir para esta mudança: ela é estrutural, não
migração de dado pessoal vivo. Feita depois do primeiro cliente, a mesma coisa exige
reescrever em produção o dado mais sensível que o sistema guarda.

Isto está registrado porque é a justificativa de fazer agora uma coisa que ainda não é
urgente.

## Decisão

**1. Cifra só onde pode cair CPF. CNPJ de nota fiscal fica em texto puro.**

| Coluna | O que é | Decisão |
|---|---|---|
| `clientes_cliente.cpf_cnpj` | cliente, pessoa ou empresa | **cifrada**, com índice cego |
| `agro_client.cpf_cnpj` | contratante da pulverização | **cifrada**, com índice cego |
| `agro_pilot.cpf` | o piloto, sempre pessoa física | **cifrada** |
| `financeiro_despesa.fornecedor_cpf_cnpj` | quem recebeu a despesa | **cifrada** |
| `tenant.cnpj` | o CNPJ da própria empresa | texto puro |
| `comercial_produto_fornecedor.fornecedor_cnpj` | fornecedor do produto | texto puro |
| `compras_nota.emitente_cnpj` | quem emitiu a NF-e recebida | texto puro |

As três últimas são **registro de empresa**: públicas na Receita Federal, impressas em toda
nota fiscal, e nos dois últimos casos precisam casar com o XML do documento. Cifrar o
emitente de uma NF-e faria a conferência com a nota depender de a chave estar no lugar — e
num domínio regulado isso troca um risco de privacidade que não existe por um risco fiscal
que existe (regra 6 do `CLAUDE.md`).

Coluna que **pode** guardar CPF é cifrada inteira, mesmo quando a linha tem um CNPJ. Decidir
por linha exigiria confiar no campo `tipo`, e um `tipo` errado deixaria um CPF em texto puro
sem ninguém perceber. Cifrar um CNPJ de empresa não custa nada; deixar um CPF aberto custa.

**2. AES-GCM na aplicação, não `pgcrypto` no banco.**

O `pgcrypto` resolveria sem dependência nova, e foi recusado por um motivo concreto: a chave
viaja dentro da instrução SQL. Instrução SQL aparece em `pg_stat_statements`, em log de
consulta lenta e em qualquer rastreamento que alguém ligue para investigar desempenho. Uma
chave que vaza por log de performance é pior que não ter log.

A cifra é AES-256-GCM, que é autenticada: adulterar o texto cifrado não produz um CPF
diferente, produz erro. O texto cifrado nasce com o rótulo da versão da chave (`v1:`), para
que trocar de chave um dia não exija descobrir, linha a linha, qual chave cifrou o quê. A
máquina de rotação **não** está construída — só o rótulo que a torna possível.

**3. Uma chave só, e duas subchaves derivadas dela.**

`DECKO_ENCRYPTION_KEY` é a única coisa a guardar. Dela saem, por HKDF com rótulos diferentes,
a chave que cifra e a chave que calcula o índice cego.

Duas variáveis seriam mais puras e piores de operar: dobram a chance de alguém fazer backup
de uma e esquecer a outra, e perder a do índice sozinha já quebraria a busca.

> **Perder a chave é perder o dado.** Não existe recuperação: é essa a propriedade pela qual
> se está pagando. O backup do banco **não** carrega a chave, e isso é de propósito — backup
> que leva o dado e a chave juntos é backup que não protege nada. Quem opera precisa guardar
> a chave fora do servidor, em cofre de senhas.

**4. Índice cego onde existe unicidade ou busca; nada onde não existe.**

Duas colunas têm `UniqueConstraint(tenant_id, cpf_cnpj)`, e o `clientes` ainda consulta por
igualdade para recusar documento repetido. Cifra autenticada produz texto diferente a cada
gravação — logo quebraria as duas coisas.

A saída é um índice cego: `HMAC-SHA256` do documento normalizado, numa coluna irmã. A
unicidade passa para ela, e a busca por igualdade também. Dois CPF iguais dão o mesmo HMAC;
quem só tem o banco não consegue voltar do HMAC para o CPF sem a chave.

O que o índice cego **vaza, e é aceito**: dá para saber que duas linhas têm o mesmo
documento, e dá para confirmar um palpite (quem suspeita de um CPF específico pode calcular o
HMAC — se tiver a chave). Sem a chave, nem isso.

`agro_pilot.cpf` e `financeiro_despesa.fornecedor_cpf_cnpj` **não** ganham índice: ninguém
consulta nem exige unicidade neles. Criar índice para busca que não existe é abstração para
caso hipotético.

**5. Mascarado por padrão. Inteiro exige permissão, e fica na trilha.**

Quem tem `<modulo>.<entidade>.read` passa a ver `***.456.789-**`. O documento inteiro exige a
permissão nova `<modulo>.<entidade>.documento`, e **cada leitura dela vira linha na trilha de
auditoria**.

A máscara preserva os quatro dígitos do meio e some com o resto. Mostrar o começo seria pior:
os três primeiros dígitos, com a cidade, estreitam muito o palpite.

### Por que isto é exceção à ADR 0029

A ADR 0029 decidiu que **leitura não entra na trilha** — volume enorme, valor defensivo quase
nulo. Esta é a exceção, e tem motivo próprio: quando o vazamento é de dado pessoal, a
pergunta da autoridade não é "quem alterou", é **"quem teve acesso"**. Para essa pergunta, a
leitura é o fato. E o volume aqui é pequeno justamente porque a permissão é separada: ver o
documento inteiro é ato incomum, não navegação.

**6. Sem chave, a gravação falha; a leitura de quem não tem documento continua.**

Diferente do Asaas (ADR 0030), isto **não** pode ter modo desligado. Instalação sem chave que
aceitasse gravar guardaria CPF em texto puro achando que está protegido — o pior resultado
possível. Então gravar documento sem chave estoura, alto, na hora.

Ler linha que não tem documento continua funcionando sem chave: quem não guarda CPF não
precisa de chave para operar.

## Consequências

- **Entra dependência nova:** `cryptography`. É a biblioteca padrão de Python para isso.
  Nenhuma alternativa na biblioteca padrão cifra — `hashlib` e `hmac` resumem, não cifram.
- **A busca por documento deixa de aceitar pedaço, e isto não era previsto.** A primeira
  versão deste ADR afirmava que nenhuma consulta por prefixo existia. Existia: o
  `clientes.procurar` comparava `cpf_cnpj LIKE '12345%'`, e um teste cobrava isso. Com o
  documento cifrado é impossível — o índice cego é um HMAC, e HMAC de pedaço não tem relação
  nenhuma com HMAC do todo.

  O que passou a valer: **documento casa inteiro ou não casa**. O caso real do balcão
  continua funcionando, porque quem lê o documento no cartão digita os onze ou catorze
  dígitos, com ponto e traço ou sem. Digitar metade acha só por nome e apelido. Foi o preço
  aceito, e ele é pequeno perto de deixar CPF aberto — mas é um preço, e está escrito aqui
  para não ser descoberto por quem vier depois.
- **O dump de backup fica ilegível sem a chave.** É o objetivo, e muda o procedimento de
  restauração: restaurar o banco não basta mais.
- **A prova semanal de restauração continua valendo**, porque ela confere tabela e contagem
  de linha, não conteúdo de campo.
- **Quem opera ganha uma obrigação nova:** guardar a chave fora do servidor.
- **O campo cresce no banco.** Texto cifrado com nonce e selo de autenticidade não cabe em
  `String(14)`: a coluna vira texto. Isso é espaço em disco, não lentidão — não há busca por
  conteúdo nela.

## Alternativas consideradas

**Cifra determinística** (o mesmo CPF sempre produz o mesmo texto cifrado). Manteria
unicidade e busca sem coluna extra. Recusada porque vaza igualdade **e** permite ataque por
dicionário: o conjunto de CPF válidos é finito e pequeno o bastante para alguém com o banco
pré-calcular todos. O índice cego vaza igualdade sem permitir isso, porque o HMAC depende de
uma chave.

**Guardar só o resumo (hash) do documento, sem o valor.** Mais seguro, e inviável: o CPF
precisa ser lido de volta para sair em nota fiscal e em receituário.

**`pgcrypto`.** Ver decisão 2.

**Adiar até existir cliente.** É o que o projeto vinha fazendo, e o motivo de não continuar
está no contexto: hoje a mudança é estrutural; depois, é migração de dado pessoal vivo.

## Questões em aberto

1. **Rotação de chave.** O rótulo `v1:` deixa a porta aberta, e a máquina não existe. Quando
   existir, vai precisar de decisão própria: reescrever tudo de uma vez ou cifrar de novo ao
   tocar na linha.
2. **Se as outras três colunas devem ser cifradas um dia.** A decisão 1 diz não para hoje, e
   o motivo é fiscal. Se um módulo fiscal próprio aparecer, vale reler.
3. **Quem recebe a permissão nova por padrão.** O reconciliador concede ao administrador da
   empresa; se o dono quiser que nem ele veja, isso é configuração dele, não decisão daqui.

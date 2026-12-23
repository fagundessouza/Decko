# ADR 0029 — A trilha de auditoria sai do núcleo

Data: 23/12/2026
Situação: aceita

## Contexto

A trilha de auditoria existe desde a primeira migração e foi bem cuidada: `core/audit.py`
decide com clareza o que **nunca** entra (o e-mail digitado numa tentativa de entrada,
senha, token, hash) e por quê, e separa o caminho do sucesso — que entra na mesma
transação do efeito — do caminho da falha, que precisa de transação própria para
sobreviver ao desfazimento da requisição.

O que a auditoria de 23/12/2026 mostrou é que ela nunca saiu de casa:

| Onde | Pontos que escrevem na trilha |
|---|---|
| `core` | 8 |
| os outros nove módulos | **0** |

Hoje a trilha responde quem entrou, quem tentou entrar, quem contratou módulo e quem mexeu
em usuário. Não responde **quem alterou um receituário** — documento que a legislação
exige, assinado por engenheiro agrônomo inscrito no CREA, e que numa fiscalização do MAPA é
exatamente o papel que vai ser pedido.

Isso contraria a regra 2 do `CLAUDE.md`, que não é ambígua: *"criptografia, RBAC e trilha
de auditoria entram junto com a funcionalidade, não depois"*. O RBAC entrou — toda rota de
escrita do agro exige permissão nomeada. A trilha não.

## Decisão

**A trilha deixa de ser um recurso do `core` e passa a ser um serviço que os módulos
chamam**, começando pelo domínio regulado.

### 1. O que é registrado

Operação que **muda um registro cuja integridade alguém pode um dia precisar defender**
diante de uma autoridade ou de um contratante.

Isso exclui, de propósito:

- **Leitura.** Volume enorme e valor defensivo quase nulo. Quem precisa saber quem *viu* um
  dado tem outro problema, e ele pede outra ferramenta.
- **Toda escrita indistintamente.** Registrar cada campo de cada entidade produz histórico
  de alterações, que é uma coisa útil e **diferente** de trilha de auditoria. Trilha que
  regista tudo é trilha que ninguém lê, e trilha que ninguém lê não defende ninguém.

### 2. Onde a chamada mora: no router, não no serviço

O `principal` (quem é, de qual empresa) e o endereço de origem existem na borda HTTP. O
serviço de domínio não os conhece — e não deve.

Levar um "ator" como parâmetro para dentro de cada função de serviço espalharia
autenticação pela camada de domínio inteira, para benefício de uma linha. O router já é o
lugar onde a permissão é cobrada; é coerente que seja onde o registro acontece.

**Consequência aceita:** quem chamar o serviço por fora da borda HTTP — linha de comando,
tarefa agendada — não deixa rastro automático. Onde isso importar, a chamada registra
explicitamente, como o `core/cli.py` já faz em `tenant.bootstrap`.

### 3. A trilha entra na mesma transação do efeito

`registrar()`, e não `registrar_a_parte()`. Se a operação for desfeita, o registro dela
também é — senão a trilha afirmaria um fato que não aconteceu, que é pior do que silêncio.

`registrar_a_parte()` continua reservado ao caminho da falha, em que a requisição levanta e
levaria a linha junto.

### 4. O nome da ação leva o módulo na frente

`agro.prescription.create`, `agro.plan.sign`. Fora do núcleo, saber de qual módulo veio a
ação é parte da informação, e o filtro por prefixo que a tela já usa passa a dar "tudo do
agro" de graça.

**As ações que o `core` já grava não são renomeadas.** A trilha é histórico de uma coisa só
acrescentada; reescrever o vocabulário faria as linhas antigas passarem a dizer outra coisa.
`auth.login` continua `auth.login`, e é isso que ele sempre quis dizer.

### 5. O que vai no campo `data`

O que identifica a mudança, e nada que seja cópia do registro.

Para um receituário: o número e o que mudou de estado. Não o conteúdo, não o nome do
produtor, não o documento. A regra que `core/audit.py` já aplica à autenticação vale igual
aqui — a trilha registra **o que aconteceu**, não uma segunda cópia do dado pessoal que o
sistema já guarda em outro lugar, com outra proteção.

### 6. O agro primeiro

É o módulo regulado, é o que está em uso real e é onde a ausência custa mais. Os outros
seguem o mesmo desenho quando chegar a vez deles, e esta ADR passa a ser o molde.

## Consequências

**A favor:**

- O documento que a lei exige passa a ter rastro de quem o criou, alterou e assinou.
- O desenho vira molde: o próximo módulo copia, não redecide.
- A regra 2 do `CLAUDE.md` deixa de ser aspiração em nove décimos do sistema.

**Contra, e aceito:**

- Cada rota de escrita do domínio regulado ganha uma chamada a mais. É ruído no router, e o
  preço de não ter o ruído é não ter a resposta no dia em que ela for pedida.
- Operação feita fora da borda HTTP não deixa rastro sozinha, conforme a decisão 3.
- A tabela cresce. A limpeza periódica (`decko-limpeza`) já existe e passa a ter mais o que
  considerar — mas trilha de domínio regulado tem prazo de guarda legal, e apagá-la pela
  idade é decisão que precisa da sua própria ADR, não de um ajuste de script.

## Alternativas descartadas

**Gatilho no banco, ou evento do SQLAlchemy em toda escrita.** Pegaria tudo sem tocar em
router nenhum, e é por isso que foi descartado: produz histórico de alteração, não trilha, e
cai exatamente no que a decisão 1 recusa. Além disso registraria a mudança sem saber **quem**
a fez, porque o ator não existe na camada do banco.

**Tabela de auditoria própria em cada módulo.** Violaria a ADR 0007 em espírito — cada
módulo guardando seu pedaço de uma coisa que só tem valor junta — e a tela de auditoria
teria de unir dez fontes para responder "o que aconteceu nesta empresa ontem".

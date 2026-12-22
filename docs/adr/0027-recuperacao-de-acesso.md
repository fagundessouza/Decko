# ADR 0027 — Recuperação de acesso

Data: 22/12/2026
Situação: aceita

## Contexto

Até hoje, perder a senha no Decko era definitivo.

O dono cria alguém com uma senha inicial (`POST /core/users`) e a pessoa é obrigada a
trocá-la na primeira entrada. A partir daí só ela consegue mexer na própria senha, por
`POST /core/auth/senha`, que exige a senha atual. `PATCH /core/users/{id}` só renomeia.

Então:

- **Operador esquece a senha.** O dono não tem como redefinir. A única saída era criar
  uma segunda conta — o que quebra a trilha de auditoria, porque o histórico da pessoa
  fica partido em duas identidades.
- **O dono esquece a senha.** Não há saída nenhuma. Nem rota, nem comando.

Isso não é um detalhe de conforto. É o defeito que aparece na primeira semana de uso
real, numa loja, no sábado, com fila no caixa — e para vender a terceiros ele precisa
estar resolvido antes, não depois.

Não existe envio de e-mail no sistema. Nenhum SMTP, nenhum provedor, nenhum registro de
DNS para isso. Acrescentar um é uma decisão com custo, dependência externa e configuração
de domínio; e, pelo ADR 0022, o produto precisa continuar funcionando com a internet caindo.

## Decisão

### 1. O dono redefine a senha de quem é da equipe, pela API

`POST /core/users/{id}/senha`, com a senha nova no corpo. Mesma conferência de senha
vazada que vale no cadastro. Sem e-mail, sem link, sem espera: o dono está na loja, a
pessoa está do lado, e o canal seguro é a sala.

### 2. Quem redefine nunca escolhe a senha definitiva

A redefinição liga `must_change_password`. A senha que o dono digitou serve para entrar
uma vez; a pessoa troca na entrada seguinte. Sem isso, o dono passaria a conhecer a senha
de quem opera o caixa — e a trilha deixaria de poder dizer quem fez o quê.

### 3. Redefinir encerra as sessões vivas daquela pessoa

Todos os *refresh tokens* dela são revogados. Redefinição que deixa sessão aberta é falsa
sensação de segurança: se a senha foi redefinida porque alguém tomou a conta, quem tomou
continuaria dentro.

### 4. A redefinição é uma permissão própria, `core.user.senha`

Separada de `core.user.update`. Renomear alguém e poder entrar na conta dessa pessoa não
são o mesmo poder, e num sistema com RBAC e trilha isso precisa ser dizível. A migração
concede a permissão nova a todo papel que já tinha `core.user.update`, para que ninguém
perca o que já podia fazer.

### 5. O dono trancado para fora sai pelo servidor

`decko-admin senha --email <e-mail> --empresa <slug>`, no servidor, pedindo a senha nova
pelo terminal. Quem opera a máquina já pode tudo no banco; o comando não concede poder
novo — dá um caminho auditado para um poder que já existia, e registra na trilha.

Enquanto o Decko é hospedado por quem o escreve, este é o caminho real para o cliente que
se trancou para fora.

### 6. Não existe "esqueci minha senha" de autoatendimento

E não vai existir enquanto não houver e-mail.

Autoatendimento precisa de um canal **fora** do sistema para provar que quem pede é quem
diz ser. Sem e-mail, as alternativas são todas piores: pergunta secreta é senha fraca com
outro nome, e qualquer coisa respondida dentro do próprio sistema é respondível por quem
já está na frente da máquina. Oferecer um botão "esqueci minha senha" que não prova nada
é pior do que não ter botão, porque parece segurança.

## Consequências

- Operador esquecido volta a trabalhar em segundos, sem perder o histórico.
- Dono trancado para fora depende de quem hospeda. É um custo operacional honesto e
  conhecido, não uma surpresa — e é o que faz o item seguinte valer a pena.
- Quando entrar e-mail (SPF e DKIM em `decko.app.br`, provedor contratado), o item 6 muda
  e o link de recuperação passa a usar a mesma máquina de revogação de sessão decidida
  aqui. Fica no `docs/ROADMAP.md`.

## Alternativas descartadas

**Link de recuperação por e-mail agora.** É a resposta certa para o dono trancado, e é
para onde o projeto vai. Mas exige provedor contratado, DNS de envio e entregabilidade —
e não resolve o caso mais comum, o operador no balcão, melhor do que o dono redefinir ali
mesmo. Entra depois, sobre a base decidida aqui, não no lugar dela.

**Deixar o dono escolher a senha final, sem troca obrigatória.** Mais simples e pior:
transforma o dono em alguém que sabe a senha dos operadores, e a trilha de auditoria passa
a ser uma suposição.

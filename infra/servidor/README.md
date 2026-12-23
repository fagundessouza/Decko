# O servidor de produção

Desde 22/12/2026 a produção do Decko roda numa VM da Oracle Cloud, em São Paulo. Antes
rodava numa TV box na casa do dono do projeto — o que serviu para provar que a instalação
inteira cabe num comando, e não serve para atender cliente pagante: queda de energia ou de
internet da casa vira queda do cliente.

## Onde cada coisa mora

| Endereço | O que é | Onde |
|---|---|---|
| `decko.app.br` | A tela que o cliente abre | Vercel, ramo `main` |
| `api.decko.app.br` | A API e o banco | **Esta VM** |
| `web.decko.app.br` | A página de prospecção | Vercel, pasta `apps/site`, publicada em 22/12/2026 a partir de `main` |

O navegador baixa a tela da Vercel; a tela conversa com a API. Por isso `VITE_API_URL`
aponta para `api.decko.app.br`, e por isso mover a API foi **um registro de DNS**: a tela
não mudou de lugar nem precisou ser remontada.

## A máquina não é só do Decko

Isto manda em quase toda decisão deste diretório. Na mesma VM rodam o **MU Medusa**
(`mu-ponte`, `mu-registro`, um PostgreSQL em contêiner) e o **SniperDB** (uma dúzia de
contêineres: API, PostgreSQL, Redis, Qdrant, n8n, Grafana, Prometheus, Jaeger, Garage).

Daí três regras que o `instalar.sh` segue:

1. **O banco do Decko não disputa a 5432.** Ela já é de um vizinho. O cluster do Decko se
   chama `decko` e sobe na 5433, e a porta fica em `/etc/decko/servidor.conf` para os
   scripts de backup acharem sem adivinhar.
2. **O dimensionamento é modesto de propósito** — um oitavo da RAM para `shared_buffers`,
   com teto. Banco que toma o que vê derruba o vizinho.
3. **O vigia faz `reload` no nginx, nunca `restart`.** Derrubar o nginx por um problema do
   Decko tiraria Medusa e Sniper do ar junto.

## Instalar ou atualizar

```bash
sudo ./instalar.sh --nginx api.decko.app.br --email <seu-email> --origem-web https://decko.app.br
```

É idempotente: rodar de novo atualiza o código, aplica migrações pendentes e não encosta
em banco existente. Sem `--nginx`, instala só a API em `127.0.0.1:8000`.

| Opção | Para quê | Padrão |
|---|---|---|
| `--ramo` | Qual ramo do Git subir | `main` |
| `--porta-pg` | Porta do cluster | `5433` |
| `--cluster` | Nome do cluster | `decko` |
| `--nginx` | Publica neste nome e emite o certificado | — |
| `--email` | Para o aviso de vencimento do Let's Encrypt | — |
| `--origem-web` | O que entra no CORS | `https://decko.app.br` |

## Três coisas que custaram tempo, para não custarem de novo

**O certificado sai por webroot, não pelo plugin do nginx.** Não é preferência: os
certificados que já existiam nesta máquina foram emitidos assim, em `/var/www/acme`, e a
renovação automática deles depende disso. Dois mecanismos de renovação no mesmo servidor é
convite para o que quebra calado.

**`http2 on;` só existe do nginx 1.25.1 em diante**, e o Ubuntu 24.04 traz o 1.24. A
diretiva solta não falha sozinha: ela derruba a configuração inteira, e levaria os vizinhos
junto no reload seguinte. O script detecta a versão.

**O pacote do PostgreSQL cria um cluster na 5432 ao instalar.** Numa máquina compartilhada
isso falha, porque a porta é de outro serviço. O `create_main_cluster = false` entra
**antes** do `apt`.

## Conferindo que está no ar

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://api.decko.app.br/health
```

Para ver se é esta máquina e não a antiga, conte as rotas — a caixa parou em 88:

```bash
curl -s https://api.decko.app.br/openapi.json | python3 -c "import sys,json;print(len(json.load(sys.stdin)['paths']),'rotas')"
```

## A cópia de segurança

Configurada em 22/12/2026. Todo dia às 03:34 UTC o `decko-backup.timer` dispara: gera o
dump, confere que ele abre, cifra com AES256 e manda para o **Object Storage da própria
Oracle**, no bucket `decko-backups`, com versionamento ligado.

```bash
sudo ./configurar-backup-remoto.sh --bucket decko-backups --namespace <namespace>
```

**Não existe segredo de nuvem nesta máquina.** A autenticação é por *instance principal*:
um grupo dinâmico (`decko-servidor`) casa com o OCID desta instância, e uma política
permite a ele exatamente duas coisas — gravar objetos e ler o bucket `decko-backups`. Nada
além. A máquina não consegue nem listar que outros buckets existem.

O que isso compra: não há chave para vazar com o disco, não há token para expirar, e não há
nada para rodar quando o IP mudar.

**A senha que cifra a cópia é outra conversa, e ela precisa estar fora daqui.** Fica em
`/etc/decko/backup.pass`, modo 600. Sem ela nenhuma cópia volta a abrir — nem por você, nem
por ninguém. Ela não acompanha o backup de propósito: backup que carrega a própria chave não
protege de quem leva o backup.

### O que protege, e o que não protege

| Risco | Coberto? |
|---|---|
| Disco da instância morre, instância é apagada | **Sim** |
| Alguém apaga ou sobrescreve o backup | **Sim** — o bucket tem versionamento |
| Alguém leva o disco da máquina | **Sim** — o que subiu está cifrado, e a chave não está no backup |
| **A conta da Oracle é perdida ou suspensa** | **Não.** Bucket e máquina estão na mesma conta |

O último é real no nível gratuito. Cobri-lo exige um segundo destino em outro provedor — o
`infra/tvbox/configurar-backup-remoto.sh` faz isso com Google Drive, e precisa do OAuth na
conta de quem administra.

## Destrancar quem perdeu a senha

Pela tela, o dono da empresa redefine a senha de quem é da equipe — é o caso comum, e não
precisa do servidor. Mas quando quem esqueceu é o **próprio dono**, não há ninguém de
dentro para fazer isso, e a empresa inteira fica sem entrada. Daí este comando:

```bash
sudo bash -c 'set -a; . /etc/decko/decko.env; set +a; cd /opt/decko/app \
  && sudo -E -u decko env HOME=/opt/decko \
       .venv/bin/decko-admin senha --tenant-slug <empresa> --email <e-mail>'
```

Duas coisas nessa linha não são enfeite, e as duas custaram erro antes de ficarem aqui.

A volta pelo `sudo` duas vezes: `/etc/decko/decko.env` é 600 do root — quem o lê é o
systemd —, então o arquivo é lido como root e só depois o comando desce para o usuário
`decko`, que é quem o serviço usa.

E o `HOME=/opt/decko`: sem ele, o `sudo -E` preserva o `HOME` do root, e o driver do
PostgreSQL vai procurar certificado de cliente em `/root/.postgresql/` — para onde o
usuário `decko` não enxerga. O comando morre em `PermissionError` antes de tocar no banco,
e o erro não diz nada sobre `HOME`.

Para ver as empresas, troque `senha ...` por `status`.

Ele pergunta a senha nova no terminal — nunca por argumento, que ficaria no histórico do
shell e na lista de processos. A pessoa troca essa senha ao entrar, as sessões abertas
dela caem, e a linha fica na trilha de auditoria da empresa.

Não concede poder novo: quem opera esta máquina já alcança o banco. O que ele dá é um
caminho auditado para um poder que já existia. Motivos em
`docs/adr/0027-recuperacao-de-acesso.md`.

## A limpeza do rastro de IP

Todo dia às 04:30 o `decko-limpeza.timer` dispara `decko-admin limpeza`, que apaga o
endereço de IP dos pedidos de contato com mais de sessenta dias e mantém o resto do pedido
intacto.

Existe porque a política de privacidade em `web.decko.app.br/privacidade` promete isso, e
promessa publicada precisa de alguém que a cumpra. A função estava escrita e testada desde
18/11/2026 e **nada a chamava** — o IP ficava guardado para sempre.

Roda depois do backup das 03:30 de propósito: se a limpeza errar, o dado do dia anterior
ainda existe cifrado no Object Storage.

```bash
systemctl list-timers decko-limpeza.timer
journalctl -u decko-limpeza.service -n 20
```

## O aviso de pedido de contato novo

De cinco em cinco minutos o `decko-aviso.timer` dispara `decko-admin aviso-de-lead`, que
procura pedido de contato ainda não avisado, manda uma notificação e marca o que avisou.
Na maioria das vezes ele roda e não faz nada — é o esperado, e é barato.

Existe porque o lead caía no banco e **ninguém ficava sabendo**. A página promete "a gente
entra em contato pelo WhatsApp ou e-mail que você deixou", e isso dependia de alguém
lembrar de abrir a tela de pedidos. Responder em minutos é a única vantagem que um
fornecedor pequeno tem garantida sobre um grande; perder isso por esquecimento é caro.

**O aviso não leva nome, e-mail, telefone nem mensagem.** Vai contagem, ramo e origem, e
nada mais. O motivo não é capricho: a política publicada em
`web.decko.app.br/privacidade` promete, com estas palavras, que *"o que você escreve no
formulário não sai daqui"* — e a notificação sai da máquina para serviço de terceiro.
Quem quer o nome abre o painel, que pede login. Há um teste que falha se alguém passar a
mandar dado pessoal junto (`test_o_aviso_nao_leva_dado_de_quem_pediu`).

### Configurar o destino

O destino vem de variável de ambiente, em `/etc/decko/decko.env`, como todo o resto:

```
DECKO_AVISO_WEBHOOK_URL=https://ntfy.sh/<um-topico-que-so-voce-sabe>
```

É um POST de texto puro. Com a variável **vazia ou ausente** o comando diz que não há
destino e sai com zero, para que um servidor sem ela não acumule falha de timer.

O tópico do ntfy é segredo: quem souber dele lê os avisos. Escolha algo longo e
aleatório, e instale o aplicativo do ntfy no celular inscrito nesse tópico.

```bash
systemctl list-timers decko-aviso.timer
journalctl -u decko-aviso.service -n 20
sudo -u decko DECKO_AVISO_WEBHOOK_URL=... \
    uv run --frozen --no-dev decko-admin aviso-de-lead   # rodar à mão
```

### O que a entrega garante, e o que não garante

- **Pelo menos uma vez, e não exatamente uma vez.** Se o envio der certo e o commit falhar
  logo depois — queda de conexão com o banco entre uma coisa e outra —, a notificação já
  saiu e os pedidos continuam por avisar, então o ciclo seguinte avisa de novo. **Aviso
  repetido ocasional é esperado**, e é o lado certo para errar: dois avisos incomodam,
  nenhum aviso perde o cliente.
- **Envio que falha não marca nada.** A unidade falha de propósito, e o ciclo seguinte
  tenta os mesmos pedidos.
- **Duas execuções ao mesmo tempo não duplicam.** O `SELECT` toma `FOR UPDATE SKIP
  LOCKED`: quem chega primeiro tranca as linhas, quem chega depois não as enxerga e sai sem
  fazer nada. Vale para timer atrasado somado a execução manual.
- **O tempo de espera do envio é finito**: 15 segundos, cobrindo conexão e leitura. Um
  serviço de notificação pendurado faz a unidade falhar, não travar.

## O que ainda falta aqui

- **Limpar as regras de SSH antigas** na lista de segurança da Oracle. Há `/32` de IPs
  domésticos antigos; são dinâmicos, e hoje pertencem a outra pessoa.
- **Um segundo destino de backup**, fora da Oracle. Ver a tabela acima.

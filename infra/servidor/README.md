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
| `web.decko.app.br` | A página de prospecção | Vercel, pasta `apps/site` (ainda não publicada) |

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

## O que ainda falta aqui

- **Confirmar o backup remoto.** O `configurar-backup-remoto.sh` existe e cifra antes de
  sair, mas nesta VM ele ainda não foi configurado: a cópia está só no disco da própria
  máquina. Perder a instância leva dado e cópia juntos.
- **Limpar as regras de SSH antigas** na lista de segurança da Oracle. Há `/32` de IPs
  domésticos antigos; são dinâmicos, e hoje pertencem a outra pessoa.

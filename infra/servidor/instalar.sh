#!/usr/bin/env bash
# Instala o Decko num servidor de verdade — VM na nuvem, com IP publico e nginx.
#
# O parente deste script e o infra/tvbox/instalar.sh, que nasceu para um TV box de
# 1,7 GB atras de um tunel Cloudflare. Aqui o cenario e outro: a maquina tem IP
# publico, memoria sobrando e ja roda outras coisas. Tres diferencas mandam no desenho:
#
#   1. **A maquina nao e so do Decko.** Porta do PostgreSQL e nome do cluster sao
#      parametros, porque 5432 pode estar ocupada por um vizinho. O padrao aqui e 5433.
#   2. **Quem publica e o nginx**, nao um tunel. O certificado sai do certbot, e a API
#      continua escutando so em 127.0.0.1.
#   3. **O dimensionamento sai da memoria da maquina**, em vez de numeros fixos de um
#      aparelho especifico.
#
# Rode como root, na maquina de destino:
#
#     sudo ./instalar.sh --nginx api.decko.app.br --origem-web https://decko.app.br
#
# E idempotente: rodar de novo nao duplica nada e nao apaga banco existente.
set -euo pipefail

APP=/opt/decko
REPO=https://github.com/fagundessouza/Decko.git
RAMO=main
PGVER=18
PGCLUSTER=decko          # nome proprio: nao encosta num cluster "main" de outro servico
PGPORT=5433              # 5432 costuma estar ocupada numa maquina compartilhada
NGINX_HOST=""
EMAIL_CERT=""
ORIGEM_WEB="${DECKO_ORIGEM_WEB:-https://decko.app.br}"

while [ $# -gt 0 ]; do
    case "$1" in
        --ramo) RAMO="$2"; shift 2 ;;
        --porta-pg) PGPORT="$2"; shift 2 ;;
        --cluster) PGCLUSTER="$2"; shift 2 ;;
        --nginx) NGINX_HOST="$2"; shift 2 ;;
        --email) EMAIL_CERT="$2"; shift 2 ;;
        --origem-web) ORIGEM_WEB="$2"; shift 2 ;;
        *) echo "argumento desconhecido: $1" >&2; exit 2 ;;
    esac
done

[ "$(id -u)" -eq 0 ] || { echo "precisa ser root" >&2; exit 1; }

passo() { printf '\n=== %s\n' "$1"; }

# ---------------------------------------------------------------- 1. PostgreSQL

passo "PostgreSQL $PGVER, cluster $PGCLUSTER na porta $PGPORT"
# Do repositorio da PGDG, e nao da distribuicao: rodar producao numa major diferente
# do desenvolvimento e da esteira e diferenca que so aparece em producao. A PGDG
# publica arm64 para Debian e para Ubuntu.
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -qq ca-certificates gnupg curl git >/dev/null
install -d /usr/share/postgresql-common/pgdg
curl -fsSL -o /usr/share/postgresql-common/pgdg/apt.postgresql.org.asc \
    https://www.postgresql.org/media/keys/ACCC4CF8.asc
. /etc/os-release
echo "deb [signed-by=/usr/share/postgresql-common/pgdg/apt.postgresql.org.asc] https://apt.postgresql.org/pub/repos/apt ${VERSION_CODENAME}-pgdg main" \
    > /etc/apt/sources.list.d/pgdg.list
apt-get update -qq

# Impedir o cluster automatico ANTES de instalar.
#
# O pacote do PostgreSQL cria um cluster "main" na 5432 e tenta subir. Numa maquina
# compartilhada essa porta pode ser de outro servico — nesta, e de um banco em conteiner
# — e a instalacao falharia ao nao conseguir escutar. Pior: se a porta estivesse livre,
# ficaria um cluster vazio gastando memoria sem ninguem usar.
#
# Entao o cluster do Decko e criado a mao, logo abaixo, com nome e porta proprios.
install -d /etc/postgresql-common
if grep -q '^create_main_cluster' /etc/postgresql-common/createcluster.conf 2>/dev/null; then
    sed -i 's/^create_main_cluster.*/create_main_cluster = false/' /etc/postgresql-common/createcluster.conf
else
    echo 'create_main_cluster = false' >> /etc/postgresql-common/createcluster.conf
fi

apt-get install -y -qq "postgresql-$PGVER" "postgresql-client-$PGVER" >/dev/null

# Se um cluster "main" ja existir de uma instalacao anterior e estiver vazio, ele sai:
# cluster vazio de pe e memoria gasta a toa. Com banco dentro, nao se encosta.
if pg_lsclusters -h 2>/dev/null | awk '{print $2}' | grep -qx main; then
    if [ ! -d "/var/lib/postgresql/$PGVER/main/base" ]; then
        pg_dropcluster "$PGVER" main --stop >/dev/null 2>&1 || true
    fi
fi

if ! pg_lsclusters -h 2>/dev/null | awk '{print $2}' | grep -qx "$PGCLUSTER"; then
    locale=$(locale -a 2>/dev/null | grep -iE '^pt_BR.utf-?8$' | head -1 || true)
    [ -z "$locale" ] && locale=C.UTF-8
    pg_createcluster --locale "$locale" -p "$PGPORT" "$PGVER" "$PGCLUSTER" >/dev/null
fi

CONFDIR="/etc/postgresql/$PGVER/$PGCLUSTER"
mkdir -p "$CONFDIR/conf.d"
grep -q "include_dir = 'conf.d'" "$CONFDIR/postgresql.conf" || \
    echo "include_dir = 'conf.d'" >> "$CONFDIR/postgresql.conf"

# Dimensionamento pela memoria da maquina, e deliberadamente modesto: aqui o Decko
# divide a maquina com outros servicos, e um banco que toma o que ve derruba o vizinho.
# Um quarto da RAM para shared_buffers e a regra comum; usamos um oitavo, com teto.
ram_mb=$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)
shared_mb=$(( ram_mb / 8 )); [ "$shared_mb" -gt 1024 ] && shared_mb=1024
[ "$shared_mb" -lt 128 ] && shared_mb=128
cache_mb=$(( ram_mb / 4 )); [ "$cache_mb" -lt 512 ] && cache_mb=512
echo "  RAM da maquina: ${ram_mb}MB  shared_buffers: ${shared_mb}MB"

cat > "$CONFDIR/conf.d/10-decko.conf" <<CONF
shared_buffers = ${shared_mb}MB
effective_cache_size = ${cache_mb}MB
work_mem = 8MB
maintenance_work_mem = 128MB
max_connections = 50

wal_compression = on
checkpoint_timeout = 15min
max_wal_size = 2GB
min_wal_size = 256MB

# Disco de nuvem e SSD: o padrao 4.0 faria o planejador evitar indice.
random_page_cost = 1.1
effective_io_concurrency = 200

# synchronous_commit fica LIGADO: o banco guarda dado fiscal de terceiro, e trocar
# durabilidade por velocidade aqui nao se faz.
CONF
systemctl restart "postgresql@$PGVER-$PGCLUSTER"
systemctl enable postgresql.service >/dev/null 2>&1

# Onde o cluster do Decko esta, para os scripts de backup e de restauracao acharem
# sem adivinhar. Sem isto eles usariam a 5432, que nesta maquina e de outro servico.
mkdir -p /etc/decko
cat > /etc/decko/servidor.conf <<CONF
PGVER=$PGVER
PGCLUSTER=$PGCLUSTER
PGPORT=$PGPORT
CONF

# ---------------------------------------------------------------- 2. papeis e segredos

passo "papeis do banco e arquivo de ambiente"
# Dois papeis, como manda docs/adr/0001: decko_owner e dono do schema e so as migracoes
# o usam; decko_app nao e dono e nao tem BYPASSRLS, e e isso que faz as politicas de
# Row Level Security valerem para a aplicacao.
if ! su postgres -c "psql -p $PGPORT -tAc \"SELECT 1 FROM pg_roles WHERE rolname='decko_app'\"" | grep -q 1; then
    s_owner=$(openssl rand -base64 24 | tr -d '/+=' | head -c 28)
    s_app=$(openssl rand -base64 24 | tr -d '/+=' | head -c 28)
    su postgres -c "psql -p $PGPORT -v ON_ERROR_STOP=1 -q" <<SQL
CREATE ROLE decko_owner LOGIN PASSWORD '$s_owner';
CREATE ROLE decko_app LOGIN PASSWORD '$s_app';
CREATE DATABASE decko OWNER decko_owner;
SQL
    su postgres -c "psql -p $PGPORT -d decko -v ON_ERROR_STOP=1 -q" <<'SQL'
GRANT USAGE ON SCHEMA public TO decko_app;
ALTER DEFAULT PRIVILEGES FOR ROLE decko_owner IN SCHEMA public
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO decko_app;
ALTER DEFAULT PRIVILEGES FOR ROLE decko_owner IN SCHEMA public
  GRANT USAGE, SELECT ON SEQUENCES TO decko_app;
SQL

    # Segredo so em variavel de ambiente, nunca em codigo — regra 3 do CLAUDE.md.
    umask 077
    cat > /etc/decko/decko.env <<ENV
DECKO_ENV=production
DECKO_DATABASE_URL=postgresql+asyncpg://decko_app:$s_app@127.0.0.1:$PGPORT/decko
DECKO_MIGRATION_DATABASE_URL=postgresql+psycopg://decko_owner:$s_owner@127.0.0.1:$PGPORT/decko
DECKO_SECRET_KEY=$(openssl rand -base64 48 | tr -d '\n')
DECKO_ENCRYPTION_KEY=$(openssl rand -base64 32 | tr -d '\n')
DECKO_CORS_ORIGINS=$ORIGEM_WEB
DECKO_BREACH_CHECK_ENABLED=true
DECKO_DB_POOL_SIZE=10
DECKO_DB_MAX_OVERFLOW=10
ENV
    chmod 600 /etc/decko/decko.env
else
    # Instalacao repetida: a origem da tela pode ter mudado, e o resto fica como esta.
    if grep -q '^DECKO_CORS_ORIGINS=' /etc/decko/decko.env; then
        sed -i "s|^DECKO_CORS_ORIGINS=.*|DECKO_CORS_ORIGINS=$ORIGEM_WEB|" /etc/decko/decko.env
    fi
    # Servidor instalado antes da ADR 0031 nao tem a chave da cifra do documento, e sem
    # ela a migracao para de proposito. Gerada uma unica vez: trocar depois tornaria
    # ilegivel todo documento ja gravado — nao existe o que reciclar aqui.
    if ! grep -q '^DECKO_ENCRYPTION_KEY=' /etc/decko/decko.env; then
        printf 'DECKO_ENCRYPTION_KEY=%s\n' "$(openssl rand -base64 32 | tr -d '\n')" \
            >> /etc/decko/decko.env
    fi
fi

# ---------------------------------------------------------------- 3. aplicacao

passo "aplicacao, ramo $RAMO"
id decko >/dev/null 2>&1 || useradd --system --home-dir "$APP" --shell /usr/sbin/nologin decko
mkdir -p "$APP/app" "$APP/.cache" "$APP/.local/share/uv"
chown -R decko:decko "$APP"

command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | UV_INSTALL_DIR=/usr/local/bin sh >/dev/null

if [ -d "$APP/app/.git" ]; then
    su -s /bin/bash decko -c "cd $APP/app && git fetch -q origin && git checkout -q $RAMO && git reset -q --hard origin/$RAMO"
else
    su -s /bin/bash decko -c "git clone -q --branch $RAMO $REPO $APP/app"
fi

# O projeto exige Python 3.13; o uv baixa a versao certa, inclusive em arm64.
su -s /bin/bash decko -c "cd $APP/app && HOME=$APP uv sync --frozen --no-dev"

passo "migracoes"
set -a; . /etc/decko/decko.env; set +a
su -s /bin/bash decko -c "cd $APP/app && HOME=$APP \
    DECKO_MIGRATION_DATABASE_URL='$DECKO_MIGRATION_DATABASE_URL' \
    DECKO_DATABASE_URL='$DECKO_DATABASE_URL' \
    DECKO_SECRET_KEY='$DECKO_SECRET_KEY' \
    DECKO_ENCRYPTION_KEY='$DECKO_ENCRYPTION_KEY' \
    uv run --frozen --no-dev alembic -c apps/api/alembic.ini upgrade heads"

# ---------------------------------------------------------------- 4. servicos

passo "servicos"
aqui="$(cd "$(dirname "$0")" && pwd)"

# A unidade aponta para o cluster escolhido: sem isto o systemd esperaria por um
# "postgresql@18-main" que nesta maquina nem existe.
sed "s|postgresql@18-main|postgresql@$PGVER-$PGCLUSTER|g" "$aqui/decko-api.service" \
    > /etc/systemd/system/decko-api.service
chmod 644 /etc/systemd/system/decko-api.service

# A limpeza fala com o banco igual a API, entao o nome do cluster precisa do mesmo conserto.
sed "s|postgresql@18-main|postgresql@$PGVER-$PGCLUSTER|g" "$aqui/decko-limpeza.service" \
    > /etc/systemd/system/decko-limpeza.service
chmod 644 /etc/systemd/system/decko-limpeza.service

# O aviso de lead tambem fala com o banco, mesmo conserto de nome de cluster.
sed "s|postgresql@18-main|postgresql@$PGVER-$PGCLUSTER|g" "$aqui/decko-aviso.service" \
    > /etc/systemd/system/decko-aviso.service
chmod 644 /etc/systemd/system/decko-aviso.service

install -m 750 "$aqui/decko-backup.sh" /usr/local/sbin/
install -m 750 "$aqui/decko-testar-restauracao.sh" /usr/local/sbin/
install -m 750 "$aqui/decko-vigia.sh" /usr/local/sbin/
install -m 644 "$aqui/decko-backup.service" /etc/systemd/system/
install -m 644 "$aqui/decko-vigia.service" /etc/systemd/system/
install -m 644 "$aqui/decko-vigia.timer" /etc/systemd/system/
install -m 644 "$aqui/decko-backup.timer" /etc/systemd/system/
install -m 644 "$aqui/decko-limpeza.timer" /etc/systemd/system/
install -m 644 "$aqui/decko-aviso.timer" /etc/systemd/system/
install -m 644 "$aqui/decko-testar-restauracao.service" /etc/systemd/system/
install -m 644 "$aqui/decko-testar-restauracao.timer" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now decko-api.service decko-backup.timer decko-vigia.timer \
    decko-limpeza.timer decko-aviso.timer decko-testar-restauracao.timer >/dev/null

# ---------------------------------------------------------------- 5. nginx e certificado

if [ -n "$NGINX_HOST" ]; then
    passo "nginx para $NGINX_HOST"
    apt-get install -y -qq nginx >/dev/null
    command -v certbot >/dev/null || apt-get install -y -qq certbot >/dev/null

    # Validacao por webroot, e nao pelo plugin do nginx.
    #
    # Nao e preferencia: e o que esta estabelecido nesta maquina. Os certificados que ja
    # existem aqui foram emitidos assim, com /var/www/acme, e a renovacao automatica deles
    # depende disso. Trazer um segundo mecanismo faria dois jeitos de renovar certificado
    # no mesmo servidor, e o que quebra calado e sempre o que ninguem lembra que existe.
    # O encaminhamento vive num trecho a parte porque o nginx nao herda proxy_pass de
    # um location para outro: cada location travado repete o encaminhamento inteiro, e
    # copia repetida a mao e copia que diverge.
    install -d -m 755 /etc/nginx/snippets
    install -m 644 "$aqui/decko-api-proxy.conf" /etc/nginx/snippets/decko-api-proxy.conf

    ACME=/var/www/acme
    mkdir -p "$ACME"
    chown -R www-data:www-data "$ACME" 2>/dev/null || true

    escreve_bloco_http() {
        cat > /etc/nginx/sites-available/decko.conf <<NGINX
# Trava de tentativas por endereco de origem. Estas zonas ficam no contexto http, que
# e onde sites-enabled e incluido, e precisam vir antes de qualquer server.
#
# O prefixo decko_ nao e enfeite: esta maquina serve mais de um projeto, e zona com
# nome repetido derruba a configuracao inteira, levando os vizinhos junto.
limit_req_zone  \$binary_remote_addr zone=decko_login:10m rate=10r/m;
limit_req_zone  \$binary_remote_addr zone=decko_lead:10m  rate=6r/m;
limit_conn_zone \$binary_remote_addr zone=decko_con:10m;

server {
    listen 80;
    listen [::]:80;
    server_name $NGINX_HOST;

    # A validacao do certificado fica na 80 e nao redireciona: o desafio precisa ser
    # servido em HTTP puro, inclusive na renovacao, quando o resto ja e HTTPS.
    location ^~ /.well-known/acme-challenge/ {
        root $ACME;
        default_type "text/plain";
    }

    location / {
        return 301 https://\$host\$request_uri;
    }
}
NGINX
    }

    # `http2 on;` so existe a partir do nginx 1.25.1. Em 1.24, que e o que o Ubuntu 24.04
    # traz, a forma e `listen 443 ssl http2;` — e a diretiva solta derruba a configuracao
    # inteira com "unknown directive", levando os vizinhos junto no proximo reload.
    versao_nginx=$(nginx -v 2>&1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)
    if [ "$(printf '%s\n1.25.1\n' "$versao_nginx" | sort -V | head -1)" = "1.25.1" ]; then
        HTTP2="    http2 on;"
    else
        HTTP2=""
    fi

    escreve_bloco_https() {
        cat >> /etc/nginx/sites-available/decko.conf <<NGINX

server {
    listen 443 ssl;
    listen [::]:443 ssl;
$HTTP2
    server_name $NGINX_HOST;

    ssl_certificate     /etc/letsencrypt/live/$NGINX_HOST/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/$NGINX_HOST/privkey.pem;

    # A API aceita planilha de voo e PDF do receituario; o padrao de 1 MB do nginx
    # recusaria os dois com um 413 que nao explica nada a quem esta no campo.
    client_max_body_size 25m;

    # Nao anunciar a versao: quem varre a internet procura versao com falha conhecida.
    server_tokens off;

    # A tela ja recebia estes cabecalhos pela Vercel; a API nao recebia nenhum.
    #
    # Ficam no server, e nenhum location abaixo declara cabecalho proprio: no nginx,
    # um add_header dentro de location descarta TODOS os herdados do server, e o
    # buraco que isso abre nao aparece ate alguem ir conferir.
    add_header Strict-Transport-Security "max-age=63072000"                 always;
    add_header X-Content-Type-Options    "nosniff"                          always;
    add_header X-Frame-Options           "DENY"                             always;
    add_header Referrer-Policy           "strict-origin-when-cross-origin"  always;
    # A API nao desenha tela: nada deve ser carregado nem embutido a partir dela.
    add_header Content-Security-Policy   "default-src 'none'; frame-ancestors 'none'" always;

    # 503 diz "o servidor teve um problema" e convida o cliente legitimo a repetir.
    # 429 diz a verdade: foi voce que pediu demais.
    limit_req_status  429;
    limit_conn_status 429;
    limit_conn decko_con 24;

    # Entrar no sistema. Sem isto, senha pode ser tentada sem fim.
    location = /api/v1/core/auth/login {
        limit_req zone=decko_login burst=5 nodelay;
        include /etc/nginx/snippets/decko-api-proxy.conf;
    }

    # Pedido de contato pela landing: aberto de proposito, e por isso alvo de robo.
    location = /api/v1/core/leads {
        limit_req zone=decko_lead burst=3 nodelay;
        include /etc/nginx/snippets/decko-api-proxy.conf;
    }

    location / {
        include /etc/nginx/snippets/decko-api-proxy.conf;
    }
}
NGINX
    }

    escreve_bloco_http
    ln -sf /etc/nginx/sites-available/decko.conf /etc/nginx/sites-enabled/decko.conf
    nginx -t >/dev/null && systemctl reload nginx

    if [ ! -d "/etc/letsencrypt/live/$NGINX_HOST" ]; then
        # Um `if`, e nao expansao condicional: `${VAR:-padrao}` devolve o VALOR quando a
        # variavel esta preenchida, e o e-mail virava argumento solto para o certbot.
        if [ -n "$EMAIL_CERT" ]; then
            certbot certonly --webroot -w "$ACME" -d "$NGINX_HOST" \
                --non-interactive --agree-tos -m "$EMAIL_CERT" --no-eff-email
        else
            certbot certonly --webroot -w "$ACME" -d "$NGINX_HOST" \
                --non-interactive --agree-tos --register-unsafely-without-email
        fi
    else
        echo "  certificado ja existe; nada a emitir"
    fi

    if [ -d "/etc/letsencrypt/live/$NGINX_HOST" ]; then
        escreve_bloco_https
        # O `echo` depende do teste passar. Dizer "https de pe" depois de uma
        # configuracao recusada e a mentira que faz alguem so descobrir pelo cliente.
        if nginx -t >/dev/null 2>&1 && systemctl reload nginx; then
            echo "  https de pe"
        else
            echo "  ERRO: a configuracao do nginx foi recusada. Detalhe:" >&2
            nginx -t 2>&1 | sed 's/^/    /' >&2
            exit 1
        fi
    else
        echo "  AVISO: sem certificado, o bloco ficou so em HTTP."
    fi
fi

# ---------------------------------------------------------------- 6. pronto

passo "pronto"
systemctl is-active "postgresql@$PGVER-$PGCLUSTER" decko-api | paste -sd' ' -
echo "API local:  $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8000/health || echo falhou)"
[ -n "$NGINX_HOST" ] && echo "publica:    https://$NGINX_HOST/health"
echo
echo "Banco em 127.0.0.1:$PGPORT, cluster $PGCLUSTER. Configuracao em /etc/decko/."

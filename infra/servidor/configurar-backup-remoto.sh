#!/usr/bin/env bash
#
# Faz a copia de seguranca sair da maquina, cifrada, para o Object Storage da Oracle.
#
# O parente deste script, em infra/tvbox/, manda para o Google Drive e pede um OAuth no
# navegador. Aqui o caminho e melhor por um motivo que nao e conveniencia: **a maquina se
# autentica pela identidade que a Oracle da a ela**, por grupo dinamico e politica. Nao ha
# chave, token nem senha de nuvem em disco nenhum — nada para vazar se alguem levar a
# instancia, e nada para rodar quando um IP mudar.
#
# O que continua igual, e e o que protege de verdade: o dump sai cifrado com AES256 por
# uma senha que **nao** acompanha o backup. Backup que carrega a propria chave nao protege
# de quem leva o backup. O dump tem CPF, CNPJ e cadastro de cliente — regra 2 do CLAUDE.md.
#
# Antes de rodar, tres coisas precisam existir na conta da Oracle:
#
#   1. Um bucket no Object Storage, de preferencia com versionamento ligado — assim
#      apagar ou sobrescrever copia nao destroi as anteriores.
#   2. Um grupo dinamico com a regra `instance.id = '<ocid da instancia>'`.
#   3. Uma politica, no compartimento raiz:
#
#        Allow dynamic-group 'Default'/'<grupo>' to manage objects in tenancy
#          where target.bucket.name = '<bucket>'
#        Allow dynamic-group 'Default'/'<grupo>' to read buckets in tenancy
#          where target.bucket.name = '<bucket>'
#
#      Repare que nao ha `inspect buckets` em toda a tenancy: a maquina nao consegue nem
#      listar que outros buckets existem. E de proposito.
#
#     sudo ./configurar-backup-remoto.sh --bucket decko-backups --namespace <namespace>
#
# O namespace e fixo por conta e aparece na URL do bucket no console, logo depois de
# /buckets/ — por exemplo .../object-storage/buckets/grlktrsrjdr8/decko-backups/details.
# Ele nao esta no metadado da instancia, e descobri-lo exigiria uma chamada assinada a
# mais; pedir uma vez e mais simples do que carregar codigo para isso.
#
# E seguro repetir: cada passo confere antes de fazer.
set -euo pipefail

BUCKET=decko-backups
NAMESPACE=""
CONFIG_REMOTO=/etc/decko/backup-remoto.env
SENHA_ARQUIVO=/etc/decko/backup.pass
RCLONE_CONFIG_ARQUIVO=/etc/decko/rclone.conf

while [ $# -gt 0 ]; do
    case "$1" in
        --bucket) BUCKET="$2"; shift 2 ;;
        --namespace) NAMESPACE="$2"; shift 2 ;;
        *) echo "argumento desconhecido: $1" >&2; exit 2 ;;
    esac
done

passo() { printf '\n\033[1;36m==> %s\033[0m\n' "$1"; }
erro() { printf '\033[1;31merro: %s\033[0m\n' "$1" >&2; exit 1; }

[ "$(id -u)" -eq 0 ] || erro "rode com sudo."

# ------------------------------------------------------------------ 1. ferramentas

passo "ferramentas"
command -v gpg >/dev/null || { apt-get update -qq; apt-get install -y -qq gnupg; }

# O rclone do repositorio do Ubuntu nao traz o backend da Oracle: ele e de antes de o
# backend existir. Entao vem o oficial — com a soma conferida ANTES de executar.
if ! rclone help backends 2>/dev/null | grep -q oracleobjectstorage; then
    echo "instalando o rclone oficial (o do sistema nao fala com a Oracle)"
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    arq_cpu=$(uname -m); case "$arq_cpu" in aarch64) arq_cpu=arm64 ;; x86_64) arq_cpu=amd64 ;; esac
    ver=$(curl -fsSL https://downloads.rclone.org/version.txt | awk '{print $2}')
    nome="rclone-${ver}-linux-${arq_cpu}.zip"
    (cd "$tmp" && curl -fsSLO "https://downloads.rclone.org/${ver}/${nome}" \
        && curl -fsSLO "https://downloads.rclone.org/${ver}/SHA256SUMS" \
        && grep " ${nome}\$" SHA256SUMS | sha256sum -c - >/dev/null) \
        || erro "a soma do rclone nao bateu; nada foi instalado."
    (cd "$tmp" && unzip -oq "$nome" && install -m 755 "rclone-${ver}-linux-${arq_cpu}/rclone" /usr/local/bin/rclone)
    command -v apt >/dev/null && apt-get remove -y -qq rclone >/dev/null 2>&1 || true
fi
echo "rclone $(rclone version | head -1 | awk '{print $2}'), gpg $(gpg --version | head -1 | awk '{print $3}')"

# ------------------------------------------------------------------ 2. a senha do cofre

passo "senha que protege a copia"
install -d -m 700 /etc/decko
if [ -f "$SENHA_ARQUIVO" ]; then
    echo "ja existe em $SENHA_ARQUIVO. Mantida."
    echo "Se voce perdeu a copia dela, as copias ja enviadas nao abrem mais."
else
    # 32 bytes de aleatoriedade do sistema. Nao e digitada por ninguem: e lida do arquivo
    # pelo gpg, e por isso pode ser longa de verdade.
    head -c 32 /dev/urandom | base64 > "$SENHA_ARQUIVO"
    chmod 600 "$SENHA_ARQUIVO"
    cat <<AVISO

  ######################################################################
  #   GUARDE ESTA SENHA FORA DESTA MAQUINA, AGORA.                     #
  #                                                                    #
  #   Sem ela, nenhuma copia enviada volta a abrir — nem por voce,     #
  #   nem por ninguem. Ela nao esta no backup, de proposito.           #
  ######################################################################

AVISO
    echo "  $(cat "$SENHA_ARQUIVO")"
    echo
fi

# ------------------------------------------------------------------ 3. identidade e destino

passo "identidade da instancia e bucket $BUCKET"
metadado() {
    curl -fsS -H "Authorization: Bearer Oracle" \
        "http://169.254.169.254/opc/v2/instance/" --max-time 10
}
dados="$(metadado)" || erro "nao consegui ler o metadado da instancia. Esta maquina e da Oracle?"
compartimento=$(echo "$dados" | python3 -c 'import sys,json;print(json.load(sys.stdin)["compartmentId"])')
regiao=$(echo "$dados" | python3 -c 'import sys,json;print(json.load(sys.stdin)["canonicalRegionName"])')

# Numa reconfiguracao, o namespace ja esta no arquivo de antes.
if [ -z "$NAMESPACE" ] && [ -f "$RCLONE_CONFIG_ARQUIVO" ]; then
    NAMESPACE=$(awk -F'= *' '/^namespace/{print $2}' "$RCLONE_CONFIG_ARQUIVO" | head -1)
fi
[ -n "$NAMESPACE" ] || erro "falta --namespace. Ele esta na URL do bucket no console, depois de /buckets/."

cat > "$RCLONE_CONFIG_ARQUIVO" <<CONF
# Destino da copia de seguranca. Nenhum segredo aqui, de proposito: a maquina se
# autentica pela identidade que a Oracle da a ela.
[oci]
type = oracleobjectstorage
provider = instance_principal_auth
namespace = $NAMESPACE
compartment = $compartimento
region = $regiao
CONF
chmod 600 "$RCLONE_CONFIG_ARQUIVO"

export RCLONE_CONFIG="$RCLONE_CONFIG_ARQUIVO"
rclone lsf "oci:$BUCKET" >/dev/null 2>&1 \
    || erro "a instancia nao alcanca o bucket '$BUCKET'. Confira o grupo dinamico e a politica (cabecalho deste arquivo)."
echo "ok: oci:$BUCKET alcancavel, sem segredo em disco"

cat > "$CONFIG_REMOTO" <<CONF
# Gerado por configurar-backup-remoto.sh. Lido pelo decko-backup.sh.
# Nenhum segredo aqui: a senha mora em arquivo proprio, 600, e a nuvem nem usa senha.
RCLONE_REMOTO=oci:$BUCKET
SENHA_ARQUIVO=$SENHA_ARQUIVO
RCLONE_CONFIG=$RCLONE_CONFIG_ARQUIVO
CONF
chmod 600 "$CONFIG_REMOTO"

# ------------------------------------------------------------------ 4. prova real

passo "copia de teste, do dump ate a nuvem e de volta"
/usr/local/sbin/decko-backup.sh

ultimo="$(rclone lsf "oci:$BUCKET" | sort | tail -1)"
[ -n "$ultimo" ] || erro "nada chegou em oci:$BUCKET."

# Baixa o que acabou de subir e abre. E a unica prova que vale: arquivo que sobe mas nao
# volta a ser um dump legivel e um backup que so falha no dia em que for preciso.
temporario="$(mktemp -d)"
trap 'rm -rf "$temporario"' EXIT
rclone copy "oci:$BUCKET/$ultimo" "$temporario/"
gpg --batch --quiet --decrypt --passphrase-file "$SENHA_ARQUIVO" \
    --pinentry-mode loopback "$temporario/$ultimo" > "$temporario/volta.dump" 2>/dev/null
pg_restore --list "$temporario/volta.dump" >/dev/null 2>&1 \
    || erro "o que voltou da nuvem nao e um dump legivel."

tabelas=$(pg_restore --list "$temporario/volta.dump" | grep -c "TABLE DATA" || true)
passo "pronto"
echo "  $ultimo foi, voltou e abre: $tabelas tabelas com dado."
echo "  A partir de agora o decko-backup.timer manda sozinho, todo dia."

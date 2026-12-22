#!/bin/bash
# Confere se o Decko responde DE FORA, e nao so se o servico esta "active".
#
# A licao veio de 17/11/2026, na maquina anterior: o tunel ficou ativo pelo systemd e
# mudo para o mundo. Do lado de dentro estava tudo verde — API de pe, servico rodando,
# nenhuma unidade em falha. Processo vivo nao e servico funcionando.
#
# Aqui quem publica e o nginx, e ele erra de outros jeitos: certificado vencido,
# configuracao recarregada pela metade, bloco de outro site capturando o server_name.
# Todos invisiveis de dentro, e todos com a mesma consequencia — o cliente nao entra.
# Entao a conferencia continua sendo pelo endereco publico.
set -uo pipefail

ENDERECO="${1:-https://api.decko.app.br/health}"
LOCAL="http://127.0.0.1:8000/health"
MARCA=/run/decko-vigia.falhas
# Duas falhas seguidas antes de mexer: uma sozinha e oscilacao de rede, e reiniciar a
# cada soluco deixaria o tunel subindo e descendo o dia inteiro.
LIMITE=2

if curl -fsS --max-time 20 "$ENDERECO" >/dev/null 2>&1; then
    rm -f "$MARCA"
    exit 0
fi

# A API local precisa estar de pe para a culpa ser de quem publica. Se ela tambem
# estiver fora, quem resolve e o Restart=always da propria unidade — recarregar o nginx
# nao adiantaria, e ainda derrubaria os vizinhos que dividem a maquina.
if ! curl -fsS --max-time 10 "$LOCAL" >/dev/null 2>&1; then
    echo "API local tambem nao responde; o nginx nao e o problema." >&2
    exit 0
fi

falhas=$(( $(cat "$MARCA" 2>/dev/null || echo 0) + 1 ))
echo "$falhas" > "$MARCA"

if [ "$falhas" -lt "$LIMITE" ]; then
    echo "$ENDERECO nao respondeu ($falhas de $LIMITE); aguardando a proxima conferencia." >&2
    exit 0
fi

echo "$ENDERECO fora em $falhas conferencias seguidas, com a API local de pe. Recarregando o nginx." >&2
# `reload` e nao `restart`: esta maquina serve outros sites, e derrubar o nginx inteiro
# por um problema do Decko tiraria os vizinhos do ar junto. Se a configuracao estiver
# invalida, o nginx recusa o reload e continua servindo a anterior — que e o que se quer.
if nginx -t >/dev/null 2>&1; then
    systemctl reload nginx
else
    echo "configuracao do nginx invalida; reload recusado de proposito." >&2
fi
rm -f "$MARCA"

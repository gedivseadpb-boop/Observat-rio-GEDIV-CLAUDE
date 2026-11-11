#!/usr/bin/env bash
# Devolve ao cofre as revisões feitas na área restrita. Recusa se a atualização automática gravou um
# cofre mais novo nesse intervalo (para não sobrescrever a coleta): nesse caso, reabra o Codespace e refaça.
# PREPARADO, NÃO TESTADO.
set -euo pipefail
cofre=painel-dados.gpg
agora="$(gh release view dados-cifrados --json assets --jq '.assets[] | select(.name=="'"$cofre"'") | .updatedAt' 2>/dev/null || true)"
antes="$(cat /tmp/cofre.versao 2>/dev/null || true)"
if [ -n "$antes" ] && [ "$agora" != "$antes" ]; then
  echo "O cofre foi atualizado pela rotina automática depois que você abriu esta sessão ($antes → $agora)." >&2
  echo "Nada foi enviado. Reabra a área restrita para trabalhar sobre a versão nova." >&2
  exit 4
fi
bash implantacao/scripts/cofre.sh guardar dados "/tmp/$cofre"
gh release upload dados-cifrados "/tmp/$cofre" --clobber
echo "Revisões guardadas. Elas aparecem no site público na próxima execução da atualização."

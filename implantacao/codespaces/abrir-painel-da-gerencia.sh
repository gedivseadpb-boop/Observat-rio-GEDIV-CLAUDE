#!/usr/bin/env bash
# Área restrita do Painel num GitHub Codespace: baixa o banco cifrado, decifra na máquina temporária
# e abre o Painel em porta PRIVADA (só a conta dona do Codespace acessa). PREPARADO, NÃO TESTADO.
set -euo pipefail
cofre=painel-dados.gpg
gh release download dados-cifrados --pattern "$cofre" --dir /tmp --clobber 2>/dev/null || echo "Ainda não há cofre publicado."
gh release view dados-cifrados --json assets --jq '.assets[] | select(.name=="'"$cofre"'") | .updatedAt' > /tmp/cofre.versao 2>/dev/null || true
bash implantacao/scripts/cofre.sh restaurar "/tmp/$cofre" dados
nohup python -m observatorio.web --dados dados --endereco 127.0.0.1 --porta 8000 > /tmp/painel.log 2>&1 &
echo "Painel da gerência em http://127.0.0.1:8000 (porta privada). Ao terminar a revisão: bash implantacao/codespaces/salvar-revisao.sh"

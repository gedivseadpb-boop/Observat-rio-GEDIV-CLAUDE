#!/usr/bin/env bash
# Cofre dos dados privados do Painel (banco SQLite com textos e decisões).
#   cofre.sh guardar  PASTA_DADOS ARQUIVO.gpg    cifra o banco (AES-256) com a chave em PAINEL_CHAVE_DADOS
#   cofre.sh restaurar ARQUIVO.gpg PASTA_DADOS   decifra, confere a integridade e só então substitui
# A chave nunca é escrita em disco nem aparece na linha de comando. Sem a chave, o arquivo é ilegível.
# Os PDFs do acervo não entram no cofre: são documentos públicos e podem ser baixados de novo.
set -euo pipefail
acao="${1:?uso: cofre.sh guardar|restaurar ...}"
: "${PAINEL_CHAVE_DADOS:?defina PAINEL_CHAVE_DADOS (32 caracteres ou mais)}"
[ "${#PAINEL_CHAVE_DADOS}" -ge 32 ] || { echo "PAINEL_CHAVE_DADOS precisa de 32 caracteres ou mais" >&2; exit 2; }
cifrar()   { gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 3 --symmetric --cipher-algo AES256 --s2k-digest-algo SHA512 --s2k-count 65011712 -o "$2" "$1" 3<<<"$PAINEL_CHAVE_DADOS"; }
decifrar() { gpg --batch --yes --quiet --pinentry-mode loopback --passphrase-fd 3 --decrypt -o "$2" "$1" 3<<<"$PAINEL_CHAVE_DADOS"; }
case "$acao" in
  guardar)
    dados="${2:?pasta de dados}"; destino="${3:?arquivo de destino}"
    banco="$dados/observatorio.sqlite3"
    [ -f "$banco" ] || { echo "banco inexistente em $dados; nada a guardar" >&2; exit 0; }
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    python3 - "$banco" "$tmp/observatorio.sqlite3" <<'PY'
import sqlite3, sys
origem, copia = sqlite3.connect(sys.argv[1]), sqlite3.connect(sys.argv[2])
origem.backup(copia)                                   # cópia consistente, mesmo com o banco em uso
assert copia.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
copia.close(); origem.close()
PY
    gzip -9 "$tmp/observatorio.sqlite3"
    cifrar "$tmp/observatorio.sqlite3.gz" "$destino"
    echo "guardado: $(wc -c < "$destino") bytes cifrados"
    ;;
  restaurar)
    origem="${2:?arquivo cifrado}"; dados="${3:?pasta de dados}"
    [ -f "$origem" ] || { echo "sem cofre anterior: começando com base vazia"; exit 0; }
    tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
    decifrar "$origem" "$tmp/observatorio.sqlite3.gz" || { echo "falha ao decifrar: chave errada ou arquivo corrompido. Nada foi alterado." >&2; exit 3; }
    gunzip "$tmp/observatorio.sqlite3.gz"
    python3 -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'" "$tmp/observatorio.sqlite3"
    mkdir -p "$dados"; mv "$tmp/observatorio.sqlite3" "$dados/observatorio.sqlite3"; chmod 600 "$dados/observatorio.sqlite3"
    echo "restaurado: $(wc -c < "$dados/observatorio.sqlite3") bytes"
    ;;
  *) echo "ação desconhecida: $acao" >&2; exit 2 ;;
esac

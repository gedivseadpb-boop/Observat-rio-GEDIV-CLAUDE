#!/usr/bin/env bash
# Um ciclo completo do Painel, igual na nuvem e em qualquer máquina:
#   ciclo.sh PASTA_DADOS PASTA_SITE [LOTES]
# sonda de acesso → descobrir/baixar/ler/classificar (histórico desde 01/01/2025) → relatório de cobertura
# → site público estático → barreira de privacidade. Nunca confere nenhum registro.
# Códigos de saída: 0 = atualizado; 3 = concluído com pendências (por exemplo, fonte sem acesso);
# qualquer outro = falha real (o site anterior permanece no ar).
set -uo pipefail
dados="${1:?pasta de dados}"; site="${2:?pasta do site}"; lotes="${3:-6}"
mkdir -p "$dados" "$site/relatorio"

python -m observatorio.sonda --saida "$site/relatorio/sonda.json" > /dev/null 2>&1 || echo "Sonda: há fonte sem acesso (detalhes em relatorio/sonda.json)."

python -m observatorio.operacao ciclo --dados "$dados" --inicio 2025-01-01 --lotes "$lotes" --contingencia \
       --site "$site" --relatorio "$site/relatorio" > "$site/relatorio/ultima-execucao.json"
codigo=$?

python - "$site" <<'PY'
import json, re, sys
site = sys.argv[1]
try:
    r = json.load(open(f"{site}/relatorio/ultima-execucao.json", encoding="utf-8"))
except Exception as e:
    sys.exit(f"Resumo do ciclo ilegível: {e}")
a = r.get("atualizacao", {})
print("VEREDITO:", r.get("veredito"), "| contingência usada:", a.get("contingencia_usada"))
for sigla, parte in a.get("fontes", {}).items():
    print("FONTE", sigla, "|", parte.get("situacao"), "| meses lidos agora:", parte.get("meses_lidos_agora"), "| erro:", parte.get("primeiro_erro"))
c = r.get("cobertura", {})
print("COBERTURA:", {k: c.get(k) for k in ("meses_coletados_sem_lacuna_conhecida", "meses_parciais", "meses_em_lacuna_por_falta_de_acesso",
                                           "meses_nao_iniciados", "edicoes_no_acervo", "edicao_mais_antiga", "edicao_mais_recente")})
# Barreira de privacidade: o site público não pode conter campos nem identificadores individuais.
texto = open(f"{site}/dados.json", encoding="utf-8").read() + open(f"{site}/relatorio/ultima-execucao.json", encoding="utf-8").read()
campos = [x for x in ("servidor", "matricula", "processo", "lotacao", "cargo", "trecho", "revisor") if re.search(rf'"{x}"\s*:', texto)]
if campos or re.search(r"\b[A-Z]{3}-(?:PSE|PRC)-20\d{2}/\d{4,}", texto):
    sys.exit(f"Dado individual no site público {campos}: publicação recusada.")
print("SITE: sem dados individuais;", len(json.loads(open(f"{site}/dados.json", encoding="utf-8").read())["linhas"]), "decisão(ões) conferida(s) publicadas")
PY
barreira=$?
[ "$barreira" -eq 0 ] || exit 10
exit "$codigo"

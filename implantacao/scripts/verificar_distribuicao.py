#!/usr/bin/env python3
"""Barreira de privacidade da distribuição: falha se a árvore de arquivos contiver algo que não deve ser público.

    python implantacao/scripts/verificar_distribuicao.py [PASTA]      (padrão: pasta atual)

Verifica: tipos de arquivo proibidos (PDF, banco, planilha, cofre), credenciais e chaves, e-mails pessoais,
CPF, caminhos de máquinas, endereços de pastas do Drive e identificadores no formato real de processo/matrícula
fora dos dados sintéticos de teste (que usam a faixa reservada 9xxxx e nomes "PESSOA FICTICIA").
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PROIBIDOS = (".pdf", ".sqlite3", ".sqlite", ".db", ".xlsx", ".xls", ".csv", ".gpg", ".fernet", ".zip", ".bundle", ".patch")
PADROES = {
    "credencial ou chave": re.compile(r"ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|-----BEGIN [A-Z ]*PRIVATE KEY-----|AKIA[0-9A-Z]{16}"),
    "e-mail pessoal": re.compile(r"[A-Za-z0-9._%+-]+@(?:gmail|hotmail|outlook|yahoo|icloud|live)\.[a-z.]+", re.I),
    "CPF": re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)"),
    "pasta do Drive": re.compile(r"drive\.google\.com/(?:drive/folders|file/d)/[\w-]{20,}|docs\.google\.com/\w+/d/[\w-]{20,}"),
    "caminho de máquina": re.compile(r"/tmp/claude|/home/[a-z]+/(?!user/Observat)|C:\\\\Users\\\\"),
    "endereço de sessão": re.compile(r"claude\.ai/code/session_\w+"),
    "processo em formato real fora da faixa sintética": re.compile(r"\b[A-Z]{3}-(?:PSE|PRC)-20\d{2}/(?![5789]\d{4}\b|0000\d\b|1234\d\b|1000\d\b|9999\d\b)\d{5}\b"),
}
TEXTO = (".py", ".md", ".json", ".txt", ".yml", ".yaml", ".toml", ".html", ".js", ".css", ".sh", ".service", ".timer", ".exemplo", "")


def arquivos(raiz: Path):
    try:
        nomes = subprocess.run(["git", "-C", str(raiz), "ls-files"], capture_output=True, text=True, check=True).stdout.split("\n")
        return [raiz / n for n in nomes if n]
    except (subprocess.CalledProcessError, FileNotFoundError):
        return [p for p in raiz.rglob("*") if p.is_file() and ".git" not in p.parts and "__pycache__" not in p.parts]


def verificar(raiz: Path) -> list[str]:
    achados = []
    for caminho in arquivos(raiz):
        rel = caminho.relative_to(raiz).as_posix()
        if caminho.suffix.lower() in PROIBIDOS:
            achados.append(f"{rel}: tipo de arquivo que não deve ser distribuído")
            continue
        if caminho.suffix.lower() not in TEXTO or rel == "implantacao/scripts/verificar_distribuicao.py":
            continue
        try:
            texto = caminho.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for nome, padrao in PADROES.items():
            for achado in padrao.finditer(texto):
                linha = texto.count("\n", 0, achado.start()) + 1
                achados.append(f"{rel}:{linha}: {nome}")
    return achados


if __name__ == "__main__":
    pasta = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    problemas = verificar(pasta)
    for p in problemas:
        print("PROBLEMA", p)
    print(f"{len(arquivos(pasta))} arquivo(s) verificados; {len(problemas)} problema(s).")
    sys.exit(1 if problemas else 0)

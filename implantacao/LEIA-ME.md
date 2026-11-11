# Implantação do Painel — hospedagem gratuita e atualização automática

**Nada aqui está ativo.** A implantação está pronta, mas depende de uma autorização (seção 3).

## 1. Arquitetura escolhida (sem custo, sem servidor institucional, sem computador ligado)

```
 GitHub Actions (agendado, 3x ao dia)                          GitHub Pages (público)
 ┌──────────────────────────────────────────────┐             ┌─────────────────────────────┐
 │ restaura o banco privado (cifrado, AES-256)  │             │ Painel público estático      │
 │ sonda → descobrir → baixar em lotes → ler    │──site───────► 7 indicadores, filtros,      │
 │ (OCR) → classificar → cobertura → site       │             │ gráficos, tabela por resenha,│
 │ guarda o banco cifrado de volta              │             │ abono, alterações, cobertura │
 └──────────────────────────────────────────────┘             │ SÓ agregados conferidos      │
        ▲ cofre: anexo cifrado de uma "release"                └─────────────────────────────┘
        ▼
 GitHub Codespaces (privado, sob demanda) — área restrita da gerência:
 pendências, revisão, dados individuais, exportações. Porta privada da conta.
```

| Parte | Serviço | Custo | Arquivo |
|---|---|---|---|
| Processamento agendado | GitHub Actions | gratuito em repositório público; em repositório privado, dentro da franquia mensal do plano | `github/workflows/painel.yml` |
| Site público | GitHub Pages | gratuito | gerado por `python -m observatorio.operacao ciclo --site …` |
| Banco privado | anexo cifrado de uma versão ("release") do próprio repositório | gratuito | `scripts/cofre.sh` |
| Área restrita | GitHub Codespaces | gratuito dentro da franquia mensal de contas pessoais | `codespaces/` |

Nenhum serviço fora do GitHub, nenhuma conta nova, nenhum cartão.

## 2. Separação entre público e restrito

- **Público (Pages):** somente registros **conferidos**, sem nome, matrícula, número de processo, lotação,
  cargo, trecho ou PDF. Uma barreira recusa a publicação se qualquer valor individual da base aparecer.
- **Restrito (Codespaces ou servidor do Painel):** tudo o mais, atrás da credencial da gerência.
- **Banco:** nunca em texto claro fora da máquina que o processa; no repositório só existe cifrado.
  Em repositório público, o arquivo cifrado fica visível (ilegível sem a chave); em repositório privado, nem isso.

## 3. O que falta para ativar — a única autorização indispensável

Permissão de escrita no repositório para:

1. copiar `implantacao/github/workflows/painel.yml` para `.github/workflows/painel.yml`;
2. criar o segredo `PAINEL_CHAVE_DADOS` (32+ caracteres aleatórios; guardar uma cópia em local seguro —
   sem ela o banco não pode ser aberto);
3. habilitar o GitHub Pages com origem "GitHub Actions".

Depois disso o workflow roda sozinho. O endereço público será o que o GitHub Pages atribuir ao repositório.

## 4. Limitação conhecida, medida — leia antes de ativar

Os executores do GitHub Actions **não conseguem conectar-se** a `auniao.pb.gov.br` nem a `cge.pb.gov.br`
(cinco medições, em Linux, Windows e macOS, todas saindo dos EUA). Portanto, ativado como está, o workflow:

- vai registrar "sem acesso" para as duas fontes oficiais a cada execução (sem insistir);
- vai tentar a **contingência**: cópias das edições guardadas no arquivo público da internet. Essa rota
  **nunca foi testada** (o ambiente de desenvolvimento não alcança esse serviço); a cobertura dela é desconhecida
  e toda edição obtida assim fica marcada como "cópia arquivada, não oficial";
- vai publicar o site e o relatório de cobertura com o que houver — inclusive nada.

A coleta oficial só passa a funcionar se a origem das conexões mudar para uma que as fontes aceitem.
Isso não se resolve com configuração gratuita dentro do GitHub.

## 5. Revisão humana

A rotina nunca confere nada. Para revisar: abrir um Codespace neste repositório com a configuração de
`implantacao/codespaces/` (ela baixa e decifra o banco e abre o Painel da gerência em porta privada); ao
terminar, `bash implantacao/codespaces/salvar-revisao.sh`. As conferências aparecem no site na execução seguinte.

## 6. Reproduzir localmente (qualquer máquina com Python 3.10+ e gpg)

```
export PAINEL_CHAVE_DADOS=...                      # 32+ caracteres
bash implantacao/scripts/cofre.sh restaurar painel-dados.gpg dados
bash implantacao/scripts/ciclo.sh dados site 6
bash implantacao/scripts/cofre.sh guardar dados painel-dados.gpg
python implantacao/scripts/verificar_distribuicao.py .
```

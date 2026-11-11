# Coleta e atualização remotas, sem depender do computador de ninguém

**Situação: preparado e testado só em simulação. Nunca foi executado contra as fontes reais.**
Nada aqui foi instalado, contratado ou publicado.

## O problema medido

De datacenters nos EUA (executores do GitHub em Linux, Windows e macOS, e o contêiner de
desenvolvimento), `auniao.pb.gov.br` e `cge.pb.gov.br` não aceitam conexão. Não existe medição a
partir de nenhuma rede brasileira. Logo, a rotina precisa rodar em uma máquina cuja rede alcance as
fontes — e **só um teste nessa máquina dirá se alcança**.

## O que foi preparado

| Arquivo | Função |
|---|---|
| `python -m observatorio.operacao atualizar` | rotina única: descobre (desde 01/01/2025), baixa em lotes educados, lê, classifica; retomável; nunca confere nada |
| `gediv-atualizar.service` + `gediv-atualizar.timer` | agenda a rotina (dias úteis e sábados, 3 vezes ao dia) num servidor Linux |
| `gediv-painel.service` | mantém o painel no ar, escutando só em `127.0.0.1` |
| `Caddyfile.exemplo` | HTTPS na frente do painel |
| `ambiente.exemplo` | variáveis (credencial da gerência) — o arquivo real fica só no servidor |

A primeira execução em uma máquina nova faz o **piloto** (até 5 edições); só depois de aprovado a
rotina passa aos lotes históricos de 10. Diante de 403, 429 ou página de verificação, a fonte fica
suspensa e a rotina para de tentar.

## Onde rodar — opções, custo e autorização

| Opção | Custo | Quem precisa autorizar | Observação |
|---|---|---|---|
| **A. Servidor ou VM da própria SEAD/CODATA** | sem custo novo | TI da SEAD/CODATA | É a rede com maior chance de alcançar as fontes e o lugar adequado para dados funcionais. Recomendada. |
| **B. VM pequena em região brasileira de um provedor de nuvem** (por exemplo, a região de São Paulo de AWS, Azure, Google Cloud ou Oracle Cloud) | pago por mês ou gratuito dentro de franquia, conforme o provedor — **valores a confirmar no site de cada um; não foram cotados** | responsável pelo projeto (conta, cartão, termos) e, por haver dados funcionais, a área de segurança da informação | Não se sabe se as fontes aceitam conexões de datacenters brasileiros. Exige o teste da sonda antes de qualquer contratação além do teste. |
| **C. Liberação institucional** pedida à A União/CODATA para um endereço fixo (da opção A ou B) | sem custo | ofício/solicitação da SEAD | Resolve a causa em vez de contorná-la. Pode ser necessária de qualquer modo, se houver proteção anti-robô. |
| **D. PDFs entregues manualmente** numa pasta do servidor | sem custo | — | Já funciona (`operacao executar PASTA`). Não é automática. |

Não recomendado: **executor próprio do GitHub Actions ("self-hosted runner") ligado a este repositório
enquanto ele for público** — um repositório público permite que terceiros proponham alterações que
rodariam nessa máquina. Por isso a rotina é agendada no próprio servidor, sem workflow novo.

## Sequência para validar (quando houver máquina e autorização)

1. `python -m observatorio.sonda --saida sonda.json` — se as fontes não conectarem, parar aqui e seguir pela opção C.
2. `python -m observatorio.operacao atualizar --dados /srv/gediv/dados` — primeira execução = piloto.
3. Conferir manualmente os PDFs do piloto e o resumo; só então habilitar o `gediv-atualizar.timer`.
4. Painel: `gediv-painel.service` + Caddy com HTTPS; acesso restrito (rede interna ou autenticação institucional).

## O que continua pendente mesmo com a máquina

- usuários individuais (hoje há uma credencial única da gerência);
- cópia de segurança cifrada do banco e do acervo, com teste de restauração;
- o endereço da consulta da CGE para 2025 não foi verificado na fonte;
- a leitura das listagens reais nunca foi exercitada: o primeiro piloto pode exigir ajuste do extrator.

# Hospedagem gratuita e coleta remota — o que foi feito e o que foi medido (11/11/2026)

Detalhes de ativação: [`implantacao/LEIA-ME.md`](../implantacao/LEIA-ME.md). Evidências: `docs/evidencias/fechamento/`.

## 1. Implementado e testado

| Item | Como foi testado |
|---|---|
| Rotina `operacao atualizar`: descoberta desde 01/01/2025, piloto, lotes, OCR, classificação, retomada, sem duplicidade, suspensão após recusa, desistência após 3 falhas de conexão | testes automatizados contra servidor simulado |
| Contingência por cópias arquivadas (fonte `wayback`), só quando nenhuma fonte oficial responde, sempre marcada como não oficial | testes automatizados contra servidor simulado |
| Relatório de cobertura e lacunas (`operacao cobertura`) | testes automatizados; executado sobre a base do ensaio |
| Site público estático (`operacao publicar`) com a mesma projeção da API pública | teste de equivalência em 21 consultas; conferido em navegador servido como arquivos, sem API |
| Barreiras de privacidade (site e distribuição) | testes automatizados, inclusive casos que devem ser recusados |
| Cofre cifrado do banco (`cofre.sh`) | ensaio real: guardar, restaurar, comparar, chave errada recusada |
| Ciclo completo (`ciclo.sh`), os mesmos passos do workflow | ensaio real em 11/11/2026 |

## 2. Coleta real — resultado medido

Em 11/11/2026 a rotina foi executada contra as fontes reais a partir do ambiente remoto de desenvolvimento,
com histórico desde 01/01/2025 (`evidencias/fechamento/coleta-real-2026-11-11.json`):

- `auniao.pb.gov.br` e `cge.pb.gov.br`: conexão reiniciada pelo outro lado; nenhuma listagem lida; nenhum PDF baixado;
- a rotina desistiu de cada fonte após três falhas seguidas e registrou a lacuna, sem insistir;
- relatório de cobertura resultante: 0 edições, 3 meses em lacuna por falta de acesso, 20 não iniciados.

Somado às cinco medições da sonda em executores do GitHub (Linux, Windows e macOS, saindo dos EUA):
**nenhum ambiente gratuito disponível até aqui alcança as fontes oficiais.**

Rotas alternativas legítimas investigadas:

| Rota | Resultado |
|---|---|
| Endereço direto do PDF, `@@download/file`, `/view`, variante `www` | mesma falha de conexão |
| Espelho da CGE | mesma falha de conexão |
| `doepb.com.br` (citado no rodapé das edições como endereço de publicações) | não pôde ser medido: a rede do ambiente de desenvolvimento não libera esse servidor, e o pedido de liberação foi recusado |
| Arquivo público da internet (Wayback Machine) | não pôde ser medido daqui, pelo mesmo motivo; a rota está implementada como contingência e será medida na primeira execução do workflow |
| Rede privada virtual, proxy ou serviço que troque a origem da conexão | **não usado**: seria contornar a restrição da fonte |

O índice de busca confirma que as edições de 2025 existem no padrão
`/servicos/doe/2025-1/<mês>/diario-oficial-DD-MM-2025-portal.pdf` (há também nomes com sufixo `-assinantes`).

## 3. Histórico desde 01/01/2025

Estrutura pronta (23 meses, de 01/2025 a 11/2026); **nenhuma edição coletada automaticamente**.
O histórico não é declarado completo nem parcial: está, hoje, sem cobertura automática.
A base com as 49 decisões da amostra não foi aberta nem alterada nesta etapa.

## 4. O que cada próxima medida destrava

| Medida | Destrava |
|---|---|
| Ativar o workflow (seção 3 do LEIA-ME) | site público no ar; medição real da contingência; registro diário do estado das fontes |
| Fontes aceitarem a origem das conexões do executor | coleta oficial, histórico e atualização diária |

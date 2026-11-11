# Exposição de dados — exame e solução proposta (11/11/2026)

O repositório é **público**. Este exame cobre os arquivos versionados, as imagens, as mensagens e os
metadados de todos os commits, a descrição do PR #5 e os registros do GitHub Actions.
**Nada foi excluído nem reescrito.** As ações abaixo dependem de autorização.

## 1. O que foi examinado e como

| Alvo | Método | Resultado |
|---|---|---|
| Arquivos de todos os commits | busca de 946 valores pessoais conhecidos (nomes, matrículas e números de processo vistos nos PDFs oficiais e no histórico) | nenhuma ocorrência (nos commits existentes até 10/11; os dois de 11/11 só alteram workflow, um JSON da sonda e texto) |
| Arquivos atuais | busca por credenciais, chaves, e-mails, caminhos locais, endereços do Drive | nenhuma ocorrência |
| 9 imagens | conferência visual | 6 mostram a base de demonstração (pessoas fictícias); 2 mostram a base real só com números de resenha e contagens; 1 é o logotipo |
| Relatórios em `docs/evidencias/` | leitura | contagens, números de resenha, páginas, SHA-256 dos PDFs — sem nomes, matrículas ou processos |
| Descrição do PR #5 | leitura | sem dados pessoais |
| Registros do Actions | leitura dos jobs | testes com dados sintéticos; a sonda registra só a região de saída do executor |

## 2. O que está exposto

| # | Item | Onde | Gravidade | Observação |
|---|---|---|---|---|
| E1 | **Endereço de e-mail da conta** que fez os merges | autor de 4 commits de merge na `main` | baixa a média | É o e-mail da conta do GitHub, gravado pelo próprio GitHub ao aceitar os PRs #1–#4. |
| E2 | Endereço de sessões de trabalho do assistente | 13 mensagens de commit e a descrição do PR | baixa | O endereço não dá acesso à sessão a terceiros, mas é um identificador desnecessário em repositório público. |
| E3 | Menção de que existe uma pasta do Drive aberta por link, com planilha de dados pessoais | `docs/07` e `docs/08` | média | O endereço da pasta **não** está no repositório. A exposição real está na pasta, não aqui. |
| E4 | Números de resenhas, páginas, contagens e SHA-256 de edições oficiais | `docs/08`, `docs/evidencias/pdf-oficial/` | nenhuma | São atos publicados no Diário Oficial; não identificam pessoas. |
| E5 | Código e regras de classificação | todo o repositório | nenhuma | Não contém dados. |

**Fora do alcance deste exame:** os outros repositórios da conta (a auditoria de 10/11 os registra
como públicos e cita arquivos de teste baseados em resenhas reais) e a própria pasta do Drive.
Não foram acessados; precisam de verificação por quem tem acesso.

## 3. Solução proposta — do menos ao mais invasivo

| Ação | O que resolve | O que preserva | Impacto | Reversível? |
|---|---|---|---|---|
| **A. Restringir a pasta do Drive** a pessoas autorizadas | E3 e a exposição real de dados pessoais | tudo | quem acessa pelo link perde o acesso até ser convidado | sim |
| **B. Tornar o repositório privado** | E1, E2, E3 de uma vez, e protege os próximos passos (dados reais de teste) | código, histórico, PR, links e Actions | deixa de ser visível publicamente; o Actions passa a consumir a franquia mensal gratuita de minutos de repositórios privados (Windows e macOS consomem mais) — **a franquia do plano da conta precisa ser conferida** | sim |
| **C. Ativar na conta "manter meu e-mail privado" e "bloquear envios que exponham meu e-mail"** | E1 dali em diante | tudo | nenhum | sim |
| **D. Deixar de incluir o endereço da sessão** nos próximos commits e editar a descrição do PR | E2 dali em diante | tudo | nenhum | sim |
| **E. Reescrever o histórico** para trocar o e-mail e remover os endereços de sessão | E1 e E2 também no passado | conteúdo dos arquivos | **muda a identificação de todos os commits**; o PR #5 precisa ser refeito; os links para commits e execuções citados em `docs/` deixam de corresponder; exige envio forçado à `main`; cópias e forks já feitos continuam com o histórico antigo; o GitHub ainda guarda os commits antigos por um tempo | **não** |

**Recomendação:** A, C e D agora; B antes de qualquer teste com dados reais versionados ou de
hospedar o painel. **E não é recomendada**: o ganho é pequeno (um e-mail de conta e identificadores
de sessão) e o custo é alto e irreversível. Um roteiro para E está em
`infra/preparado-nao-executado/reescrever-historico.md`, apenas para o caso de ser decidida.

## 4. Proteções que já existem no código

- A API só entrega nomes, matrículas, processos, trechos, PDFs e exportações com a credencial da gerência.
- O relatório de validação com PDF oficial é gerado sem dados pessoais; a amostra de conferência é
  privada e está no `.gitignore`.
- Banco, acervo de PDFs, exportações e amostras nunca são versionados.

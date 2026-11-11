# Roteiro para reescrever o histórico — PREPARADO, NÃO EXECUTADO, NÃO RECOMENDADO

Só faz sentido se a responsável decidir remover do passado o e-mail da conta (4 commits de merge)
e os endereços de sessão (mensagens de commit). Leia o impacto em `docs/09-exposicao-de-dados.md`, seção 3, ação E.

Pré-requisitos: cópia de segurança completa do repositório (`git clone --mirror`), ninguém trabalhando
em outras branches, e a ferramenta `git-filter-repo`.

1. Em um clone novo: criar `mailmap.txt` com uma linha
   `Nome Público <ID+usuario@users.noreply.github.com> <e-mail-atual-da-conta>`
   (o endereço `noreply` aparece em Configurações → E-mails do GitHub).
2. `git filter-repo --mailmap mailmap.txt --message-callback 'import re; return re.sub(rb"\nClaude-Session: \S+", b"", message)'`
3. Conferir: `git log --all --format='%an <%ae>'` e `git log --all --format=%B | grep -c claude.ai/code/session` (deve dar 0).
4. Rodar toda a suíte de testes.
5. Somente então: envio forçado de todas as branches, reabrir o PR, e atualizar em `docs/` os
   identificadores de commits e os links de execuções do Actions, que terão mudado.

O conteúdo dos arquivos não muda. A identificação de todos os commits muda.

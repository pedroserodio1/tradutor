---
name: tradutor
description: Traduz e adapta jogos, ROMs, legendas, documentos, apps e sites para qualquer idioma. Use quando a pessoa apontar um jogo ou arquivo e pedir para traduzir, extrair textos ou criar um patch de tradução.
---

# Tradutor

## Antes de começar

- **Idioma de destino:** é escolha da pessoa. Se ela não disser, use o idioma em que ela conversa e avise qual foi. Nunca deixe um idioma fixo em scripts: receba-o como parâmetro.
- **Linguagem simples:** a pessoa pode não ser técnica.
- **Trabalhe sempre em uma cópia.** Nunca altere a instalação original sem a pessoa pedir.

## Fluxo

0. **Checar o risco de ban antes de tudo**, seguindo `knowledge/risco-de-ban.md`. Sem essa checagem, não baixe nem altere o jogo.
1. Detectar plataforma, engine e formato.
2. Procurar em `knowledge/` e `adapters/` algo para o tipo. Se não houver, investigar.
3. Extrair o texto da cópia.
4. Traduzir com o dicionário em `glossaries/` e o contexto de cada fala.
5. Validar variáveis, limite de espaço e acentos na fonte.
6. Reinserir, gerar o patch e testar no jogo.
7. Registrar o que funcionou e o que falhou.

## Investigar um caso novo

1. Listar os arquivos e procurar textos conhecidos do jogo.
2. Testar codificações, tabelas de caracteres e compressões comuns.
3. Pesquisar ferramentas e documentação da comunidade.
4. Alterar uma única frase e conferir se ela aparece no jogo.
5. Sem caminho seguro, parar e explicar o bloqueio em linguagem simples.

## Limites

- Não incluir chaves nem quebrar proteção contra cópia. Não contornar anti-cheat.
- Publicar só ferramenta e patches, nunca ROMs ou arquivos de jogos.
- Receitas de um jogo específico ficam em `receitas-locais/`, que não vai para o Git. Só o aprendizado geral vai para `knowledge/`.

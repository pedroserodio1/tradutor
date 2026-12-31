---
name: videogame-translate
description: Traduz e adapta jogos, ROMs, legendas, documentos, apps e sites para qualquer idioma. Use quando a pessoa apontar um jogo ou arquivo e pedir para traduzir, extrair textos ou criar um patch de tradução.
---

# videogame-translate

Fale em linguagem simples: a pessoa pode não ser técnica. Os arquivos citados ficam em `${CLAUDE_PLUGIN_ROOT}`; leia cada um só quando chegar nele.

## Princípio número um: adaptar

Não traduza no automático. Piada, trocadilho, gíria ou referência: mostre o original, por que o direto falha, recomende e deixe a pessoa decidir. Como fazer: `knowledge/adaptacao.md`.

## Fluxo

1. **Ban antes de tudo:** `knowledge/risco-de-ban.md`. Sem essa checagem, não baixe, copie nem altere o jogo.
2. **Idioma de destino:** a pessoa escolhe. Se não disser, use o da conversa e avise.
3. **Cópia:** trabalhe em uma pasta fora do plugin (ex.: `Traducoes\<jogo>\`, com `original` e `traduzido`). Nunca altere a instalação sem a pessoa pedir.
4. **Identificar:** `python "${CLAUDE_PLUGIN_ROOT}/scripts/identificar.py" PASTA`. Compare com `knowledge/tipos-de-traducao.md` antes de investigar do zero. Para arquivo desconhecido: `scripts/investigar.py ARQUIVO --texto "frase do jogo"`.
5. **Extrair** o texto da cópia e provar a ida e volta. Achar o menu não é achar a história.
6. **Estimar** com a skill `estimar-traducao`, mostrar o tamanho do trabalho e perguntar até onde ir.
7. **Adaptar**, com contexto de cada fala. Em trabalho pequeno (menu ou um trecho), faça você mesmo, **sem agentes**. Em trabalho grande, veja abaixo.
8. **Validar:** `scripts/validar_traducao.py --help` (variáveis, tags, limite, linhas, caracteres). Confira os acentos na fonte e releia o arquivo do disco.
9. **Gerar o patch:** `scripts/patch.py --help`; o formato está em `knowledge/padrao-de-patch.md`. `--distribuir` faz o zip para mandar a alguém.
10. **Registrar** na pasta de trabalho o que funcionou e o que falhou.
11. **Contribuir:** sugira um PR, seguindo `knowledge/contribuir.md`, se outro método funcionou onde as receitas e os scripts daqui não bastaram, ou se a pessoa aprovou adaptações de expressões comuns que faltam em `glossaries/geral/`. Nada sai sem o sim da pessoa.

## Trabalho grande

1. `scripts/preparar_lotes.py preparar` junta repetidos, cria lotes e põe em cada um só os verbetes que aparecem (`--help`). Formatos e dicionário: `glossaries/README.md`. Os termos do jogo vão no `dicionario.json` da pasta de trabalho, escolhidos pela pessoa.
2. Um agente `tradutor-de-lote` por lote: faz o comum e marca piadas e referências. Comece por um lote, mostre o resultado e o gasto antes dos outros.
3. O agente `adaptador` propõe os marcados; você pergunta à pessoa e grava `traduzidos/decisoes.json`.
4. `preparar_lotes.py juntar`, depois o validador e, no fim, o agente `revisor`.

`progresso` mostra onde parou. Formato desconhecido e grande: agente `investigador`.

## Regras

- **Nunca abra o jogo** sem a pessoa autorizar naquele momento. Sem abrir, diga que a tradução não foi testada no jogo.
- **Proteção de verdade** (cifra, DRM, chave no executável, anti-cheat): pare e explique em linguagem simples. Não contorne.
- **Tradução, receita de jogo e arquivo de jogo nunca entram no repositório.** A tradução fica com quem a fez, e a pessoa decide se a compartilha.
- **Tradução não se vende.** A regra do projeto é não vender, não cobrar pelo acesso e não lucrar com as traduções. **Exceção:** quem traduz o próprio jogo, ou tem autorização de quem detém os direitos, pode vender; basta a pessoa dizer que é o caso. Nos outros casos, avise em uma frase antes de gerar o patch para distribuir. Se a pessoa disser que quer vender ou cobrar, explique a regra e não prepare essa versão; continue ajudando com a versão gratuita.

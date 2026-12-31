# Contribuir

Duas coisas melhoram o plugin para todo mundo: um **método novo** de extração e **verbetes novos** para o dicionário de adaptação.

Sugira **uma vez**, no fim do trabalho, juntando as duas se houver. Diga em linguagem simples o que seria enviado e pergunte se a pessoa quer contribuir. Se ela não quiser, encerre o assunto.

## Método novo: quando sugerir

Quando as receitas de `tipos-de-traducao.md` e os scripts não bastaram, a extração só funcionou por outro caminho e tudo isto é verdade:

- O método é novo: não está em `tipos-de-traducao.md`, ou corrige algo que está lá.
- A ida e volta foi provada: extrair, regravar idêntico, trocar um texto e reler.
- Serve para outros jogos do mesmo tipo, não só para este.
- Não contorna cifra, DRM nem anti-cheat.

## Verbete novo: quando sugerir

Quando a pessoa aprovou a adaptação de uma expressão e tudo isto é verdade:

- É uma expressão comum do idioma: gíria, provérbio, trocadilho conhecido, modo de falar. Apareceria em outros jogos.
- Não está em `glossaries/geral/`, ou a opção aprovada é melhor que as de lá.
- Não é nome, lugar, item, bordão ou piada criada para aquele jogo. Isso fica no `dicionario.json` da pessoa.

Escreva o verbete com **exemplo e contexto próprios**, sem copiar a fala do jogo nem citar o jogo. Dê pelo menos duas opções, com quando usar cada uma, e diga quando manter o original. Pode ser um par de idiomas que ainda não existe.

## O que entra

- **Verbete:** em `glossaries/geral/<origem>-<idioma>.json`, no formato de `glossaries/README.md`. Confira com `python scripts/preparar_lotes.py conferir-dicionario ARQUIVO`.
- **Método:** uma seção curta em `tipos-de-traducao.md`: como reconhecer, passos, o que foi provado, riscos e o que falta testar.
- Se ajudar, um script genérico, só com a biblioteca padrão do Python, e um teste com dados inventados.

## O que nunca entra

- Texto, tradução, chave ou arquivo de jogo, nem o `dicionario.json` inteiro da pessoa.
- Receita de um jogo específico. Descreva o formato, não o jogo.
- Nome, e-mail, caminhos do computador ou qualquer dado da pessoa.

## Como abrir o PR

1. Mostre à pessoa o texto e os arquivos exatos. **Só envie depois do sim dela**: o PR é público e sai na conta dela do GitHub. Avise também que o nome e o e-mail configurados no Git ficam visíveis nos commits.
2. Faça um fork de `pedroserodio1/videogame-translate` e trabalhe num clone em pasta separada. Não edite o plugin instalado: a próxima atualização apaga a mudança.
3. Crie um branch, faça a mudança e rode `python -m unittest discover -s tests`.
4. Confira o `git diff` contra a lista do que nunca entra.
5. Abra o PR. Para método, diga o tipo de formato, o que foi provado e se alguém viu funcionar com o jogo aberto. Para verbete, diga o par de idiomas e por que as opções funcionam. Método e verbetes vão em PRs separados.

Sem conta no GitHub ou sem o programa `gh`: escreva a contribuição num arquivo e explique como a pessoa pode enviar pela página do projeto.

A contribuição entra sob a GPL v3, a mesma licença do plugin.

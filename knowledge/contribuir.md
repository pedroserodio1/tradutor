# Contribuir com um método novo

Use quando as receitas de `tipos-de-traducao.md` e os scripts não bastaram e a extração só funcionou por outro caminho.

## Quando sugerir

Sugira **uma vez**, no fim do trabalho, se tudo isto for verdade:

- O método é novo: não está em `tipos-de-traducao.md`, ou corrige algo que está lá.
- A ida e volta foi provada: extrair, regravar idêntico, trocar um texto e reler.
- Serve para outros jogos do mesmo tipo, não só para este.
- Não contorna cifra, DRM nem anti-cheat.

Diga em linguagem simples o que foi descoberto e pergunte se a pessoa quer contribuir. Se ela não quiser, encerre o assunto.

## O que entra

- Uma seção curta em `tipos-de-traducao.md`: como reconhecer, passos, o que foi provado, riscos e o que falta testar.
- Se ajudar, um script genérico, só com a biblioteca padrão do Python, e um teste com dados inventados.

## O que nunca entra

- Texto, tradução, chave ou arquivo de jogo.
- Receita de um jogo específico. Descreva o formato, não o jogo.
- Nome, e-mail, caminhos do computador ou qualquer dado da pessoa.

## Como abrir o PR

1. Mostre à pessoa o texto e os arquivos exatos. **Só envie depois do sim dela**: o PR é público e sai na conta dela do GitHub. Avise também que o nome e o e-mail configurados no Git ficam visíveis nos commits.
2. Faça um fork de `pedroserodio1/videogame-translate` e trabalhe num clone em pasta separada. Não edite o plugin instalado: a próxima atualização apaga a mudança.
3. Crie um branch, faça a mudança e rode `python -m unittest discover -s tests`.
4. Confira o `git diff` contra a lista do que nunca entra.
5. Abra o PR dizendo o tipo de formato, o que foi provado e se alguém viu funcionar com o jogo aberto.

Sem conta no GitHub ou sem o programa `gh`: escreva a seção num arquivo e explique como a pessoa pode enviar pela página do projeto.

A contribuição entra sob a GPL v3, a mesma licença do plugin.

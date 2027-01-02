# videogame-translate

Plugin do Claude Code que traduz jogos **adaptando** o texto: piada continua engraçada, e você decide os casos difíceis. Não é jogar tudo no tradutor automático.

**Versão 0.2.3.**

> **Não venda traduções feitas com este plugin.** Também não cobre pelo acesso a elas nem lucre com elas de outro jeito. Elas são para circular de graça. Exceção: quem fez o jogo pode traduzir e vender o próprio jogo.

## Como funciona

1. Confere se mexer no jogo pode dar ban.
2. Trabalha numa cópia e descobre como o texto está guardado.
3. Extrai o texto e mostra o tamanho do trabalho. Você diz até onde ir.
4. Adapta, perguntando nas piadas e referências, e confere variáveis, espaço e acentos.
5. Gera um patch que aplica e desfaz a tradução.

## Instalar

Precisa de: [Claude Code](https://claude.com/claude-code), Python 3 e Windows.

No Claude Code, digite um comando de cada vez:

```
/plugin marketplace add pedroserodio1/videogame-translate
/plugin install videogame-translate@videogame-translate
```

Depois, abra uma conversa nova. Se você recebeu o plugin em zip, extraia (por exemplo em `C:\videogame-translate`) e use essa pasta no primeiro comando, no lugar de `pedroserodio1/videogame-translate`.

## Usar

- "Quero traduzir o jogo em `D:\Jogos\MeuJogo` para português."
- "Traduz só o menu desse jogo."
- "Quantos tokens vou gastar para traduzir isso tudo?" (responde em faixa, antes de começar)

## Um exemplo de adaptação

> **Original:** "I used to be a banker, but I lost interest."
> **Direto:** "Eu era banqueiro, mas perdi o interesse." Some a graça: *interest* também é "juros".
> **Recomendação:** "Eu era banqueiro, mas o trabalho já não me rendia." *Render* serve para dinheiro e satisfação.
> **Alternativa:** "Larguei o banco: não via mais juros nenhum naquilo."

**Usou? [Conte como foi](https://github.com/pedroserodio1/videogame-translate/issues/new).** Diga o jogo, o que deu certo e onde travou. Vale até se não funcionou. Só não cole textos nem arquivos do jogo.

## Trabalhos grandes

O Claude faz isto por você, mas os comandos também funcionam à mão. Os textos ficam numa pasta sua, fora do plugin.

```
python scripts/preparar_lotes.py preparar --textos falas.jsonl --pasta D:\Traducoes\MeuJogo\lotes --idioma pt-BR --cena cena
python scripts/preparar_lotes.py progresso --pasta D:\Traducoes\MeuJogo\lotes
python scripts/preparar_lotes.py juntar --pasta D:\Traducoes\MeuJogo\lotes --saida D:\Traducoes\MeuJogo\pronto.json
python scripts/validar_traducao.py --original falas.jsonl --traducao D:\Traducoes\MeuJogo\pronto.json --idioma pt-BR
```

- Textos repetidos são traduzidos uma vez só; dá para parar e continuar depois.
- O [dicionário de adaptação](glossaries/README.md) sugere opções para expressões. O seu `dicionario.json`, na pasta de trabalho, vence o geral.
- Agentes: um traduz cada lote e marca as piadas, outro propõe a adaptação, outro revisa por amostra. Em trabalho pequeno eles não entram.

## O que já dá para fazer

As receitas orientam o Claude, que escreve o extrator de cada jogo na hora. **Quase tudo foi provado só nos arquivos.** A exceção: em um jogo com pacote de correção e história embaralhada, o menu e o começo da história foram vistos na tela, com acentos, e funcionaram.

| Tipo de jogo | Situação |
| --- | --- |
| Com suporte a idiomas (ex.: Ren'Py) | Menu e diálogos saem e voltam |
| Binário com tamanhos (ex.: RPG Maker 2000/2003) | Menu e uma fala de teste saem e voltam |
| Texto comprimido (ex.: jogos de DOS) | Menu e história saem e voltam; fonte pode não ter acentos |
| Pacotes com correção por cima | Menu sai e volta, confirmado na tela em um jogo |
| Menu aberto, história embaralhada | História sai e volta; o começo traduzido foi confirmado na tela em um jogo |

## Mandar a tradução para alguém

Peça "gera o zip para eu mandar". Quem recebe só precisa do próprio jogo: extrai o zip e clica em `INSTALAR.bat` (ou `DESINSTALAR.bat`). Não precisa de Claude nem de Python. O zip leva a tradução, não o jogo.

## Cuidados

- A checagem de ban vem primeiro, e "nenhum sinal de risco" não é garantia.
- Trabalhe numa cópia.
- Tradução e arquivos de jogo nunca entram neste repositório.
- Para passar o plugin adiante, gere o zip com `git archive --format=zip -o ..\videogame-translate.zip HEAD`. Não compacte a pasta inteira: ela pode ter cópias de jogos.

## Pastas

| Pasta | O que guarda |
| --- | --- |
| `skills/` | As instruções que o Claude segue |
| `scripts/` | Identificar, investigar, estimar, lotes, validar e o patch |
| `agents/` | Ajudantes para trabalhos grandes |
| `glossaries/` | Dicionário de adaptação geral |
| `knowledge/` | Tipos de tradução, adaptação, ban, patch e como contribuir |
| `tests/` | Testes (`python -m unittest discover -s tests`) |

## Limites conhecidos

- Só testado no Windows.
- Com o jogo aberto, só um jogo foi confirmado: o menu e as primeiras falas da história. Nenhum jogo foi traduzido inteiro.
- Jogos com cifra, DRM ou anti-cheat ficam de fora.
- Imagens, vídeos e áudio com texto precisam de trabalho à parte.
- A estimativa de tokens é aproximada.
- Lotes e validador foram testados com textos inventados e nos arquivos; os agentes ainda não foram usados numa tradução inteira.
- O dicionário geral é pequeno e só tem inglês para português do Brasil.
- Textos iguais ganham a mesma tradução, mesmo ditos por personagens diferentes.

## Próximos passos

- Testar com o jogo aberto os outros tipos.
- Usar os agentes num trabalho grande de verdade e ajustar.
- Aumentar o dicionário.

## Contribuir

No fim do trabalho, a skill pode sugerir um PR com o que serve para todo mundo:

- **Método novo** de extração, para que o próximo jogo do mesmo tipo saia mais fácil.
- **Verbetes novos** para o [dicionário de adaptação](glossaries/README.md): expressões comuns do idioma, em qualquer par de idiomas.

Nada é enviado sem o seu sim, e nunca entra texto, tradução ou arquivo de jogo. Veja [como contribuir](knowledge/contribuir.md).

## Licença e uso das traduções

**Traduções:** a regra do projeto é não vender, não cobrar pelo acesso e não lucrar com elas. A exceção é quem traduz o próprio jogo, ou tem autorização de quem detém os direitos: esse pode vender normalmente. É uma regra de uso à parte: não faz parte da GPL nem muda o que ela permite com o código.

**Código:** Copyright (C) 2026 pedroserodio1. [GPL v3](LICENSE): pode usar, mudar e repassar, mas quem distribuir uma versão, modificada ou não, precisa manter a mesma licença e o código aberto. Vale para o plugin, não para os jogos nem para os textos traduzidos com ele.

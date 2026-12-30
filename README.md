# Tradutor

Plugin do Claude Code que traduz jogos **adaptando** o texto: piada continua engraçada, e você decide os casos difíceis. Não é jogar tudo no tradutor automático.

**Versão 0.1.0, inicial.**

## Como funciona

1. Confere se mexer no jogo pode dar ban.
2. Trabalha numa cópia e descobre como o texto está guardado.
3. Extrai o texto e mostra o tamanho do trabalho. Você diz até onde ir.
4. Adapta, perguntando nas piadas e referências, e confere variáveis, espaço e acentos.
5. Gera um patch que aplica e desfaz a tradução.

## Instalar

Precisa de: [Claude Code](https://claude.com/claude-code), Python 3 e Windows.

1. Extraia a pasta do plugin, por exemplo em `C:\Tradutor`.
2. No Claude Code, digite:

```
/plugin marketplace add C:\Tradutor
/plugin install tradutor@tradutor
```

Depois, abra uma conversa nova.

## Usar

- "Quero traduzir o jogo em `D:\Jogos\MeuJogo` para português."
- "Traduz só o menu desse jogo."
- "Quantos tokens vou gastar para traduzir isso tudo?" (responde em faixa, antes de começar)

## Um exemplo de adaptação

> **Original:** "I used to be a banker, but I lost interest."
> **Direto:** "Eu era banqueiro, mas perdi o interesse." Some a graça: *interest* também é "juros".
> **Recomendação:** "Eu era banqueiro, mas o trabalho já não me rendia." *Render* serve para dinheiro e satisfação.
> **Alternativa:** "Larguei o banco: não via mais juros nenhum naquilo."

## O que já dá para fazer

As receitas orientam o Claude, que escreve o extrator de cada jogo na hora. **Tudo foi provado só nos arquivos, nunca com o jogo aberto.**

| Tipo de jogo | Situação |
| --- | --- |
| Com suporte a idiomas (ex.: Ren'Py) | Menu e diálogos saem e voltam |
| Binário com tamanhos (ex.: RPG Maker 2000/2003) | Menu e uma fala de teste saem e voltam |
| Texto comprimido (ex.: jogos de DOS) | Menu e história saem e voltam; fonte pode não ter acentos |
| Pacotes com correção por cima | Menu sai e volta |
| Menu aberto, história embaralhada | Falas de teste saem e voltam |

## Mandar a tradução para alguém

Peça "gera o zip para eu mandar". Quem recebe só precisa do próprio jogo: extrai o zip e clica em `INSTALAR.bat` (ou `DESINSTALAR.bat`). Não precisa de Claude nem de Python. O zip leva a tradução, não o jogo.

## Cuidados

- A checagem de ban vem primeiro, e "nenhum sinal de risco" não é garantia.
- Trabalhe numa cópia.
- Tradução e arquivos de jogo nunca entram neste repositório.
- Para passar o plugin adiante, gere o zip com `git archive --format=zip -o ..\tradutor.zip HEAD`. Não compacte a pasta inteira: ela pode ter cópias de jogos.

## Pastas

| Pasta | O que guarda |
| --- | --- |
| `skills/` | As instruções que o Claude segue |
| `scripts/` | Identificar, investigar, estimar e o patch |
| `knowledge/` | Tipos de tradução, adaptação, ban e patch |
| `tests/` | Testes (`python -m unittest discover -s tests`) |

## Limites conhecidos

- Só testado no Windows.
- Nenhum jogo traduzido foi testado aberto.
- Jogos com cifra, DRM ou anti-cheat ficam de fora.
- Imagens, vídeos e áudio com texto precisam de trabalho à parte.
- A estimativa de tokens é aproximada.

## Próximos passos

Ainda não existem: dicionário de adaptação, preparação de lotes, validador automático e agentes especializados.

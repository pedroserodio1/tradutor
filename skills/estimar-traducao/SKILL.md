---
name: estimar-traducao
description: Estima antes de traduzir quanto a tradução vai gastar. Use quando a pessoa perguntar "quanto vou gastar", "quantos tokens", "quantas sessões", "vai caber no meu plano" ou quanto custa traduzir um jogo, legenda ou arquivo; e sempre antes de começar uma tradução grande.
---

# Estimar a tradução

Rode (nunca chute números):

```
python "${CLAUDE_PLUGIN_ROOT}/scripts/estimar_tokens.py" --textos textos.json --campo texto --origem en --idioma pt-BR --menu-letras N
```

Sem os textos extraídos, use `--letras N` e avise que é bem mais incerto. `--menu-letras` é opcional.

## Como responder, em linguagem simples

- Diga o que foi **medido** (textos, repetidos, palavras, letras) e o que é **estimado** (tokens, sempre em faixa, leitura e escrita separadas).
- Mostre os cenários: só menu, um trecho piloto, tudo. Pergunte até onde ir.
- Dicas para gastar menos: modelo mais barato nas falas comuns, só a história principal, parar e retomar depois.

## Sessões de 5 horas

Não há número publicado de tokens por janela, nem no Claude nem no Codex, e há também limite semanal. **Não invente.** Faça um piloto:

1. A pessoa anota a % usada na tela de uso do app.
2. Traduza um trecho real, grande o bastante para gastar 3 pontos ou mais.
3. A pessoa anota a % de novo.
4. Rode com `--piloto-letras` (letras do trecho), `--piloto-porcento` (diferença) e, se quiser, `--piloto-porcento-semanal`.

O resultado muda com o modelo, o plano e outras conversas abertas.

# Dicionário de adaptação

Guarda como adaptar expressões que não funcionam ao pé da letra. É um JSON por par de idiomas, que você edita à mão.

- **Geral:** `geral/<origem>-<idioma>.json` (ex.: `en-pt-BR.json`), vale para qualquer projeto.
- **Do projeto:** `dicionario.json` na sua pasta de trabalho, no mesmo formato. **Vence o geral.** É onde ficam os seus termos para aquele jogo (nomes, lugares, bordões). Nunca vai para este repositório.

## Formato

```json
{
  "origem": "en",
  "idioma": "pt-BR",
  "verbetes": [
    {
      "expressao": "break a leg",
      "formas": ["break a leg!"],
      "sentido": "o que quer dizer",
      "contexto": "quem costuma dizer, em que situação, que armadilha tem",
      "opcoes": [{"texto": "Arrasa!", "quando": "quando usar esta opção"}],
      "manter_original": "quando é melhor não mudar"
    }
  ]
}
```

Só `formas` é opcional: outras maneiras de a expressão aparecer. A busca ignora maiúsculas e procura palavras inteiras.

Confira depois de editar:

```
python scripts/preparar_lotes.py conferir-dicionario dicionario.json
```

O dicionário sugere; quem decide continua sendo a pessoa.

## Contribuir com verbetes

Expressão comum do idioma, que apareceria em outros jogos, pode entrar no dicionário geral por PR. Termo de um jogo só, não. Veja [como contribuir](../knowledge/contribuir.md).

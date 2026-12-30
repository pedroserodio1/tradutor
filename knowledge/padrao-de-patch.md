# Padrão de patch

Por dentro cada jogo muda. Para quem usa, é sempre igual: o mesmo pacote e os mesmos quatro comandos.

## Comandos

```
python scripts/patch.py criar     --original PASTA --traduzido PASTA --info info.json --saida PACOTE
python scripts/patch.py verificar --jogo PASTA --patch PACOTE
python scripts/patch.py aplicar   --jogo PASTA --patch PACOTE
python scripts/patch.py desfazer  --jogo PASTA
```

## Pacote

Uma pasta ou um `.zip` com:

- `patch.json`: o que é e o que muda
- `dados/`: arquivos novos e diferenças
- `LEIA-ME.txt`: instruções simples no idioma de destino

```json
{
  "formato": 1,
  "jogo": { "nome": "Nome", "plataforma": "steam", "id": "000000", "versao": "opcional" },
  "idioma": "pt-BR",
  "versao_do_patch": "0.1.0",
  "operacoes": [
    { "tipo": "adicionar", "arquivo": "game/tl.rpy", "dados": "dados/0001", "sha256_final": "..." },
    { "tipo": "diferenca", "arquivo": "dados.bin", "dados": "dados/0002",
      "sha256_original": "...", "sha256_final": "..." },
    { "tipo": "configurar", "arquivo": "config.ini", "secao": "Geral", "chave": "Idioma", "valor": "pt-BR" }
  ]
}
```

| Tipo | Quando usar |
| --- | --- |
| `adicionar` | O motor lê arquivos soltos ou tem pasta de idioma. É a opção preferida, por não tocar no original |
| `diferenca` | O texto está dentro de um arquivo do jogo. Guarda só o que mudou |
| `configurar` | Falta apenas ativar o idioma em um arquivo de texto (INI) |

## A info (entrada do `criar`)

```json
{
  "jogo": { "nome": "Nome", "plataforma": "steam", "id": "000000" },
  "idioma": "pt-BR",
  "idioma_original": "en",
  "versao_do_patch": "0.1.0",
  "incluir": ["game/tl"],
  "ignorar": ["salvos", "*.log"],
  "gerados": { "game/x.rpy": ["game/x.rpyc"] },
  "configurar": [{ "arquivo": "config.ini", "secao": "Geral", "chave": "Idioma", "valor": "pt-BR" }],
  "requisitos": { "pagina_de_codigo": 1252 },
  "testado_no_jogo": false
}
```

Só `jogo.nome` e `idioma` são obrigatórios.

- `idioma_original`: de qual idioma foi traduzido. Sem ele, há um aviso.
- `ignorar`: nunca entra na comparação (saves, logs, cache). `*` e `?` valem; o nome de uma pasta vale para tudo dentro dela.
- `incluir`: se preenchida, **só** isso entra no patch; o resto que mudou é avisado. Use quando a cópia já foi aberta no jogo.
- `gerados`: arquivos que o jogo cria a partir de um arquivo nosso. O `desfazer` apaga também, mas só se não existiam antes. Para `.rpy`, o `.rpyc` é automático.
- `requisitos.pagina_de_codigo`: para jogos antigos cujos acentos dependem do idioma do Windows. Quem aplica em outro recebe um aviso.
- `.rpy` só é aceito com blocos `translate` e a linha `config.language`.

**Pasta raiz:** todos os caminhos partem da pasta de instalação do jogo (a que aparece em "Procurar arquivos locais" na Steam), com `/`. `--original` e `--traduzido` apontam para essa pasta. Se quem aplica apontar uma subpasta, o programa tenta subir até a raiz.

**Atualizar um patch já aplicado:** basta `aplicar` o novo. O antigo é desfeito e o novo aplicado. Se um arquivo mudou por fora depois do antigo, o programa para e pede `desfazer` antes.

## Limites conhecidos

- O patch não apaga arquivos do jogo.
- Instalador só para Windows; testado em pastas inventadas, não com jogo de verdade aberto.
- O instalador procura o jogo pela Steam ou pede a pasta; outras lojas, só pela pasta.

## Para quem recebe a tradução

Quem recebe não precisa da skill, do Claude, de Python nem de linha de comando. Precisa só ter o próprio jogo: **o pacote leva a tradução, nunca o jogo**.

`criar --distribuir` gera um `.zip` pronto para enviar:

```
Nome do jogo - Tradução pt-BR/
  INSTALAR.bat
  DESINSTALAR.bat
  LEIA-ME.txt
  patch/            patch.json, dados/ e o instalador
```

1. A pessoa extrai o zip e dá dois cliques em `INSTALAR.bat`.
2. O instalador procura o jogo nas bibliotecas da Steam pelo `id`. Se não achar, abre uma janela para escolher a pasta.
3. Confere a versão, avisa o que vai fazer, faz backup e aplica.
4. Termina dizendo, em linguagem simples, se deu certo ou o que fazer.

O instalador é **o mesmo para todos os jogos** e usa só o que vem no Windows (PowerShell 5.1). Por isso as diferenças são comprimidas em deflate puro, que o .NET lê sem ajuda. Ele segue todas as regras abaixo, inclusive a de anti-cheat, e não pede administrador sem necessidade.

- O Windows pode mostrar um aviso por ser um arquivo baixado da internet. O `LEIA-ME.txt` explica isso com honestidade e não manda desligar o antivírus.
- ROM ou ISO: o pacote inclui também um `.bps`, para usar em qualquer aplicador da comunidade, em qualquer sistema.
- Os textos do instalador ficam em um arquivo por idioma, porque o idioma de destino varia.

## Regras

1. **Nada de código no pacote.** O patch só descreve mudanças; nunca executa scripts.
2. **Conferir antes de tocar.** Se o `sha256_original` de qualquer arquivo não bater, nada é alterado: a versão do jogo é outra.
3. **Tudo ou nada.** Uma falha no meio desfaz o que já foi feito.
4. **Backup sempre**, em `.tradutor-backup/` na pasta do jogo, com registro para o `desfazer`.
5. **Caminhos só dentro da pasta do jogo.** Recusar caminho absoluto, `..` e atalhos que saiam dela.
6. **Anti-cheat bloqueia.** Se houver sinal de anti-cheat, recusar. Ver `risco-de-ban.md`.
7. **Sem conteúdo do jogo.** Se a diferença carregar grande parte do arquivo original, avisar na criação: o patch não deve ser publicado.
8. **Executável e DLL** exigem confirmação explícita (`--permitir-executavel`).

## Consoles e emuladores

A pasta do jogo dá lugar a um arquivo único (ROM ou ISO). O pacote continua igual, com uma operação `diferenca`. Para enviar a outras pessoas, exportar também em BPS, que os aplicadores da comunidade já usam.

## Atualização da Steam

Atualizar ou verificar os arquivos pela Steam pode apagar o patch. `verificar` diz qual é a situação: aplicado, não aplicado ou versão diferente.

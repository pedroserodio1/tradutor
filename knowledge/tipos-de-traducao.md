# Tipos de tradução

Antes de investigar do zero, veja se o jogo se parece com um destes. Se não se parecer, investigue e, no fim, acrescente o tipo aqui, sem nome nem texto do jogo.

**Honestidade:** o que há aqui foi provado só nos arquivos, **não com o jogo aberto**, com uma exceção: em um jogo que junta os tipos 4 e 5, o **menu** e as **primeiras falas da história** foram confirmados na tela, com acentos. Os outros tipos continuam sem essa prova.

## Regras para todos

1. Prefira **tradução externa** (arquivo novo). Só altere arquivo do jogo se não houver outro caminho.
2. Só reescreva um arquivo depois de **regravar sem mudanças e sair idêntico**, byte a byte.
3. **Achar o menu não quer dizer que achou a história.** Prove que o diálogo também sai e volta. Sem isso, a receita é **parcial**, e a pessoa precisa saber.
4. Teste com uma fala mais longa e uma mais curta que a original, e releia do disco.
5. Gere o patch **antes** de abrir a cópia no jogo (ou use `incluir`/`ignorar`).
6. Cifra de verdade, DRM ou chave escondida no executável: pare e explique. Não contorne.
7. Texto em imagem, vídeo e áudio fica fora até combinar com a pessoa.

## 1. Tradução externa (ex.: Ren'Py)

**Reconhecer:** o motor já aceita idiomas. No Ren'Py: pasta `renpy/`, arquivos `.rpa`/`.rpyc`, recurso `game/tl/`.

**Passos**
1. Ler `.rpa` e `.rpyc` sem executar nada do jogo.
2. Extrair falas, escolhas e textos de tela. Não confie só na marca `_()`: há textos em telas, em `show`, em `call screen`, no próprio motor (`renpy/common`) e em código.
3. Escrever `game/tl/<idioma>/*.rpy`: falas em `translate <idioma> <id>:`, menu e escolhas em `translate <idioma> strings:`.
4. Ativar com `define config.language`.
5. Conferir variáveis `[...]`, tags `{...}`, `%s`, originais repetidos e se um texto curto do menu também é uma fala.
6. Ver se a fonte tem os acentos; se não, colocar outra com o mesmo caminho em `game/tl/<idioma>/`.

**Prova obrigatória:** recalcular o identificador de **todas** as falas e bater com o do jogo; gerar falas de teste (com variável, tag, aspas, id repetido) e reler iguais.

**Patch:** `adicionar`. O `.rpyc` que o jogo cria é apagado no `desfazer`.

**Riscos:** identificador errado deixa a fala no idioma original; a regra do id pode mudar entre versões do motor; campos como nome do jogador podem não aceitar acento.

## 2. Reescrita de binário com tamanhos (ex.: RPG Maker 2000/2003)

**Reconhecer:** `RPG_RT.ldb`, `.lmu`. Em geral: blocos `id, tamanho, dados`, sem pasta de idioma.

**Passos**
1. Confirmar os cabeçalhos (`LcfDataBase`, `LcfMapUnit`). A documentação do EasyRPG descreve os campos.
2. Desmontar até os comandos de evento e **regravar sem mudar**.
3. Detectar a codificação de origem (japonês cp932, ocidental cp1252). Guardar bytes estranhos como `hex:`.
4. Trocar o texto e recalcular **todos** os tamanhos, inclusive o campo à parte com o tamanho da lista de comandos.
5. Conferir fonte e limite de colunas. Mensagens centralizadas com espaços precisam ser recalculadas.
6. Nunca traduzir nome de arquivo, variável ou evento usado como referência.

**Prova obrigatória:** 100% dos arquivos idênticos na ida e volta; alterar uma fala de um mapa e reler só ela mudada.

**Patch:** `diferenca`, uma por arquivo alterado.

**Riscos:** tamanho errado corrompe o arquivo; acentos dependem da página de código do Windows (preencha `requisitos.pagina_de_codigo`); menus que são imagem.

## 3. Texto comprimido com índice separado (ex.: jogo de DOS)

**Reconhecer:** abrir os arquivos só mostra ruído; há um trio dados + índice + tabela. Uma tabela de 512 a 1024 bytes com pares de números pequenos sugere árvore de Huffman.

**Passos**
1. Testar a hipótese: ordem dos bits e direção, até sair texto legível.
2. Se precisar, **ler** o executável (sem rodar nem alterar) para achar limites: vagas do índice, blocos, tamanho na memória.
3. Decodificar tudo e regravar sem mudar.
4. Anexar os textos novos no fim e reapontar o índice: nada anda de lugar e o patch fica pequeno.
5. Fonte sem acento: desenhar o acento em **todas** as fontes usadas (opção parada e selecionada podem usar fontes diferentes). Faltando espaço, escolher palavras que não precisem.
6. Gerar uma imagem simulando as telas para achar acento ruim e texto cortado.

**Prova obrigatória:** ida e volta idêntica; ler a cópia traduzida com as mesmas regras do jogo e confirmar que só mudaram os textos pretendidos; ensaiar o texto da história mais longo para ver se cabe.

**Patch:** `diferenca`. O tamanho pode mudar.

**Riscos:** o limite real está no código, não no maior texto original; passar dele pode corromper a memória; listas de teclas e palavras que o jogador digita não podem ser traduzidas sem cuidado; o jogo grava saves na própria pasta (use `ignorar`).

## 4. Pacote de correção com prioridade sobre o principal

**Reconhecer:** poucos arquivos enormes e versões `_patch` bem menores.

**Passos**
1. Ler o índice dos pacotes e confirmar que o `_patch` tem prioridade.
2. Procurar o texto em todas as cópias e usar a versão do pacote de correção; a antiga, no pacote grande, não vale.
3. Gravar só no `_patch`; os pacotes grandes ficam intactos.

**Prova obrigatória:** ida e volta idêntica do pacote; reler e confirmar que os outros arquivos não mudaram.

**Patch:** `diferenca` no `_patch`.

**Riscos:** prioridade confirmada na tela só em um jogo; outro mod no mesmo arquivo conflita; um arquivo de texto inteiro copiado para o pacote leva texto original junto (o `criar` avisa).

## 5. Menu aberto, história embaralhada

Costuma vir junto com o tipo 4.

**Reconhecer:** o menu está em texto aberto (ex.: JSON), mas procurar uma frase da história não acha nada. No arquivo suspeito, um trecho meio legível se repete no começo, e os bytes coincidem muito mais em distâncias múltiplas de 16 (ou outro período curto). Isso indica um padrão fixo somado (ou XOR) ao conteúdo.

**Passos**
1. Confirmar o período contando coincidências em várias distâncias.
2. Deduzir o padrão **pelo próprio arquivo** (onde o conteúdo era zero, o padrão aparece). Nada tirado do executável, e nada de gravar o padrão no repositório.
3. Desembaralhar na cópia e entender o formato: blocos, comandos, onde começa e termina cada texto.
4. Embaralhar de volta e **regravar idêntico**.
5. Ao mudar o tamanho de um texto, corrigir rótulos, tabela de blocos e ponteiros, respeitando o alinhamento. Comparar o mesmo script em dois idiomas mostra o que é estrutura.

**Prova obrigatória:** ida e volta idêntica; uma fala maior e outra menor, com os rótulos apontando para os mesmos comandos e os outros blocos iguais.

**Patch:** `diferenca`, na versão do arquivo que o jogo realmente usa.

**Limite:** se for cifra de verdade, DRM ou chave escondida no executável, **pare e explique**. Antes de desembaralhar, conte à pessoa o que achou e peça o ok.

**Vídeos:** a legenda da abertura pode estar em um arquivo próprio, fora da história e do menu. Procure-a à parte e avise a pessoa de que o vídeo continua no idioma original até lá.

**Riscos:** saves antigos podem guardar posições antigas; não se sabe o limite de linhas na tela sem abrir o jogo.

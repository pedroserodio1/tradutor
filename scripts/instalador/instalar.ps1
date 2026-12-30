# Instalador de traducoes. E o mesmo para todos os jogos.
#
# - So usa o que vem no Windows (PowerShell 5.1). Nao baixa nada, nao abre o jogo.
# - Confere tudo antes de tocar no jogo, guarda os originais e sabe desfazer.
# - Segue as mesmas regras e o mesmo registro de scripts/patch.py: mude os dois juntos.
# - Este arquivo e so ASCII; os textos ficam em textos.json, por idioma.
#
# Codigo de saida: 0 = certo; 1 = nao deu; 2 = uso errado; 3 = anti-cheat.
param(
    [ValidateSet('aplicar', 'desfazer', 'verificar')][string]$Acao = 'aplicar',
    [string]$Jogo = '',
    [switch]$Silencioso,
    [switch]$PermitirExecutavel,
    [string]$PastaSteam = ''
)

Set-StrictMode -Version 2.0
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = New-Object Text.UTF8Encoding($false) } catch { }

$MB = 1048576
$RESERVADO = '.tradutor-'
$EXECUTAVEIS = '.exe .dll .sys .com .bat .cmd .ps1 .scr .msi .vbs .asi .ocx .cpl .drv .pif .lnk .hta .reg .wsf .jse .vbe .jar .js .mjs .lua .rb .py .pyc .pyo .pyd .rpyc .rpym .rpymc .so .dylib'.Split(' ')
$PASTA_PATCH = [IO.Path]::GetDirectoryName($PSScriptRoot)
$UTF8 = New-Object Text.UTF8Encoding($false, $true)
$script:Codigo = 1
$script:PermitirExe = [bool]$PermitirExecutavel
$script:Info = $null

# --- Textos e erros ---------------------------------------------------------
$TEXTOS = [IO.File]::ReadAllText([IO.Path]::Combine($PSScriptRoot, 'textos.json'), $UTF8) | ConvertFrom-Json

function T([string]$chave, [hashtable]$valores = @{}) {
    $t = [string]$TEXTOS.$chave
    $todos = @{ instalar = $TEXTOS.arquivo_instalar; desinstalar = $TEXTOS.arquivo_desinstalar }
    foreach ($k in $valores.Keys) { $todos[$k] = $valores[$k] }
    foreach ($k in $todos.Keys) { $t = $t.Replace('{' + $k + '}', [string]$todos[$k]) }
    return $t
}

function Falhar([string]$chave, [hashtable]$valores = @{}, [int]$codigo = 1) {
    $script:Codigo = $codigo
    throw (New-Object InvalidOperationException((T $chave $valores)))
}

function Exigir($ok, [string]$motivo) {
    if (-not $ok) { Falhar 'pacote_invalido' @{ motivo = $motivo } }
}

function Campo($obj, [string]$nome, $padrao = $null) {
    if ($null -eq $obj) { return $padrao }
    $p = $obj.PSObject.Properties[$nome]
    if ($null -eq $p -or $null -eq $p.Value) { return $padrao }
    return , $p.Value
}

function Lista($obj, [string]$nome) {
    $r = New-Object Collections.Generic.List[object]
    $p = $null
    if ($null -ne $obj) { $p = $obj.PSObject.Properties[$nome] }
    if ($null -ne $p -and $null -ne $p.Value) { foreach ($x in $p.Value) { $r.Add($x) } }
    return , $r
}

# --- Caminhos e arquivos ----------------------------------------------------
function Caminho-Seguro($rel) {
    if ($rel -isnot [string] -or $rel.Length -eq 0 -or $rel.Length -gt 1000) { return $false }
    if ($rel -match '[\x00-\x1f<>:"|?*\\]') { return $false }
    foreach ($p in $rel.Split('/')) {
        if ($p -eq '' -or $p -eq '.' -or $p -eq '..' -or $p.EndsWith('.') -or $p.EndsWith(' ')) { return $false }
        if ($p -match '^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)') { return $false }
        if ($p.ToLowerInvariant().StartsWith($RESERVADO)) { return $false }
    }
    return $true
}

function Existe([string]$p) { return ([IO.File]::Exists($p) -or [IO.Directory]::Exists($p)) }

function Eh-Atalho([string]$p) {
    if (-not (Existe $p)) { return $false }
    return (([IO.File]::GetAttributes($p) -band [IO.FileAttributes]::ReparsePoint) -ne 0)
}

function Resolver([string]$raiz, [string]$rel) {
    Exigir (Caminho-Seguro $rel) $rel
    $atual = $raiz
    foreach ($p in $rel.Split('/')) {
        $atual = [IO.Path]::Combine($atual, $p)
        Exigir (-not (Eh-Atalho $atual)) $rel
    }
    return $atual
}

function Obter-Hash([string]$p) {
    $s = [Security.Cryptography.SHA256]::Create()
    $f = New-Object IO.FileStream($p, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::ReadWrite, $MB)
    try { return [BitConverter]::ToString($s.ComputeHash($f)).Replace('-', '').ToLowerInvariant() }
    finally { $f.Dispose(); $s.Dispose() }
}

function Hash-Bytes([byte[]]$b) {
    $s = [Security.Cryptography.SHA256]::Create()
    try { return [BitConverter]::ToString($s.ComputeHash($b)).Replace('-', '').ToLowerInvariant() }
    finally { $s.Dispose() }
}

function Apagar-Pasta([string]$p) {
    $nome = [IO.Path]::GetFileName($p)
    if ($nome.StartsWith($RESERVADO) -and [IO.Directory]::Exists($p) -and -not (Eh-Atalho $p)) {
        foreach ($f in [IO.Directory]::GetFiles($p, '*', [IO.SearchOption]::AllDirectories)) {
            [IO.File]::SetAttributes($f, [IO.FileAttributes]::Normal)
        }
        [IO.Directory]::Delete($p, $true)
    }
}

function Novo-Jogo([string]$caminho) {
    $p = [IO.Path]::GetFullPath($caminho.Trim('"'))
    if ([IO.File]::Exists($p)) {
        $raiz = [IO.Path]::GetDirectoryName($p); $arquivo = [IO.Path]::GetFileName($p); $final = "-$arquivo"
    }
    elseif ([IO.Directory]::Exists($p)) {
        $raiz = $p; $arquivo = $null; $final = ''
        if ($raiz.Length -gt 3) { $raiz = $raiz.TrimEnd('\') }
    }
    else { Falhar 'nao_existe' @{ pasta = $p } 2 }
    $j = @{
        raiz = $raiz; arquivo = $arquivo
        backup = [IO.Path]::Combine($raiz, $RESERVADO + 'backup' + $final)
        preparo = [IO.Path]::Combine($raiz, $RESERVADO + 'preparo' + $final)
    }
    $j.registro = [IO.Path]::Combine($j.backup, 'registro.json')
    Exigir (-not (Eh-Atalho $j.backup) -and -not (Eh-Atalho $j.preparo)) $RESERVADO
    return $j
}

# --- Anti-cheat -------------------------------------------------------------
function Checar-Anticheat([string]$pasta) {
    $raiz = $pasta
    $m = [regex]::Match($pasta, '^(.*\\steamapps\\common\\[^\\]+)', 'IgnoreCase')
    if ($m.Success) { $raiz = $m.Groups[1].Value }
    $regras = [IO.File]::ReadAllText([IO.Path]::Combine($PSScriptRoot, 'anticheat.json'), $UTF8) | ConvertFrom-Json
    $padroes = foreach ($p in $regras.produtos) { '(?:' + $p.padrao + ')' }
    $tudo = New-Object regex(($padroes -join '|'))
    $fila = New-Object Collections.Generic.Stack[string]
    $fila.Push($raiz)
    while ($fila.Count -gt 0) {
        $atual = $fila.Pop()
        try { $itens = [IO.Directory]::GetFileSystemEntries($atual) }
        catch { Falhar 'anticheat_incerto' @{ pasta = $atual } }
        foreach ($i in $itens) {
            $rel = $i.Substring($raiz.TrimEnd('\').Length + 1).Replace('\', '/').ToLowerInvariant()
            if ($tudo.IsMatch($rel)) {
                foreach ($p in $regras.produtos) {
                    if ([regex]::IsMatch($rel, $p.padrao)) { Falhar 'anticheat' @{ nome = $p.nome } 3 }
                }
            }
            if ([IO.Directory]::Exists($i) -and -not (Eh-Atalho $i)) { $fila.Push($i) }
        }
    }
}

# --- Codigo no pacote -------------------------------------------------------
$RPY_TEXTO = '"(?:[^"\\]|\\.)*"'
$RPY_NOME = '[A-Za-z_][A-Za-z0-9_]*'
$RPY_COMANDOS = 'python init label jump call return if elif else while for show scene hide with play queue stop pause image define default screen style transform menu translate window nvl voice early rpy testcase camera layeredimage import from old new on at add use expression renpy input extend_python'.Split(' ')

function Rpy-VariaveisSimples([string]$texto) {
    $t = $texto.Replace('[[', '')
    $i = 0
    while ($true) {
        $i = $t.IndexOf('[', $i)
        if ($i -lt 0) { return $true }
        $nivel = 0; $j = $i
        while ($j -lt $t.Length) {
            if ($t[$j] -eq '[') { $nivel++ } elseif ($t[$j] -eq ']') { $nivel-- }
            if ($nivel -eq 0) { break }
            $j++
        }
        if ($nivel -ne 0) { return $false }
        if ($t.Substring($i + 1, $j - $i - 1) -cnotmatch "^$RPY_NOME(?:\.$RPY_NOME|\[[A-Za-z0-9_]+\])*(?:![a-z]+)?(?::[A-Za-z0-9_.,<>^+-]*)?$") { return $false }
        $i = $j + 1
    }
}

function Rpy-Recusa([string]$arquivo) {
    try { $texto = $UTF8.GetString([IO.File]::ReadAllBytes($arquivo)) } catch { return 'UTF-8' }
    if ($texto.StartsWith([string][char]0xFEFF, [StringComparison]::Ordinal)) { $texto = $texto.Substring(1) }
    $bloco = ''; $n = 0
    foreach ($linha in $texto.Replace("`r`n", "`n").Split("`n")) {
        $n++
        if ($linha -match '[\x00-\x09\x0b-\x1f\x7f\x85\u2028\u2029]') { return "$n" }
        if ($linha -match '^ *(#.*)?$') { continue }
        if (-not $linha.StartsWith(' ')) {
            $m = [regex]::Match($linha, "^translate $RPY_NOME ($RPY_NOME(?:\.$RPY_NOME)*) *: *(#.*)?$")
            if ($m.Success -and @('python', 'style') -cnotcontains $m.Groups[1].Value) {
                if ($m.Groups[1].Value -ceq 'strings') { $bloco = 'textos' } else { $bloco = 'falas' }
                continue
            }
            if ($linha -cmatch "^define config\.language = ($RPY_TEXTO|None) *(#.*)?$") { $bloco = ''; continue }
            return "$n"
        }
        if ($bloco -eq 'textos') {
            $m = [regex]::Match($linha, "^ +(old|new) ($RPY_TEXTO) *(#.*)?$")
            if (-not $m.Success) { return "$n" }
            if ($m.Groups[1].Value -ceq 'new' -and -not (Rpy-VariaveisSimples $m.Groups[2].Value)) { return "$n" }
        }
        elseif ($bloco -eq 'falas') {
            if ($linha -cmatch "^ +(pass|nvl clear|voice sustain|voice $RPY_TEXTO) *(#.*)?$") { continue }
            $m = [regex]::Match($linha, "^ +(?:($RPY_NOME(?:\.$RPY_NOME)*)((?: +-?$RPY_NOME)*) +)?($RPY_TEXTO)(?: +nointeract)?(?: +with +$RPY_NOME)? *(#.*)?$")
            if (-not $m.Success -or $RPY_COMANDOS -ccontains $m.Groups[1].Value) { return "$n" }
            if (-not (Rpy-VariaveisSimples $m.Groups[3].Value)) { return "$n" }
        }
        else { return "$n" }
    }
    return ''
}

function Perguntar([string]$texto) {
    if ($Silencioso) { return $true }
    $r = Read-Host $texto
    return ($r.Trim().ToUpperInvariant().StartsWith((T 'letra_sim').ToUpperInvariant()))
}

function Checar-Codigo([string]$arquivo, $novo) {
    $ext = [IO.Path]::GetExtension($arquivo).ToLowerInvariant()
    if ($ext -eq '.rpy') {
        if ($novo) {
            $r = Rpy-Recusa $novo
            Exigir ($r -eq '') "${arquivo}: $r"
        }
        return
    }
    $suspeito = $EXECUTAVEIS -contains $ext
    if ($novo -and -not $suspeito) {
        $f = [IO.File]::OpenRead($novo)
        try { $suspeito = ($f.ReadByte() -eq 0x4D -and $f.ReadByte() -eq 0x5A) } finally { $f.Dispose() }
    }
    if ($suspeito -and -not $script:PermitirExe) {
        if ($Silencioso) { Falhar 'executavel_bloqueado' @{ arquivo = $arquivo } }
        Write-Host (T 'executavel' @{ arquivo = $arquivo })
        if (-not (Perguntar (T 'confirmar'))) { Falhar 'cancelado' }
        $script:PermitirExe = $true
    }
}

# --- Pacote -----------------------------------------------------------------
function Eh-Inteiro($n) { return ($n -is [int] -or $n -is [long]) }

function Ler-Pacote {
    $p = [IO.Path]::Combine($PASTA_PATCH, 'patch.json')
    Exigir ([IO.File]::Exists($p)) 'patch.json'
    $bruto = [IO.File]::ReadAllBytes($p)
    $script:PatchHash = Hash-Bytes $bruto
    try { $i = $UTF8.GetString($bruto).TrimStart([char]0xFEFF) | ConvertFrom-Json } catch { Exigir $false 'patch.json' }
    Exigir ((Campo $i 'formato') -eq 1) 'formato'
    Exigir ((Campo (Campo $i 'jogo') 'nome') -is [string]) 'jogo'
    Exigir ((Campo $i 'idioma') -is [string]) 'idioma'
    $ops = Lista $i 'operacoes'
    Exigir ($ops.Count -gt 0) 'operacoes'
    $vistos = @{}
    $gerados = @{}
    foreach ($op in $ops) {
        $tipo = Campo $op 'tipo'; $arq = Campo $op 'arquivo'
        Exigir (@('adicionar', 'diferenca', 'configurar') -ccontains $tipo) 'tipo'
        Exigir (Caminho-Seguro $arq) "$arq"
        Exigir (-not $vistos.ContainsKey($arq) -or ($vistos[$arq] -eq 'configurar' -and $tipo -eq 'configurar')) $arq
        $vistos[$arq] = $tipo
        if ($tipo -eq 'configurar') {
            foreach ($c in 'secao', 'chave', 'valor') {
                $v = Campo $op $c
                Exigir ($v -is [string] -and $v -notmatch '[\r\n\x00]') $arq
            }
            Exigir ($op.secao -notmatch '[\[\]]' -and $op.secao -ceq $op.secao.Trim()) $arq
            Exigir ($op.chave -match '^[^;#=\[\s]([^=]*[^=\s])?$') $arq
            continue
        }
        Exigir ((Campo $op 'dados') -cmatch '^dados/[0-9]{4,}$') $arq
        Exigir ((Campo $op 'sha256_final') -cmatch '^[0-9a-f]{64}$') $arq
        Exigir ((Eh-Inteiro (Campo $op 'tamanho_final')) -and $op.tamanho_final -ge 0) $arq
        if ($tipo -eq 'diferenca') { Exigir ((Campo $op 'sha256_original') -cmatch '^[0-9a-f]{64}$') $arq }
        $g = Lista $op 'gerados'
        Exigir ($g.Count -eq 0 -or $tipo -eq 'adicionar') $arq
        foreach ($x in $g) { Exigir (Caminho-Seguro $x) "$x"; $gerados[$x] = 1 }
    }
    foreach ($x in $gerados.Keys) { Exigir (-not $vistos.ContainsKey($x)) $x }
    foreach ($c in (Lista $i 'conferir')) {
        Exigir (Caminho-Seguro (Campo $c 'arquivo')) 'conferir'
        $h = Campo $c 'sha256'
        Exigir ($null -eq $h -or $h -cmatch '^[0-9a-f]{64}$') 'conferir'
    }
    $script:Info = $i
    $script:Ops = $ops
}

function Dados-Do-Pacote([string]$nome) {
    $p = [IO.Path]::Combine($PASTA_PATCH, $nome.Replace('/', '\'))
    Exigir ([IO.File]::Exists($p) -and -not (Eh-Atalho $p)) $nome
    return $p
}

# --- INI (mesma logica de scripts/_ini.py) ----------------------------------
function Ini-Abrir([byte[]]$b) {
    $boms = @(
        @{ bom = [byte[]](0xEF, 0xBB, 0xBF); cod = $UTF8 },
        @{ bom = [byte[]](0xFF, 0xFE); cod = (New-Object Text.UnicodeEncoding($false, $false, $true)) },
        @{ bom = [byte[]](0xFE, 0xFF); cod = (New-Object Text.UnicodeEncoding($true, $false, $true)) })
    foreach ($x in $boms) {
        $n = $x.bom.Length
        if ($b.Length -ge $n -and [BitConverter]::ToString($b, 0, $n) -eq [BitConverter]::ToString($x.bom)) {
            return @{ bom = $x.bom; cod = $x.cod; texto = $x.cod.GetString($b, $n, $b.Length - $n) }
        }
    }
    try { return @{ bom = [byte[]]@(); cod = $UTF8; texto = $UTF8.GetString($b) } }
    catch {
        $latin = [Text.Encoding]::GetEncoding(28591, (New-Object Text.EncoderExceptionFallback), (New-Object Text.DecoderExceptionFallback))
        return @{ bom = [byte[]]@(); cod = $latin; texto = $latin.GetString($b) }
    }
}

function Ini-Linhas([string]$texto) {
    $r = New-Object Collections.Generic.List[string]
    foreach ($m in [regex]::Matches($texto, '[^\r\n]*(?:\r\n|\n|\r)|[^\r\n]+')) { $r.Add($m.Value) }
    return , $r
}

$INI_CHAVE = '^([ \t]*)([^;#=\[\s][^=]*?)([ \t]*=[ \t]*)(.*)$'

function Ini-Localizar($linhas, [string]$secao, [string]$chave) {
    $dentro = ($secao -eq ''); $inserir = -1
    if ($dentro) { $inserir = 0 }
    for ($i = 0; $i -lt $linhas.Count; $i++) {
        $corpo = $linhas[$i].TrimEnd("`r", "`n")
        $m = [regex]::Match($corpo, '^[ \t]*\[([^\]]*)\]')
        if ($m.Success) {
            if ($dentro) { break }
            $dentro = ($secao -ne '' -and $m.Groups[1].Value.Trim().ToLowerInvariant() -ceq $secao.ToLowerInvariant())
            if ($dentro) { $inserir = $i + 1 }
            continue
        }
        if (-not $dentro) { continue }
        if ($corpo.Trim() -ne '') { $inserir = $i + 1 }
        $m = [regex]::Match($corpo, $INI_CHAVE)
        if ($m.Success -and $m.Groups[2].Value.ToLowerInvariant() -ceq $chave.ToLowerInvariant()) { return @{ i = $i; inserir = $inserir } }
    }
    return @{ i = -1; inserir = $inserir }
}

function Ini-Ler([byte[]]$b, [string]$secao, [string]$chave) {
    $linhas = Ini-Linhas (Ini-Abrir $b).texto
    $l = Ini-Localizar $linhas $secao $chave
    if ($l.i -lt 0) { return $null }
    return [regex]::Match($linhas[$l.i].TrimEnd("`r", "`n"), $INI_CHAVE).Groups[4].Value
}

function Ini-Trocar([byte[]]$b, [string]$secao, [string]$chave, $valor) {
    $a = Ini-Abrir $b
    $linhas = Ini-Linhas $a.texto
    $quebra = "`n"
    if ($a.texto.Contains("`r`n") -or -not $a.texto.Contains("`n")) { $quebra = "`r`n" }
    $l = Ini-Localizar $linhas $secao $chave
    if ($l.i -ge 0 -and $null -eq $valor) { $linhas.RemoveAt($l.i) }
    elseif ($l.i -ge 0) {
        $corpo = $linhas[$l.i].TrimEnd("`r", "`n")
        $m = [regex]::Match($corpo, $INI_CHAVE)
        $linhas[$l.i] = $m.Groups[1].Value + $m.Groups[2].Value + $m.Groups[3].Value + $valor + $linhas[$l.i].Substring($corpo.Length)
    }
    elseif ($null -ne $valor) {
        $onde = $l.inserir
        $novas = New-Object Collections.Generic.List[string]
        if ($onde -lt 0) { $onde = $linhas.Count; $novas.Add("[$secao]$quebra") }
        $novas.Add("$chave=$valor$quebra")
        if ($onde -gt 0 -and $linhas[$onde - 1] -notmatch '[\r\n]$') { $linhas[$onde - 1] += $quebra }
        $linhas.InsertRange($onde, $novas)
    }
    $corpo = $a.cod.GetBytes([string]::Concat($linhas.ToArray()))
    $r = New-Object byte[] ($a.bom.Length + $corpo.Length)
    [Array]::Copy($a.bom, 0, $r, 0, $a.bom.Length)
    [Array]::Copy($corpo, 0, $r, $a.bom.Length, $corpo.Length)
    return , $r
}

# --- Situacao ---------------------------------------------------------------
function Achar-Pasta([string]$caminho) {
    $j = Novo-Jogo $caminho
    if ($j.arquivo) {
        if ($Ops.Count -ne 1 -or $Ops[0].tipo -ne 'diferenca') { Falhar 'precisa_pasta' @{} 2 }
        return $j
    }
    $precisa = $null
    foreach ($op in $Ops) { if ($op.tipo -ne 'adicionar') { $precisa = $op.arquivo; break } }
    if (-not $precisa) { foreach ($c in (Lista $Info 'conferir')) { $precisa = $c.arquivo; break } }
    if ($precisa -and -not [IO.File]::Exists([IO.Path]::Combine($j.raiz, $precisa.Replace('/', '\')))) {
        $pastas = $precisa.Split('/')
        for ($i = 1; $i -lt $pastas.Length; $i++) {
            $final = '\' + (($pastas[0..($i - 1)]) -join '\')
            if ($j.raiz.EndsWith($final, [StringComparison]::OrdinalIgnoreCase)) {
                $acima = $j.raiz.Substring(0, $j.raiz.Length - $final.Length)
                if ($acima.Length -gt 2 -and [IO.File]::Exists([IO.Path]::Combine($acima, $precisa.Replace('/', '\')))) { return (Novo-Jogo $acima) }
            }
        }
    }
    return $j
}

function Bytes-Da-Fonte($fonte) {
    if ($fonte -is [string]) { return , [IO.File]::ReadAllBytes($fonte) }
    return , [byte[]]$fonte.dados
}

function Montar-Alvos($j, $virtual) {
    $ordem = New-Object Collections.Generic.List[object]
    $porNome = @{}
    foreach ($op in $Ops) {
        $rel = $op.arquivo
        if ($j.arquivo) { $rel = $j.arquivo }
        if (-not $porNome.ContainsKey($rel)) {
            $porNome[$rel] = @{ arquivo = $rel; tipo = $op.tipo; ops = (New-Object Collections.Generic.List[object]); ajustes = @() }
            $ordem.Add($porNome[$rel])
        }
        $porNome[$rel].ops.Add($op)
    }
    foreach ($a in $ordem) {
        $a.caminho = Resolver $j.raiz $a.arquivo
        $ocupado = $false; $fonte = $null
        if ($null -ne $virtual -and $virtual.ContainsKey($a.arquivo)) { $fonte = $virtual[$a.arquivo] }
        elseif ([IO.File]::Exists($a.caminho)) { $fonte = $a.caminho }
        else { $ocupado = [IO.Directory]::Exists($a.caminho) }
        $a.fonte = $fonte; $a.sha = $null
        if ($fonte -is [string]) { $a.sha = Obter-Hash $fonte } elseif ($null -ne $fonte) { $a.sha = Hash-Bytes $fonte.dados }
        $op = $a.ops[0]
        if ($a.tipo -eq 'configurar') {
            if ($null -eq $fonte) { $a.situacao = 'versao'; continue }
            $b = Bytes-Da-Fonte $fonte
            $a.situacao = 'aplicado'
            foreach ($o in $a.ops) {
                $v = Ini-Ler $b $o.secao $o.chave
                if ($null -eq $v) { $v = '' }
                if ($v.Trim() -cne $o.valor.Trim()) { $a.situacao = 'falta' }
            }
        }
        elseif ($a.sha -eq $op.sha256_final) { $a.situacao = 'aplicado' }
        elseif ($a.tipo -eq 'adicionar') {
            if ($null -ne $fonte -or $ocupado) { $a.situacao = 'ocupado' } else { $a.situacao = 'falta' }
        }
        elseif ($a.sha -eq $op.sha256_original) { $a.situacao = 'falta' }
        else { $a.situacao = 'versao' }
    }
    return , $ordem
}

function Checar-Referencias($j) {
    foreach ($c in (Lista $Info 'conferir')) {
        $p = Resolver $j.raiz $c.arquivo
        $h = Campo $c 'sha256'
        if (-not [IO.File]::Exists($p) -or ($h -and (Obter-Hash $p) -ne $h)) { return $c.arquivo }
    }
    return $null
}

# --- Backup e desfazer ------------------------------------------------------
function Gravar-Registro([string]$caminho, $dados) {
    $tmp = "$caminho.tmp"
    [IO.File]::WriteAllText($tmp, ($dados | ConvertTo-Json -Depth 8), (New-Object Text.UTF8Encoding($false)))
    if ([IO.File]::Exists($caminho)) { [IO.File]::Replace($tmp, $caminho, [NullString]::Value) }
    else { [IO.File]::Move($tmp, $caminho) }
}

function Ler-Registro($j) {
    $r = $null
    try { $r = [IO.File]::ReadAllText($j.registro, $UTF8) | ConvertFrom-Json } catch { }
    $ok = ((Campo $r 'formato') -eq 1 -and @('aplicando', 'aplicado') -ccontains (Campo $r 'estado'))
    foreach ($i in (Lista $r 'arquivos')) {
        $ok = $ok -and (Caminho-Seguro (Campo $i 'arquivo')) -and (Campo $i 'sha256_final') -cmatch '^[0-9a-f]{64}$'
        foreach ($g in (Lista $i 'gerados')) { $ok = $ok -and (Caminho-Seguro $g) }
        $o = Campo $i 'original'
        if ($null -ne $o) { $ok = $ok -and $o -cmatch '^originais/[0-9]{4,}$' -and (Campo $i 'sha256_original') -cmatch '^[0-9a-f]{64}$' }
    }
    foreach ($p in (Lista $r 'pastas_criadas')) { $ok = $ok -and (Caminho-Seguro $p) }
    if (-not $ok) { Falhar 'backup_danificado' @{ arquivo = 'registro.json' } }
    return $r
}

function Planejar-Restauro($j, $r) {
    $trocas = New-Object Collections.Generic.List[object]
    $mantidos = New-Object Collections.Generic.List[object]
    $itens = Lista $r 'arquivos'
    for ($n = $itens.Count - 1; $n -ge 0; $n--) {
        $i = $itens[$n]
        $alvo = Resolver $j.raiz $i.arquivo
        $atual = $null
        if ([IO.File]::Exists($alvo)) { $atual = Obter-Hash $alvo }
        $original = Campo $i 'original'
        $ajustes = Lista $i 'ajustes'
        if ($null -eq $original) {
            if ($null -ne $atual -and $atual -ne $i.sha256_final) { $mantidos.Add($i.arquivo); continue }
            foreach ($g in (Lista $i 'gerados')) {
                $p = Resolver $j.raiz $g
                if ([IO.File]::Exists($p)) { $trocas.Add(@{ acao = 'apagar'; rel = $g; alvo = $p; fonte = $null }) }
            }
            if ($null -ne $atual) { $trocas.Add(@{ acao = 'apagar'; rel = $i.arquivo; alvo = $alvo; fonte = $null }) }
        }
        elseif ($atual -eq $i.sha256_original) { continue }
        elseif ($null -eq $atual -or $atual -eq $i.sha256_final) {
            $g = [IO.Path]::Combine($j.backup, $original.Replace('/', '\'))
            if (-not [IO.File]::Exists($g) -or (Obter-Hash $g) -ne $i.sha256_original) { Falhar 'backup_danificado' @{ arquivo = $i.arquivo } }
            $trocas.Add(@{ acao = 'voltar'; rel = $i.arquivo; alvo = $alvo; fonte = $g })
        }
        elseif ($ajustes.Count -gt 0) {
            $b = [IO.File]::ReadAllBytes($alvo)
            for ($k = $ajustes.Count - 1; $k -ge 0; $k--) {
                $b = Ini-Trocar $b $ajustes[$k].secao $ajustes[$k].chave (Campo $ajustes[$k] 'valor_anterior')
            }
            $trocas.Add(@{ acao = 'ajustar'; rel = $i.arquivo; alvo = $alvo; fonte = @{ dados = $b } })
        }
        else { $mantidos.Add($i.arquivo) }
    }
    return @{ trocas = $trocas; mantidos = $mantidos }
}

function Restaurar($j, $r, $trocas) {
    foreach ($t in $trocas) {
        if ($t.acao -eq 'apagar') { [IO.File]::Delete($t.alvo) }
        elseif ($t.acao -eq 'voltar') {
            if ([IO.File]::Exists($t.alvo)) { [IO.File]::Delete($t.alvo) }
            [IO.File]::Move($t.fonte, $t.alvo)
        }
        else { [IO.File]::WriteAllBytes($t.alvo, $t.fonte.dados) }
    }
    $pastas = Lista $r 'pastas_criadas'
    for ($n = $pastas.Count - 1; $n -ge 0; $n--) {
        try { [IO.Directory]::Delete((Resolver $j.raiz $pastas[$n]), $false) } catch { }
    }
}

function Fazer-Desfazer([string]$caminho) {
    $j = Novo-Jogo $caminho
    if (-not [IO.File]::Exists($j.registro) -and -not $j.arquivo) {
        $acima = $j.raiz
        for ($n = 0; $n -lt 4; $n++) {
            $acima = [IO.Path]::GetDirectoryName($acima)
            if (-not $acima) { break }
            if ([IO.File]::Exists([IO.Path]::Combine($acima, $RESERVADO + 'backup\registro.json'))) { $j = Novo-Jogo $acima; break }
        }
    }
    if (-not [IO.File]::Exists($j.registro)) { Falhar 'nada_para_desfazer' }
    Write-Host (T 'desfazendo')
    $r = Ler-Registro $j
    $plano = Planejar-Restauro $j $r
    Restaurar $j $r $plano.trocas
    Apagar-Pasta $j.preparo
    if ($plano.mantidos.Count -eq 0) {
        Apagar-Pasta $j.backup
        Write-Host (T 'desfeito')
        return
    }
    $antigo = [IO.Path]::Combine($j.raiz, $RESERVADO + 'antigo-' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    [IO.Directory]::Move($j.backup, $antigo)
    Write-Host (T 'desfeito_parcial' @{ arquivos = (($plano.mantidos | Select-Object -First 10) -join ', '); pasta = $antigo })
}

# --- Aplicar ----------------------------------------------------------------
function Reconstruir([string]$original, [string]$delta, $saida, [long]$tamanhoFinal, [string]$nome) {
    # Formato descrito em scripts/_delta.py.
    $buf = New-Object byte[] $MB
    $total = [long]0
    $o = [IO.File]::Open($original, 'Open', 'Read', 'ReadWrite')
    $f = [IO.File]::OpenRead($delta)
    try {
        $marca = New-Object byte[] 8
        $lidos = $f.Read($marca, 0, 8)
        Exigir ($lidos -eq 8 -and [Text.Encoding]::ASCII.GetString($marca) -ceq 'TRDELTA1') $nome
        $z = New-Object IO.Compression.DeflateStream($f, [IO.Compression.CompressionMode]::Decompress)
        $l = New-Object IO.BinaryReader((New-Object IO.BufferedStream($z, 65536)))
        while ($true) {
            $tipo = $l.ReadByte()
            if ($tipo -eq 0) { break }
            if ($tipo -eq 1) {
                $pos = $l.ReadInt64(); $tam = $l.ReadInt64()
                Exigir ($pos -ge 0 -and $tam -gt 0 -and $tam -le $o.Length -and $pos -le $o.Length - $tam -and $total + $tam -le $tamanhoFinal) $nome
                [void]$o.Seek($pos, 'Begin')
                $falta = $tam
                while ($falta -gt 0) {
                    $n = $o.Read($buf, 0, [int][Math]::Min([long]$MB, $falta))
                    Exigir ($n -gt 0) $nome
                    $saida.Write($buf, 0, $n)
                    $falta -= $n
                }
            }
            elseif ($tipo -eq 2) {
                $tam = $l.ReadInt32()
                Exigir ($tam -gt 0 -and $tam -le $MB -and $total + $tam -le $tamanhoFinal) $nome
                $b = $l.ReadBytes($tam)
                Exigir ($b.Length -eq $tam) $nome
                $saida.Write($b, 0, $tam)
            }
            else { Exigir $false $nome }
            $total += $tam
        }
        Exigir ($total -eq $tamanhoFinal) $nome
    }
    catch [IO.EndOfStreamException] { Exigir $false $nome }
    catch [IO.InvalidDataException] { Exigir $false $nome }
    finally { $f.Dispose(); $o.Dispose() }
}

function Montar-Novo($a, [string]$destino) {
    $op = $a.ops[0]
    if ($a.tipo -eq 'configurar') {
        $b = Bytes-Da-Fonte $a.fonte
        $ajustes = New-Object Collections.Generic.List[object]
        foreach ($o in $a.ops) {
            $ajustes.Add([ordered]@{ secao = $o.secao; chave = $o.chave; valor_anterior = (Ini-Ler $b $o.secao $o.chave) })
            $b = Ini-Trocar $b $o.secao $o.chave $o.valor
        }
        $a.ajustes = $ajustes.ToArray()
        [IO.File]::WriteAllBytes($destino, $b)
        return (Hash-Bytes $b)
    }
    $dados = Dados-Do-Pacote $op.dados
    $saida = [IO.File]::Create($destino, $MB)
    try {
        if ($a.tipo -eq 'adicionar') {
            Exigir ((New-Object IO.FileInfo($dados)).Length -eq $op.tamanho_final) $a.arquivo
            $f = [IO.File]::OpenRead($dados)
            try { $f.CopyTo($saida, $MB) } finally { $f.Dispose() }
        }
        else { Reconstruir $a.fonte $dados $saida $op.tamanho_final $a.arquivo }
    }
    finally { $saida.Dispose() }
    $h = Obter-Hash $destino
    Exigir ($h -eq $op.sha256_final) $a.arquivo
    return $h
}

function Fazer-Aplicar([string]$caminho) {
    $j = Achar-Pasta $caminho
    Checar-Anticheat $j.raiz
    $esperada = Campo (Campo $Info 'requisitos') 'pagina_de_codigo'
    $atual = [Text.Encoding]::Default.CodePage
    if ($esperada -and $esperada -ne $atual) { Write-Host (T 'requisito_pagina' @{ esperada = $esperada; atual = $atual }) }
    Write-Host (T 'conferindo')
    $falta = Checar-Referencias $j
    if ($falta) { Falhar 'nao_e_o_jogo' @{ jogo = $Info.jogo.nome; arquivo = $falta } }

    $antigo = $null; $plano = $null; $virtual = $null
    if ([IO.File]::Exists($j.registro)) {
        $antigo = Ler-Registro $j
        if ($antigo.estado -ne 'aplicado') { Falhar 'interrompido' }
        $plano = Planejar-Restauro $j $antigo
        if ($plano.mantidos.Count -gt 0) { Falhar 'mudou_depois' @{ arquivo = $plano.mantidos[0] } }
        if ((Campo $antigo 'patch_sha256') -eq $PatchHash) {
            $outros = @((Montar-Alvos $j $null).ToArray() | Where-Object { $_.situacao -ne 'aplicado' })
            if ($outros.Count -eq 0) { Write-Host (T 'ja_aplicado'); return }
        }
        $virtual = @{}
        foreach ($t in $plano.trocas) { $virtual[$t.rel] = $t.fonte }
    }
    else {
        $g = [IO.Path]::Combine($j.backup, 'originais')
        if ([IO.Directory]::Exists($g) -and [IO.Directory]::GetFileSystemEntries($g).Length -gt 0) { Falhar 'backup_sem_registro' @{ pasta = $j.backup } }
    }

    $fazer = New-Object Collections.Generic.List[object]
    $preciso = [long](16 * $MB)
    foreach ($a in (Montar-Alvos $j $virtual)) {
        if ($a.situacao -eq 'versao') { Falhar 'versao_diferente' @{ arquivo = $a.arquivo } }
        if ($a.situacao -eq 'ocupado') { Falhar 'arquivo_no_lugar' @{ arquivo = $a.arquivo } }
        if ($a.situacao -eq 'falta') {
            Checar-Codigo $a.arquivo $null
            $fazer.Add($a)
            if ($a.tipo -ne 'configurar') { $preciso += [long]$a.ops[0].tamanho_final }
        }
    }
    if ($fazer.Count -eq 0 -and $null -eq $antigo) { Write-Host (T 'ja_aplicado'); return }
    if ($antigo) { Write-Host (T 'vou_atualizar') }
    Write-Host (T 'vou_fazer' @{ quantos = $fazer.Count })
    if (-not (Perguntar (T 'confirmar'))) { Falhar 'cancelado' }
    if ($j.raiz -match '^[A-Za-z]:') {
        if ((New-Object IO.DriveInfo($j.raiz.Substring(0, 1))).AvailableFreeSpace -lt $preciso) { Falhar 'sem_espaco' @{ mb = [Math]::Ceiling($preciso / $MB) } }
    }
    Write-Host (T 'aplicando')

    # 1. Monta tudo fora do lugar. Ate aqui o jogo nao foi tocado.
    Apagar-Pasta $j.preparo
    $novos = [IO.Path]::Combine($j.backup, 'novos')
    $itens = New-Object Collections.Generic.List[object]
    try {
        [void][IO.Directory]::CreateDirectory([IO.Path]::Combine($j.preparo, 'novos'))
        [void][IO.Directory]::CreateDirectory([IO.Path]::Combine($j.preparo, 'originais'))
        $n = 0
        foreach ($a in $fazer) {
            $n++
            $novo = [IO.Path]::Combine($j.preparo, 'novos', $n.ToString('0000'))
            $final = Montar-Novo $a $novo
            Checar-Codigo $a.arquivo $novo
            $original = $null
            if ($a.sha) { $original = 'originais/' + $n.ToString('0000') }
            $itens.Add([ordered]@{ tipo = $a.tipo; arquivo = $a.arquivo; original = $original; sha256_original = $a.sha
                    sha256_final = $final; ajustes = [object[]]$a.ajustes; gerados = [object[]]@() })
        }
        # 2. Se ha traducao antiga, volta ao original.
        if ($antigo) { Restaurar $j $antigo $plano.trocas }
        Apagar-Pasta $j.backup
        $pastas = New-Object Collections.Generic.List[object]
        for ($n = 0; $n -lt $fazer.Count; $n++) {
            $gerados = New-Object Collections.Generic.List[object]
            foreach ($g in (Lista $fazer[$n].ops[0] 'gerados')) { if (-not (Existe (Resolver $j.raiz $g))) { $gerados.Add($g) } }
            $itens[$n].gerados = $gerados.ToArray()
            $partes = $fazer[$n].arquivo.Split('/')
            for ($k = 1; $k -lt $partes.Length; $k++) {
                $p = $partes[0..($k - 1)] -join '/'
                if ($pastas -notcontains $p -and -not [IO.Directory]::Exists([IO.Path]::Combine($j.raiz, $p.Replace('/', '\')))) { $pastas.Add($p) }
            }
        }
        $r = [ordered]@{ formato = 1; estado = 'aplicando'; jogo = $Info.jogo.nome; idioma = $Info.idioma
            versao_do_patch = [string](Campo $Info 'versao_do_patch' ''); patch_sha256 = $PatchHash
            arquivos = $itens.ToArray(); pastas_criadas = $pastas.ToArray() }
        Gravar-Registro ([IO.Path]::Combine($j.preparo, 'registro.json')) $r
        [IO.Directory]::Move($j.preparo, $j.backup)
    }
    catch {
        $e = $_
        try { Apagar-Pasta $j.preparo } catch { }
        throw $e
    }

    # 3. Troca os arquivos. Qualquer falha volta tudo.
    try {
        foreach ($p in $pastas) { [void][IO.Directory]::CreateDirectory([IO.Path]::Combine($j.raiz, $p.Replace('/', '\'))) }
        for ($n = 0; $n -lt $fazer.Count; $n++) {
            $a = $fazer[$n]
            [void](Resolver $j.raiz $a.arquivo)
            if ($itens[$n].original) { [IO.File]::Move($a.caminho, [IO.Path]::Combine($j.backup, $itens[$n].original.Replace('/', '\'))) }
            [IO.File]::Move([IO.Path]::Combine($novos, ($n + 1).ToString('0000')), $a.caminho)
        }
        for ($n = 0; $n -lt $fazer.Count; $n++) {
            if ((Obter-Hash $fazer[$n].caminho) -ne $itens[$n].sha256_final) { throw $fazer[$n].arquivo }
        }
        $r.estado = 'aplicado'
        Gravar-Registro $j.registro $r
    }
    catch {
        $e = $_.Exception
        try {
            $lido = Ler-Registro $j
            Restaurar $j $lido (Planejar-Restauro $j $lido).trocas
            Apagar-Pasta $j.backup
        }
        catch { Falhar 'falhou_incompleto' }
        while ($null -ne $e.InnerException) { $e = $e.InnerException }
        if ($e -is [UnauthorizedAccessException]) { Write-Host (T 'sem_permissao') }
        Falhar 'falhou_desfeito'
    }
    try { if ([IO.Directory]::Exists($novos)) { [IO.Directory]::Delete($novos, $true) } } catch { }
    Write-Host (T 'aplicado')
}

function Fazer-Verificar([string]$caminho) {
    $j = Achar-Pasta $caminho
    $falta = Checar-Referencias $j
    $estados = @{}
    foreach ($a in (Montar-Alvos $j $null)) {
        if (-not $falta -and @('versao', 'ocupado') -contains $a.situacao) { $falta = $a.arquivo }
        $estados[$a.situacao] = 1
    }
    if ($falta) { Falhar 'situacao_versao' @{ arquivo = $falta } }
    if ($estados.Count -gt 1) { Falhar 'situacao_parcial' }
    if ($estados.ContainsKey('aplicado')) { Write-Host (T 'situacao_aplicado') } else { Write-Host (T 'situacao_nao_aplicado') }
}

# --- Achar o jogo -----------------------------------------------------------
function Achar-NaSteam([string]$id) {
    if ($id -notmatch '^[0-9]+$') { return $null }
    $raizes = New-Object Collections.Generic.List[string]
    if ($PastaSteam) { $raizes.Add([IO.Path]::GetFullPath($PastaSteam)) }
    else {
        foreach ($r in @(@('HKCU:\Software\Valve\Steam', 'SteamPath'), @('HKLM:\SOFTWARE\WOW6432Node\Valve\Steam', 'InstallPath'), @('HKLM:\SOFTWARE\Valve\Steam', 'InstallPath'))) {
            try { $raizes.Add([IO.Path]::GetFullPath((Get-ItemProperty -LiteralPath $r[0]).($r[1]))) } catch { }
        }
    }
    foreach ($raiz in $raizes.ToArray()) {
        $vdf = [IO.Path]::Combine($raiz, 'steamapps\libraryfolders.vdf')
        if (-not [IO.File]::Exists($vdf)) { continue }
        foreach ($m in [regex]::Matches([IO.File]::ReadAllText($vdf), '"(?:path|\d+)"\s+"([^"]*[\\/][^"]*)"')) { $raizes.Add($m.Groups[1].Value.Replace('\\', '\')) }
    }
    foreach ($raiz in $raizes) {
        try {
            $acf = [IO.Path]::Combine($raiz, "steamapps\appmanifest_$id.acf")
            if (-not [IO.File]::Exists($acf)) { continue }
            $m = [regex]::Match([IO.File]::ReadAllText($acf), '"installdir"\s+"([^"\\/:]+)"')
            if (-not $m.Success -or $m.Groups[1].Value -match '^\.+$') { continue }
            $p = [IO.Path]::Combine($raiz, 'steamapps\common', $m.Groups[1].Value)
            if ([IO.Directory]::Exists($p)) { return $p }
        }
        catch { }
    }
    return $null
}

function Achar-Jogo {
    if ($Jogo) { return $Jogo }
    Write-Host (T 'procurando')
    $unico = [bool](Campo $Info.jogo 'arquivo_unico' $false)
    if (-not $unico -and (Campo $Info.jogo 'plataforma') -eq 'steam') {
        $p = Achar-NaSteam ([string](Campo $Info.jogo 'id' ''))
        if ($p) { Write-Host (T 'encontrei' @{ pasta = $p }); return $p }
    }
    if ($Silencioso) { Falhar 'sem_jogo' @{} 2 }
    Write-Host (T 'nao_encontrei')
    Add-Type -AssemblyName System.Windows.Forms
    if ($unico) {
        $d = New-Object Windows.Forms.OpenFileDialog
        $d.Title = T 'escolha_arquivo'
        if ($d.ShowDialog() -eq 'OK') { return $d.FileName }
    }
    else {
        $d = New-Object Windows.Forms.FolderBrowserDialog
        $d.Description = T 'escolha_pasta'
        $d.ShowNewFolderButton = $false
        if ($d.ShowDialog() -eq 'OK') { return $d.SelectedPath }
    }
    Falhar 'sem_jogo' @{} 2
}

# --- Inicio -----------------------------------------------------------------
try {
    Ler-Pacote
    Write-Host (T 'titulo' @{ jogo = $Info.jogo.nome; idioma = $Info.idioma; versao = (Campo $Info 'versao_do_patch' '') })
    $pasta = Achar-Jogo
    if ($Acao -eq 'aplicar') { Fazer-Aplicar $pasta }
    elseif ($Acao -eq 'desfazer') { Fazer-Desfazer $pasta }
    else { Fazer-Verificar $pasta }
    $script:Codigo = 0
}
catch {
    $e = $_.Exception
    while ($null -ne $e.InnerException) { $e = $e.InnerException }
    if ($script:Codigo -eq 0) { $script:Codigo = 1 }
    if ($e -is [UnauthorizedAccessException] -or $e -is [Security.SecurityException]) { Write-Host (T 'sem_permissao') }
    elseif ($e -is [InvalidOperationException]) { Write-Host $e.Message }
    else { Write-Host (T 'erro' @{ detalhe = "$($e.Message) [$($_.InvocationInfo.ScriptLineNumber)]" }) }
}
if (-not $Silencioso) { [void](Read-Host (T 'fechar')) }
exit $script:Codigo

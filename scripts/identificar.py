#!/usr/bin/env python3
"""Aponta indícios de motor, formato e anti-cheat em uma pasta ou arquivo.

Só leitura: não altera, não executa e não extrai nada.
"""

from __future__ import annotations

import json
import os
import re
import struct
import sys
import zipfile
from pathlib import Path

from _comum import (SAIDA_ANTICHEAT, SAIDA_OK, SAIDA_PROBLEMAS, SAIDA_USO,
                    Argumentos, erro, preparar_saida)

ARQUIVO_ANTICHEAT = Path(__file__).resolve().parent / "instalador" / "anticheat.json"
ANTICHEAT = tuple(
    (p["nome"], re.compile(p["padrao"]))
    for p in json.loads(ARQUIVO_ANTICHEAT.read_text(encoding="utf-8"))["produtos"]
)


def procurar_anticheat(caminhos) -> dict[str, list[str]]:
    """Recebe caminhos relativos; devolve {produto: [caminhos]}."""
    achados: dict[str, list[str]] = {}
    for caminho in caminhos:
        normal = str(caminho).replace("\\", "/")
        for nome, padrao in ANTICHEAT:
            if padrao.search(normal.lower()):
                achados.setdefault(nome, []).append(normal)
                break
    return achados


# (motor, padrão do caminho em minúsculas, indício forte?, explicação)
REGRAS = (
    ("Ren'Py", r"\.rpyc$", True, "roteiro compilado do Ren'Py"),
    ("Ren'Py", r"\.rpy$", True, "roteiro aberto do Ren'Py"),
    ("Ren'Py", r"(^|/)renpy/(bootstrap|config)\.py[co]?$", True, "código do motor Ren'Py"),
    ("Ren'Py", r"\.rpa$", False, "arquivo no nome usado pelo Ren'Py"),
    ("RPG Maker 2000/2003", r"(^|/)rpg_rt\.(ldb|lmt)$", True, "banco de dados do RPG Maker 2000/2003"),
    ("RPG Maker 2000/2003", r"(^|/)map\d{4}\.lmu$", True, "mapa do RPG Maker 2000/2003"),
    ("RPG Maker XP", r"\.(rxdata|rgssad)$", True, "dados do RPG Maker XP"),
    ("RPG Maker VX", r"\.(rvdata|rgss2a)$", True, "dados do RPG Maker VX"),
    ("RPG Maker VX Ace", r"\.(rvdata2|rgss3a)$", True, "dados do RPG Maker VX Ace"),
    ("RPG Maker XP", r"(^|/)rgss10\d[a-z]*\.dll$", False, "biblioteca RGSS1"),
    ("RPG Maker VX", r"(^|/)rgss20\d[a-z]*\.dll$", False, "biblioteca RGSS2"),
    ("RPG Maker VX Ace", r"(^|/)rgss30\d[a-z]*\.dll$", False, "biblioteca RGSS3"),
    ("RPG Maker MV", r"(^|/)js/rpg_(core|managers|windows)\.js$", True, "código do RPG Maker MV"),
    ("RPG Maker MZ", r"(^|/)js/rmmz_(core|managers|windows)\.js$", True, "código do RPG Maker MZ"),
    ("RPG Maker MV", r"\.rpgmv[pmo]$", True, "mídia cifrada do RPG Maker MV"),
    ("Wolf RPG Editor", r"\.wolf$", True, "pacote do Wolf RPG Editor"),
    ("Wolf RPG Editor", r"(^|/)data/basicdata/(database|cdatabase)\.project$", True, "banco de dados do Wolf RPG Editor"),
    ("Unity (IL2CPP)", r"(^|/)gameassembly\.(dll|so)$", True, "código do jogo compilado em IL2CPP"),
    ("Unity (IL2CPP)", r"(^|/)global-metadata\.dat$", True, "metadados do IL2CPP"),
    ("Unity (Mono)", r"_data/managed/assembly-csharp\.dll$", True, "código do jogo em Mono/.NET"),
    ("Unity", r"(^|/)(unityplayer\.dll|globalgamemanagers|data\.unity3d)$", True, "arquivo central do Unity"),
    ("Unity", r"_data/(maindata|resources\.assets|sharedassets\d+\.assets|level\d+)$", True, "recursos do Unity"),
    ("Unreal Engine 4/5", r"(^|/)content/paks/[^/]+\.(pak|utoc|ucas)$", True, "pacote do Unreal"),
    ("Unreal Engine 4/5", r"-(win64|wingdk|win32)-shipping\.exe$", True, "executável do Unreal"),
    ("Unreal Engine 4/5", r"\.(uasset|umap|locres)$", True, "recurso solto do Unreal"),
    ("Unreal Engine 3", r"(^|/)cookedpc[^/]*/.+\.(upk|u|xxx)$", True, "pacote do Unreal 3"),
    ("GameMaker", r"(^|/)(data\.win|game\.(unx|ios|droid))$", False, "arquivo de dados com nome do GameMaker"),
    ("Godot", r"(^|/)project\.(godot|binary)$", True, "projeto do Godot"),
    ("DOS / DOSBox", r"(^|/)dosbox[^/]*\.(exe|conf)$", True, "DOSBox junto do jogo"),
    ("DOS / DOSBox", r"\.com$", False, "programa .COM, comum no DOS"),
    ("KiriKiri", r"\.xp3$", False, "pacote com nome do KiriKiri"),
    ("NScripter / ONScripter", r"(^|/)(nscript\.dat|arc\d*\.nsa|onscript\.nt2)$", True, "roteiro ou pacote do NScripter"),
    ("Source (Valve)", r"(^|/)gameinfo\.txt$", False, "configuração usada pelo Source"),
    ("Electron", r"(^|/)resources/app\.asar$", True, "aplicativo Electron"),
    ("NW.js", r"(^|/)(nw\.dll|package\.nw)$", True, "aplicativo NW.js"),
    ("Java", r"\.jar$", False, "pacote Java"),
    ("Legenda SubRip (.srt)", r"\.srt$", False, "extensão de legenda"),
    ("Legenda ASS/SSA", r"\.(ass|ssa)$", False, "extensão de legenda"),
    ("Legenda WebVTT (.vtt)", r"\.vtt$", False, "extensão de legenda"),
    ("Tradução gettext (.po/.mo)", r"\.(po|pot|mo)$", False, "arquivo de tradução gettext"),
    ("Tradução XLIFF", r"\.(xlf|xliff)$", False, "arquivo de tradução XLIFF"),
    ("ROM de Super Nintendo", r"\.(sfc|smc)$", False, "extensão de ROM de Super Nintendo"),
)
REGRAS = tuple((m, re.compile(p), f, e) for m, p, f, e in REGRAS)

ONDE_OLHAR = {
    "Ren'Py": "Falas em .rpy/.rpyc, às vezes dentro de .rpa. O motor aceita traduções em game/tl/IDIOMA/, sem tocar no original.",
    "RPG Maker 2000/2003": "Falas em Map*.lmu; menus e nomes em RPG_RT.ldb. A codificação varia (japonês costuma ser cp932).",
    "RPG Maker XP": "Dados em Ruby Marshal (.rxdata), às vezes dentro de .rgssad.",
    "RPG Maker VX": "Dados em Ruby Marshal (.rvdata), às vezes dentro de .rgss2a.",
    "RPG Maker VX Ace": "Dados em Ruby Marshal (.rvdata2), às vezes dentro de .rgss3a.",
    "RPG Maker MV": "Falas em data/*.json (às vezes em www/data/).",
    "RPG Maker MZ": "Falas em data/*.json.",
    "Wolf RPG Editor": "Mapas .mps e bancos de dados, em geral dentro de .wolf.",
    "Unity": "Textos em TextAsset ou MonoBehaviour, dentro de .assets ou bundles. Procure também StreamingAssets.",
    "Unity (Mono)": "Além dos recursos, pode haver texto em Assembly-CSharp.dll.",
    "Unity (IL2CPP)": "Além dos recursos, pode haver texto em global-metadata.dat.",
    "Unreal Engine 4/5": "Textos em .locres ou em .uasset, dentro de .pak/.utoc. O pacote pode estar cifrado.",
    "Unreal Engine 3": "Textos em arquivos por idioma (.int e similares) ou em .upk.",
    "GameMaker": "Textos no bloco STRG de data.win, ou em arquivos soltos ao lado.",
    "Godot": "Textos em .translation, .csv, .tscn ou scripts dentro do .pck.",
    "DOS / DOSBox": "Textos em arquivos próprios do jogo ou no executável. Use investigar.py com uma frase conhecida.",
    "KiriKiri": "Roteiros .ks/.scn dentro de .xp3.",
    "NScripter / ONScripter": "Roteiro em nscript.dat (codificado) ou 0.txt.",
    "Electron": "Textos em JavaScript ou JSON dentro de resources/app.asar.",
    "NW.js": "Textos em JavaScript ou JSON em www/ ou package.nw.",
}

EXTENSOES_ZIP = {".zip", ".jar", ".apk", ".aab", ".ipa", ".obb", ".docx", ".xlsx", ".pptx", ".odt",
                 ".ods", ".odp", ".epub", ".cbz", ".xpi", ".nw", ".love", ".pk3", ".pk4", ".whl", ".nupkg"}
ROM_POR_TRECHO = (
    (0, b"NES\x1a", "ROM de Nintendo (NES)"),
    (0, b"\x80\x37\x12\x40", "ROM de Nintendo 64"),
    (0, b"\x37\x80\x40\x12", "ROM de Nintendo 64"),
    (0, b"\x40\x12\x37\x80", "ROM de Nintendo 64"),
    (0x104, b"\xce\xed\x66\x66", "ROM de Game Boy"),
    (0x04, b"\x24\xff\xae\x51", "ROM de Game Boy Advance"),
    (0xC0, b"\x24\xff\xae\x51", "ROM de Nintendo DS"),
    (0x100, b"SEGA", "ROM de Mega Drive"),
)
LIMITE_CABECALHOS = 5000


class Coletor:
    def __init__(self):
        self.motores: dict[str, dict] = {}

    def indicio(self, motor: str, forte: bool, explicacao: str, caminho: str) -> None:
        item = self.motores.setdefault(motor, {})
        prova = item.setdefault(explicacao, {"forte": forte, "quantidade": 0, "exemplo": caminho})
        prova["quantidade"] += 1

    def resultado(self) -> list[dict]:
        saida = []
        for motor, provas in self.motores.items():
            forte = any(p["forte"] for p in provas.values())
            saida.append({
                "tipo": motor,
                "confianca": "alta" if forte else ("média" if len(provas) > 1 else "baixa"),
                "indicios": [{"explicacao": e, "quantidade": p["quantidade"], "exemplo": p["exemplo"]}
                             for e, p in provas.items()],
                "onde_olhar": ONDE_OLHAR.get(motor, ""),
            })
        ordem = {"alta": 0, "média": 1, "baixa": 2}
        saida.sort(key=lambda r: (ordem[r["confianca"]], -sum(i["quantidade"] for i in r["indicios"])))
        return saida


def listar(raiz: Path) -> tuple[list[tuple[str, Path]], list[str], list[str]]:
    """Lista (caminho relativo, caminho real), pastas e problemas de leitura."""
    if raiz.is_file():
        return [(raiz.name, raiz)], [], []
    arquivos, pastas, problemas = [], [], []

    def falhou(e: OSError):
        problemas.append(f"não consegui abrir {e.filename}")

    for atual, subpastas, nomes in os.walk(raiz, onerror=falhou, followlinks=False):
        subpastas.sort()
        base = Path(atual)
        pastas += [(base / s).relative_to(raiz).as_posix() for s in subpastas]
        arquivos += [((base / n).relative_to(raiz).as_posix(), base / n) for n in nomes]
    arquivos.sort(key=lambda a: (a[0].count("/"), a[0].lower()))
    return arquivos, pastas, problemas


def _trecho(f, inicio: int, tamanho: int) -> bytes:
    f.seek(inicio)
    return f.read(tamanho)


def olhar_conteudo(relativo: str, caminho: Path, c: Coletor) -> None:
    """Confere a assinatura do arquivo. Pode lançar OSError."""
    ext = Path(relativo).suffix.lower()
    tamanho = caminho.stat().st_size

    def achou(motor, texto, forte=True):
        c.indicio(motor, forte, texto, relativo)

    with open(caminho, "rb") as f:
        h = f.read(512)
        rom = next((nome for pos, marca, nome in ROM_POR_TRECHO if h[pos:pos + len(marca)] == marca), None)
        if rom:
            achou(rom, "assinatura no cabeçalho")
        elif h.startswith(b"RPA-"):
            achou("Ren'Py", "pacote .rpa com assinatura do Ren'Py")
        elif h.startswith((b"\x0bLcfDataBase", b"\x0aLcfMapTree", b"\x0aLcfMapUnit")):
            achou("RPG Maker 2000/2003", "assinatura interna do RPG Maker 2000/2003")
        elif h.startswith(b"RGSSAD\0"):
            motor = {".rgssad": "RPG Maker XP", ".rgss2a": "RPG Maker VX", ".rgss3a": "RPG Maker VX Ace"}.get(ext)
            achou(motor or "RPG Maker XP/VX/VX Ace", "pacote cifrado RGSSAD")
        elif h.startswith((b"UnityFS\0", b"UnityWeb\0", b"UnityRaw\0")):
            achou("Unity", "bundle do Unity")
        elif h.startswith(b"FORM") and h[8:12] == b"GEN8":
            achou("GameMaker", "arquivo de dados com assinatura do GameMaker")
        elif h.startswith(b"GDPC"):
            achou("Godot", "pacote .pck do Godot")
        elif h.startswith(b"XP3\r\n \n\x1a"):
            achou("KiriKiri", "pacote XP3 com assinatura do KiriKiri")
        elif h.startswith(b"\x34\x12\xaa\x55") and ext == ".vpk":
            achou("Source (Valve)", "pacote VPK")
        elif h.startswith((b"FWS", b"CWS", b"ZWS")) and ext == ".swf":
            achou("Flash (.swf)", "assinatura de Flash")
        elif h.startswith((b"PK\x03\x04", b"PK\x05\x06")):
            if ext not in EXTENSOES_ZIP:
                achou("ZIP disfarçado", f"é um ZIP com extensão {ext or 'nenhuma'}")
            elif ext == ".love":
                achou("LÖVE", "pacote do LÖVE")
            else:
                achou("Pacote ZIP", f"ZIP com extensão {ext}", forte=False)
        elif h.startswith(b"7z\xbc\xaf\x27\x1c"):
            achou("Pacote 7-Zip", "assinatura 7z")
        elif h.startswith(b"Rar!\x1a\x07"):
            achou("Pacote RAR", "assinatura RAR")
        elif h.startswith(b"SQLite format 3\0"):
            achou("Banco SQLite", "assinatura SQLite")

        if ext == ".pak" and b"\xe1\x12\x6f\x5a" in _trecho(f, max(0, tamanho - 256), 256):
            achou("Unreal Engine 4/5", "rodapé de pacote .pak do Unreal")
        if ext in (".iso", ".bin", ".img") and tamanho > 0x9400:
            if _trecho(f, 0x8001, 5) == b"CD001" or b"CD001" in _trecho(f, 0x9300, 64):
                achou("Imagem de disco (ISO 9660)", "assinatura CD001")
        if ext == ".exe" and h.startswith(b"MZ") and len(h) >= 64:
            novo = struct.unpack_from("<I", h, 0x3C)[0]
            marca = _trecho(f, novo, 2) if novo < tamanho else b""
            if marca == b"NE":
                achou("Windows 16 bits", "executável antigo de 16 bits")
            elif marca != b"PE":
                achou("DOS / DOSBox", "executável de DOS")
            elif _trecho(f, tamanho - 4, 4) == b"GDPC":
                achou("Godot", "pacote .pck embutido no executável")
            elif zipfile.is_zipfile(f):
                achou("ZIP disfarçado", "ZIP no fim do executável", forte=False)
        if ext in (".srt", ".ass", ".ssa", ".vtt"):
            bruto = _trecho(f, 0, 4096)
            cod = "utf-16" if bruto[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
            texto = bruto.decode(cod, errors="replace")
            if ext == ".srt" and re.search(r"\d\d:\d\d:\d\d,\d{3} *-->", texto):
                achou("Legenda SubRip (.srt)", "tempos no formato SubRip")
            elif ext in (".ass", ".ssa") and "[script info]" in texto.lower():
                achou("Legenda ASS/SSA", "cabeçalho [Script Info]")
            elif ext == ".vtt" and texto.startswith("WEBVTT"):
                achou("Legenda WebVTT (.vtt)", "cabeçalho WEBVTT")


def analisar(raiz: Path) -> dict:
    arquivos, pastas, problemas = listar(raiz)
    nomes = [a[0] for a in arquivos]
    c = Coletor()
    for nome in nomes:
        baixo = nome.lower()
        for motor, padrao, forte, explicacao in REGRAS:
            if padrao.search(baixo):
                c.indicio(motor, forte, explicacao, nome)
    for relativo, caminho in arquivos[:LIMITE_CABECALHOS]:
        try:
            olhar_conteudo(relativo, caminho, c)
        except OSError as e:
            problemas.append(f"não consegui ler {relativo} ({e.strerror or e})")

    outros = []
    if any(re.search(r"(^|/)(lib)?steam_api(64)?\.(dll|so|dylib)$", n.lower()) for n in nomes):
        outros.append("Usa recursos da Steam (steam_api). Não prova que há VAC nem modo online: confira na página da loja.")
    if len(arquivos) > LIMITE_CABECALHOS:
        outros.append(f"Pasta grande: conferi o conteúdo de {LIMITE_CABECALHOS} de {len(arquivos)} arquivos. "
                      "Os nomes foram todos conferidos.")
    return {
        "caminho": str(raiz),
        "pasta": raiz.is_dir(),
        "arquivos": len(arquivos),
        "anticheat": procurar_anticheat(nomes + pastas),
        "formatos": c.resultado(),
        "outros_sinais": outros,
        "problemas_de_leitura": problemas,
    }


def mostrar(r: dict) -> None:
    print(f"Analisado: {r['caminho']} ({r['arquivos']} arquivo(s))\n")
    print("RISCO DE BAN")
    if r["anticheat"]:
        print("  PARE: há indício de anti-cheat. Não altere este jogo.")
        for nome, caminhos in r["anticheat"].items():
            print(f"  - {nome}: {caminhos[0]}" + (f" e mais {len(caminhos) - 1}" if len(caminhos) > 1 else ""))
    else:
        print("  Nenhum indício de anti-cheat nos nomes dos arquivos. Isso NÃO garante que não exista.")
        print("  O VAC não aparece nos arquivos. Confira também a página da loja e a parte online.")
        if not r["pasta"]:
            print("  Só um arquivo foi analisado. Aponte a pasta inteira do jogo para uma checagem melhor.")
    print("\nMOTOR OU FORMATO")
    if not r["formatos"]:
        print("  Não reconheci nada. Use investigar.py em um arquivo grande, com uma frase que aparece no jogo.")
    for f in r["formatos"]:
        print(f"  {f['tipo']} (confiança {f['confianca']})")
        for i in f["indicios"]:
            print(f"    - {i['explicacao']}: {i['quantidade']}x, ex.: {i['exemplo']}")
        if f["onde_olhar"] and f["confianca"] != "baixa":
            print(f"    Onde olhar: {f['onde_olhar']}")
    if r["outros_sinais"]:
        print("\nOUTROS SINAIS")
        for s in r["outros_sinais"]:
            print(f"  - {s}")
    if r["problemas_de_leitura"]:
        print("\nATENÇÃO: análise incompleta")
        for p in r["problemas_de_leitura"][:10]:
            print(f"  - {p}")
        if len(r["problemas_de_leitura"]) > 10:
            print(f"  - e mais {len(r['problemas_de_leitura']) - 10}")


def main(argv=None) -> int:
    preparar_saida()
    p = Argumentos(prog="identificar.py", description=__doc__,
                   epilog="Código de saída: 0 = analisado; 1 = parte não pôde ser lida; 2 = uso errado; 3 = indício de anti-cheat.")
    p.add_argument("caminho", help="pasta do jogo (melhor) ou um arquivo")
    p.add_argument("--json", action="store_true", help="mostra o resultado em JSON")
    a = p.parse_args(argv)
    raiz = Path(a.caminho)
    if not raiz.exists():
        erro(f"não encontrei: {raiz}")
        return SAIDA_USO
    r = analisar(raiz)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        mostrar(r)
    if r["anticheat"]:
        return SAIDA_ANTICHEAT
    return SAIDA_PROBLEMAS if r["problemas_de_leitura"] else SAIDA_OK


if __name__ == "__main__":
    sys.exit(main())

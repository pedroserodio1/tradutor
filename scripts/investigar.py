#!/usr/bin/env python3
"""Investiga um arquivo de formato desconhecido. Só leitura.

Mostra a assinatura, a entropia por regiões, onde aparece um texto conhecido
(em várias codificações, tabelas próprias ou XOR simples) e trechos comprimidos.
"""

from __future__ import annotations

import bz2
import json
import lzma
import math
import re
import sys
import zlib
from collections import Counter
from pathlib import Path

from _comum import (SAIDA_OK, SAIDA_PROBLEMAS, SAIDA_USO, Argumentos, erro,
                    preparar_saida, tamanho_legivel)

CODIFICACOES = ("utf-8", "utf-16-le", "utf-16-be", "cp932", "cp1252", "euc-jp")
MB = 1024 * 1024

ASSINATURAS = (
    (b"PK\x03\x04", "ZIP"), (b"7z\xbc\xaf\x27\x1c", "7-Zip"), (b"Rar!\x1a\x07", "RAR"),
    (b"\x1f\x8b\x08", "gzip"), (b"\xfd7zXZ\0", "XZ/LZMA2"), (b"BZh", "bzip2"),
    (b"\x28\xb5\x2f\xfd", "Zstandard"), (b"\x04\x22\x4d\x18", "LZ4"), (b"LZSS", "LZSS"),
    (b"Yaz0", "Yaz0 (Nintendo)"), (b"\x89PNG\r\n\x1a\n", "imagem PNG"), (b"\xff\xd8\xff", "imagem JPEG"),
    (b"GIF8", "imagem GIF"), (b"DDS ", "textura DDS"), (b"OggS", "áudio Ogg"), (b"RIFF", "RIFF (WAV/AVI)"),
    (b"MZ", "executável do DOS/Windows"), (b"\x7fELF", "executável ELF"), (b"SQLite format 3\0", "banco SQLite"),
    (b"RPA-", "pacote Ren'Py"), (b"RGSSAD\0", "pacote RPG Maker XP/VX/Ace"), (b"UnityFS\0", "bundle Unity"),
    (b"FORM", "IFF/GameMaker"), (b"GDPC", "pacote Godot"), (b"XP3\r\n", "pacote KiriKiri"),
    (b"NES\x1a", "ROM de NES"), (b"%PDF", "PDF"), (b"\xef\xbb\xbf", "texto UTF-8 com BOM"),
    (b"\xff\xfe", "texto UTF-16LE com BOM"), (b"\xfe\xff", "texto UTF-16BE com BOM"),
)
# Só marcas longas o bastante para não aparecerem por acaso no meio dos dados.
EMBUTIDAS = tuple(a for a in ASSINATURAS if a[0] in (
    b"PK\x03\x04", b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07", b"\x89PNG\r\n\x1a\n", b"OggS", b"RIFF", b"DDS ",
    b"UnityFS\0", b"SQLite format 3\0", b"Yaz0"))


# --- Entropia ---------------------------------------------------------------
def entropia(bloco: bytes) -> float:
    total = len(bloco)
    if not total:
        return 0.0
    return -sum(n / total * math.log2(n / total) for n in Counter(bloco).values())


def classe_entropia(e: float) -> str:
    if e < 1:
        return "quase vazio ou repetido"
    if e < 5.5:
        return "texto ou tabelas"
    if e < 7.5:
        return "código, imagem ou dados mistos"
    return "comprimido ou cifrado"


def regioes_de_entropia(dados: bytes, bloco: int = 4096, inicio: int = 0) -> list[dict]:
    """Junta blocos vizinhos da mesma classe em regiões."""
    regioes: list[dict] = []
    for i in range(0, len(dados), bloco):
        pedaco = dados[i:i + bloco]
        if len(pedaco) < 256 and regioes:  # sobra pequena demais para medir
            regioes[-1]["fim"] = inicio + i + len(pedaco)
            continue
        e = entropia(pedaco)
        classe = classe_entropia(e)
        if regioes and regioes[-1]["classe"] == classe:
            r = regioes[-1]
            r["_soma"] += e
            r["_n"] += 1
            r["fim"] = inicio + i + len(pedaco)
        else:
            regioes.append({"inicio": inicio + i, "fim": inicio + i + len(pedaco), "classe": classe, "_soma": e, "_n": 1})
    for r in regioes:
        r["entropia"] = round(r.pop("_soma") / r.pop("_n"), 2)
    return regioes


# --- Busca de texto ---------------------------------------------------------
def achar_todos(dados: bytes, alvo: bytes, limite: int = 10000) -> list[int]:
    achados, i = [], dados.find(alvo)
    while i >= 0 and len(achados) < limite:
        achados.append(i)
        i = dados.find(alvo, i + 1)
    return achados


def codificar(texto: str) -> tuple[dict[bytes, list[str]], list[str]]:
    """Agrupa as codificações que dão os mesmos bytes; diz quais não servem."""
    grupos: dict[bytes, list[str]] = {}
    impossiveis = []
    for cod in CODIFICACOES:
        try:
            grupos.setdefault(texto.encode(cod), []).append(cod)
        except UnicodeEncodeError:
            impossiveis.append(cod)
    return grupos, impossiveis


def buscar_direto(dados: bytes, texto: str) -> list[dict]:
    grupos, _ = codificar(texto)
    saida = []
    for alvo, cods in grupos.items():
        posicoes = achar_todos(dados, alvo)
        if posicoes:
            saida.append({"codificacoes": cods, "posicoes": posicoes})
    return saida


def _diferencas(dados: bytes) -> bytes:
    """dados[i+1] - dados[i] (mod 256) para o bloco todo, usando inteiros gigantes."""
    n = len(dados) - 1
    if n < 1:
        return b""
    a, b = int.from_bytes(dados[1:], "little"), int.from_bytes(dados[:-1], "little")
    alto = int.from_bytes(b"\x80" * n, "little")
    baixo = int.from_bytes(b"\x7f" * n, "little")
    return (((a | alto) - (b & baixo)) ^ ((a ^ b ^ alto) & alto)).to_bytes(n, "little")


def _xor_vizinhos(dados: bytes) -> bytes:
    n = len(dados) - 1
    if n < 1:
        return b""
    return (int.from_bytes(dados[1:], "little") ^ int.from_bytes(dados[:-1], "little")).to_bytes(n, "little")


def _procurar_no_fluxo(dados: bytes, transformar, alvo: bytes, limite: int = 10000, passo: int = 4 * MB) -> list[int]:
    achados: list[int] = []
    for i in range(0, max(1, len(dados)), passo):
        # A sobra é menor que o alvo, então nada é contado duas vezes.
        fluxo = transformar(dados[i:i + passo + len(alvo)])
        achados += [i + p for p in achar_todos(fluxo, alvo, limite - len(achados))]
        if len(achados) >= limite:
            break
    return achados


def _classe(c: str) -> str:
    if "a" <= c <= "z":
        return "minúsculas"
    if "A" <= c <= "Z":
        return "maiúsculas"
    if "0" <= c <= "9":
        return "números"
    if "\u3041" <= c <= "\u3096":
        return "hiragana"
    if "\u30a1" <= c <= "\u30fa":
        return "katakana"
    return ""


def trecho_para_tabela(texto: str) -> tuple[int, str]:
    """Maior trecho com letras do mesmo grupo: só dentro dele a ordem da tabela é previsível."""
    melhor, inicio = (0, ""), 0
    for i in range(len(texto) + 1):
        if i == len(texto) or not _classe(texto[i]) or (i > inicio and _classe(texto[i]) != _classe(texto[inicio])):
            if i - inicio > len(melhor[1]):
                melhor = (inicio, texto[inicio:i])
            inicio = i if i < len(texto) and _classe(texto[i]) else i + 1
    return melhor


def _amostra(valores: list[int], base: int) -> str:
    letras = []
    for v in valores:
        cp = v + base
        letras.append(chr(cp) if 0x20 <= cp < 0x3100 and chr(cp).isprintable() else "·")
    return "".join(letras)


def buscar_relativo(dados: bytes, texto: str) -> dict:
    """Procura o texto pelas distâncias entre letras (tabela própria de caracteres)."""
    _, t = trecho_para_tabela(texto)
    r = {"trecho": t, "achados": [], "motivo": ""}
    if len(t) < 4 or len(set(t)) < 3:
        r["motivo"] = "preciso de pelo menos 4 letras seguidas do mesmo tipo (ex.: só minúsculas), com 3 diferentes"
        return r
    cps = [ord(c) for c in t]
    alvo = bytes((cps[i + 1] - cps[i]) % 256 for i in range(len(cps) - 1))
    grupos: dict[tuple, list[int]] = {}

    for p in _procurar_no_fluxo(dados, _diferencas, alvo):
        desvio = (dados[p] - cps[0]) % 256
        if desvio or max(cps) > 255:  # desvio zero é texto comum, já coberto pela busca direta
            grupos.setdefault((1, "", desvio), []).append(p)

    for paridade in (0, 1):  # 2 bytes por letra: olha uma metade de cada par
        metade = dados[paridade::2]
        for q in _procurar_no_fluxo(metade, _diferencas, alvo):
            for ordem, p in (("little", q * 2 + paridade), ("big", q * 2 + paridade - 1)):
                if p < 0 or p + 2 * len(t) > len(dados):
                    continue
                vals = [int.from_bytes(dados[p + 2 * k:p + 2 * k + 2], ordem) for k in range(len(t))]
                desvio = vals[0] - cps[0]
                if desvio and all(v - c == desvio for v, c in zip(vals, cps)):
                    grupos.setdefault((2, ordem, desvio), []).append(p)

    for (largura, ordem, desvio), pos in grupos.items():
        p = pos[0]
        ini = max(0, p - 8 * largura)
        bruto = dados[ini:p + (len(t) + 16) * largura]
        if largura == 1:
            # Distância com sinal em relação à primeira letra achada.
            vals = [((b - dados[p] + 128) % 256) - 128 for b in bruto]
            amostra = _amostra(vals, cps[0])
        else:
            vals = [int.from_bytes(bruto[k:k + 2], ordem) for k in range(0, len(bruto) - 1, 2)]
            amostra = _amostra(vals, -desvio)
        r["achados"].append({
            "bytes_por_letra": largura, "ordem": {"little": "LE", "big": "BE"}.get(ordem, ""),
            "letra": t[0], "valor_da_letra": dados[p] if largura == 1 else cps[0] + desvio,
            "posicoes": pos, "amostra": amostra,
        })
    r["achados"].sort(key=lambda a: -len(a["posicoes"]))
    return r


def buscar_xor(dados: bytes, texto: str) -> list[dict]:
    """Procura o texto cifrado com XOR de um único byte."""
    grupos: dict[tuple, dict] = {}
    for alvo, cods in codificar(texto)[0].items():
        if len(alvo) < 5 or len(set(alvo)) < 3:
            continue
        for p in _procurar_no_fluxo(dados, _xor_vizinhos, _xor_vizinhos(alvo)):
            chave = dados[p] ^ alvo[0]
            if chave:
                g = grupos.setdefault((chave, alvo), {"chave": chave, "codificacoes": cods, "posicoes": []})
                g["posicoes"].append(p)
    return sorted(grupos.values(), key=lambda g: -len(g["posicoes"]))


# --- Compressão -------------------------------------------------------------
_CANDIDATOS = re.compile(
    b"\x1f\x8b\x08|\xfd7zXZ\0|BZh[1-9]1AY&SY|[\x5d\x6d]\0\0|[\x08\x18\x28\x38\x48\x58\x68\x78][\\x00-\\xff]", re.DOTALL)
LIMITE_POR_TRECHO = 64 * MB
LIMITE_GUARDADO = 8 * MB
LIMITE_TOTAL = 1024 * MB


def _abrir(tipo: str):
    if tipo == "zlib":
        return zlib.decompressobj()
    if tipo == "gzip":
        return zlib.decompressobj(31)
    if tipo == "bzip2":
        return bz2.BZ2Decompressor()
    if tipo == "xz":
        return lzma.LZMADecompressor(lzma.FORMAT_XZ, memlimit=256 * MB)
    return lzma.LZMADecompressor(lzma.FORMAT_ALONE, memlimit=256 * MB)


def _descomprimir(dados: bytes, pos: int, tipo: str) -> dict | None:
    d = _abrir(tipo)
    eh_zlib = tipo in ("zlib", "gzip")
    guardado, total, i, fim, cortado = bytearray(), 0, pos, len(dados), False
    entrada = b""
    try:
        while not d.eof:
            if eh_zlib:
                entrada = d.unconsumed_tail
            if not entrada and (eh_zlib or d.needs_input):
                if i >= fim:
                    break
                entrada = dados[i:i + 65536]
                i += len(entrada)
            saida = d.decompress(entrada, MB)
            entrada = b""
            total += len(saida)
            if len(guardado) < LIMITE_GUARDADO:
                guardado += saida[:LIMITE_GUARDADO - len(guardado)]
            if total >= LIMITE_POR_TRECHO:
                cortado = True
                break
    except (zlib.error, lzma.LZMAError, OSError, EOFError, ValueError):
        return None
    if d.eof:
        usado = i - pos - len(d.unused_data)
    elif total >= 4096 and (cortado or i >= fim):
        usado = i - pos
    else:
        return None
    if total == 0 or (tipo == "lzma" and total < 16):
        return None
    return {"tipo": tipo, "posicao": pos, "tamanho_comprimido": usado, "tamanho_aberto": total,
            "completo": d.eof, "_dados": bytes(guardado)}


def achar_comprimidos(dados: bytes, textos: list[str] = (), maximo: int = 500) -> tuple[list[dict], bool]:
    """Devolve (trechos, parou_antes_do_fim)."""
    achados, pos, gasto = [], 0, 0
    while True:
        m = _CANDIDATOS.search(dados, pos)
        if not m:
            return achados, False
        if len(achados) >= maximo or gasto >= LIMITE_TOTAL:
            return achados, True
        i, marca = m.start(), m.group()
        pos = i + 1
        if marca.startswith(b"\x1f\x8b"):
            tipo = "gzip"
        elif marca.startswith(b"\xfd7z"):
            tipo = "xz"
        elif marca.startswith(b"BZh"):
            tipo = "bzip2"
        elif marca[1:] == b"\0\0" and marca[0] in (0x5D, 0x6D):
            tipo = "lzma"
        else:
            tipo = "zlib"
            if (marca[0] * 256 + marca[1]) % 31 or marca[1] & 0x20:
                continue
        r = _descomprimir(dados, i, tipo)
        if not r:
            continue
        gasto += r["tamanho_aberto"]
        aberto = r.pop("_dados")
        r["contem"] = [{"texto": t, "codificacoes": a["codificacoes"], "vezes": len(a["posicoes"])}
                       for t in textos for a in buscar_direto(aberto, t)]
        r["assinatura"] = assinatura(aberto)
        achados.append(r)
        pos = i + max(1, r["tamanho_comprimido"])


def assinatura(dados: bytes) -> str:
    return next((nome for marca, nome in ASSINATURAS if dados.startswith(marca)), "")


# --- Programa ---------------------------------------------------------------
def investigar(caminho: Path, textos: list[str], inicio: int = 0, limite: int = 64 * MB,
               bloco: int = 4096, comprimidos: bool = True) -> dict:
    tamanho = caminho.stat().st_size
    with open(caminho, "rb") as f:
        cabeca = f.read(64)
        f.seek(inicio)
        dados = f.read(limite)
    r = {
        "arquivo": str(caminho), "tamanho": tamanho, "inicio": inicio, "analisado": len(dados),
        "assinatura": assinatura(cabeca), "primeiros_bytes": cabeca[:32].hex(" "),
        "assinaturas_no_meio": [], "entropia": regioes_de_entropia(dados, bloco, inicio), "textos": [],
        "comprimidos": [], "compressao_parcial": False,
    }
    for marca, nome in EMBUTIDAS:
        pos = [p for p in achar_todos(dados, marca) if p + inicio > 0]
        if pos:
            r["assinaturas_no_meio"].append({"tipo": nome, "posicoes": pos})
    for t in textos:
        r["textos"].append({
            "texto": t, "nao_cabe_em": codificar(t)[1], "direto": buscar_direto(dados, t),
            "tabela": buscar_relativo(dados, t), "xor": buscar_xor(dados, t),
        })
    if comprimidos:
        r["comprimidos"], r["compressao_parcial"] = achar_comprimidos(dados, textos)
    if inicio:  # tudo vira posição real no arquivo
        for lista in ([a["posicoes"] for a in r["assinaturas_no_meio"]]
                      + [d["posicoes"] for t in r["textos"] for d in t["direto"] + t["tabela"]["achados"] + t["xor"]]):
            lista[:] = [p + inicio for p in lista]
        for c in r["comprimidos"]:
            c["posicao"] += inicio
    return r


def _posicoes(pos: list[int], maximo: int = 5) -> str:
    texto = ", ".join(f"0x{p:X}" for p in pos[:maximo])
    return texto + (f" e mais {len(pos) - maximo}" if len(pos) > maximo else "")


def mostrar(r: dict) -> None:
    print(f"Arquivo: {r['arquivo']} ({tamanho_legivel(r['tamanho'])})")
    if r["analisado"] < r["tamanho"]:
        print(f"ATENÇÃO: analisei só {tamanho_legivel(r['analisado'])} a partir de 0x{r['inicio']:X}. "
              "Use --inicio e --limite-mb para ver o resto.")
    print(f"Assinatura: {r['assinatura'] or 'desconhecida'}  [{r['primeiros_bytes']}]")
    for a in r["assinaturas_no_meio"]:
        print(f"  Dentro do arquivo: {a['tipo']} em {_posicoes(a['posicoes'])}")

    print("\nENTROPIA (0 = repetido, 8 = comprimido ou cifrado)")
    maiores = sorted(r["entropia"], key=lambda x: x["inicio"] - x["fim"])[:20]
    for x in sorted(maiores, key=lambda x: x["inicio"]):
        print(f"  0x{x['inicio']:08X} a 0x{x['fim']:08X}  {x['entropia']:.2f}  {x['classe']}")
    if len(r["entropia"]) > 20:
        print(f"  (mostrando as 20 maiores de {len(r['entropia'])} regiões; use --json para ver todas)")

    for t in r["textos"]:
        print(f"\nTEXTO \"{t['texto']}\"")
        for d in t["direto"]:
            print(f"  Achei em {'/'.join(d['codificacoes'])}: {len(d['posicoes'])}x em {_posicoes(d['posicoes'])}")
        if not t["direto"]:
            print("  Não achei nas codificações comuns.")
        if t["nao_cabe_em"]:
            print(f"  Este texto não pode ser escrito em: {', '.join(t['nao_cabe_em'])}")
        if t["tabela"]["motivo"]:
            print(f"  Busca por tabela própria não feita: {t['tabela']['motivo']}.")
        for a in t["tabela"]["achados"][:5]:
            print(f"  Possível tabela própria: '{a['letra']}' = 0x{a['valor_da_letra']:02X}, "
                  f"{a['bytes_por_letra']} byte(s) por letra {a['ordem']}: {len(a['posicoes'])}x em {_posicoes(a['posicoes'], 3)}")
            print(f"    Como ficaria: {a['amostra']}")
        if t["tabela"]["achados"] and len(t["tabela"]["trecho"]) < 6:
            print("    Trecho curto: pode ser coincidência. Repita com uma palavra maior.")
        for x in t["xor"][:5]:
            print(f"  Possível XOR com 0x{x['chave']:02X} em {'/'.join(x['codificacoes'])}: "
                  f"{len(x['posicoes'])}x em {_posicoes(x['posicoes'], 3)}")

    print("\nTRECHOS COMPRIMIDOS")
    if not r["comprimidos"]:
        print("  Nenhum zlib, gzip, bzip2, xz ou lzma reconhecido.")
    comprimidos = sorted(r["comprimidos"], key=lambda c: (not c["contem"], c["posicao"]))
    for c in comprimidos[:20]:
        nota = "" if c["completo"] else " (parcial)"
        nota += " (sem verificação interna: confirme)" if c["tipo"] == "lzma" else ""
        nota += f" -> {c['assinatura']}" if c["assinatura"] else ""
        print(f"  0x{c['posicao']:08X} {c['tipo']}: {tamanho_legivel(c['tamanho_comprimido'])} viram "
              f"{tamanho_legivel(c['tamanho_aberto'])}{nota}")
        for x in c["contem"]:
            print(f"    CONTÉM \"{x['texto']}\" em {'/'.join(x['codificacoes'])} ({x['vezes']}x)")
    if len(comprimidos) > 20:
        print(f"  (mostrando 20 de {len(comprimidos)}; use --json para ver todos)")
    if r["compressao_parcial"]:
        print("  Parei antes do fim porque há trechos demais. Use --inicio para continuar.")


def main(argv=None) -> int:
    preparar_saida()
    p = Argumentos(prog="investigar.py", description=__doc__,
                   epilog="Dica: use uma frase que você viu no jogo, sem quebra de linha, e também uma palavra só em minúsculas.")
    p.add_argument("arquivo", help="arquivo a investigar")
    p.add_argument("--texto", action="append", default=[], help="texto conhecido do jogo (pode repetir a opção)")
    p.add_argument("--inicio", type=lambda v: int(v, 0), default=0, help="posição inicial, ex.: 0x1000 (padrão: 0)")
    p.add_argument("--limite-mb", type=int, default=64, help="quanto ler de uma vez, em MB (padrão: 64)")
    p.add_argument("--bloco", type=int, default=4096, help="tamanho do bloco para medir entropia (padrão: 4096)")
    p.add_argument("--sem-compressao", action="store_true", help="não procura trechos comprimidos")
    p.add_argument("--json", action="store_true", help="mostra o resultado completo em JSON")
    a = p.parse_args(argv)
    caminho = Path(a.arquivo)
    if not caminho.is_file():
        erro(f"não encontrei o arquivo: {caminho}" + (" (é uma pasta; use identificar.py)" if caminho.is_dir() else ""))
        return SAIDA_USO
    if a.inicio < 0 or a.limite_mb < 1 or a.bloco < 256:
        erro("--inicio não pode ser negativo, --limite-mb precisa ser 1 ou mais e --bloco 256 ou mais")
        return SAIDA_USO
    if any(not t for t in a.texto):
        erro("--texto não pode ser vazio")
        return SAIDA_USO
    try:
        r = investigar(caminho, a.texto, a.inicio, a.limite_mb * MB, a.bloco, not a.sem_compressao)
    except OSError as e:
        erro(f"não consegui ler o arquivo: {e.strerror or e}")
        return SAIDA_PROBLEMAS
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        mostrar(r)
    return SAIDA_OK


if __name__ == "__main__":
    sys.exit(main())

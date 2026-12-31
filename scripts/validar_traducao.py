#!/usr/bin/env python3
"""Compara o original com a tradução e aponta o que pode quebrar o jogo.

Dois arquivos (--original e --traducao): {id: texto} ou lista/JSONL com id e texto.
Ou um arquivo de pares (--pares), em que cada item tem o original e a tradução.

Erros (saída 1): id faltando ou a mais, variáveis e tags diferentes, texto vazio,
limite de tamanho estourado, caractere que não pode.
Avisos (saída 0): igual ao original, número de linhas diferente, muito mais longo.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter

from _comum import SAIDA_OK, SAIDA_PROBLEMAS, SAIDA_USO, Argumentos, erro, ler_dados, preparar_saida

PADROES = {
    "escapes": r"\[\[|\{\{|%%",              # [[, {{ e %% valem como um sinal só
    "colchetes": r"\[[^\[\]\n]*\]",
    "chaves": r"\{(?!#)[^{}\n]*\}",       # {#...} é marca de contexto do Ren'Py: não se repete
    "porcento": r"%(?:\([^)\n]*\))?[-+#0]*\d*(?:\.\d+)?[sdifxXc]",
    "barra-n": r"\\[ntr]",                   # \n escrito com dois caracteres
}


def sem_contexto(texto: str) -> str:
    return re.sub(r"\{#[^{}]*\}", "", texto)


def marcas(texto: str, padrao: re.Pattern) -> Counter:
    return Counter(m.group(0) for m in padrao.finditer(texto))


def carregar(caminho, lista=None):
    dados = ler_dados(caminho)
    if lista:
        dados = dados[lista]
    return dados


def por_id(dados, campo_id: str, campo_texto: str) -> dict:
    """{id: registro}; o registro sempre tem o texto em "_texto"."""
    if isinstance(dados, dict):
        dados = [{campo_id: k, **(v if isinstance(v, dict) else {campo_texto: v})} for k, v in dados.items()]
    saida = {}
    for n, r in enumerate(dados, 1):
        if not isinstance(r, dict) or campo_id not in r or not isinstance(r.get(campo_texto), str):
            raise ValueError(f"item {n}: faltam os campos '{campo_id}' e '{campo_texto}' (texto)")
        if str(r[campo_id]) in saida:
            raise ValueError(f"id repetido: {r[campo_id]}")
        saida[str(r[campo_id])] = {**r, "_texto": r[campo_texto]}
    return saida


def de_pares(dados, campo_original: str, campo_traducao: str, campo_id: str):
    originais, traducoes = {}, {}
    for n, r in enumerate(dados, 1):
        if not isinstance(r, dict) or not isinstance(r.get(campo_original), str):
            raise ValueError(f"par {n}: falta o campo '{campo_original}'")
        i = str(r.get(campo_id, f"item {n}"))
        if i in originais:
            raise ValueError(f"id repetido: {i}")
        originais[i] = {**r, "_texto": r[campo_original]}
        if isinstance(r.get(campo_traducao), str):
            traducoes[i] = {**r, "_texto": r[campo_traducao]}
    return originais, traducoes


def validar(originais: dict, traducoes: dict, *, padrao, limites=None, campo_limite="limite", manter=(),
            campo_manter="manter", permitidos=None, codificacao=None, em_bytes=False, fator=1.5,
            quebra_erro=False) -> tuple[list, list, int]:
    """(erros, avisos, limites ignorados); cada problema é (tipo, id, detalhe)."""
    erros, avisos, ignorados = [], [], 0
    limites, manter = limites or {}, set(manter)
    erros += [("id faltando", i, "") for i in originais if i not in traducoes]
    erros += [("id a mais", i, "") for i in traducoes if i not in originais]
    for i, reg in originais.items():
        if i not in traducoes:
            continue
        o, t = reg["_texto"], traducoes[i]["_texto"]
        if not t.strip():
            if o.strip():
                erros.append(("vazio", i, ""))
            continue
        a, b = marcas(o, padrao), marcas(t, padrao)
        if a != b:
            partes = [f"{nome} {', '.join(map(repr, c.elements()))}"
                      for nome, c in (("faltou", a - b), ("sobrou", b - a)) if c]
            erros.append(("variáveis e tags", i, "; ".join(partes)))
        limite = limites.get(i, reg.get(campo_limite))
        if limite is not None:
            if isinstance(limite, int) and not isinstance(limite, bool):
                n = len(t.encode(codificacao or "utf-8", "replace")) if em_bytes else len(t)
                if n > limite:
                    erros.append(("limite de tamanho", i, f"{n} de {limite}"))
            else:
                ignorados += 1
        ruins = set()
        if permitidos is not None:
            ruins = {c for c in t if c not in permitidos and c != "\n"}
        if codificacao:
            for c in set(t):
                try:
                    c.encode(codificacao)
                except UnicodeEncodeError:
                    ruins.add(c)
        if ruins:
            erros.append(("caractere não permitido", i,
                          ", ".join(f"{c!r} (U+{ord(c):04X})" for c in sorted(ruins))))
        if o.count("\n") != t.count("\n"):
            destino = erros if quebra_erro else avisos
            destino.append(("linhas diferentes", i, f"{o.count(chr(10)) + 1} -> {t.count(chr(10)) + 1}"))
        fica = i in manter or bool(reg.get(campo_manter) or traducoes[i].get(campo_manter))
        if sem_contexto(o) == sem_contexto(t) and not fica and any(c.isalpha() for c in padrao.sub("", sem_contexto(o))):
            avisos.append(("igual ao original", i, ""))
        if len(t) > len(o) * fator and len(t) - len(o) >= 10:
            avisos.append(("muito mais longo", i, f"{len(o)} -> {len(t)} letras"))
    return erros, avisos, ignorados


def mostrar(titulo: str, problemas: list, maximo: int) -> None:
    print(f"{titulo}: {len(problemas)}")
    for tipo, quantos in Counter(p[0] for p in problemas).items():
        print(f"  {tipo}: {quantos}")
        do_tipo = [p for p in problemas if p[0] == tipo]
        for _, i, detalhe in do_tipo[:maximo or None]:
            print(f"    {i}" + (f": {detalhe}" if detalhe else ""))
        if maximo and len(do_tipo) > maximo:
            print(f"    ... mais {len(do_tipo) - maximo} (veja com --max 0)")


def main(argv=None) -> int:
    preparar_saida()
    p = Argumentos(prog="validar_traducao.py", description=__doc__)
    p.add_argument("--original", help="textos originais")
    p.add_argument("--traducao", help="textos traduzidos")
    p.add_argument("--pares", help="um arquivo com original e tradução em cada item")
    p.add_argument("--lista", help="em --pares, nome da lista dentro do JSON")
    p.add_argument("--idioma", required=True, help="idioma da tradução, ex.: pt-BR")
    p.add_argument("--campo-id", default="id", help="padrão: id")
    p.add_argument("--campo-texto", default="texto", help="padrão: texto")
    p.add_argument("--campo-original", default="original", help="em --pares (padrão: original)")
    p.add_argument("--campo-traducao", default="traducao", help="em --pares (padrão: traducao)")
    p.add_argument("--campo-limite", default="limite", help="campo com o tamanho máximo do item")
    p.add_argument("--limites", help="JSON {id: tamanho máximo}")
    p.add_argument("--unidade-limite", choices=("letras", "bytes"), default="letras")
    p.add_argument("--campo-manter", default="manter", help="campo que diz que ficar igual é de propósito")
    p.add_argument("--manter", help="JSON com a lista de ids que ficam iguais")
    p.add_argument("--permitidos", help="arquivo de texto com todos os caracteres permitidos")
    p.add_argument("--codificacao", help="codificação que o jogo aceita, ex.: cp1252")
    p.add_argument("--padrao", action="append", default=[], help="expressão regular extra a preservar (repita)")
    p.add_argument("--sem-padrao", action="append", default=[], choices=[n for n in PADROES if n != "escapes"],
                   help="não conferir este padrão (repita)")
    p.add_argument("--quebra-erro", action="store_true", help="número de linhas diferente vira erro")
    p.add_argument("--fator-longo", type=float, default=1.5, help="quantas vezes maior gera aviso (padrão: 1.5)")
    p.add_argument("--max", type=int, default=10, help="exemplos por tipo; 0 mostra todos")
    a = p.parse_args(argv)
    if bool(a.pares) == bool(a.original or a.traducao) or bool(a.original) != bool(a.traducao):
        erro("informe --original e --traducao, ou só --pares")
        return SAIDA_USO
    try:
        partes = [v for n, v in PADROES.items() if n not in a.sem_padrao] + a.padrao
        padrao = re.compile("|".join(f"(?:{x})" for x in partes))
        if a.codificacao:
            "a".encode(a.codificacao)
        if a.pares:
            originais, traducoes = de_pares(carregar(a.pares, a.lista), a.campo_original,
                                            a.campo_traducao, a.campo_id)
        else:
            originais = por_id(carregar(a.original), a.campo_id, a.campo_texto)
            traducoes = por_id(carregar(a.traducao), a.campo_id, a.campo_texto)
        permitidos = None
        if a.permitidos:
            with open(a.permitidos, encoding="utf-8-sig") as f:
                permitidos = set(f.read())
        erros, avisos, ignorados = validar(
            originais, traducoes, padrao=padrao,
            limites=json.loads(open(a.limites, encoding="utf-8-sig").read()) if a.limites else None,
            campo_limite=a.campo_limite, manter=ler_dados(a.manter) if a.manter else (),
            campo_manter=a.campo_manter, permitidos=permitidos, codificacao=a.codificacao,
            em_bytes=a.unidade_limite == "bytes", fator=a.fator_longo, quebra_erro=a.quebra_erro)
    except (OSError, ValueError, KeyError, TypeError, LookupError, re.error) as e:
        erro(f"não consegui validar: {e}")
        return SAIDA_PROBLEMAS
    print(f"Conferidos {len(originais)} textos ({a.idioma}).")
    mostrar("Erros", erros, a.max)
    mostrar("Avisos", avisos, a.max)
    if ignorados:
        print(f"{ignorados} itens têm '{a.campo_limite}' que não é um número e não foram medidos.")
    return SAIDA_PROBLEMAS if erros else SAIDA_OK


if __name__ == "__main__":
    sys.exit(main())

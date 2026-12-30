#!/usr/bin/env python3
"""Estima, em faixa, quantos tokens uma tradução gasta, antes de começar.

Com um piloto medido (--piloto-letras e --piloto-porcento), diz quantas
janelas de 5 horas o resto leva.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

from _comum import SAIDA_OK, SAIDA_PROBLEMAS, SAIDA_USO, Argumentos, erro, preparar_saida

SUPOSICOES = Path(__file__).resolve().parent / "suposicoes-tokens.json"


def ler_textos(caminho, campo: str = "texto") -> list[str]:
    """Lista JSON (de textos ou objetos) ou JSONL."""
    bruto = Path(caminho).read_text(encoding="utf-8-sig")
    try:
        dados = json.loads(bruto)
    except ValueError:
        dados = [json.loads(x) for x in bruto.splitlines() if x.strip()]
    if not isinstance(dados, list):
        raise ValueError("esperava uma lista JSON ou um arquivo JSONL")
    return [x if isinstance(x, str) else x[campo] for x in dados]


def contar(textos: list[str]) -> dict:
    unicos = [t for t in dict.fromkeys(textos) if t.strip()]
    return {"textos": len(textos), "repetidos": len(textos) - len(set(textos)), "unicos": len(unicos),
            "palavras": sum(len(t.split()) for t in unicos), "letras": sum(map(len, unicos))}


def estimar(letras: int, textos: int, origem: str, idioma: str, perfil: str, s: dict) -> dict:
    """{"leitura": (mínimo, máximo), "escrita": (mínimo, máximo)} em tokens."""
    o, d = origem.lower().split("-")[0], idioma.lower().split("-")[0]
    cpt, fator = s["letras_por_token"], s["perfis"][perfil]["fator"]
    tabela = s["letras_da_traducao_por_letra_do_original"]
    cresce = tabela.get(o, {}).get(d, tabela["padrao"])
    lotes = math.ceil(letras / s["letras_por_lote"]) if letras else 0
    leitura, escrita = [], []
    for i in (0, 1):
        fonte = letras / cpt.get(o, cpt["outro"]) * fator
        traducao = letras * cresce[i] / cpt.get(d, cpt["outro"]) * fator
        formato = textos * s["tokens_de_formato_por_texto"][i] * fator
        revisao = s["parte_revisada"][i]
        leitura.append(round(fonte + formato + lotes * s["tokens_de_instrucoes_e_dicionario_por_lote"][i] * fator
                             + revisao * (fonte + traducao)))
        # A revisão escreve pouco: só as correções (cerca de um décimo do que leu).
        escrita.append(round((traducao + formato) * s["folga_de_adaptacao"][i] + revisao * traducao * 0.1))
    return {"leitura": tuple(leitura), "escrita": tuple(escrita)}


def janelas(total: int, piloto: int, porcento: float) -> tuple[float, float]:
    """Janelas (de 5 horas ou semanas) que o resto leva, com 25% de margem para cada lado."""
    resto = max(total - piloto, 0) / piloto * porcento / 100
    return resto * 0.75, resto * 1.25


def num(n: float) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}".replace(".", ",") + (" milhão" if n < 2_000_000 else " milhões")
    if n >= 1000:
        return f"{n / 1000:.0f} mil"
    return str(round(n))


def main(argv=None) -> int:
    preparar_saida()
    p = Argumentos(prog="estimar_tokens.py", description=__doc__)
    p.add_argument("--textos", help="textos extraídos: JSON ou JSONL")
    p.add_argument("--campo", default="texto", help="nome do campo com o texto (padrão: texto)")
    p.add_argument("--letras", type=int, help="total de letras, se ainda não houver os textos")
    p.add_argument("--idioma", required=True, help="idioma de destino, ex.: pt-BR")
    p.add_argument("--origem", default="en", help="idioma de origem (padrão: en)")
    p.add_argument("--menu-letras", type=int, help="quantas letras são só do menu")
    p.add_argument("--trecho-letras", type=int, default=10000, help="tamanho do trecho piloto")
    p.add_argument("--piloto-letras", type=int, help="letras do piloto já traduzido")
    p.add_argument("--piloto-porcento", type=float, help="quantos pontos da janela de 5 horas o piloto gastou")
    p.add_argument("--piloto-porcento-semanal", type=float, help="quantos pontos do limite semanal o piloto gastou")
    p.add_argument("--suposicoes", default=str(SUPOSICOES), help="JSON com as suposições")
    a = p.parse_args(argv)
    if (a.textos is None) == (a.letras is None):
        erro("informe --textos ou --letras (um dos dois)")
        return SAIDA_USO
    if (a.piloto_letras is None) != (a.piloto_porcento is None) or (a.piloto_porcento_semanal and not a.piloto_letras):
        erro("o piloto precisa de --piloto-letras e --piloto-porcento")
        return SAIDA_USO
    if any(v is not None and v <= 0 for v in (a.letras, a.piloto_letras, a.piloto_porcento, a.piloto_porcento_semanal)):
        erro("letras e porcentagens precisam ser maiores que zero")
        return SAIDA_USO
    try:
        s = json.loads(Path(a.suposicoes).read_text(encoding="utf-8-sig"))
        if a.textos:
            c = contar(ler_textos(a.textos, a.campo))
        else:
            c = {"letras": a.letras, "unicos": math.ceil(a.letras / s["letras_por_texto_se_nao_houver_lista"])}
        total = c["letras"]
        if not total:
            erro("não há texto para estimar")
            return SAIDA_PROBLEMAS
        if a.textos:
            print(f"Medido: {c['textos']} textos, {c['repetidos']} repetidos, {c['unicos']} únicos, "
                  f"{num(c['palavras'])} palavras, {num(total)} letras únicas.")
        else:
            print(f"Informado: {num(total)} letras. A quantidade de textos é estimada.")
        cenarios = ([("Só o menu", min(a.menu_letras, total))] if a.menu_letras else []) + [
            ("Um trecho piloto", min(a.trecho_letras, total)), ("Tudo", total)]
        print(f"Estimativa em tokens, de {a.origem} para {a.idioma} (suposições aproximadas de {s['data']}):")
        for nome, letras in cenarios:
            print(f"\n{nome} ({num(letras)} letras)")
            for perfil in s["perfis"]:
                e = estimar(letras, math.ceil(c["unicos"] * letras / total), a.origem, a.idioma, perfil, s)
                print(f"  {perfil}: leitura de {num(e['leitura'][0])} a {num(e['leitura'][1])}; "
                      f"escrita de {num(e['escrita'][0])} a {num(e['escrita'][1])} (a escrita pesa mais)")
        print()
        for perfil, v in s["perfis"].items():
            print(f"{perfil}: {v['nota']}")
        if a.piloto_letras:
            for porcento, nome in ((a.piloto_porcento, "janela(s) de 5 horas"),
                                   (a.piloto_porcento_semanal, "limite(s) semanal(is)")):
                if porcento:
                    minimo, maximo = janelas(total, a.piloto_letras, porcento)
                    faixa = [f"{x:.1f}".replace(".", ",") for x in (minimo, maximo)]
                    print(f"Pelo piloto, o resto leva de {faixa[0]} a {faixa[1]} {nome}.")
            if a.piloto_porcento < 3:
                print("ATENÇÃO: o piloto gastou menos de 3 pontos. A conta fica ruim; traduza um trecho maior.")
            print("Muda com o modelo, o plano e outras conversas abertas na mesma conta.")
        else:
            print("Para saber em sessões: anote a % usada, traduza um trecho, anote de novo e rode com "
                  "--piloto-letras e --piloto-porcento.")
    except (OSError, ValueError, KeyError, TypeError) as e:
        erro(f"não consegui estimar: {e}")
        return SAIDA_PROBLEMAS
    return SAIDA_OK


if __name__ == "__main__":
    sys.exit(main())

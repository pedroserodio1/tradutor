#!/usr/bin/env python3
"""Divide os textos extraídos em lotes para traduzir e junta tudo de volta.

  preparar  textos (JSON ou JSONL) -> PASTA/lotes/lote-0001.json, ...
  progresso mostra o que falta traduzir
  juntar    lotes traduzidos -> um arquivo {id: texto}
  conferir-dicionario  confere o formato de um dicionário

A tradução de cada lote vai em PASTA/traduzidos/<nome do lote>, como {id: "tradução"}
ou {id: {"texto": ..., "manter": true, "marca": "motivo da dúvida", "nota": ...}}.
Item com marca e sem texto continua pendente. PASTA/traduzidos/decisoes.json vale mais.
Pode rodar "preparar" de novo: nada já traduzido se perde.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import _dicionario
from _comum import SAIDA_OK, SAIDA_PROBLEMAS, SAIDA_USO, Argumentos, erro, ler_dados, preparar_saida

RAIZ = Path(__file__).resolve().parent.parent
SUPOSICOES = Path(__file__).resolve().parent / "suposicoes-tokens.json"


def fora_do_repositorio(caminho) -> None:
    """Textos de jogo não podem cair numa pasta do plugin que vá para o Git."""
    try:
        partes = Path(caminho).resolve().relative_to(RAIZ).parts
    except ValueError:
        return
    if not partes or partes[0] not in ("trabalho", "receitas-locais"):
        raise ValueError(f"{caminho} fica dentro do plugin; use uma pasta de trabalho fora dele")


def registros(caminho, campo_id: str, campo_texto: str) -> list[dict]:
    dados = ler_dados(caminho)
    if isinstance(dados, dict):
        dados = [{campo_id: k, campo_texto: v} for k, v in dados.items()]
    ids = set()
    for n, r in enumerate(dados, 1):
        if not isinstance(r, dict) or campo_id not in r or not isinstance(r.get(campo_texto), str):
            raise ValueError(f"item {n}: faltam os campos '{campo_id}' e '{campo_texto}' (texto)")
        i = str(r[campo_id])
        if i in ids:
            raise ValueError(f"id repetido: {i}")
        ids.add(i)
    return dados


def agrupar(itens_de_entrada: list[dict], campo_id, campo_texto, contexto, cena):
    """Junta textos iguais, na ordem da primeira aparição."""
    itens, ids_de, vazios = {}, {}, []
    for r in itens_de_entrada:
        texto, i = r[campo_texto], str(r[campo_id])
        if not texto.strip():
            vazios.append([i, texto])
            continue
        chave = "t" + hashlib.sha1(texto.encode("utf-8", "surrogatepass")).hexdigest()[:12]
        if chave not in itens:
            item = {"id": chave, "texto": texto}
            for c in dict.fromkeys(([cena] if cena else []) + contexto):
                if r.get(c) not in (None, ""):
                    item[c] = r[c]
            itens[chave] = item
        ids_de.setdefault(chave, []).append(i)
    for chave, ids in ids_de.items():
        if len(ids) > 1:
            itens[chave]["vezes"] = len(ids)
    return list(itens.values()), ids_de, vazios


def dividir(itens: list[dict], tamanho: int, cena) -> list[list[dict]]:
    """Lotes de até `tamanho` letras; se der, corta na troca de cena."""
    cenas = []
    for item in itens:
        if cenas and (not cena or cenas[-1][-1].get(cena) == item.get(cena)):
            cenas[-1].append(item)
        else:
            cenas.append([item])
    lotes, atual, letras = [], [], 0
    for grupo in cenas:
        total = sum(len(i["texto"]) for i in grupo)
        # Cena que não cabe no resto começa num lote novo, se o atual já está pela metade.
        if cena and atual and letras + total > tamanho and letras >= tamanho / 2:
            lotes.append(atual)
            atual, letras = [], 0
        for item in grupo:
            n = len(item["texto"])
            if atual and letras + n > tamanho:
                lotes.append(atual)
                atual, letras = [], 0
            atual.append(item)
            letras += n
    return lotes + ([atual] if atual else [])


def gravar(caminho: Path, dados) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    temporario = caminho.with_name(caminho.name + ".tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=1), encoding="utf-8")
    temporario.replace(caminho)


def traducoes(pasta: Path) -> tuple[dict, list[str]]:
    """{id do item: entrada} de tudo em PASTA/traduzidos, e os avisos."""
    juntas, avisos = {}, []
    arquivos = sorted((pasta / "traduzidos").glob("*.json"), key=lambda a: (a.name == "decisoes.json", a.name))
    for a in arquivos:
        try:
            dados = json.loads(a.read_text(encoding="utf-8-sig"))
            if not isinstance(dados, dict):
                raise ValueError("esperava um objeto {id: tradução}")
        except ValueError as e:
            avisos.append(f"{a.name} ignorado: {e}")
            continue
        for chave, v in dados.items():
            v = {"texto": v} if isinstance(v, str) else v
            if not isinstance(v, dict):
                avisos.append(f"{a.name}: {chave} em formato desconhecido")
                continue
            antes = juntas.get(chave, {})
            if isinstance(v.get("texto"), str) and v["texto"].strip():
                if antes.get("texto") not in (None, v["texto"]) and a.name != "decisoes.json":
                    avisos.append(f"{chave} tem duas traduções; ficou a de {a.name}")
                juntas[chave] = v
            elif "texto" not in antes:
                juntas[chave] = {k: x for k, x in v.items() if k != "texto"}
    return juntas, avisos


def ler_indice(pasta: Path) -> dict:
    caminho = pasta / "indice.json"
    if not caminho.is_file():
        raise ValueError(f"não achei {caminho}; rode 'preparar' primeiro")
    return json.loads(caminho.read_text(encoding="utf-8"))


def situacao(pasta: Path) -> tuple[int, int]:
    indice = ler_indice(pasta)
    feitas, avisos = traducoes(pasta)
    pendentes, marcados = [], 0
    for nome, ids in indice["lotes"].items():
        falta = [i for i in ids if "texto" not in feitas.get(i, {})]
        marcados += sum(1 for i in falta if feitas.get(i, {}).get("marca"))
        if falta:
            pendentes.append((nome, len(falta)))
    total = sum(map(len, indice["lotes"].values()))
    falta = sum(n for _, n in pendentes)
    print(f"{total - falta} de {total} textos únicos traduzidos; "
          f"{len(pendentes)} de {len(indice['lotes'])} lotes pendentes.")
    if pendentes:
        print("Próximos: " + ", ".join(f"{n} ({q})" for n, q in pendentes[:5]))
    if marcados:
        print(f"{marcados} marcados esperam decisão (grave em traduzidos/decisoes.json).")
    for a in avisos[:10]:
        print(f"Aviso: {a}")
    return falta, marcados


def preparar(a) -> int:
    pasta = Path(a.pasta)
    fora_do_repositorio(pasta)
    tamanho = a.letras_por_lote or json.loads(SUPOSICOES.read_text(encoding="utf-8-sig"))["letras_por_lote"]
    if tamanho <= 0:
        erro("--letras-por-lote precisa ser maior que zero")
        return SAIDA_USO
    local = a.dicionario or (pasta / "dicionario.json" if (pasta / "dicionario.json").is_file() else None)
    verbetes = _dicionario.carregar(a.origem, a.idioma, local)
    entrada = registros(a.textos, a.campo_id, a.campo_texto)
    contexto = [c for c in a.contexto.split(",") if c]
    itens, ids_de, vazios = agrupar(entrada, a.campo_id, a.campo_texto, contexto, a.cena)
    if not itens:
        erro("não há texto para traduzir")
        return SAIDA_PROBLEMAS
    for velho in (pasta / "lotes").glob("lote-*.json"):
        velho.unlink()
    indice = {"origem": a.origem, "idioma": a.idioma, "lotes": {},
              "ordem": [str(r[a.campo_id]) for r in entrada], "itens": ids_de, "vazios": vazios}
    anteriores = []
    for n, lote in enumerate(dividir(itens, tamanho, a.cena), 1):
        nome = f"lote-{n:04d}.json"
        textos = [i["texto"] for i in lote]
        dados = {"lote": nome, "origem": a.origem, "idioma": a.idioma,
                 "dicionario": _dicionario.presentes(verbetes, textos)}
        if anteriores:
            dados["antes"] = anteriores  # só contexto: não traduzir
        dados["itens"] = lote
        gravar(pasta / "lotes" / nome, dados)
        indice["lotes"][nome] = [i["id"] for i in lote]
        anteriores = textos[-3:]
    gravar(pasta / "indice.json", indice)
    (pasta / "traduzidos").mkdir(exist_ok=True)
    print(f"{len(entrada)} textos lidos, {len(itens)} únicos, {len(vazios)} vazios, "
          f"{len(indice['lotes'])} lotes em {pasta / 'lotes'}.")
    situacao(pasta)
    return SAIDA_OK


def juntar(a) -> int:
    pasta, saida = Path(a.pasta), Path(a.saida)
    fora_do_repositorio(saida)
    indice = ler_indice(pasta)
    feitas, avisos = traducoes(pasta)
    textos, manter = dict(indice["vazios"]), []
    faltam, marcados = [], []
    for chave, ids in indice["itens"].items():
        v = feitas.get(chave, {})
        if "texto" not in v:
            (marcados if v.get("marca") else faltam).extend(ids)
            continue
        for i in ids:
            textos[i] = v["texto"]
            if v.get("manter"):
                manter.append(i)
    gravar(saida, {i: textos[i] for i in indice["ordem"] if i in textos})
    lista_manter = saida.with_name(saida.stem + ".manter.json")
    if manter:
        gravar(lista_manter, manter)
    elif lista_manter.is_file():
        lista_manter.unlink()
    print(f"{len(textos)} de {len(indice['ordem'])} textos gravados em {saida}.")
    if manter:
        print(f"{len(manter)} marcados como 'manter': {lista_manter}")
    for nome, ids in (("Sem tradução", faltam), ("Esperando decisão", marcados)):
        if ids:
            print(f"{nome}: {len(ids)} (ex.: {', '.join(ids[:5])})")
    for x in avisos[:10]:
        print(f"Aviso: {x}")
    return SAIDA_PROBLEMAS if faltam or marcados else SAIDA_OK


def main(argv=None) -> int:
    preparar_saida()
    p = Argumentos(prog="preparar_lotes.py", description=__doc__)
    sub = p.add_subparsers(dest="comando", required=True, parser_class=Argumentos, title="comandos")
    s = sub.add_parser("preparar", help="cria os lotes")
    s.add_argument("--textos", required=True, help="textos extraídos: JSON ou JSONL")
    s.add_argument("--pasta", required=True, help="pasta de trabalho dos lotes, fora do plugin")
    s.add_argument("--idioma", required=True, help="idioma de destino, ex.: pt-BR")
    s.add_argument("--origem", default="en", help="idioma de origem (padrão: en)")
    s.add_argument("--campo-id", default="id", help="campo com o id (padrão: id)")
    s.add_argument("--campo-texto", default="texto", help="campo com o texto (padrão: texto)")
    s.add_argument("--contexto", default="quem", help="campos de contexto, separados por vírgula (padrão: quem)")
    s.add_argument("--cena", help="campo que identifica a cena, ex.: rotulo")
    s.add_argument("--letras-por-lote", type=int, help="tamanho do lote (padrão: o da estimativa)")
    s.add_argument("--dicionario", help="dicionário local (padrão: PASTA/dicionario.json, se existir)")
    s = sub.add_parser("progresso", help="mostra o que falta")
    s.add_argument("--pasta", required=True, help="pasta de trabalho dos lotes")
    s = sub.add_parser("juntar", help="junta os lotes traduzidos")
    s.add_argument("--pasta", required=True, help="pasta de trabalho dos lotes")
    s.add_argument("--saida", required=True, help="arquivo {id: texto} a gravar")
    s = sub.add_parser("conferir-dicionario", help="confere o formato de um dicionário")
    s.add_argument("arquivo", help="dicionário em JSON")
    a = p.parse_args(argv)
    try:
        if a.comando == "preparar":
            return preparar(a)
        if a.comando == "juntar":
            return juntar(a)
        if a.comando == "progresso":
            situacao(Path(a.pasta))
            return SAIDA_OK
        print(f"Formato certo: {len(_dicionario.ler(a.arquivo)['verbetes'])} verbetes.")
        return SAIDA_OK
    except (OSError, ValueError, KeyError) as e:
        erro(str(e))
        return SAIDA_PROBLEMAS


if __name__ == "__main__":
    sys.exit(main())

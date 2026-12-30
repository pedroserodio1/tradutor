"""Cria o pacote de patch comparando a pasta original com a traduzida."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import unicodedata
import zipfile
from pathlib import Path

import _delta
import identificar
from _comum import SAIDA_USO, tamanho_legivel
from _pacote import (FORMATO, MB, RESERVADO, ErroPatch, Pacote, caminho_seguro, checar_anticheat, checar_codigo,
                     eh_atalho, sha256_de)

INSTALADOR = Path(__file__).resolve().parent / "instalador"


# --- Info e saída -----------------------------------------------------------
def ler_info(caminho) -> dict:
    try:
        return json.loads(Path(caminho).read_text(encoding="utf-8-sig"))
    except OSError as e:
        raise ErroPatch(f"não consegui ler {caminho}: {e.strerror}", SAIDA_USO) from e
    except ValueError as e:
        raise ErroPatch(f"{caminho} não é um JSON válido: {e}", SAIDA_USO) from e


def _conferir_info(info) -> None:
    if not isinstance(info, dict) or not isinstance(info.get("jogo"), dict) or not str(info["jogo"].get("nome") or "").strip():
        raise ErroPatch("a info precisa de \"jogo\": {\"nome\": ...}", SAIDA_USO)
    for campo in ("idioma", "idioma_original"):
        if campo == "idioma" or campo in info:
            if not re.fullmatch(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*", str(info.get(campo) or "")):
                raise ErroPatch(f"\"{campo}\" precisa ser um código de idioma, ex.: \"pt-BR\"", SAIDA_USO)
    for campo in ("configurar", "ignorar", "incluir"):
        if not isinstance(info.get(campo, []), list):
            raise ErroPatch(f"\"{campo}\" precisa ser uma lista", SAIDA_USO)
    if not isinstance(info.get("gerados", {}), dict) or not all(isinstance(v, list) for v in info.get("gerados", {}).values()):
        raise ErroPatch("\"gerados\" precisa ser {\"arquivo nosso\": [\"arquivo que o jogo cria\"]}", SAIDA_USO)


def nome_de_pasta(texto: str) -> str:
    limpo = re.sub(r'[\x00-\x1f<>:"/\\|?*%]', "", texto)
    return re.sub(r"\s+", " ", limpo).strip(" .")[:80].strip(" .") or "traducao"


def preencher(texto: str, valores: dict) -> str:
    for k, v in valores.items():
        texto = texto.replace("{" + k + "}", str(v))
    return texto


def carregar_textos(idioma: str) -> tuple[dict, bool]:
    """Textos do instalador no idioma pedido; inglês se não houver. Diz se achou."""
    todos = {p.stem.lower(): p for p in sorted((INSTALADOR / "textos").glob("*.json"))}
    base = idioma.lower().split("-")[0]
    achado = (todos.get(idioma.lower()) or todos.get(base)
              or next((p for n, p in todos.items() if n.split("-")[0] == base), None))
    return json.loads((achado or todos["en"]).read_text(encoding="utf-8")), achado is not None


def exigir_fora_do_git(pasta: Path) -> None:
    """Tradução nunca fica em repositório. Pasta ignorada pelo Git é aceita."""
    pasta = Path(os.path.abspath(pasta))
    repo = next((p for p in (pasta, *pasta.parents) if (p / ".git").exists()), None)
    if not repo:
        return
    # Testa um nome neutro: quem precisa estar ignorada é a pasta, não só o tipo do arquivo.
    try:
        r = subprocess.run(["git", "-C", str(repo), "check-ignore", "-q", str(pasta / "sonda")], capture_output=True, timeout=30)
        ignorada = r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        ignorada = False
    if not ignorada:
        raise ErroPatch(f"não salvo tradução dentro de um repositório Git ({repo}). Ela é de quem traduziu. "
                        "Escolha outra pasta em --saida, ou uma pasta ignorada pelo Git.")


def _resolver_saida(info: dict, textos: dict, saida, distribuir: bool) -> tuple[Path, str]:
    nome = nome_de_pasta(preencher(textos["nome_da_pasta"], {"idioma": info["idioma"], "jogo": info["jogo"]["nome"]}))
    destino = Path(os.path.abspath(saida)) if saida else Path.home() / "Traducoes" / nome
    if distribuir and destino.suffix.lower() != ".zip":
        destino = destino / f"{nome}.zip"
    em_zip = destino.suffix.lower() == ".zip"
    exigir_fora_do_git(destino.parent if em_zip else destino)
    if destino.exists() and (em_zip or not destino.is_dir() or any(destino.iterdir())):
        raise ErroPatch(f"{destino} já existe. Escolha outro lugar em --saida; não apago nada.")
    return destino, nome


# --- Comparação -------------------------------------------------------------
def _combina(rel: str, padroes: list) -> bool:
    """Padrões com * e ?; o nome de uma pasta vale para tudo dentro dela."""
    baixo = rel.lower()
    for p in padroes:
        p = str(p).replace("\\", "/").lower().rstrip("/")
        if fnmatch.fnmatchcase(baixo, p) or baixo.startswith(p + "/"):
            return True
    return False


def _listar(pasta: Path, ignorar: list) -> dict[str, tuple[str, Path]]:
    """{caminho em minúsculas: (caminho, arquivo)}"""
    return {rel.lower(): (rel, p) for rel, p in identificar.listar(pasta)[0]
            if not rel.lower().startswith(RESERVADO) and not _combina(rel, ignorar)}


def _mesmo_conteudo(a: Path, b: Path) -> bool:
    x, y = a.stat(), b.stat()
    if x.st_size != y.st_size:
        return False
    if x.st_ino and (x.st_ino, x.st_dev) == (y.st_ino, y.st_dev):
        return True  # arquivos ligados: é o mesmo no disco
    with open(a, "rb") as f, open(b, "rb") as g:
        while (p := f.read(MB)) == g.read(MB):
            if not p:
                return True
    return False


def _criar_diferenca(original: Path, novo: Path, destino: Path) -> tuple[int, str]:
    with _delta.mapear(original) as a, _delta.mapear(novo) as b:
        with open(destino, "wb") as f:
            inseridos = _delta.gravar(a, b, f)
        h = hashlib.sha256()  # prova na hora que o patch refaz o arquivo
        with open(destino, "rb") as f:
            _delta.reconstruir(a, f, h.update, len(b))
    final = sha256_de(novo)
    if h.hexdigest() != final:
        raise ErroPatch(f"erro interno: a diferença de {novo.name} não refaz o arquivo")
    return inseridos, final


# --- Arquivos que acompanham ------------------------------------------------
def montar_leia_me(info: dict, textos: dict, tem_bps: bool, com_instalador: bool) -> bytes:
    v = {"instalar": textos["arquivo_instalar"], "desinstalar": textos["arquivo_desinstalar"],
         "versao": info["versao_do_patch"], "idioma": info["idioma"], "jogo": info["jogo"]["nome"]}
    v["titulo"] = preencher(textos["titulo"], v)
    linhas = [preencher(x, v) for x in textos["leia_me" if com_instalador else "leia_me_simples"]]
    if not info["testado_no_jogo"]:
        linhas.append(textos["leia_me_nao_testado"])
    if info.get("requisitos", {}).get("pagina_de_codigo"):
        linhas.append(preencher(textos["leia_me_pagina"], {"pagina": info["requisitos"]["pagina_de_codigo"]}))
    if tem_bps:
        linhas.append(textos["leia_me_bps"])
    return b"\xef\xbb\xbf" + ("\r\n".join(linhas) + "\r\n").encode("utf-8")


def montar_bat(textos: dict, acao: str) -> bytes:
    """O .bat é só ASCII: o cmd lê o arquivo na codificação antiga do Windows."""
    aviso = unicodedata.normalize("NFKD", textos["bat_sem_extrair"]).encode("ascii", "ignore").decode()
    aviso = re.sub(r"[^A-Za-z0-9 .,]", "", aviso).strip() or "Extract the zip file first."
    return ("\r\n".join((
        "@echo off", "setlocal DisableDelayedExpansion", "chcp 65001 >nul",
        'if not exist "%~dp0patch\\instalador\\instalar.ps1" goto extrair',
        '"%SystemRoot%\\System32\\WindowsPowerShell\\v1.0\\powershell.exe" -NoProfile -ExecutionPolicy Bypass '
        f'-File "%~dp0patch\\instalador\\instalar.ps1" -Acao {acao} %*',
        "exit /b %ERRORLEVEL%", ":extrair", f"echo {aviso}", "pause", "exit /b 2")) + "\r\n").encode("ascii")


# --- Criar ------------------------------------------------------------------
def criar(original, traduzido, info: dict, saida=None, distribuir: bool = False,
          permitir_executavel: bool = False, conteudo_conferido: bool = False) -> tuple[Path, list[str]]:
    original, traduzido = Path(os.path.abspath(original)), Path(os.path.abspath(traduzido))
    if not ((original.is_dir() and traduzido.is_dir()) or (original.is_file() and traduzido.is_file())):
        raise ErroPatch("--original e --traduzido precisam existir e ser duas pastas ou dois arquivos", SAIDA_USO)
    _conferir_info(info)
    unico, info, avisos = original.is_file(), dict(info), []
    info.setdefault("versao_do_patch", "0.1.0")
    info["testado_no_jogo"] = info.get("testado_no_jogo") is True
    checar_anticheat(original.parent if unico else original)
    textos, tem_textos = carregar_textos(info["idioma"])
    if not tem_textos:
        avisos.append(f"Não há textos do instalador em {info['idioma']}; usei inglês. "
                      f"Para mudar, crie scripts/instalador/textos/{info['idioma']}.json.")
    if "idioma_original" not in info:
        avisos.append("A info não diz o idioma de origem do jogo (\"idioma_original\").")
    destino, nome = _resolver_saida(info, textos, saida, distribuir)
    if not unico and any(p in (destino, *destino.parents) for p in (original, traduzido)):
        raise ErroPatch("--saida não pode ficar dentro das pastas do jogo")

    configurar, ignorar, incluir = (info.pop(c, []) for c in ("configurar", "ignorar", "incluir"))
    gerados = {str(k).lower(): v for k, v in info.pop("gerados", {}).items()}
    ops = [{"tipo": "configurar", **{k: (c.get(k) if isinstance(c, dict) else None)
                                     for k in ("arquivo", "secao", "chave", "valor")}} for c in configurar]
    configurados = {str(o["arquivo"]).lower() for o in ops}
    if unico:
        antes, depois = {"x": (original.name, original)}, {"x": (original.name, traduzido)}
        info["jogo"] = {**info["jogo"], "arquivo_unico": True}
        incluir = []
    else:
        antes, depois = _listar(original, ignorar), _listar(traduzido, ignorar)
        sumiram = [rel for k, (rel, _) in antes.items() if k not in depois]
        if sumiram:
            avisos.append(f"O patch não apaga arquivos. {len(sumiram)} existem só no original, ex.: {sumiram[0]}.")

    mudancas, fora = [], []
    for k, (rel, b) in depois.items():
        if k in configurados or (k in antes and _mesmo_conteudo(antes[k][1], b)):
            continue
        if incluir and not _combina(rel, incluir):
            fora.append(rel)
            continue
        if eh_atalho(b) or not caminho_seguro(rel):
            raise ErroPatch(f"não consigo colocar em um patch: {rel} (atalho ou nome não aceito)")
        mudancas.append((k, rel, b))
    if fora:
        avisos.append(f"{len(fora)} mudança(s) fora da lista \"incluir\" não entraram no patch, ex.: {', '.join(fora[:3])}. "
                      "Se alguém abriu o jogo nesta cópia, é o esperado; senão, confira.")
    por_tamanho: dict[int, list[Path]] = {}
    for _, p in antes.values():
        por_tamanho.setdefault(p.stat().st_size, []).append(p)

    destino.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=RESERVADO + "tmp-", dir=destino.parent) as tmp:
        base = Path(tmp) / nome
        patch = base / "patch" if distribuir else base
        (patch / "dados").mkdir(parents=True)
        nossos, pesado, soma = {k for k, _, _ in mudancas}, [], 0
        for n, (k, rel, b) in enumerate(mudancas, 1):
            checar_codigo(rel, b, permitir_executavel)
            dados, tamanho = f"dados/{n:04d}", b.stat().st_size
            if k in antes:
                rel, a = antes[k]
                inseridos, final = _criar_diferenca(a, b, patch / dados)
                if inseridos > 64 * 1024 and inseridos > 0.3 * tamanho:
                    pesado.append(f"{rel} ({100 * inseridos // tamanho}% do arquivo vai no patch)")
                ops.append({"tipo": "diferenca", "arquivo": rel, "dados": dados, "sha256_original": sha256_de(a),
                            "sha256_final": final, "tamanho_final": tamanho})
                continue
            shutil.copyfile(b, patch / dados)
            soma += tamanho
            if tamanho and any(_mesmo_conteudo(b, o) for o in por_tamanho.get(tamanho, ())):
                pesado.append(f"{rel} (é cópia de um arquivo do jogo)")
            op = {"tipo": "adicionar", "arquivo": rel, "dados": dados, "sha256_final": sha256_de(patch / dados),
                  "tamanho_final": tamanho}
            criados = gerados.get(k) or ([rel + "c"] if k.endswith(".rpy") else [])  # o Ren'Py compila o .rpy ao lado
            criados = [g for g in criados if str(g).lower() not in nossos]
            if criados:
                op["gerados"] = criados
            ops.append(op)
        if soma > 20 * MB:
            pesado.append(f"os arquivos novos somam {tamanho_legivel(soma)}")
        if not ops:
            raise ErroPatch("não há diferença entre o original e o traduzido. Nenhum patch foi criado.")
        if "conferir" not in info and not any(o["tipo"] == "diferenca" for o in ops):
            # Sem diferença, nenhum hash prova que a pasta é a do jogo: usa arquivos que ela precisa ter.
            chaves = sorted((k for k in antes if k not in configurados and caminho_seguro(antes[k][0])),
                            key=lambda k: (k.count("/"), not k.endswith(".exe"), k))
            info["conferir"] = [{"arquivo": antes[k][0]} for k in chaves[:3]]
        pacote_info = {"formato": FORMATO, **{k: v for k, v in info.items() if k not in ("formato", "operacoes")}, "operacoes": ops}
        (patch / "patch.json").write_text(json.dumps(pacote_info, ensure_ascii=False, indent=2) + "\n",
                                          encoding="utf-8", newline="\n")
        Pacote(patch).fechar()  # o que sai daqui passa pelas mesmas regras de quem aplica
        if pesado:
            aviso = ("ATENÇÃO: este patch pode levar conteúdo do jogo e NÃO deve ser publicado assim: " + "; ".join(pesado[:5])
                     + ". Se o arquivo é comprimido, prefira alterar por dentro e fechar com a mesma compressão.")
            if distribuir and not conteudo_conferido:
                raise ErroPatch(aviso + " Pacote não criado. Se conferiu que é tudo da tradução, repita com --conteudo-conferido.")
            avisos.append(aviso)
        if unico:
            with _delta.mapear(original) as a, _delta.mapear(traduzido) as b, open(base / f"{nome}.bps", "wb") as f:
                _delta.gravar_bps(a, b, f)
        (base / f"{textos['arquivo_leia_me']}.txt").write_bytes(montar_leia_me(pacote_info, textos, unico, distribuir))
        if distribuir:
            (patch / "instalador").mkdir()
            for arquivo in ("instalar.ps1", "anticheat.json"):
                shutil.copyfile(INSTALADOR / arquivo, patch / "instalador" / arquivo)
            (patch / "instalador" / "textos.json").write_text(json.dumps(textos, ensure_ascii=False, indent=1), encoding="utf-8")
            for chave, acao in (("arquivo_instalar", "aplicar"), ("arquivo_desinstalar", "desfazer")):
                (base / f"{textos[chave]}.bat").write_bytes(montar_bat(textos, acao))
        if destino.suffix.lower() == ".zip":
            pronto = Path(tmp) / "pronto.zip"
            with zipfile.ZipFile(pronto, "w", zipfile.ZIP_DEFLATED) as z:
                for p in sorted(base.rglob("*")):
                    if p.is_file():
                        z.write(p, p.relative_to(base.parent if distribuir else base).as_posix())
            os.replace(pronto, destino)
        else:
            if destino.exists():
                destino.rmdir()  # já conferido: está vazia
            os.replace(base, destino)
    return destino, avisos

"""Verificar, aplicar e desfazer. instalador/instalar.ps1 segue a mesma lógica e o mesmo registro."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
import zipfile
from pathlib import Path

import _delta
import _ini
from _comum import SAIDA_USO, tamanho_legivel
from _pacote import (FORMATO, HASH, MB, PASTA_BACKUP, RESERVADO, ErroPatch, Jogo, Pacote, apagar_pasta,
                     caminho_seguro, checar_anticheat, checar_codigo, resolver, sha256_de)

_ORIGINAIS = re.compile(r"originais/[0-9]{4,}")
APLICADO, NAO_APLICADO, PARCIAL, OUTRA_VERSAO, OCUPADO = (
    "aplicado", "não aplicado", "parcial", "versão diferente", "ocupado")


# --- Situação ---------------------------------------------------------------
def achar_jogo(caminho, pacote: Pacote) -> Jogo:
    """Os caminhos do patch partem da pasta de instalação. Se a pessoa apontar uma subpasta, sobe até ela."""
    jogo, ops = Jogo(caminho), pacote.info["operacoes"]
    if jogo.arquivo:
        if len(ops) != 1 or ops[0]["tipo"] != "diferenca":
            raise ErroPatch("este patch é para a pasta do jogo, não para um arquivo.", SAIDA_USO)
        return jogo
    precisa = [o["arquivo"] for o in ops if o["tipo"] != "adicionar"] + [c["arquivo"] for c in pacote.info.get("conferir", [])]
    if precisa and not (jogo.raiz / precisa[0]).is_file():
        pastas, partes = precisa[0].lower().split("/")[:-1], jogo.raiz.parts
        for i in range(1, min(len(pastas), len(partes) - 1) + 1):
            acima = Path(*partes[:-i])
            if [x.lower() for x in partes[-i:]] == pastas[:i] and (acima / precisa[0]).is_file():
                return Jogo(acima)
    return jogo


def montar_alvos(jogo: Jogo, pacote: Pacote, virtual: dict | None = None) -> list[dict]:
    """Uma entrada por arquivo, com a situação dele.

    `virtual` diz como cada arquivo ficará depois de desfazer o patch atual:
    um caminho (backup), bytes, ou None se o arquivo vai deixar de existir.
    """
    alvos: dict[str, dict] = {}
    for op in pacote.info["operacoes"]:
        rel = jogo.arquivo or op["arquivo"]
        alvos.setdefault(rel.lower(), {"arquivo": rel, "tipo": op["tipo"], "ops": []})["ops"].append(op)
    for chave, a in alvos.items():
        caminho = a["caminho"] = resolver(jogo.raiz, a["arquivo"])
        if virtual is not None and chave in virtual:
            fonte, ocupado = virtual[chave], False
        else:
            fonte, ocupado = (caminho, False) if caminho.is_file() else (None, caminho.exists())
        a["fonte"], a["sha"] = fonte, None if fonte is None else sha256_de(fonte)
        op = a["ops"][0]
        if a["tipo"] == "configurar":
            if fonte is None:
                a["situacao"] = OUTRA_VERSAO
                continue
            dados = fonte if isinstance(fonte, bytes) else fonte.read_bytes()
            try:
                certos = [(_ini.ler(dados, o["secao"], o["chave"]) or "").strip() == o["valor"].strip() for o in a["ops"]]
            except _ini.ErroIni as e:
                raise ErroPatch(f"{a['arquivo']}: {e}. Nada foi alterado.") from e
            a["situacao"] = APLICADO if all(certos) else NAO_APLICADO
        elif a["sha"] == op["sha256_final"]:
            a["situacao"] = APLICADO
        elif a["tipo"] == "adicionar":
            a["situacao"] = OCUPADO if fonte is not None or ocupado else NAO_APLICADO
        else:
            a["situacao"] = NAO_APLICADO if a["sha"] == op["sha256_original"] else OUTRA_VERSAO
    return list(alvos.values())


def checar_referencias(jogo: Jogo, pacote: Pacote) -> str | None:
    """Arquivos que mostram que a pasta é a do jogo certo. Devolve o que não bate."""
    for c in pacote.info.get("conferir", []):
        p = resolver(jogo.raiz, c["arquivo"])
        if not p.is_file() or (c.get("sha256") and sha256_de(p) != c["sha256"]):
            return c["arquivo"]
    return None


def verificar(caminho_jogo, caminho_pacote) -> tuple[str, list[str]]:
    with Pacote(caminho_pacote) as pacote:
        jogo = achar_jogo(caminho_jogo, pacote)
        alvos, falta = montar_alvos(jogo, pacote), checar_referencias(jogo, pacote)
    ruins = [a["arquivo"] for a in alvos if a["situacao"] in (OUTRA_VERSAO, OCUPADO)] + ([falta] if falta else [])
    if ruins:
        return OUTRA_VERSAO, ruins
    estados = {a["situacao"] for a in alvos}
    return (estados.pop() if len(estados) == 1 else PARCIAL), []


# --- Backup e desfazer ------------------------------------------------------
def _gravar_json(caminho: Path, dados: dict) -> None:
    tmp = caminho.with_name(caminho.name + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, caminho)


def ler_registro(jogo: Jogo) -> dict:
    try:
        r = json.loads(jogo.registro.read_text(encoding="utf-8-sig"))
        ok = r["formato"] == FORMATO and r["estado"] in ("aplicando", "aplicado")
        for i in r["arquivos"]:
            ok = ok and caminho_seguro(i["arquivo"]) and HASH.fullmatch(i["sha256_final"])
            ok = ok and isinstance(i["ajustes"], list) and all(caminho_seguro(g) for g in i["gerados"])
            if i["original"] is not None:
                ok = ok and _ORIGINAIS.fullmatch(i["original"]) and HASH.fullmatch(i["sha256_original"])
        ok = ok and all(caminho_seguro(p) for p in r["pastas_criadas"])
    except (ValueError, KeyError, TypeError, AttributeError):
        ok = False
    if not ok:
        raise ErroPatch(f"o registro do backup está danificado ({jogo.registro}). Nada foi alterado.")
    return r


def planejar_restauro(jogo: Jogo, registro: dict) -> tuple[list[tuple], list[str]]:
    """Decide o que fazer com cada arquivo, sem tocar em nada. Pode ser repetido sem dano."""
    trocas, mantidos = [], []
    for item in reversed(registro["arquivos"]):
        alvo = resolver(jogo.raiz, item["arquivo"])
        atual = sha256_de(alvo) if alvo.is_file() else None
        if item["original"] is None:
            if atual not in (None, item["sha256_final"]):
                mantidos.append(item["arquivo"])
                continue
            # O registro só lista gerados que não existiam antes de aplicar.
            for g in item["gerados"]:
                p = resolver(jogo.raiz, g)
                if p.is_file():
                    trocas.append(("apagar", g, p, None))
            if atual:
                trocas.append(("apagar", item["arquivo"], alvo, None))
        elif atual == item["sha256_original"]:
            pass  # nunca foi trocado, já voltou, ou a Steam restaurou
        elif atual is None or atual == item["sha256_final"]:
            guardado = jogo.backup / item["original"]
            if not guardado.is_file() or sha256_de(guardado) != item["sha256_original"]:
                raise ErroPatch(f"o backup de {item['arquivo']} sumiu ou está danificado. Nada foi alterado. "
                                "Na Steam, use 'Verificar integridade dos arquivos'.")
            trocas.append(("voltar", item["arquivo"], alvo, guardado))
        elif item["ajustes"]:  # a pessoa mudou outra coisa no INI: volta só a nossa chave
            dados = alvo.read_bytes()
            try:
                for a in reversed(item["ajustes"]):
                    dados = _ini.trocar(dados, a["secao"], a["chave"], a["valor_anterior"])
            except _ini.ErroIni as e:
                raise ErroPatch(f"{item['arquivo']}: {e}. Nada foi alterado.") from e
            trocas.append(("ajustar", item["arquivo"], alvo, dados))
        else:
            mantidos.append(item["arquivo"])
    return trocas, mantidos


def restaurar(jogo: Jogo, registro: dict, trocas: list[tuple]) -> None:
    for acao, _, alvo, fonte in trocas:
        if acao == "apagar":
            alvo.unlink()
        elif acao == "voltar":
            os.replace(fonte, alvo)
        else:
            tmp = jogo.backup / "ajuste.tmp"
            tmp.write_bytes(fonte)
            os.replace(tmp, alvo)
    for p in reversed(registro["pastas_criadas"]):
        try:
            resolver(jogo.raiz, p).rmdir()
        except OSError:
            pass  # não existe ou tem outros arquivos: fica


def desfazer(caminho_jogo) -> str:
    jogo = Jogo(caminho_jogo)
    if not jogo.registro.is_file() and not jogo.arquivo:
        # A pessoa pode ter apontado uma subpasta da instalação.
        for acima in list(jogo.raiz.parents)[:4]:
            if (acima / PASTA_BACKUP / "registro.json").is_file():
                jogo = Jogo(acima)
                break
    if not jogo.registro.is_file():
        raise ErroPatch(f"não encontrei tradução aplicada em {caminho_jogo}.")
    registro = ler_registro(jogo)
    trocas, mantidos = planejar_restauro(jogo, registro)
    restaurar(jogo, registro, trocas)
    apagar_pasta(jogo.preparo)
    if not mantidos:
        apagar_pasta(jogo.backup)
        return "Pronto: o jogo voltou ao original."
    antigo = jogo.raiz / f"{RESERVADO}antigo-{time.strftime('%Y%m%d-%H%M%S')}"
    os.replace(jogo.backup, antigo)
    return ("Desfiz o que era da tradução. Estes arquivos mudaram depois dela e ficaram como estão: "
            f"{', '.join(mantidos[:10])}{' ...' if len(mantidos) > 10 else ''}. Os originais antigos estão em {antigo}.")


# --- Aplicar ----------------------------------------------------------------
def _montar_novo(pacote: Pacote, alvo: dict, destino: Path) -> str:
    """Monta o arquivo novo fora do lugar e devolve o hash. Não toca no original."""
    op, fonte = alvo["ops"][0], alvo["fonte"]
    if alvo["tipo"] == "configurar":
        dados, alvo["ajustes"] = fonte if isinstance(fonte, bytes) else fonte.read_bytes(), []
        try:
            for o in alvo["ops"]:
                alvo["ajustes"].append({"secao": o["secao"], "chave": o["chave"],
                                        "valor_anterior": _ini.ler(dados, o["secao"], o["chave"])})
                dados = _ini.trocar(dados, o["secao"], o["chave"], o["valor"])
        except _ini.ErroIni as e:
            raise ErroPatch(f"{alvo['arquivo']}: {e}. Nada foi alterado.") from e
        destino.write_bytes(dados)
        return sha256_de(dados)
    h, total = hashlib.sha256(), 0
    with pacote.abrir(op["dados"]) as origem, open(destino, "wb") as f:
        def escrever(b):
            h.update(b)
            f.write(b)
        try:
            if alvo["tipo"] == "adicionar":
                while pedaco := origem.read(MB):
                    total += len(pedaco)
                    if total > op["tamanho_final"]:
                        break
                    escrever(pedaco)
            else:
                with _delta.mapear(fonte) as original:
                    _delta.reconstruir(original, origem, escrever, op["tamanho_final"])
        except (_delta.ErroDelta, zipfile.BadZipFile) as e:
            raise ErroPatch(f"pacote danificado em {alvo['arquivo']}: {e}. Nada foi alterado.") from e
    if h.hexdigest() != op["sha256_final"]:
        raise ErroPatch(f"pacote danificado: {alvo['arquivo']} não ficou como deveria. Nada foi alterado.")
    return h.hexdigest()


def _pastas_que_faltam(raiz: Path, alvos: list[dict]) -> list[str]:
    faltam: dict[str, str] = {}
    for a in alvos:
        partes = a["arquivo"].split("/")[:-1]
        for i in range(1, len(partes) + 1):
            p = "/".join(partes[:i])
            if p.lower() not in faltam and not (raiz / p).is_dir():
                faltam[p.lower()] = p
    return list(faltam.values())


def _olhar_traducao_antiga(jogo: Jogo, pacote: Pacote):
    """Devolve (registro antigo, trocas para desfazer, arquivos como ficarão); tudo vazio se não há."""
    if not jogo.registro.is_file():
        guardados = jogo.backup / "originais"
        if guardados.is_dir() and any(guardados.iterdir()):
            raise ErroPatch(f"há um backup sem registro em {jogo.backup}. Guarde ou apague essa pasta antes. Nada foi alterado.")
        return None, [], None
    antigo = ler_registro(jogo)
    if antigo["estado"] != "aplicado":
        raise ErroPatch("uma aplicação anterior parou no meio. Rode 'desfazer' antes. Nada foi alterado.")
    trocas, mantidos = planejar_restauro(jogo, antigo)
    if mantidos:
        raise ErroPatch(f"já há uma tradução aplicada, mas {mantidos[0]} mudou depois dela. "
                        "Rode 'desfazer' antes. Nada foi alterado.")
    return antigo, trocas, {rel.lower(): None if acao == "apagar" else fonte for acao, rel, _, fonte in trocas}


def aplicar(caminho_jogo, caminho_pacote, permitir_executavel: bool = False) -> list[str]:
    """Aplica e devolve as mensagens. Se já houver outra tradução, desfaz a antiga antes."""
    ja_esta = "Esta tradução já está aplicada. Não precisei mudar nada."
    with Pacote(caminho_pacote) as pacote:
        jogo = achar_jogo(caminho_jogo, pacote)
        checar_anticheat(jogo.raiz)
        mensagens = [m for m in (pacote.aviso_de_requisito(),) if m]
        falta = checar_referencias(jogo, pacote)
        if falta:
            raise ErroPatch(f"esta não parece ser a pasta de {pacote.info['jogo']['nome']} ou a versão é outra "
                            f"(confira {falta}). Nada foi alterado.")
        antigo, trocas, virtual = _olhar_traducao_antiga(jogo, pacote)
        if antigo and antigo["patch_sha256"] == pacote.sha256:
            if all(a["situacao"] == APLICADO for a in montar_alvos(jogo, pacote)):
                return mensagens + [ja_esta]
        fazer = []
        for a in montar_alvos(jogo, pacote, virtual):
            if a["situacao"] == OUTRA_VERSAO:
                raise ErroPatch(f"a versão do jogo é outra ({a['arquivo']} não confere). Nada foi alterado.")
            if a["situacao"] == OCUPADO:
                raise ErroPatch(f"já existe um arquivo diferente em {a['arquivo']}; pode ser outro mod. Nada foi alterado.")
            if a["situacao"] == NAO_APLICADO:
                checar_codigo(a["arquivo"], None, permitir_executavel)
                fazer.append(a)
        if not fazer and not antigo:
            return mensagens + [ja_esta]
        preciso = sum(a["ops"][0].get("tamanho_final", 0) for a in fazer) + 16 * MB
        if shutil.disk_usage(jogo.raiz).free < preciso:
            raise ErroPatch(f"falta espaço em disco: preciso de {tamanho_legivel(preciso)}. Nada foi alterado.")

        # 1. Monta tudo fora do lugar. Até aqui o jogo não foi tocado.
        apagar_pasta(jogo.preparo)
        try:
            (jogo.preparo / "novos").mkdir(parents=True)
            (jogo.preparo / "originais").mkdir()
            itens = []
            for n, a in enumerate(fazer, 1):
                novo = jogo.preparo / "novos" / f"{n:04d}"
                final = _montar_novo(pacote, a, novo)
                checar_codigo(a["arquivo"], novo, permitir_executavel)
                itens.append({"tipo": a["tipo"], "arquivo": a["arquivo"], "original": f"originais/{n:04d}" if a["sha"] else None,
                              "sha256_original": a["sha"], "sha256_final": final, "ajustes": a.get("ajustes", []), "gerados": []})
            # 2. Se há tradução antiga, volta ao original.
            if antigo:
                restaurar(jogo, antigo, trocas)
                mensagens.append("Desfiz a tradução antiga.")
            apagar_pasta(jogo.backup)
            for a, item in zip(fazer, itens):
                item["gerados"] = [g for g in a["ops"][0].get("gerados", []) if not resolver(jogo.raiz, g).exists()]
            registro = {
                "formato": FORMATO, "estado": "aplicando", "jogo": pacote.info["jogo"]["nome"],
                "idioma": pacote.info["idioma"], "versao_do_patch": str(pacote.info.get("versao_do_patch", "")),
                "patch_sha256": pacote.sha256, "arquivos": itens, "pastas_criadas": _pastas_que_faltam(jogo.raiz, fazer),
            }
            _gravar_json(jogo.preparo / "registro.json", registro)
            os.replace(jogo.preparo, jogo.backup)
        except BaseException:
            apagar_pasta(jogo.preparo)
            raise

        # 3. Troca os arquivos. Qualquer falha volta tudo.
        try:
            for p in registro["pastas_criadas"]:
                (jogo.raiz / p).mkdir()
            for n, (a, item) in enumerate(zip(fazer, itens), 1):
                resolver(jogo.raiz, a["arquivo"])  # confere de novo na hora de trocar
                if item["original"]:
                    os.replace(a["caminho"], jogo.backup / item["original"])
                elif a["caminho"].exists():
                    raise ErroPatch(f"{a['arquivo']} apareceu durante a aplicação")
                os.replace(jogo.backup / "novos" / f"{n:04d}", a["caminho"])
            for a, item in zip(fazer, itens):
                if sha256_de(a["caminho"]) != item["sha256_final"]:
                    raise ErroPatch(f"{a['arquivo']} não ficou como deveria")
            registro["estado"] = "aplicado"
            _gravar_json(jogo.registro, registro)
        except BaseException as e:
            try:
                restaurar(jogo, registro, planejar_restauro(jogo, registro)[0])
                apagar_pasta(jogo.backup)
            except (OSError, ErroPatch) as e2:
                raise ErroPatch(f"falhou no meio ({e}) e não consegui voltar tudo ({e2}). Feche o jogo e rode 'desfazer'.") from e
            raise ErroPatch(f"falhou no meio ({e}). Desfiz tudo: o jogo está no original.") from e
        shutil.rmtree(jogo.backup / "novos", ignore_errors=True)
        return mensagens + [f"Tradução aplicada em {len(fazer)} arquivo(s). Para voltar ao original, use 'desfazer'.",
                            "O jogo não foi aberto: ainda falta alguém conferir a tradução dentro dele."]

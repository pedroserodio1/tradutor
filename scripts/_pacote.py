"""Regras comuns do patch: caminhos, pasta do jogo, anti-cheat e leitura do pacote."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import sys
import zipfile
from pathlib import Path

import _rpy
import identificar
from _comum import SAIDA_ANTICHEAT, SAIDA_PROBLEMAS, SAIDA_USO

MB = 1024 * 1024
FORMATO = 1
RESERVADO = ".tradutor-"
PASTA_BACKUP = RESERVADO + "backup"
PASTA_PREPARO = RESERVADO + "preparo"
# Programas e scripts que o sistema ou o motor executa. Mesma lista em instalador/instalar.ps1.
EXECUTAVEIS = frozenset(
    ".exe .dll .sys .com .bat .cmd .ps1 .scr .msi .vbs .asi .ocx .cpl .drv .pif .lnk .hta .reg .wsf .jse .vbe "
    ".jar .js .mjs .lua .rb .py .pyc .pyo .pyd .rpyc .rpym .rpymc .so .dylib".split())
_RESERVADOS = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)", re.I)
_PROIBIDOS = re.compile(r'[\x00-\x1f<>:"|?*\\]')
HASH = re.compile(r"[0-9a-f]{64}")
_DADOS = re.compile(r"dados/[0-9]{4,}")


class ErroPatch(Exception):
    def __init__(self, mensagem: str, codigo: int = SAIDA_PROBLEMAS):
        super().__init__(mensagem)
        self.codigo = codigo


# --- Caminhos e arquivos ----------------------------------------------------
def caminho_seguro(rel) -> bool:
    if not isinstance(rel, str) or not rel or len(rel) > 1000 or _PROIBIDOS.search(rel):
        return False
    return all(p and p not in (".", "..") and p[-1] not in ". " and not _RESERVADOS.match(p)
               and not p.lower().startswith(RESERVADO) for p in rel.split("/"))


def eh_atalho(p: Path) -> bool:
    """Link simbólico ou junção do Windows."""
    try:
        s = os.lstat(p)
    except (FileNotFoundError, NotADirectoryError):
        return False
    return stat.S_ISLNK(s.st_mode) or bool(getattr(s, "st_file_attributes", 0) & 0x400)


def resolver(raiz: Path, rel: str) -> Path:
    """Caminho real dentro da pasta do jogo. Recusa qualquer coisa que saia dela."""
    if not caminho_seguro(rel):
        raise ErroPatch(f"caminho não permitido no patch: {rel!r}. Nada foi alterado.")
    atual = raiz
    for parte in rel.split("/"):
        atual = atual / parte
        if eh_atalho(atual):
            raise ErroPatch(f"{rel} passa por um atalho que pode sair da pasta do jogo. Nada foi alterado.")
    return atual


def sha256_de(fonte: Path | bytes) -> str:
    if isinstance(fonte, bytes):
        return hashlib.sha256(fonte).hexdigest()
    h = hashlib.sha256()
    with open(fonte, "rb") as f:
        while pedaco := f.read(MB):
            h.update(pedaco)
    return h.hexdigest()


def apagar_pasta(p: Path) -> None:
    """Só apaga pastas criadas por este programa."""
    if p.name.startswith(RESERVADO) and p.is_dir() and not eh_atalho(p):
        shutil.rmtree(p)


def pagina_de_codigo() -> int | None:
    """Página de código do Windows para programas antigos; None em outros sistemas."""
    if sys.platform != "win32":
        return None
    import ctypes
    return ctypes.windll.kernel32.GetACP()


class Jogo:
    """Pasta do jogo, ou um arquivo único (ROM ou ISO)."""

    def __init__(self, caminho: str | Path):
        p = Path(os.path.abspath(caminho))
        if p.is_file():
            self.raiz, self.arquivo = p.parent, p.name
        elif p.is_dir():
            self.raiz, self.arquivo = p, None
        else:
            raise ErroPatch(f"não encontrei: {p}", SAIDA_USO)
        final = f"-{self.arquivo}" if self.arquivo else ""
        self.backup = self.raiz / (PASTA_BACKUP + final)
        self.preparo = self.raiz / (PASTA_PREPARO + final)
        if eh_atalho(self.backup) or eh_atalho(self.preparo):
            raise ErroPatch("a pasta de backup é um atalho. Nada foi alterado.")

    @property
    def registro(self) -> Path:
        return self.backup / "registro.json"


# --- Travas -----------------------------------------------------------------
def checar_anticheat(pasta: Path) -> None:
    """Olha a pasta e, se for da Steam, a instalação inteira."""
    raiz, partes = pasta, [x.lower() for x in pasta.parts]
    for i in range(len(partes) - 2):
        if partes[i:i + 2] == ["steamapps", "common"]:
            raiz = Path(*pasta.parts[:i + 3])
    arquivos, pastas, problemas = identificar.listar(raiz)
    achados = identificar.procurar_anticheat([a[0] for a in arquivos] + pastas)
    if achados:
        raise ErroPatch(f"PAREI: há indício de anti-cheat ({', '.join(achados)}). Alterar este jogo pode dar ban. "
                        "Nada foi alterado.", SAIDA_ANTICHEAT)
    if problemas:
        raise ErroPatch("PAREI: não consegui olhar todas as pastas para descartar anti-cheat "
                        f"({problemas[0]}). Nada foi alterado.")


def checar_codigo(arquivo: str, novo: Path | None, permitir: bool) -> None:
    """Recusa .rpy com código; exige autorização para programas e scripts."""
    ext = Path(arquivo).suffix.lower()
    if ext == ".rpy":
        motivo = _rpy.motivo_de_recusa(novo.read_bytes()) if novo else ""
        if motivo:
            raise ErroPatch(f"{arquivo} tem mais do que tradução ({motivo}). O pacote não pode levar código. "
                            "Nada foi alterado.")
        return
    suspeito = ext in EXECUTAVEIS
    if novo and not suspeito:
        with open(novo, "rb") as f:
            suspeito = f.read(2) == b"MZ"
    if suspeito and not permitir:
        raise ErroPatch(f"o patch altera um programa ({arquivo}). Isso tem mais risco. "
                        "Se a pessoa entender e aceitar, repita com --permitir-executavel. Nada foi alterado.")


# --- Pacote -----------------------------------------------------------------
def exigir(ok, motivo: str) -> None:
    if not ok:
        raise ErroPatch(f"pacote inválido: {motivo}. Nada foi alterado.")


def validar_info(i) -> None:
    exigir(isinstance(i, dict) and i.get("formato") == FORMATO, "formato desconhecido")
    exigir(isinstance(i.get("jogo"), dict) and isinstance(i["jogo"].get("nome"), str), "falta o nome do jogo")
    exigir(isinstance(i.get("idioma"), str), "falta o idioma")
    exigir(isinstance(i.get("operacoes"), list) and i["operacoes"], "não há operações")
    requisitos = i.get("requisitos", {})
    exigir(isinstance(requisitos, dict) and type(requisitos.get("pagina_de_codigo", 0)) is int, "requisitos malformados")
    vistos: dict[str, str] = {}
    gerados: set[str] = set()
    for op in i["operacoes"]:
        exigir(isinstance(op, dict), "operação malformada")
        tipo, arq = op.get("tipo"), op.get("arquivo")
        exigir(tipo in ("adicionar", "diferenca", "configurar"), f"operação desconhecida: {tipo}")
        exigir(caminho_seguro(arq), f"caminho não permitido: {arq!r}")
        # Só "configurar" pode repetir o arquivo: são várias chaves no mesmo INI.
        exigir(arq.lower() not in vistos or vistos[arq.lower()] == tipo == "configurar", f"arquivo repetido: {arq}")
        vistos[arq.lower()] = tipo
        if tipo == "configurar":
            exigir(all(isinstance(op.get(c), str) for c in ("secao", "chave", "valor")), f"configuração incompleta em {arq}")
            exigir(not re.search(r"[\r\n\0]", op["secao"] + op["chave"] + op["valor"])
                   and not re.search(r"[\[\]]", op["secao"]) and op["secao"] == op["secao"].strip()
                   and re.fullmatch(r"[^;#=\[\s]([^=]*[^=\s])?", op["chave"]), f"configuração inválida em {arq}")
            continue
        exigir(_DADOS.fullmatch(str(op.get("dados"))), f"dados fora do lugar em {arq}")
        exigir(HASH.fullmatch(str(op.get("sha256_final"))), f"falta sha256_final em {arq}")
        exigir(type(op.get("tamanho_final")) is int and op["tamanho_final"] >= 0, f"falta tamanho_final em {arq}")
        exigir(tipo == "adicionar" or HASH.fullmatch(str(op.get("sha256_original"))), f"falta sha256_original em {arq}")
        lista = op.get("gerados", [])
        exigir(isinstance(lista, list) and all(caminho_seguro(g) for g in lista) and (tipo == "adicionar" or not lista),
               f"lista 'gerados' inválida em {arq}")
        gerados.update(g.lower() for g in lista)
    exigir(not gerados & set(vistos), "um arquivo gerado também está nas operações")
    exigir(isinstance(i.get("conferir", []), list), "lista 'conferir' malformada")
    for c in i.get("conferir", []):
        exigir(isinstance(c, dict) and caminho_seguro(c.get("arquivo")), "caminho não permitido em 'conferir'")
        exigir(c.get("sha256") is None or HASH.fullmatch(str(c["sha256"])), "hash inválido em 'conferir'")


class Pacote:
    """Lê uma pasta ou zip sem extrair nada para o disco."""

    def __init__(self, caminho: str | Path):
        self.caminho, self.zip = Path(caminho), None
        try:
            if self.caminho.is_dir():
                self.base = next((b for b in (self.caminho, self.caminho / "patch") if (b / "patch.json").is_file()), None)
                if not self.base:
                    raise ErroPatch(f"não achei patch.json em {self.caminho}", SAIDA_USO)
            elif self.caminho.is_file():
                self.zip = zipfile.ZipFile(self.caminho)
                self.base = self._conferir_zip()
            else:
                raise ErroPatch(f"não encontrei o pacote: {self.caminho}", SAIDA_USO)
            with self.abrir("patch.json") as f:
                bruto = f.read(64 * MB + 1)
            exigir(len(bruto) <= 64 * MB, "patch.json grande demais")
            self.sha256 = hashlib.sha256(bruto).hexdigest()
            self.info = json.loads(bruto.decode("utf-8-sig"))
            validar_info(self.info)
        except zipfile.BadZipFile as e:
            self.fechar()
            raise ErroPatch("o pacote não é um zip válido. Nada foi alterado.") from e
        except (ValueError, RecursionError) as e:
            self.fechar()
            raise ErroPatch("patch.json não é um JSON válido. Nada foi alterado.") from e
        except BaseException:
            self.fechar()
            raise

    def _conferir_zip(self) -> str:
        nomes = []
        for item in self.zip.infolist():
            nome, tipo = item.orig_filename.rstrip("/"), item.external_attr >> 16
            if not caminho_seguro(nome) or stat.S_ISLNK(tipo):
                raise ErroPatch(f"o zip tem um caminho perigoso ({item.orig_filename!r}). Nada foi alterado.")
            nomes.append(nome)
        exigir(len({n.lower() for n in nomes}) == len(nomes), "o zip tem nomes repetidos")
        achados = [n for n in nomes if n.split("/")[-1] == "patch.json" and n.count("/") <= 2]
        exigir(len(achados) == 1, "o zip precisa ter exatamente um patch.json")
        return achados[0][:-len("patch.json")]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.fechar()

    def fechar(self):
        if self.zip:
            self.zip.close()

    def abrir(self, nome: str):
        try:
            if self.zip:
                return self.zip.open(self.base + nome)
            alvo = self.base / nome
            exigir(not eh_atalho(alvo) and not eh_atalho(alvo.parent), "há um atalho no lugar de um arquivo")
            return open(alvo, "rb")
        except (KeyError, FileNotFoundError) as e:
            raise ErroPatch(f"falta {nome} no pacote. Nada foi alterado.") from e

    def aviso_de_requisito(self) -> str:
        esperada, atual = self.info.get("requisitos", {}).get("pagina_de_codigo"), pagina_de_codigo()
        if esperada and atual and esperada != atual:
            return (f"ATENÇÃO: esta tradução foi feita para um Windows com a página de código {esperada}, e este usa a "
                    f"{atual}. Os acentos podem aparecer errados no jogo.")
        return ""

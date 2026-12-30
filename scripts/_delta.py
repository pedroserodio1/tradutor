"""Diferença entre dois arquivos: copiar do original ou inserir dados novos.

Formato (lido também por instalador/instalar.ps1):
  8 bytes "TRDELTA1", depois um único fluxo em deflate puro com registros:
    1 + posição (int64) + tamanho (int64)      copia do original
    2 + tamanho (int32, até 1 MB) + bytes      insere dados novos
    0                                          fim
  Números em little-endian.

Os arquivos são mapeados (mmap), então vários GB não ocupam a memória do programa.
"""

from __future__ import annotations

import mmap
import struct
import zlib
from contextlib import contextmanager

MARCA = b"TRDELTA1"
MB = 1024 * 1024
JANELA = 32            # menor trecho igual que vale a pena copiar
BUSCA = 64 * 1024      # quanto do arquivo novo é examinado por vez
MAX_INDICE = 512 * 1024
_ZEROS = b"\0" * JANELA


class ErroDelta(Exception):
    pass


@contextmanager
def mapear(caminho):
    """Dá acesso de leitura ao arquivo como se fosse bytes."""
    with open(caminho, "rb") as f:
        f.seek(0, 2)
        if f.tell() == 0:  # mmap não aceita arquivo vazio
            yield b""
            return
        with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            yield m


def _iguais_a_frente(a, i: int, b, j: int) -> int:
    """Quantos bytes seguidos são iguais em a[i:] e b[j:]."""
    limite = min(len(a) - i, len(b) - j)
    if i < 0 or limite <= 0:
        return 0
    n, passo = 0, 4096
    while n < limite:
        tam = min(passo, limite - n)
        x, y = a[i + n:i + n + tam], b[j + n:j + n + tam]
        if x != y:
            while len(x) > 4096:
                meio = len(x) // 2
                if x[:meio] == y[:meio]:
                    n += meio
                    x, y = x[meio:], y[meio:]
                else:
                    x, y = x[:meio], y[:meio]
            d = int.from_bytes(x, "little") ^ int.from_bytes(y, "little")
            return n + ((d & -d).bit_length() - 1) // 8
        n += tam
        passo = min(passo * 2, MB)
    return n


def _iguais_atras(a, i: int, b, j: int, maximo: int) -> int:
    n, maximo = 0, min(maximo, i, j)
    while n < maximo and a[i - n - 1] == b[j - n - 1]:
        n += 1
    return n


def _indexar(original) -> dict[bytes, int]:
    passo = JANELA
    while len(original) // passo > MAX_INDICE:
        passo *= 2
    indice: dict[bytes, int] = {}
    for p in range(0, len(original) - JANELA + 1, passo):
        chave = original[p:p + JANELA]
        if len(set(chave)) > 2:  # áreas repetidas não servem para se localizar
            indice.setdefault(chave, p)
    return indice


def _reencontro(original, s: int, novo, t: int, tam: int) -> int:
    """Primeira posição, no mesmo alinhamento, em que voltam a ser iguais; -1 se não há."""
    limite = min(tam + JANELA, len(novo) - t, len(original) - s)
    n = 512  # quase toda mudança é curta: olha perto antes de olhar longe
    while limite >= JANELA:
        n = min(n, limite)
        x = int.from_bytes(novo[t:t + n], "little") ^ int.from_bytes(original[s:s + n], "little")
        achou = x.to_bytes(n, "little").find(_ZEROS)
        if achou >= 0 or n == limite:
            return achou
        n *= 8
    return -1


def calcular(original, novo):
    """Gera ("copiar", posição, tamanho) e ("inserir", início, fim no arquivo novo)."""
    indice = None
    t = pendente = desvio = 0
    fim = len(novo)
    while t < fim:
        s = t + desvio
        iguais = _iguais_a_frente(original, s, novo, t) if s >= 0 else 0
        if iguais >= JANELA or (iguais and t + iguais == fim and t == pendente):
            if pendente < t:
                yield ("inserir", pendente, t)
            yield ("copiar", s, iguais)
            t += iguais
            pendente = t
            continue
        tam = min(BUSCA, fim - t)
        volta = _reencontro(original, s, novo, t, tam) if 0 <= s < len(original) else -1
        alcance = volta if volta >= 0 else tam
        if indice is None:
            indice = _indexar(original)
        janela = novo[t:t + alcance + JANELA]
        achou = None
        for i in range(alcance):
            p = indice.get(janela[i:i + JANELA])
            if p is not None and p - i != s:
                achou = (p, t + i)
                break
        if achou:
            p, j = achou
            atras = _iguais_atras(original, p, novo, j, j - pendente)
            desvio = p - j
            t = j - atras
        else:
            t += max(1, alcance)
    if pendente < fim:
        yield ("inserir", pendente, fim)


def gravar(original, novo, saida, observar=None) -> int:
    """Grava a diferença em `saida`; devolve quantos bytes novos ela leva."""
    z = zlib.compressobj(9, zlib.DEFLATED, -15)
    inseridos = 0
    saida.write(MARCA)
    for op in calcular(original, novo):
        if observar:
            observar(op)
        if op[0] == "copiar":
            saida.write(z.compress(struct.pack("<Bqq", 1, op[1], op[2])))
            continue
        for i in range(op[1], op[2], MB):
            pedaco = novo[i:min(i + MB, op[2])]
            inseridos += len(pedaco)
            saida.write(z.compress(struct.pack("<Bi", 2, len(pedaco)) + pedaco))
    saida.write(z.compress(b"\0") + z.flush())
    return inseridos


class _LeitorDeflate:
    def __init__(self, f):
        self.f, self.z, self.sobra = f, zlib.decompressobj(-15), b""

    def ler(self, n: int) -> bytes:
        while len(self.sobra) < n:
            entrada = self.z.unconsumed_tail or self.f.read(65536)
            if not entrada or self.z.eof:
                raise ErroDelta("diferença incompleta")
            try:
                self.sobra += self.z.decompress(entrada, MB)
            except zlib.error as e:
                raise ErroDelta("diferença danificada") from e
        r, self.sobra = self.sobra[:n], self.sobra[n:]
        return r


def reconstruir(original, delta, escrever, tamanho_final: int) -> None:
    """Lê a diferença e chama escrever(bytes). Nunca passa de tamanho_final."""
    if delta.read(8) != MARCA:
        raise ErroDelta("arquivo de diferença desconhecido")
    leitor, total = _LeitorDeflate(delta), 0
    while True:
        tipo = leitor.ler(1)[0]
        if tipo == 0:
            break
        if tipo == 1:
            pos, tam = struct.unpack("<qq", leitor.ler(16))
            if pos < 0 or tam <= 0 or pos + tam > len(original) or total + tam > tamanho_final:
                raise ErroDelta("diferença com valores inválidos")
            for i in range(pos, pos + tam, MB):
                escrever(original[i:min(i + MB, pos + tam)])
        elif tipo == 2:
            tam = struct.unpack("<i", leitor.ler(4))[0]
            if tam <= 0 or tam > MB or total + tam > tamanho_final:
                raise ErroDelta("diferença com valores inválidos")
            escrever(leitor.ler(tam))
        else:
            raise ErroDelta("diferença com registro desconhecido")
        total += tam
    if total != tamanho_final:
        raise ErroDelta("a diferença não gera o tamanho esperado")


# --- BPS: formato aberto usado por aplicadores de ROM -----------------------
def _numero(n: int) -> bytes:
    saida = bytearray()
    while True:
        x = n & 0x7F
        n >>= 7
        if n == 0:
            saida.append(0x80 | x)
            return bytes(saida)
        saida.append(x)
        n -= 1


def _crc(dados) -> int:
    c = 0
    for i in range(0, len(dados), MB):
        c = zlib.crc32(dados[i:i + MB], c)
    return c


def gravar_bps(original, novo, saida) -> None:
    crc = 0

    def escrever(b):
        nonlocal crc
        crc = zlib.crc32(b, crc)
        saida.write(b)

    escrever(b"BPS1" + _numero(len(original)) + _numero(len(novo)) + _numero(0))
    feito = relativo = 0
    for op in calcular(original, novo):
        if op[0] == "copiar":
            _, pos, tam = op
            if pos == feito:
                escrever(_numero((tam - 1) << 2))
            else:
                d = pos - relativo
                escrever(_numero(((tam - 1) << 2) | 2) + _numero((abs(d) << 1) | (d < 0)))
                relativo = pos + tam
            feito += tam
        else:
            _, ini, fim = op
            escrever(_numero(((fim - ini - 1) << 2) | 1))
            for i in range(ini, fim, MB):
                escrever(novo[i:min(i + MB, fim)])
            feito += fim - ini
    escrever(struct.pack("<II", _crc(original), _crc(novo)))
    saida.write(struct.pack("<I", crc))

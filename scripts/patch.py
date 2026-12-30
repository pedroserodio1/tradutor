#!/usr/bin/env python3
"""Cria, confere, aplica e desfaz patches de tradução, igual para qualquer jogo.

O padrão completo está em knowledge/padrao-de-patch.md.
Este programa nunca abre o jogo.
"""

from __future__ import annotations

import sys

from _aplicar import APLICADO, NAO_APLICADO, aplicar, desfazer, verificar
from _comum import SAIDA_OK, SAIDA_PROBLEMAS, Argumentos, preparar_saida
from _criar import criar, ler_info
from _pacote import ErroPatch


def _argumentos() -> Argumentos:
    p = Argumentos(prog="patch.py", description=__doc__,
                   epilog="Código de saída: 0 = certo; 1 = não deu ou situação diferente; 2 = uso errado; 3 = anti-cheat.")
    subs = p.add_subparsers(dest="comando", required=True, metavar="COMANDO", parser_class=Argumentos)
    exe = {"action": "store_true", "help": "aceita alterar .exe, .dll, scripts e parecidos"}
    c = subs.add_parser("criar", help="compara original e traduzido e gera o pacote")
    c.add_argument("--original", required=True, help="pasta de instalação (ou arquivo único) original")
    c.add_argument("--traduzido", required=True, help="a mesma pasta (ou arquivo único), já traduzida")
    c.add_argument("--info", required=True, help="JSON com jogo, idioma e versão do patch")
    c.add_argument("--saida", help="pasta ou .zip de saída (padrão: Traducoes, na pasta da pessoa)")
    c.add_argument("--distribuir", action="store_true", help="gera um zip com instalador para quem só tem o jogo")
    c.add_argument("--permitir-executavel", **exe)
    c.add_argument("--conteudo-conferido", action="store_true", help="confirma que o pacote não leva conteúdo do jogo")
    jogo = {"required": True, "help": "pasta de instalação do jogo, ou o arquivo se for ROM ou ISO"}
    for nome, ajuda in (("verificar", "diz se a tradução está aplicada"),
                        ("aplicar", "confere, faz backup e aplica (troca a versão antiga, se houver)")):
        s = subs.add_parser(nome, help=ajuda)
        s.add_argument("--jogo", **jogo)
        s.add_argument("--patch", required=True, help="pasta ou .zip do pacote")
        if nome == "aplicar":
            s.add_argument("--permitir-executavel", **exe)
    subs.add_parser("desfazer", help="volta ao original").add_argument("--jogo", **jogo)
    return p


def main(argv=None) -> int:
    preparar_saida()
    a = _argumentos().parse_args(argv)
    try:
        if a.comando == "criar":
            destino, avisos = criar(a.original, a.traduzido, ler_info(a.info), a.saida, a.distribuir,
                                    a.permitir_executavel, a.conteudo_conferido)
            print(f"Pacote criado: {destino}")
            for aviso in avisos:
                print(f"- {aviso}")
        elif a.comando == "verificar":
            situacao, ruins = verificar(a.jogo, a.patch)
            print(f"Situação: {situacao}")
            for r in ruins[:10]:
                print(f"- não confere: {r}")
            return SAIDA_OK if situacao in (APLICADO, NAO_APLICADO) else SAIDA_PROBLEMAS
        elif a.comando == "aplicar":
            print("\n".join(aplicar(a.jogo, a.patch, a.permitir_executavel)))
        else:
            print(desfazer(a.jogo))
        return SAIDA_OK
    except ErroPatch as e:
        print(f"Erro: {e}", file=sys.stderr)
        return e.codigo
    except OSError as e:
        print(f"Erro: o sistema não deixou continuar ({e}). Feche o jogo e confira as permissões da pasta.", file=sys.stderr)
        return SAIDA_PROBLEMAS


if __name__ == "__main__":
    sys.exit(main())

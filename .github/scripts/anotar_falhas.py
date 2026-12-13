"""Lê o relatório JUnit do pytest e escreve cada falha como anotação do GitHub Actions (::error), que aparece na
página da execução sem precisar abrir o log. O GitHub mostra até 10 anotações de erro por passo."""

import sys
import xml.etree.ElementTree as ET


def escapar(texto: str) -> str:
    return texto.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def escapar_propriedade(texto: str) -> str:
    return escapar(texto).replace(":", "%3A").replace(",", "%2C")


def main(caminho: str) -> None:
    falhas = []
    for caso in ET.parse(caminho).iter("testcase"):
        for problema in (*caso.iter("failure"), *caso.iter("error")):
            nome = f"{caso.get('classname')}::{caso.get('name')}"
            falhas.append((nome, (problema.text or problema.get("message") or "")[-1500:]))
    if not falhas:
        return
    # A primeira anotação lista todas: o GitHub só mostra as 10 primeiras de cada passo.
    lista = "\n".join(nome for nome, _ in falhas)
    print(f"::error title={escapar_propriedade(f'{len(falhas)} teste(s) falharam')}::{escapar(lista)}")
    for nome, detalhe in falhas[:9]:
        print(f"::error title={escapar_propriedade(nome)}::{escapar(detalhe)}")


if __name__ == "__main__":
    main(sys.argv[1])

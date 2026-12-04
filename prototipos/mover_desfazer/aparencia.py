"""Cores do protótipo: perfis globais e cores próprias de cada card. Sem interface.

Um perfil tem cor de fundo, cor do texto e negrito. Claro e Escuro já vêm prontos e podem ser ajustados, mas não
excluídos. As demais cores da tela (mesa, seleção, contornos) são calculadas a partir do fundo e do texto.

O negrito é de exibição: deixa todo o texto em negrito e não acrescenta marcas ao texto nem à exportação.

Os perfis ficam nas preferências deste computador. As cores de um card ficam no roteiro, uma por perfil.
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import dataclass, replace
from pathlib import Path

ESCURO, CLARO = "escuro", "claro"
SISTEMA = "sistema"
CONTRASTE_MINIMO = 4.5                   # WCAG 2.x, nível AA para texto comum
_HEX = re.compile(r"#[0-9a-f]{6}")
_ID_PERFIL = re.compile(r"[A-Za-z0-9_-]+")


class ErroCores(ValueError):
    """Cor ou perfil inválido. Nada foi alterado."""


@dataclass(frozen=True, slots=True)
class Cores:
    fundo: str
    texto: str
    negrito: bool = False

    def __post_init__(self):
        for cor in (self.fundo, self.texto):
            if not isinstance(cor, str) or not _HEX.fullmatch(cor):
                raise ErroCores(f"Cor inválida: {cor!r} (use #rrggbb, em minúsculas)")
        if type(self.negrito) is not bool:
            raise ErroCores("Negrito precisa ser verdadeiro ou falso")

    @property
    def contraste(self) -> float:
        return contraste(self.fundo, self.texto)


@dataclass(frozen=True, slots=True)
class Perfil:
    id: str
    nome: str
    cores: Cores

    def __post_init__(self):
        if not isinstance(self.id, str) or not _ID_PERFIL.fullmatch(self.id):
            raise ErroCores(f"ID de perfil inválido: {self.id!r}")
        if not isinstance(self.nome, str) or not self.nome.strip():
            raise ErroCores("O perfil precisa de um nome")

    @property
    def embutido(self) -> bool:
        return self.id in PADRAO


# Os mesmos valores de `pagina` e `tinta` dos temas da tela de estudo.
PADRAO = {ESCURO: Perfil(ESCURO, "Escuro", Cores("#1d322b", "#e2ece7")),
          CLARO: Perfil(CLARO, "Claro", Cores("#f6f9f7", "#18302b"))}


# ====================================================================== cálculo de cores

def normalizar_cor(cor: str) -> str:
    """Aceita #RGB e #RRGGBB, em qualquer caixa, e devolve #rrggbb."""
    cor = cor.strip().lower() if isinstance(cor, str) else ""
    if re.fullmatch(r"#[0-9a-f]{3}", cor):
        cor = "#" + "".join(c * 2 for c in cor[1:])
    if not _HEX.fullmatch(cor):
        raise ErroCores(f"Cor inválida: {cor!r}")
    return cor


def _rgb(cor: str) -> tuple[int, int, int]:
    return int(cor[1:3], 16), int(cor[3:5], 16), int(cor[5:7], 16)


def misturar(a: str, b: str, quanto_de_b: float) -> str:
    """A cor `a` com uma fração de `b` (0 = só a, 1 = só b)."""
    return "#" + "".join(f"{round(x + (y - x) * quanto_de_b):02x}" for x, y in zip(_rgb(a), _rgb(b)))


def luminancia(cor: str) -> float:
    """Luminância relativa do WCAG 2.x."""
    def canal(c: int) -> float:
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (canal(c) for c in _rgb(cor))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contraste(a: str, b: str) -> float:
    """De 1 (nenhum) a 21 (preto e branco)."""
    claro, escuro = sorted((luminancia(a), luminancia(b)), reverse=True)
    return (claro + 0.05) / (escuro + 0.05)


def cores_da_tela(cores: Cores) -> dict[str, str]:
    """As cores da tela (campos de `estudo.Tema`, exceto `papeis`) a partir do fundo e do texto de um perfil.

    A página usa o fundo escolhido; a mesa e os detalhes são misturas dele com o texto. Assim, qualquer par
    escolhido gera uma tela coerente, sem pedir onze cores."""
    f, t = cores.fundo, cores.texto
    preto_ou_branco = "#000000" if luminancia(f) > 0.18 else "#ffffff"
    return {
        "mesa": misturar(f, preto_ou_branco, 0.10), "malha": misturar(f, preto_ou_branco, 0.16),
        "na_mesa": t, "na_mesa_suave": misturar(t, f, 0.35), "sombra": misturar(f, "#000000", 0.45),
        "pagina": f, "tinta": t, "tinta_suave": misturar(t, f, 0.40), "foco": t, "selecao": misturar(f, t, 0.30),
    }


def papel_do_card(cores: Cores) -> str:
    """O papel dos cards que seguem o perfil: um pouco diferente da página, para se destacar da mesa."""
    return misturar(cores.fundo, cores.texto, 0.10)


# ====================================================================== preferências

class Preferencias:
    """Perfis e a escolha atual. Com `caminho=None`, ficam só na memória (usado nos testes).

    Um arquivo ilegível nunca é sobrescrito: é renomeado, e os perfis voltam ao padrão. O aviso fica em `problema`.
    """

    VERSAO = 1

    def __init__(self, caminho: Path | None = None):
        self.caminho = Path(caminho) if caminho is not None else None
        self.escolha = ESCURO
        self._perfis: dict[str, Perfil] = dict(PADRAO)
        self.problema: str | None = None
        if self.caminho is not None and self.caminho.exists():
            try:
                self._ler(json.loads(self.caminho.read_text(encoding="utf-8")))
            except (OSError, ValueError, TypeError, KeyError, AttributeError, ErroCores) as exc:
                self._separar_arquivo(exc)

    # ------------------------------------------------------------------ consulta
    @property
    def perfis(self) -> list[Perfil]:
        """Escuro e Claro primeiro; depois, os criados, na ordem de criação."""
        return list(self._perfis.values())

    def perfil(self, id_: str) -> Perfil:
        try:
            return self._perfis[id_]
        except KeyError:
            raise ErroCores(f"Perfil não encontrado: {id_!r}") from None

    def perfil_atual(self, sistema_claro: bool | None) -> Perfil:
        """`sistema_claro`: o que o computador informa (None = não informa, e vale o escuro)."""
        if self.escolha == SISTEMA:
            return self._perfis[CLARO if sistema_claro else ESCURO]
        return self._perfis[self.escolha]

    # ------------------------------------------------------------------ mudanças (cada uma é gravada)
    def escolher(self, escolha: str) -> None:
        if escolha != SISTEMA:
            self.perfil(escolha)
        self.escolha = escolha
        self._gravar()

    def criar(self, nome: str, cores: Cores) -> Perfil:
        perfil = Perfil(uuid.uuid4().hex[:12], nome.strip(), cores)
        self._perfis[perfil.id] = perfil
        self._gravar()
        return perfil

    def alterar(self, id_: str, *, nome: str | None = None, cores: Cores | None = None) -> Perfil:
        perfil = self.perfil(id_)
        if nome is not None and perfil.embutido and nome.strip() != perfil.nome:
            raise ErroCores("Claro e Escuro não podem ser renomeados")
        novo = replace(perfil, nome=perfil.nome if nome is None else nome.strip(),
                       cores=perfil.cores if cores is None else cores)
        self._perfis[id_] = novo
        self._gravar()
        return novo

    def restaurar(self, id_: str) -> Perfil:
        if id_ not in PADRAO:
            raise ErroCores("Só Claro e Escuro têm cores padrão")
        self._perfis[id_] = PADRAO[id_]
        self._gravar()
        return PADRAO[id_]

    def excluir(self, id_: str) -> None:
        if self.perfil(id_).embutido:
            raise ErroCores("Claro e Escuro não podem ser excluídos")
        del self._perfis[id_]
        if self.escolha == id_:
            self.escolha = ESCURO
        self._gravar()

    # ------------------------------------------------------------------ arquivo
    def _ler(self, dados: dict) -> None:
        if dados.get("versao") != self.VERSAO:
            raise ValueError(f"versão desconhecida: {dados.get('versao')!r}")
        perfis = dict(PADRAO)
        for item in dados["perfis"]:
            perfil = Perfil(item["id"], item["nome"], Cores(item["fundo"], item["texto"], item["negrito"]))
            perfis[perfil.id] = perfil
        escolha = dados["escolha"]
        if escolha != SISTEMA and escolha not in perfis:
            raise ValueError(f"perfil escolhido não existe: {escolha!r}")
        self._perfis, self.escolha = perfis, escolha

    def _separar_arquivo(self, exc: Exception) -> None:
        guardado = self.caminho.with_name(f"{self.caminho.name}.ilegivel-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            os.replace(self.caminho, guardado)
            self.problema = f"As preferências de cor não puderam ser lidas ({exc}). O arquivo foi guardado como {guardado.name}."
        except OSError:
            self.problema = f"As preferências de cor não puderam ser lidas ({exc}). Nada será gravado nelas."
            self.caminho = None

    def _gravar(self) -> None:
        if self.caminho is None:
            return
        dados = {"versao": self.VERSAO, "escolha": self.escolha,
                 "perfis": [{"id": p.id, "nome": p.nome, "fundo": p.cores.fundo, "texto": p.cores.texto,
                             "negrito": p.cores.negrito} for p in self._perfis.values() if p != PADRAO.get(p.id)]}
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario = self.caminho.with_name(f".{self.caminho.name}.{uuid.uuid4().hex}.tmp")
        try:
            with open(temporario, "x", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporario, self.caminho)
        finally:
            temporario.unlink(missing_ok=True)

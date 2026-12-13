"""Cores do EVR: perfis globais e cores próprias de cada card. Sem interface.

Um perfil tem cor de fundo, cor do texto e negrito. Claro e Escuro já vêm prontos e podem ser ajustados, mas não
excluídos. As demais cores da tela (mesa, seleção, contornos) são calculadas a partir do fundo e do texto.

O negrito é de exibição: deixa todo o texto em negrito e não acrescenta marcas ao texto nem à exportação.

Os perfis ficam nas preferências deste computador. As cores de um card ficam no roteiro, uma por perfil.

A exibição do texto (tamanho, peso e espaço entre letras) também é deste computador, vale para todos os perfis e
nunca entra no roteiro. O negrito do perfil engrossa o peso escolhido (veja `peso_final`).
"""

from __future__ import annotations

import json
import os
import re
import time
import uuid
from dataclasses import dataclass, replace
from pathlib import Path

from evr.tempo_fala import VELOCIDADE_PADRAO, VELOCIDADES

ESCURO, CLARO = "escuro", "claro"
SISTEMA = "sistema"
CONTRASTE_MINIMO = 4.5                   # WCAG 2.x, nível AA para texto comum
_HEX = re.compile(r"#[0-9a-f]{6}")
_ID_PERFIL = re.compile(r"[A-Za-z0-9_-]+")


class ErroCores(ValueError):
    """Cor ou perfil inválido. Nada foi alterado."""


# ====================================================================== exibição do texto

TAMANHOS = (10, 11, 12, 13, 14, 15, 16, 18, 20, 22, 24, 28, 32)   # em pontos, do roteiro
PESOS = {200: "Extrafina", 300: "Fina", 400: "Normal", 500: "Média", 600: "Seminegrito"}
ESPACOS = (-2, 0, 2, 4, 6, 8, 10, 15)                             # espaço extra entre letras, em % da letra
ACRESCIMO_NEGRITO = 300                                           # 400 vira 700, o negrito comum
PESO_MAXIMO = 900                                                 # o mais grosso da fonte do texto


@dataclass(frozen=True, slots=True)
class Texto:
    tamanho: int = 14
    peso: int = 400
    espaco: int = 0

    def __post_init__(self):
        if self.tamanho not in TAMANHOS:
            raise ErroCores(f"Tamanho inválido: {self.tamanho!r}")
        if self.peso not in PESOS:
            raise ErroCores(f"Peso inválido: {self.peso!r}")
        if self.espaco not in ESPACOS:
            raise ErroCores(f"Espaço entre letras inválido: {self.espaco!r}")

    def passo(self, campo: str, direcao: int) -> Texto:
        """O valor vizinho de `campo` (-1 ou +1). Nos extremos, fica onde está."""
        opcoes = {"tamanho": TAMANHOS, "peso": tuple(PESOS), "espaco": ESPACOS}[campo]
        i = opcoes.index(getattr(self, campo)) + direcao
        return replace(self, **{campo: opcoes[max(0, min(i, len(opcoes) - 1))]})


def peso_final(peso: int, negrito: bool) -> int:
    """O negrito é relativo: engrossa o peso escolhido. Assim "fina + negrito" ainda é mais fina que "normal +
    negrito", e as duas escolhas continuam valendo juntas."""
    return min(peso + ACRESCIMO_NEGRITO, PESO_MAXIMO) if negrito else peso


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


# Os mesmos valores de `pagina` e `tinta` dos temas de visual.py.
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
    """As cores da tela (campos de `visual.Tema`, exceto `papeis`) a partir do fundo e do texto de um perfil.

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
    MAX_COPIAS = 30                      # cópias de segurança do arquivo, uma por gravação que muda algo

    def __init__(self, caminho: Path | None = None):
        self.caminho = Path(caminho) if caminho is not None else None
        self.escolha = ESCURO
        self._perfis: dict[str, Perfil] = dict(PADRAO)
        self.texto = Texto()
        self.barra_edicao = True                 # a barra de edição no rodapé
        self.fala_ppm = VELOCIDADE_PADRAO        # velocidade de fala, para estimar a duração
        self.duracao_na_margem = True            # duração de cada sequência, na margem direita
        self.mostrar_espacos = False             # espaços e tabulações visíveis, como no Sublime Text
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

    def definir_texto(self, texto: Texto) -> None:
        if texto != self.texto:
            self.texto = texto
            self._gravar()

    def definir_fala(self, ppm: int) -> None:
        if ppm not in VELOCIDADES:
            raise ErroCores(f"Velocidade inválida: {ppm!r}")
        if ppm != self.fala_ppm:
            self.fala_ppm = ppm
            self._gravar()

    def mostrar_duracao_na_margem(self, mostrar: bool) -> None:
        if mostrar != self.duracao_na_margem:
            self.duracao_na_margem = mostrar
            self._gravar()

    def definir_mostrar_espacos(self, mostrar: bool) -> None:
        if mostrar != self.mostrar_espacos:
            self.mostrar_espacos = mostrar
            self._gravar()

    def mostrar_barra_edicao(self, mostrar: bool) -> None:
        if mostrar != self.barra_edicao:
            self.barra_edicao = mostrar
            self._gravar()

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
        # A exibição é opcional e tolerante: um valor estranho volta ao padrão, sem perder os perfis.
        exibicao = dados.get("exibicao")
        if isinstance(exibicao, dict):
            try:
                self.texto = Texto(**{k: exibicao[k] for k in ("tamanho", "peso", "espaco") if k in exibicao})
            except (ErroCores, TypeError):
                self.texto = Texto()
            self.barra_edicao = exibicao.get("barra_edicao", True) is not False
            ppm = exibicao.get("fala_ppm", VELOCIDADE_PADRAO)
            self.fala_ppm = ppm if type(ppm) is int and ppm in VELOCIDADES else VELOCIDADE_PADRAO
            self.duracao_na_margem = exibicao.get("duracao_na_margem", True) is not False
            self.mostrar_espacos = exibicao.get("mostrar_espacos", False) is True

    @property
    def pasta_copias(self) -> Path | None:
        return None if self.caminho is None else self.caminho.with_name(f"{self.caminho.stem}-copias")

    def copias(self) -> list[Path]:
        """Da mais antiga para a mais recente."""
        pasta = self.pasta_copias
        return sorted(pasta.glob("*.json")) if pasta is not None and pasta.is_dir() else []

    def _guardar_copia(self) -> None:
        """Antes de substituir o arquivo, guarda o anterior: um ajuste perdido (Restaurar padrão, Excluir perfil)
        pode ser recuperado. Uma cópia que falha não impede a gravação."""
        try:
            anterior = self.caminho.read_bytes()
        except OSError:
            return
        copias = self.copias()
        if copias and copias[-1].read_bytes() == anterior:
            return
        try:
            self.pasta_copias.mkdir(exist_ok=True)
            carimbo = time.strftime("%Y%m%d-%H%M%S")
            for n in range(1000):
                try:
                    with open(self.pasta_copias / f"{carimbo}-{n:03d}.json", "xb") as f:
                        f.write(anterior)
                    break
                except FileExistsError:
                    continue
            for antiga in self.copias()[:-self.MAX_COPIAS]:
                antiga.unlink(missing_ok=True)
        except OSError:
            pass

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
                             "negrito": p.cores.negrito} for p in self._perfis.values() if p != PADRAO.get(p.id)],
                 "exibicao": {"tamanho": self.texto.tamanho, "peso": self.texto.peso, "espaco": self.texto.espaco,
                              "barra_edicao": self.barra_edicao, "fala_ppm": self.fala_ppm,
                              "duracao_na_margem": self.duracao_na_margem,
                              "mostrar_espacos": self.mostrar_espacos}}
        self.caminho.parent.mkdir(parents=True, exist_ok=True)
        self._guardar_copia()
        temporario = self.caminho.with_name(f".{self.caminho.name}.{uuid.uuid4().hex}.tmp")
        try:
            with open(temporario, "x", encoding="utf-8") as f:
                json.dump(dados, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporario, self.caminho)
        finally:
            temporario.unlink(missing_ok=True)

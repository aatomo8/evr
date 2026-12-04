"""Projetos do protótipo: cada projeto é uma pasta com o roteiro dentro. Sem interface (só QtCore, para a trava).

    NOME DO PROJETO/
    └── roteiro.md

Um projeto novo nasce na pasta oculta do app e é salvo sozinho. "Salvar como" cria a pasta do projeto onde a pessoa
escolher; dali em diante, o salvamento automático grava nela. A pasta oculta também guarda a lista de recentes, as
travas e as cópias de segurança:

    PASTA_DO_APP/
    ├── projetos/        projetos que ainda não foram levados para outro lugar, uma pasta cada
    ├── copias/          cópias de segurança, uma pasta por projeto
    ├── travas/          impede abrir o mesmo projeto em duas janelas deste computador
    └── recentes.json

O nome do projeto é o nome da pasta. O arquivo dentro dela tem sempre o mesmo nome: renomear a pasta fora do EVR
não quebra o projeto.

Proteções ao gravar:
- **Mudança externa:** se o arquivo no disco não for o último que o EVR leu ou gravou, nada é gravado.
- **Cópias:** antes de substituir o arquivo, guarda uma cópia do anterior (no máximo uma a cada 10 minutos).
- **Troca atômica:** feita por `arquivo.salvar`, que também se recusa a substituir arquivos que não consegue abrir.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QLockFile

import arquivo
from documento import Estado

ARQUIVO_ROTEIRO = "roteiro.md"
NOME_PADRAO = "Sem título"
MAX_RECENTES = 10
MAX_COPIAS = 20
INTERVALO_COPIAS = 10 * 60               # segundos entre duas cópias de segurança do mesmo projeto
_MAX_NOME = 100

# Proibidos no Windows (e "/" em todos). Os nomes reservados do Windows valem com qualquer extensão.
_PROIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


class ErroProjeto(Exception):
    """O projeto não pode ser aberto ou gravado. Nada foi alterado no disco."""


class ProjetoEmUso(ErroProjeto):
    """O projeto já está aberto em outra janela deste computador."""


class MudancaExterna(ErroProjeto):
    """Outro programa mudou, moveu ou apagou o arquivo. Gravar por cima perderia essa mudança."""


def nome_de_arquivo(nome: str) -> str:
    """Um nome de pasta válido no Windows, no macOS e no Linux, o mais parecido possível com `nome`."""
    nome = unicodedata.normalize("NFC", nome)
    nome = _PROIBIDOS.sub("", nome).strip().rstrip(".").strip()[:_MAX_NOME].rstrip(" .")
    if not nome:
        return NOME_PADRAO
    if nome.split(".")[0].lower() in _RESERVADOS:
        nome = f"_{nome}"
    return nome


def _ler_bytes(caminho: Path) -> bytes | None:
    try:
        return caminho.read_bytes()
    except FileNotFoundError:
        return None


def _chave(caminho: Path) -> str:
    """Identifica o projeto nas pastas de travas e cópias, sem depender de caracteres permitidos no nome."""
    return hashlib.sha1(os.path.normcase(str(caminho)).encode("utf-8")).hexdigest()[:16]


def eh_projeto(pasta: Path) -> bool:
    return (Path(pasta) / ARQUIVO_ROTEIRO).is_file()


@dataclass(frozen=True)
class ItemProjeto:
    """Uma linha da lista de projetos."""
    pasta: Path
    interno: bool                        # está na pasta do EVR
    modificado: float                    # quando o roteiro foi gravado pela última vez

    @property
    def nome(self) -> str:
        return self.pasta.name


# ====================================================================== projeto aberto

class Projeto:
    """Uma pasta de projeto aberta e travada. `gravar` pode ser chamada de outra thread."""

    def __init__(self, biblioteca: Biblioteca, pasta: Path):
        pasta = Path(pasta).resolve()
        if pasta.is_file() and pasta.name == ARQUIVO_ROTEIRO:
            pasta = pasta.parent                         # escolheram o roteiro, e não a pasta
        self.biblioteca = biblioteca
        self.pasta = pasta
        self._trava = biblioteca._travar(self.pasta)
        self._mutex = threading.Lock()
        try:
            if not self.pasta.is_dir():
                raise ErroProjeto(f"A pasta do projeto não existe: {self.pasta}")
            self._conhecido = _ler_bytes(self.arquivo)
            if self._conhecido is None:
                raise ErroProjeto(f"Esta pasta não é um projeto do EVR (falta o {ARQUIVO_ROTEIRO}): {self.pasta}")
            self.estado = arquivo.interpretar(self._conhecido.decode("utf-8-sig"))
        except (ErroProjeto, arquivo.ErroArquivo, UnicodeDecodeError, OSError) as exc:
            self._trava.unlock()
            if isinstance(exc, ErroProjeto):
                raise
            raise ErroProjeto(f"Não foi possível abrir {self.pasta.name}: {exc}") from exc

    @property
    def arquivo(self) -> Path:
        return self.pasta / ARQUIVO_ROTEIRO

    @property
    def nome(self) -> str:
        return self.pasta.name

    @property
    def interno(self) -> bool:
        """Ainda está na pasta oculta do app."""
        return self.pasta.parent == self.biblioteca.pasta_projetos

    def gravar(self, estado: Estado, *, ignorar_mudanca_externa: bool = False) -> None:
        with self._mutex:
            atual = _ler_bytes(self.arquivo)
            if atual != self._conhecido and not ignorar_mudanca_externa:
                raise MudancaExterna("O roteiro foi mudado, movido ou apagado por outro programa")
            conteudo = arquivo.serializar(estado).encode("utf-8")
            if atual == conteudo:
                return
            if atual is not None:
                self.biblioteca._guardar_copia(self.pasta, atual)
            try:
                self.pasta.mkdir(exist_ok=True)              # se a pasta foi apagada e a pessoa mandou gravar
                arquivo.salvar(self.arquivo, estado)
            except arquivo.ErroArquivo as exc:
                raise ErroProjeto(str(exc)) from exc
            self._conhecido = conteudo

    def mudar_para(self, destino: Path, estado: Estado) -> None:
        """"Salvar como": cria a pasta `destino`, com o roteiro dentro, e passa a gravar nela. `destino` não pode
        existir, ou precisa ser uma pasta vazia: nada de ninguém é substituído.

        Se o projeto estava na pasta do EVR, o roteiro antigo vai para as cópias de segurança (não é apagado) e a
        pasta vazia é removida. Fora dela, o projeto antigo fica onde está."""
        destino = Path(destino).resolve()
        if destino == self.pasta:
            self.gravar(estado)
            return
        if destino.exists() and (not destino.is_dir() or any(destino.iterdir())):
            raise ErroProjeto(f"Já existe {'uma pasta com conteúdo' if destino.is_dir() else 'um arquivo'} com esse "
                              f"nome: {destino}. Escolha outro nome")
        if not destino.parent.is_dir():
            raise ErroProjeto(f"A pasta onde o projeto seria criado não existe: {destino.parent}")
        nova_trava = self.biblioteca._travar(destino)
        criada = False
        try:
            with self._mutex:
                try:
                    destino.mkdir(exist_ok=True)
                    criada = True
                    arquivo.salvar(destino / ARQUIVO_ROTEIRO, estado)
                except arquivo.ErroArquivo as exc:
                    raise ErroProjeto(str(exc)) from exc
                antiga, era_interno = self.pasta, self.interno
                self.pasta = destino
                self._conhecido = _ler_bytes(self.arquivo)
        except BaseException:
            if criada and not any(destino.iterdir()):
                destino.rmdir()
            nova_trava.unlock()
            raise
        self._trava.unlock()
        self._trava = nova_trava
        self.biblioteca.esquecer(antiga)
        self.biblioteca.lembrar(destino)
        if era_interno:
            roteiro_antigo = antiga / ARQUIVO_ROTEIRO
            if (conteudo := _ler_bytes(roteiro_antigo)) is not None:
                self.biblioteca._guardar_copia(antiga, conteudo, sempre=True)
                roteiro_antigo.unlink(missing_ok=True)
            try:
                antiga.rmdir()                               # só se ficou vazia: o que mais houver lá fica
            except OSError:
                pass

    def fechar(self) -> None:
        self._trava.unlock()


# ====================================================================== pasta do app

class Biblioteca:
    def __init__(self, base: Path, agora: Callable[[], float] = time.time):
        self.base = Path(base).resolve()
        self.pasta_projetos = self.base / "projetos"
        self._copias, self._travas = self.base / "copias", self.base / "travas"
        self._recentes = self.base / "recentes.json"
        self._agora = agora
        for pasta in (self.pasta_projetos, self._copias, self._travas):
            pasta.mkdir(parents=True, exist_ok=True)
        self._migrar_arquivos_soltos()

    # ------------------------------------------------------------------ projetos
    def criar(self, nome: str) -> Projeto:
        """Um projeto vazio na pasta do EVR. Se o nome já existir, acrescenta um número."""
        base = nome_de_arquivo(nome)
        for n in range(1, 10_000):
            pasta = self.pasta_projetos / (base if n == 1 else f"{base} {n}")
            try:
                pasta.mkdir()                                # sem exist_ok: nunca reaproveita uma pasta existente
            except FileExistsError:
                continue
            with open(pasta / ARQUIVO_ROTEIRO, "xb") as f:
                f.write(arquivo.serializar(Estado()).encode("utf-8"))
                f.flush()
                os.fsync(f.fileno())
            return self.abrir(pasta)
        raise ErroProjeto("Há projetos demais com esse nome")

    def abrir(self, pasta: Path) -> Projeto:
        projeto = Projeto(self, pasta)
        self.lembrar(projeto.pasta)
        return projeto

    def listar(self) -> list[ItemProjeto]:
        """Os projetos da pasta do EVR e os recentes de outras pastas, do mais recente para o mais antigo."""
        pastas = {p.resolve() for p in self.pasta_projetos.iterdir() if p.is_dir() and eh_projeto(p)}
        pastas.update(self.recentes())
        itens = [ItemProjeto(p, p.parent == self.pasta_projetos, (p / ARQUIVO_ROTEIRO).stat().st_mtime)
                 for p in pastas if eh_projeto(p)]
        return sorted(itens, key=lambda i: (-i.modificado, i.nome.casefold()))

    def _travar(self, pasta: Path) -> QLockFile:
        trava = QLockFile(str(self._travas / f"{_chave(pasta)}.lock"))
        # Uma trava de um EVR que caiu é removida pelo Qt: o processo dono dela não existe mais.
        if not trava.tryLock(0):
            raise ProjetoEmUso(f"{pasta.name} já está aberto em outra janela do EVR")
        return trava

    def _migrar_arquivos_soltos(self) -> None:
        """Projetos da primeira versão do protótipo eram arquivos soltos em `projetos/`: cada um vira uma pasta.
        Um arquivo aberto por um EVR antigo (com trava) fica para a próxima vez."""
        soltos = sorted(p for p in self.pasta_projetos.glob("*.md") if p.is_file())
        if not soltos:
            return
        recentes = self._ler_recentes()
        for solto in soltos:
            trava = QLockFile(str(self._travas / f"{_chave(solto.resolve())}.lock"))
            if not trava.tryLock(0):
                continue
            try:
                for n in range(1, 10_000):
                    pasta = self.pasta_projetos / (solto.stem if n == 1 else f"{solto.stem} {n}")
                    try:
                        pasta.mkdir()
                        break
                    except FileExistsError:
                        continue
                os.replace(solto, pasta / ARQUIVO_ROTEIRO)
                copias = self._copias / _chave(solto.resolve())
                if copias.is_dir() and not (self._copias / _chave(pasta.resolve())).exists():
                    os.replace(copias, self._copias / _chave(pasta.resolve()))
                recentes = [pasta.resolve() if c == solto.resolve() else c for c in recentes]
            finally:
                trava.unlock()
        self._gravar_recentes(recentes)

    # ------------------------------------------------------------------ recentes
    def _ler_recentes(self) -> list[Path]:
        try:
            dados = json.loads(self._recentes.read_text(encoding="utf-8"))
            return [Path(c) for c in dados["recentes"] if isinstance(c, str)]
        except (OSError, ValueError, TypeError, KeyError):
            return []                                    # a lista é só um atalho: perdê-la não perde roteiros

    def recentes(self) -> list[Path]:
        """As pastas de projeto que ainda existem, da mais recente para a mais antiga."""
        return [c for c in self._ler_recentes() if eh_projeto(c)]

    def ultimo(self) -> Path | None:
        recentes = self.recentes()
        return recentes[0] if recentes else None

    def lembrar(self, pasta: Path) -> None:
        pasta = Path(pasta).resolve()
        self._gravar_recentes([pasta, *(c for c in self.recentes() if c != pasta)][:MAX_RECENTES])

    def esquecer(self, pasta: Path) -> None:
        pasta = Path(pasta).resolve()
        self._gravar_recentes([c for c in self.recentes() if c != pasta])

    def _gravar_recentes(self, caminhos: list[Path]) -> None:
        temporario = self._recentes.with_name(f".recentes.{uuid.uuid4().hex}.tmp")
        try:
            temporario.write_text(json.dumps({"versao": 1, "recentes": [str(c) for c in caminhos]},
                                             ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporario, self._recentes)
        finally:
            temporario.unlink(missing_ok=True)

    # ------------------------------------------------------------------ cópias de segurança
    def copias(self, pasta: Path) -> list[Path]:
        """Da mais antiga para a mais recente."""
        dono = self._copias / _chave(Path(pasta).resolve())
        return sorted(dono.glob("*.md")) if dono.is_dir() else []

    def _guardar_copia(self, pasta: Path, conteudo: bytes, *, sempre: bool = False) -> None:
        existentes = self.copias(pasta)
        agora = self._agora()
        if not sempre and existentes and agora - existentes[-1].stat().st_mtime < INTERVALO_COPIAS:
            return
        dono = self._copias / _chave(pasta)
        dono.mkdir(exist_ok=True)
        carimbo = time.strftime("%Y%m%d-%H%M%S", time.localtime(agora))
        for n in range(1000):
            destino = dono / f"{carimbo}-{n:03d} {pasta.name}.md"
            try:
                with open(destino, "xb") as f:
                    f.write(conteudo)
                break
            except FileExistsError:
                continue
        os.utime(destino, (agora, agora))
        for antiga in self.copias(pasta)[:-MAX_COPIAS]:
            antiga.unlink(missing_ok=True)


def pasta_do_app() -> Path:
    """A pasta oculta de dados do app em cada sistema (AppData no Windows, Application Support no macOS,
    ~/.local/share no Linux). Exige que o nome do app já esteja definido no QCoreApplication."""
    from PySide6.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))

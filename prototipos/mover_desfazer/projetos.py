"""Projetos do protótipo: cada projeto é um arquivo de roteiro. Sem interface (só QtCore, para a trava).

Um projeto novo nasce na pasta oculta do app e é salvo sozinho. "Salvar como" o leva para qualquer lugar; dali em
diante, o salvamento automático grava nesse arquivo. A pasta oculta também guarda a lista de recentes, as travas e
as cópias de segurança:

    PASTA_DO_APP/
    ├── projetos/        projetos que ainda não foram levados para outro lugar
    ├── copias/          cópias de segurança, uma pasta por projeto
    ├── travas/          impede abrir o mesmo projeto em duas janelas deste computador
    └── recentes.json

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
import shutil
import threading
import time
import unicodedata
import uuid
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QLockFile

import arquivo
from documento import Estado

EXTENSAO = ".md"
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
    """Um nome de arquivo válido no Windows, no macOS e no Linux, o mais parecido possível com `nome`."""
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


# ====================================================================== projeto aberto

class Projeto:
    """Um arquivo de roteiro aberto e travado. `gravar` pode ser chamada de outra thread."""

    def __init__(self, biblioteca: Biblioteca, caminho: Path):
        self.biblioteca = biblioteca
        self.caminho = Path(caminho).resolve()
        self._trava = biblioteca._travar(self.caminho)
        self._mutex = threading.Lock()
        try:
            self._conhecido = _ler_bytes(self.caminho)
            if self._conhecido is None:
                raise ErroProjeto(f"O arquivo não existe: {self.caminho}")
            self.estado = arquivo.interpretar(self._conhecido.decode("utf-8-sig"))
        except (ErroProjeto, arquivo.ErroArquivo, UnicodeDecodeError, OSError) as exc:
            self._trava.unlock()
            if isinstance(exc, ErroProjeto):
                raise
            raise ErroProjeto(f"Não foi possível abrir {self.caminho.name}: {exc}") from exc

    @property
    def nome(self) -> str:
        return self.caminho.stem

    @property
    def interno(self) -> bool:
        """Ainda está na pasta oculta do app."""
        return self.caminho.parent == self.biblioteca.pasta_projetos

    def gravar(self, estado: Estado, *, ignorar_mudanca_externa: bool = False) -> None:
        with self._mutex:
            atual = _ler_bytes(self.caminho)
            if atual != self._conhecido and not ignorar_mudanca_externa:
                raise MudancaExterna("O arquivo foi mudado, movido ou apagado por outro programa")
            conteudo = arquivo.serializar(estado).encode("utf-8")
            if atual == conteudo:
                return
            if atual is not None:
                self.biblioteca._guardar_copia(self.caminho, atual)
            try:
                arquivo.salvar(self.caminho, estado)
            except arquivo.ErroArquivo as exc:
                raise ErroProjeto(str(exc)) from exc
            self._conhecido = conteudo

    def mudar_para(self, destino: Path, estado: Estado) -> None:
        """"Salvar como": grava em `destino`, que passa a ser o arquivo do projeto. Se o projeto estava na pasta
        oculta, o arquivo antigo vai para as cópias de segurança (não é apagado); senão, fica onde está."""
        destino = Path(destino).resolve()
        if destino == self.caminho:
            self.gravar(estado)
            return
        nova_trava = self.biblioteca._travar(destino)
        try:
            with self._mutex:
                if (substituido := _ler_bytes(destino)) is not None:
                    self.biblioteca._guardar_copia(destino, substituido, sempre=True)
                try:
                    arquivo.salvar(destino, estado)
                except arquivo.ErroArquivo as exc:
                    raise ErroProjeto(str(exc)) from exc
                antigo, era_interno = self.caminho, self.interno
                self.caminho, self._conhecido = destino, _ler_bytes(destino)
        except BaseException:
            nova_trava.unlock()
            raise
        self._trava.unlock()
        self._trava = nova_trava
        self.biblioteca.esquecer(antigo)
        self.biblioteca.lembrar(destino)
        if era_interno and (conteudo := _ler_bytes(antigo)) is not None:
            self.biblioteca._guardar_copia(antigo, conteudo, sempre=True)
            antigo.unlink(missing_ok=True)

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

    # ------------------------------------------------------------------ projetos
    def criar(self, nome: str) -> Projeto:
        """Um projeto vazio na pasta oculta. Se o nome já existir, acrescenta um número."""
        base = nome_de_arquivo(nome)
        for n in range(1, 10_000):
            caminho = self.pasta_projetos / f"{base if n == 1 else f'{base} {n}'}{EXTENSAO}"
            try:
                with open(caminho, "xb") as f:               # "x": nunca substitui um projeto que já exista
                    f.write(arquivo.serializar(Estado()).encode("utf-8"))
                    f.flush()
                    os.fsync(f.fileno())
            except FileExistsError:
                continue
            return self.abrir(caminho)
        raise ErroProjeto("Há projetos demais com esse nome")

    def abrir(self, caminho: Path) -> Projeto:
        projeto = Projeto(self, caminho)
        self.lembrar(projeto.caminho)
        return projeto

    def _travar(self, caminho: Path) -> QLockFile:
        trava = QLockFile(str(self._travas / f"{_chave(caminho)}.lock"))
        # Uma trava de um EVR que caiu é removida pelo Qt: o processo dono dela não existe mais.
        if not trava.tryLock(0):
            raise ProjetoEmUso(f"{caminho.name} já está aberto em outra janela do EVR")
        return trava

    # ------------------------------------------------------------------ recentes
    def recentes(self) -> list[Path]:
        """Os que ainda existem, do mais recente para o mais antigo."""
        try:
            dados = json.loads(self._recentes.read_text(encoding="utf-8"))
            caminhos = [Path(c) for c in dados["recentes"] if isinstance(c, str)]
        except (OSError, ValueError, TypeError, KeyError):
            return []                                    # a lista é só um atalho: perdê-la não perde roteiros
        return [c for c in caminhos if c.is_file()]

    def ultimo(self) -> Path | None:
        recentes = self.recentes()
        return recentes[0] if recentes else None

    def lembrar(self, caminho: Path) -> None:
        caminho = Path(caminho).resolve()
        self._gravar_recentes([caminho, *(c for c in self.recentes() if c != caminho)][:MAX_RECENTES])

    def esquecer(self, caminho: Path) -> None:
        caminho = Path(caminho).resolve()
        self._gravar_recentes([c for c in self.recentes() if c != caminho])

    def _gravar_recentes(self, caminhos: list[Path]) -> None:
        temporario = self._recentes.with_name(f".recentes.{uuid.uuid4().hex}.tmp")
        try:
            temporario.write_text(json.dumps({"versao": 1, "recentes": [str(c) for c in caminhos]},
                                             ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temporario, self._recentes)
        finally:
            temporario.unlink(missing_ok=True)

    # ------------------------------------------------------------------ cópias de segurança
    def copias(self, caminho: Path) -> list[Path]:
        """Da mais antiga para a mais recente."""
        pasta = self._copias / _chave(Path(caminho).resolve())
        return sorted(pasta.glob(f"*{EXTENSAO}")) if pasta.is_dir() else []

    def _guardar_copia(self, caminho: Path, conteudo: bytes, *, sempre: bool = False) -> None:
        existentes = self.copias(caminho)
        agora = self._agora()
        if not sempre and existentes and agora - existentes[-1].stat().st_mtime < INTERVALO_COPIAS:
            return
        pasta = self._copias / _chave(caminho)
        pasta.mkdir(exist_ok=True)
        carimbo = time.strftime("%Y%m%d-%H%M%S", time.localtime(agora))
        for n in range(1000):
            destino = pasta / f"{carimbo}-{n:03d} {caminho.stem}{EXTENSAO}"
            try:
                with open(destino, "xb") as f:
                    f.write(conteudo)
                break
            except FileExistsError:
                continue
        os.utime(destino, (agora, agora))
        for antiga in self.copias(caminho)[:-MAX_COPIAS]:
            antiga.unlink(missing_ok=True)


def pasta_do_app() -> Path:
    """A pasta oculta de dados do app em cada sistema (AppData no Windows, Application Support no macOS,
    ~/.local/share no Linux). Exige que o nome do app já esteja definido no QCoreApplication."""
    from PySide6.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))

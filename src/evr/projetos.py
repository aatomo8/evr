"""Projetos do EVR: cada projeto é um arquivo `.evr` (veja pacote.py), com o roteiro e os outros arquivos do
projeto dentro. Sem interface (só QtCore, para a trava e a lixeira).

Um projeto novo nasce na pasta oculta do app e é salvo sozinho. "Salvar como" o leva para onde a pessoa escolher;
dali em diante, o salvamento automático grava lá, e a lista de recentes lembra o lugar. O lugar do projeto é sempre
onde ele foi aberto: nenhum caminho fica gravado dentro do arquivo, então um projeto copiado para outro computador
ou outro sistema abre e grava no lugar novo.

    PASTA_DO_APP/
    ├── projetos/        projetos que ainda não foram levados para outro lugar (NOME.evr)
    ├── copias/          cópias de segurança, uma pasta por projeto (pelo identificador, que segue o projeto)
    ├── travas/          impede abrir o mesmo arquivo em duas janelas deste computador
    └── recentes.json

O nome do projeto é o nome do arquivo, sem a extensão.

Proteções ao gravar:
- **Mudança externa:** se outro programa gravou no arquivo, ou se ele foi movido, apagado ou trocado, nada é gravado
  sem confirmação.
- **Cópias:** antes de mudar o arquivo, guarda uma cópia inteira dele (no máximo uma a cada 10 minutos).
- **Transação:** cada gravação entra inteira ou não entra (SQLite).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import tempfile
import unicodedata
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QFile, QFileInfo, QLockFile

from evr import arquivo
from evr.documento import Estado
from evr.pacote import EXTENSAO, ROTEIRO, TAMANHO_MAXIMO, ErroPacote, Pacote, eh_pacote, nome_interno

NOME_PADRAO = "Sem título"
MAX_RECENTES = 10
MAX_COPIAS = 20
INTERVALO_COPIAS = 10 * 60               # segundos entre duas cópias de segurança do mesmo projeto
ESPACO_A_RECUPERAR = 10 * 1024 * 1024    # ao fechar, devolve ao disco o espaço de dados apagados acima disto
_MAX_NOME = 100

# Proibidos no Windows (e "/" em todos). Os nomes reservados do Windows valem com qualquer extensão.
_PROIBIDOS = re.compile(r'[<>:"/\\|?*\x00-\x1f\x7f]')
_RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
# Arquivos que o sistema cria sozinho numa pasta aberta no gerenciador de arquivos. Não entram ao importar.
_LIXO_DO_SISTEMA = {".DS_Store", "desktop.ini", "Thumbs.db", ".directory"}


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


def com_extensao(caminho: Path) -> Path:
    caminho = Path(caminho)
    return caminho if caminho.suffix.lower() == EXTENSAO else caminho.with_name(caminho.name + EXTENSAO)


def _chave(caminho: Path) -> str:
    """Identifica o arquivo na pasta de travas, sem depender de caracteres permitidos no nome."""
    return hashlib.sha1(os.path.normcase(str(caminho)).encode("utf-8")).hexdigest()[:16]


def eh_projeto(caminho: Path) -> bool:
    return Path(caminho).is_file() and eh_pacote(caminho)


def _ler_roteiro(pacote: Pacote) -> Estado:
    dados = pacote.ler(ROTEIRO)
    if dados is None:
        raise ErroProjeto(f"{pacote.caminho.name} não tem roteiro ({ROTEIRO})")
    try:
        return arquivo.interpretar(dados.decode("utf-8-sig"))
    except UnicodeDecodeError as exc:
        raise ErroProjeto(f"O roteiro de {pacote.caminho.name} não está em UTF-8") from exc


def _abrir_para_ler(caminho: Path) -> Pacote | None:
    try:
        return Pacote(caminho, somente_leitura=True)
    except ErroPacote:
        return None


@dataclass(frozen=True)
class ItemProjeto:
    """Uma linha da lista de projetos."""
    caminho: Path
    interno: bool                        # está na pasta do EVR
    modificado: float                    # quando o arquivo foi gravado pela última vez
    criado: float | None = None          # quando o arquivo foi criado neste disco; None se o sistema não informa

    @property
    def nome(self) -> str:
        return self.caminho.stem


def criacao(caminho: Path) -> float | None:
    """Quando o arquivo foi criado neste disco. Copiar de outro lugar conta como criar. Nem todo sistema de
    arquivos guarda essa data: nesse caso, None."""
    momento = QFileInfo(str(caminho)).birthTime()
    return momento.toMSecsSinceEpoch() / 1000 if momento.isValid() else None


@dataclass(frozen=True)
class Resumo:
    palavras: int                        # só no veio principal
    esquerda: int                        # cards de cada lado
    direita: int


def resumir(caminho: Path) -> Resumo | None:
    """Lê o roteiro sem abrir (nem travar) o projeto. None se ele não puder ser lido."""
    if (pacote := _abrir_para_ler(caminho)) is None:
        return None
    try:
        estado = _ler_roteiro(pacote)
    except (ErroProjeto, ErroPacote, arquivo.ErroArquivo):
        return None
    finally:
        pacote.fechar()
    return Resumo(len(estado.texto.split()), len(estado.esquerda), len(estado.direita))


# ====================================================================== projeto aberto

class Projeto:
    """Um arquivo de projeto aberto e travado. `gravar` pode ser chamada de outra thread."""

    def __init__(self, biblioteca: Biblioteca, caminho: Path):
        caminho = Path(caminho).resolve()
        if caminho.is_dir():
            raise ErroProjeto(f"{caminho.name} é uma pasta. Para trazer uma pasta para o EVR, use Importar pasta")
        self.biblioteca = biblioteca
        self.caminho = caminho
        self._trava = biblioteca._travar(caminho)
        self._mutex = threading.Lock()
        try:
            self._pacote = Pacote(caminho)
        except ErroPacote as exc:
            self._trava.unlock()
            raise ErroProjeto(str(exc)) from exc
        try:
            self.estado = _ler_roteiro(self._pacote)
        except (ErroProjeto, ErroPacote, arquivo.ErroArquivo) as exc:
            self._pacote.fechar()
            self._trava.unlock()
            if isinstance(exc, ErroProjeto):
                raise
            raise ErroProjeto(f"Não foi possível abrir {caminho.name}: {exc}") from exc

    @property
    def nome(self) -> str:
        return self.caminho.stem

    @property
    def interno(self) -> bool:
        """Ainda está na pasta oculta do app."""
        return self.caminho.parent == self.biblioteca.pasta_projetos

    @property
    def identificador(self) -> str:
        """Lido ao abrir (vale também depois de fechar); muda só num "Salvar como" fora da pasta do EVR."""
        return self._identificador

    @property
    def _pacote(self) -> Pacote:
        return self.__pacote

    @_pacote.setter
    def _pacote(self, pacote: Pacote) -> None:
        self.__pacote = pacote
        self._identificador = pacote.identificador

    def gravar(self, estado: Estado, *, ignorar_mudanca_externa: bool = False) -> None:
        try:
            conteudo = arquivo.preparar(estado).encode("utf-8")
        except arquivo.ErroArquivo as exc:
            raise ErroProjeto(str(exc)) from exc
        with self._mutex:
            if self._pacote.mudou_por_fora():
                if not ignorar_mudanca_externa:
                    raise MudancaExterna("O projeto foi mudado, movido ou apagado por outro programa")
                if self._pacote.trocado():
                    self._reabrir_no_lugar()
            try:
                if self._pacote.ler(ROTEIRO) == conteudo:
                    return
                self.biblioteca._guardar_copia(self._pacote)
                self._pacote.gravar(ROTEIRO, conteudo)
            except ErroPacote as exc:
                raise ErroProjeto(str(exc)) from exc

    def _reabrir_no_lugar(self) -> None:
        """Depois de confirmar: o arquivo sumiu ou foi trocado. Grava no mesmo caminho, sem nunca substituir um
        arquivo que não seja do EVR."""
        identificador = self._pacote.identificador
        if self.caminho.exists() and not eh_pacote(self.caminho):
            raise ErroProjeto(f"Outro arquivo, que não é do EVR, está no lugar de {self.caminho.name}. Nada foi "
                              f"gravado; use Salvar como")
        if not self.caminho.parent.is_dir():
            raise ErroProjeto(f"A pasta do projeto não existe mais: {self.caminho.parent}. Use Salvar como")
        try:
            novo = Pacote(self.caminho) if self.caminho.exists() else Pacote.criar(self.caminho, identificador)
        except ErroPacote as exc:
            raise ErroProjeto(str(exc)) from exc
        self._pacote.fechar()
        self._pacote = novo

    def mudar_para(self, destino: Path, estado: Estado) -> None:
        """"Salvar como": leva o projeto para o arquivo `destino` (que não pode existir) e passa a gravar nele.

        Se o projeto estava na pasta do EVR, ele é **movido**: o arquivo antigo sai de lá e as cópias de segurança
        continuam valendo. Fora dela, é uma cópia: o projeto antigo fica onde está, e o novo ganha outro
        identificador (outras cópias de segurança)."""
        destino = com_extensao(Path(destino)).resolve()
        if destino == self.caminho:
            self.gravar(estado)
            return
        if destino.exists():
            raise ErroProjeto(f"Já existe um arquivo com esse nome: {destino}. Escolha outro nome")
        if not destino.parent.is_dir():
            raise ErroProjeto(f"A pasta onde o projeto seria criado não existe: {destino.parent}")
        try:
            conteudo = arquivo.preparar(estado).encode("utf-8")
        except arquivo.ErroArquivo as exc:
            raise ErroProjeto(str(exc)) from exc
        nova_trava = self.biblioteca._travar(destino)
        try:
            with self._mutex:
                mudado = self._pacote.mudou_por_fora()
                try:
                    if self._pacote.trocado():           # o original sumiu: leva o que está nesta janela
                        novo = Pacote.criar(destino, self._pacote.identificador)
                    else:
                        self._pacote.copiar_para(destino)
                        novo = Pacote(destino)
                    try:
                        if not self.interno:
                            novo.definir_identificador(uuid.uuid4().hex)
                        novo.gravar(ROTEIRO, conteudo)
                    except BaseException:
                        novo.fechar()
                        raise
                except BaseException:
                    destino.unlink(missing_ok=True)
                    raise
                antigo, antigo_caminho, era_interno = self._pacote, self.caminho, self.interno
                self._pacote, self.caminho = novo, destino
        except ErroPacote as exc:
            nova_trava.unlock()
            raise ErroProjeto(str(exc)) from exc
        except BaseException:
            nova_trava.unlock()
            raise
        antigo.fechar()
        self._trava.unlock()
        self._trava = nova_trava
        self.biblioteca.esquecer(antigo_caminho)
        self.biblioteca.lembrar(destino)
        if era_interno and not mudado:
            # Movido. Se outro programa mexeu no antigo, ele fica: apagar perderia essa mudança.
            antigo_caminho.unlink(missing_ok=True)

    # ------------------------------------------------------------------ arquivos do projeto (barra lateral)
    @contextmanager
    def _mexendo(self):
        """Uma operação nos arquivos do projeto: com a trava do salvamento, nunca por cima de uma mudança de fora."""
        with self._mutex:
            if self._pacote.mudou_por_fora():
                raise MudancaExterna("O projeto foi mudado, movido ou apagado por outro programa")
            try:
                yield self._pacote
            except ErroPacote as exc:
                raise ErroProjeto(str(exc)) from exc

    def arquivos(self) -> list[str]:
        with self._mutex:
            return self._pacote.nomes()

    def pastas(self) -> list[str]:
        """As pastas guardadas como pastas (vazias ou criadas pela pessoa)."""
        with self._mutex:
            return self._pacote.pastas()

    @staticmethod
    def _caminho(dentro: str, nome: str) -> str:
        """O que a pessoa digitou ("A/B/C", com / para pastas dentro de pastas), dentro de `dentro`. Barras
        repetidas ou nas pontas e espaços em volta de cada parte são ignorados."""
        partes = [p.strip() for p in f"{dentro}/{nome}".split("/") if p.strip()]
        if not partes or not nome.strip(" /"):
            raise ErroProjeto("Digite um nome")
        return "/".join(partes)

    def criar_pasta(self, dentro: str = "", nome: str = "Nova pasta") -> str:
        """Cria a pasta, e as que faltarem se `nome` tiver /. Nome ocupado ganha número. Devolve o nome final."""
        with self._mexendo() as pacote:
            return pacote.criar_pasta(pacote.nome_livre(pacote.grafia(self._caminho(dentro, nome))))

    def criar_arquivo(self, dentro: str = "", nome: str = "Sem título.md") -> str:
        """Um arquivo vazio; com / no nome, nas pastas do caminho (as que faltarem passam a existir)."""
        with self._mexendo() as pacote:
            final = pacote.nome_livre(pacote.grafia(self._caminho(dentro, nome)))
            pacote.gravar(final, b"")
            return final

    def renomear_arquivo(self, nome: str, novo: str) -> str:
        """Muda só o nome (não a pasta) de um arquivo ou de uma pasta. Devolve o nome completo novo."""
        self._proteger_roteiro(nome)
        if "/" in novo:
            raise ErroProjeto("O nome não pode ter /. Para mudar de pasta, arraste na árvore")
        pasta = nome.rpartition("/")[0]
        destino = (f"{pasta}/" if pasta else "") + novo.strip()
        with self._mexendo() as pacote:
            nome_interno(destino)
            if destino.casefold() != nome.casefold() and pacote.existe(destino):
                raise ErroProjeto(f"Já existe {destino} no projeto. Escolha outro nome")
            pacote.renomear(nome, destino)
            return destino

    def gravar_arquivo(self, nome: str, dados: bytes) -> None:
        """Grava um arquivo de apoio editado no EVR. O roteiro principal só é gravado por `gravar`."""
        self._proteger_roteiro(nome)
        with self._mexendo() as pacote:
            if pacote.ler(nome) != dados:
                pacote.gravar(nome, dados)

    def ler_arquivo(self, nome: str) -> bytes | None:
        with self._mutex:
            try:
                return self._pacote.ler(nome)
            except ErroPacote as exc:
                raise ErroProjeto(str(exc)) from exc

    def trazer(self, origens: list[Path], pasta: str = "") -> list[str]:
        """Copia arquivos e pastas do computador para dentro do projeto, em `pasta` ("" = a raiz). Um nome ocupado
        ganha um número ("NOME 2.md"): nada do projeto é substituído. Tudo numa transação só. Devolve os nomes
        dados, na ordem."""
        novos: list[tuple[str, Path]] = []
        for origem in map(Path, origens):
            if origem.is_symlink():
                continue
            if origem.is_dir():
                novos.append((origem.name, origem))       # a pasta em si: entra mesmo vazia
                # A mesma ordem em todo sistema (o Path do Windows compara sem maiúsculas; o do Linux, com elas).
                for item in sorted(origem.rglob("*"), key=lambda p: (p.as_posix().casefold(), p.as_posix())):
                    if item.is_symlink() or item.name in _LIXO_DO_SISTEMA:
                        continue
                    if item.is_file() or (item.is_dir() and not any(item.iterdir())):
                        relativo = "/".join((origem.name, *item.relative_to(origem).parts))
                        novos.append((relativo, item))
            elif origem.is_file() and origem.name not in _LIXO_DO_SISTEMA:
                novos.append((origem.name, origem))
        prefixo = f"{pasta}/" if pasta else ""
        with self._mexendo() as pacote:
            # Uma pasta trazida inteira ganha um nome livre só para ela; os arquivos de dentro seguem esse nome.
            raizes: dict[str, str] = {}
            dados, dados_nomes = [], set()
            for relativo, item in novos:
                topo, _, resto = relativo.partition("/")
                if topo not in raizes:
                    raizes[topo] = pacote.nome_livre(prefixo + topo, reservados=dados_nomes)
                nome = raizes[topo] + ("/" + resto if resto else "")
                dados_nomes.add(raizes[topo])
                if item.is_dir():
                    dados.append((nome, None, item.stat().st_mtime))
                    continue
                if item.stat().st_size > TAMANHO_MAXIMO:
                    raise ErroProjeto(f"{item.name} passa de 1 GB, o limite por arquivo. Nada foi trazido")
                dados.append((nome, item.read_bytes(), item.stat().st_mtime))
            pacote.gravar_varios(dados)
        return [nome for nome, conteudo, _ in dados if conteudo is not None]

    def mover(self, nome: str, pasta: str) -> str:
        """Leva um arquivo, ou uma pasta inteira, para dentro de `pasta` ("" = a raiz). Devolve o nome novo."""
        self._proteger_roteiro(nome)
        with self._mexendo() as pacote:
            destino = (f"{pasta}/" if pasta else "") + nome.rpartition("/")[2]
            if destino.casefold() == nome.casefold():
                return nome
            if pacote.existe(destino):
                raise ErroProjeto(f"Já existe {destino} no projeto. Nada foi movido")
            pacote.renomear(nome, destino)
            return destino

    def apagar_arquivo(self, nome: str, para_a_lixeira: Callable[[Path], bool]) -> None:
        """Tira um arquivo (ou uma pasta) do projeto e o põe na lixeira do sistema, de onde dá para recuperar. Se a
        lixeira recusar, nada sai do projeto."""
        self._proteger_roteiro(nome)
        with self._mexendo() as pacote:
            temporaria = Path(tempfile.mkdtemp(prefix="evr-lixeira-"))
            try:
                pacote.exportar_selecao(nome, temporaria)
                if not para_a_lixeira(temporaria / nome.rpartition("/")[2]):
                    raise ErroProjeto(f"Não foi possível mover {nome} para a lixeira. Nada foi apagado")
                pacote.remover(nome)
            finally:
                shutil.rmtree(temporaria, ignore_errors=True)

    def _proteger_roteiro(self, nome: str) -> None:
        if nome == ROTEIRO:
            raise ErroProjeto("O roteiro principal fica sempre no projeto, com esse nome")

    def exportar_pasta(self, destino: Path) -> None:
        """Os arquivos do projeto como estão gravados, numa pasta nova."""
        with self._mutex:
            try:
                self._pacote.exportar_pasta(destino)
            except ErroPacote as exc:
                raise ErroProjeto(str(exc)) from exc

    def fechar(self) -> None:
        with self._mutex:
            try:
                if not self._pacote.mudou_por_fora() and self._pacote.espaco_livre() > ESPACO_A_RECUPERAR:
                    self._pacote.recuperar_espaco()
            except Exception:                            # noqa: BLE001 - recuperar espaço é só otimização
                pass
            self._pacote.fechar()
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
    def _novo_pacote(self, nome: str) -> Pacote:
        """Um pacote vazio na pasta do EVR. Se o nome já existir, acrescenta um número."""
        base = nome_de_arquivo(nome)
        for n in range(1, 10_000):
            caminho = self.pasta_projetos / f"{base if n == 1 else f'{base} {n}'}{EXTENSAO}"
            if caminho.exists():
                continue
            try:
                return Pacote.criar(caminho)
            except ErroPacote:
                if caminho.exists():                     # criado por outro nesse meio-tempo
                    continue
                raise
        raise ErroProjeto("Há projetos demais com esse nome")

    def criar(self, nome: str) -> Projeto:
        try:
            pacote = self._novo_pacote(nome)
            try:
                pacote.gravar(ROTEIRO, arquivo.preparar(Estado()).encode("utf-8"))
            except BaseException:
                pacote.fechar()
                pacote.caminho.unlink(missing_ok=True)
                raise
        except ErroPacote as exc:
            raise ErroProjeto(str(exc)) from exc
        pacote.fechar()
        return self.abrir(pacote.caminho)

    def importar_pasta(self, pasta: Path) -> Projeto:
        """Um projeto novo, na pasta do EVR, com todos os arquivos de `pasta` (que fica como está). Se a pasta tiver
        um `roteiro.md`, ele precisa ser um roteiro do EVR; se não tiver, o projeto começa com um roteiro vazio."""
        pasta = Path(pasta).resolve()
        if not pasta.is_dir():
            raise ErroProjeto(f"A pasta não existe: {pasta}")
        arquivos: dict[str, Path] = {}
        try:
            for item in sorted(pasta.rglob("*")):
                if item.is_symlink() or not item.is_file() or item.name in _LIXO_DO_SISTEMA:
                    continue
                arquivos[nome_interno("/".join(item.relative_to(pasta).parts))] = item
        except ErroPacote as exc:
            raise ErroProjeto(f"{exc}. Renomeie o arquivo e importe de novo") from exc
        dados = {nome: caminho.read_bytes() for nome, caminho in arquivos.items()}
        if ROTEIRO in dados:
            try:
                arquivo.interpretar(dados[ROTEIRO].decode("utf-8-sig"))
            except (UnicodeDecodeError, arquivo.ErroArquivo) as exc:
                raise ErroProjeto(f"O {ROTEIRO} da pasta não é um roteiro do EVR: {exc}. Nada foi importado") from exc
        else:
            dados[ROTEIRO] = arquivo.preparar(Estado()).encode("utf-8")
        try:
            pacote = self._novo_pacote(pasta.name)
            try:
                for nome, conteudo in dados.items():
                    origem = arquivos.get(nome)
                    pacote.gravar(nome, conteudo, mtime=origem.stat().st_mtime if origem else None)
            except BaseException:
                pacote.fechar()
                pacote.caminho.unlink(missing_ok=True)
                raise
        except ErroPacote as exc:
            raise ErroProjeto(f"{exc}. Nada foi importado") from exc
        pacote.fechar()
        return self.abrir(pacote.caminho)

    def abrir(self, caminho: Path) -> Projeto:
        projeto = Projeto(self, caminho)
        self.lembrar(projeto.caminho)
        return projeto

    def listar(self) -> list[ItemProjeto]:
        """Os projetos da pasta do EVR e os recentes de outras pastas, do mais recente para o mais antigo."""
        caminhos = {p.resolve() for p in self.pasta_projetos.glob(f"*{EXTENSAO}") if eh_projeto(p)}
        caminhos.update(self.recentes())
        itens = [ItemProjeto(c, c.parent == self.pasta_projetos, c.stat().st_mtime, criacao(c))
                 for c in caminhos if eh_projeto(c)]
        return sorted(itens, key=lambda i: (-i.modificado, i.nome.casefold()))

    def apagar(self, caminho: Path, *, permanente: bool = False) -> None:
        """Manda o arquivo do projeto para a lixeira do sistema ou, com `permanente`, apaga de vez.

        Um projeto aberto (nesta ou em outra janela) não é apagado. As cópias de segurança ficam se o projeto for
        para a lixeira (ele pode voltar) e são apagadas junto no permanente."""
        caminho = Path(caminho).resolve()
        if not eh_projeto(caminho):
            raise ErroProjeto(f"Este arquivo não é um projeto do EVR: {caminho}")
        trava = self._travar(caminho)
        try:
            identificador = self._identificador(caminho)
            if permanente:
                caminho.unlink()
                Path(f"{caminho}-journal").unlink(missing_ok=True)
                if identificador:
                    shutil.rmtree(self._copias / identificador, ignore_errors=True)
            elif not QFile.moveToTrash(str(caminho)):
                raise ErroProjeto(f"Não foi possível mover {caminho.stem} para a lixeira. Nada foi apagado")
        except OSError as exc:
            raise ErroProjeto(f"Não foi possível apagar {caminho.stem}: {exc}") from exc
        finally:
            trava.unlock()
        self.esquecer(caminho)

    def renomear(self, caminho: Path, novo_nome: str) -> Path:
        """Renomeia o arquivo do projeto no mesmo lugar e devolve o novo caminho. Um projeto aberto não é
        renomeado."""
        caminho = Path(caminho).resolve()
        destino = caminho.with_name(nome_de_arquivo(novo_nome) + EXTENSAO)
        if destino == caminho:
            return caminho
        if not eh_projeto(caminho):
            raise ErroProjeto(f"Este arquivo não é um projeto do EVR: {caminho}")
        # Em discos que não diferenciam maiúsculas, mudar só a caixa encontra o próprio arquivo.
        if destino.exists() and not os.path.samefile(destino, caminho):
            raise ErroProjeto(f"Já existe {destino.stem} neste lugar. Escolha outro nome")
        trava = self._travar(caminho)
        try:
            nova_trava = self._travar(destino)
            try:
                os.rename(caminho, destino)
            except OSError as exc:
                raise ErroProjeto(f"Não foi possível renomear {caminho.stem}: {exc}") from exc
            finally:
                nova_trava.unlock()
        finally:
            trava.unlock()
        self._gravar_recentes([destino if c == caminho else c for c in self._ler_recentes()])
        return destino

    def _travar(self, caminho: Path) -> QLockFile:
        trava = QLockFile(str(self._travas / f"{_chave(caminho)}.lock"))
        # Uma trava de um EVR que caiu é removida pelo Qt: o processo dono dela não existe mais.
        if not trava.tryLock(0):
            raise ProjetoEmUso(f"{caminho.stem} já está aberto em outra janela do EVR")
        return trava

    # ------------------------------------------------------------------ recentes
    def _ler_recentes(self) -> list[Path]:
        try:
            dados = json.loads(self._recentes.read_text(encoding="utf-8"))
            return [Path(c) for c in dados["recentes"] if isinstance(c, str)]
        except (OSError, ValueError, TypeError, KeyError):
            return []                                    # a lista é só um atalho: perdê-la não perde roteiros

    def recentes(self) -> list[Path]:
        """Os projetos que ainda existem no lugar lembrado, do mais recente para o mais antigo."""
        return [c for c in self._ler_recentes() if eh_projeto(c)]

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
    def _identificador(self, caminho: Path) -> str | None:
        if (pacote := _abrir_para_ler(caminho)) is None:
            return None
        try:
            return pacote.identificador
        finally:
            pacote.fechar()

    def copias(self, caminho: Path) -> list[Path]:
        """Da mais antiga para a mais recente. Seguem o projeto mesmo se ele for movido ou renomeado."""
        identificador = self._identificador(Path(caminho))
        dono = self._copias / identificador if identificador else None
        return sorted(dono.glob(f"*{EXTENSAO}")) if dono and dono.is_dir() else []

    def _guardar_copia(self, pacote: Pacote, *, sempre: bool = False) -> None:
        dono = self._copias / pacote.identificador
        existentes = sorted(dono.glob(f"*{EXTENSAO}")) if dono.is_dir() else []
        agora = self._agora()
        if not sempre and existentes and agora - existentes[-1].stat().st_mtime < INTERVALO_COPIAS:
            return
        dono.mkdir(exist_ok=True)
        carimbo = time.strftime("%Y%m%d-%H%M%S", time.localtime(agora))
        for n in range(1000):
            destino = dono / f"{carimbo}-{n:03d} {pacote.caminho.stem}{EXTENSAO}"
            if destino.exists():
                continue
            pacote.copiar_para(destino)
            break
        os.utime(destino, (agora, agora))
        for antiga in sorted(dono.glob(f"*{EXTENSAO}"))[:-MAX_COPIAS]:
            antiga.unlink(missing_ok=True)


def ler_roteiro(caminho: Path) -> Estado:
    """O roteiro de um arquivo de projeto (ou de uma cópia de segurança), sem travar. Para testes e ferramentas."""
    pacote = Pacote(caminho, somente_leitura=True)
    try:
        return _ler_roteiro(pacote)
    finally:
        pacote.fechar()


def pasta_do_app() -> Path:
    """A pasta oculta de dados do app em cada sistema (AppData no Windows, Application Support no macOS,
    ~/.local/share no Linux). Exige que o nome do app já esteja definido no QCoreApplication."""
    from PySide6.QtCore import QStandardPaths
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation))

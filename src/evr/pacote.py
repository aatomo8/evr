"""Arquivo do projeto (`.evr`): um banco SQLite com os arquivos do projeto dentro. Sem interface.

Um projeto é um objeto só, que a pessoa move, copia e leva para outro sistema como qualquer arquivo. Por dentro:

    sqlar(name, mode, mtime, sz, data)   os arquivos do projeto, no formato "SQLite Archive" do próprio SQLite
    metadados(chave, valor)              dados do pacote (identificador do projeto), não do roteiro

- **sqlar sem compressão:** `sz` é sempre o tamanho de `data`, que fica gravado como está. Quem tiver a ferramenta
  `sqlite3` extrai tudo sem o EVR (`sqlite3 ARQUIVO -Ax`). Os nomes usam `/`, nunca começam com `/` e nunca têm `..`.
- **Identificação:** `PRAGMA application_id` (os bytes "EVR1" no cabeçalho) e `PRAGMA user_version`. Há uma versão
  só enquanto o EVR é construído: um pacote de outra versão é recusado.
- **Diário DELETE, não WAL:** fora de uma gravação, o arquivo está sempre completo e sozinho, sem `-wal` e `-shm` ao
  lado. Copiar ou mover o `.evr` com o EVR aberto leva o projeto inteiro. `synchronous=FULL`: o que foi gravado chega
  ao disco antes de a gravação terminar.
- **auto_vacuum incremental:** ligado ao criar (depois não dá sem reescrever o arquivo). O espaço de dados apagados
  volta com `recuperar_espaco`.
- **Nenhum caminho do computador fica dentro do pacote.** O lugar do projeto é sempre onde ele foi aberto.

Uma conexão por pacote aberto. As chamadas não podem ser simultâneas: quem usa de mais de uma thread (o salvamento
automático) protege com uma trava própria.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
import sqlite3
import stat
import time
import unicodedata
import uuid
from pathlib import Path

EXTENSAO = ".evr"
APPLICATION_ID = 0x45565231              # "EVR1", nos bytes 68 a 71 do cabeçalho do arquivo
VERSAO = 1
ROTEIRO = "roteiro.md"
TAMANHO_MAXIMO = 1_000_000_000            # por arquivo: o limite padrão do SQLite para um valor                   # o roteiro principal, no formato evr/1 (veja arquivo.py)
_CABECALHO_SQLITE = b"SQLite format 3\x00"
_MODO_ARQUIVO = stat.S_IFREG | 0o644
_MODO_PASTA = stat.S_IFDIR | 0o755             # pasta vazia: no sqlar, uma linha sem dados (como faz o sqlite3 -A)
_TIPO = 0o170000                         # parte do `mode` que diz se é arquivo ou pasta
_RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_PROIBIDOS = set('<>:"\\|?*') | {chr(i) for i in range(32)} | {"\x7f"}
_ESQUEMA = """
CREATE TABLE sqlar(name TEXT PRIMARY KEY, mode INT, mtime INT, sz INT, data BLOB);
CREATE TABLE metadados(chave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""


class ErroPacote(Exception):
    """O pacote não pode ser aberto ou gravado. Nada foi alterado."""


def eh_pacote(caminho: Path) -> bool:
    """Se o arquivo é um pacote do EVR, só pelo cabeçalho (sem abrir o banco). Rápido para listas."""
    try:
        with open(caminho, "rb") as f:
            cabecalho = f.read(72)
    except OSError:
        return False
    return (len(cabecalho) == 72 and cabecalho.startswith(_CABECALHO_SQLITE)
            and int.from_bytes(cabecalho[68:72], "big") == APPLICATION_ID)


def nome_interno(nome: str) -> str:
    """O nome de um arquivo dentro do pacote, válido ao exportar no Windows, no macOS e no Linux. Recusa, sem
    corrigir: um nome mudado em silêncio seria outro arquivo."""
    nome = unicodedata.normalize("NFC", nome)
    partes = nome.split("/")
    if not nome or any(p in ("", ".", "..") for p in partes):
        raise ErroPacote(f"Nome de arquivo inválido no projeto: {nome!r}")
    for parte in partes:
        if _PROIBIDOS & set(parte) or parte != parte.rstrip(" .") or parte.split(".")[0].casefold() in _RESERVADOS:
            raise ErroPacote(f"Nome de arquivo que não vale em todos os sistemas: {parte!r}")
    return nome


def _uri(caminho: Path, modo: str) -> str:
    # Path.as_uri protege espaços, "?", "#" e "%" no caminho; o SQLite lê o modo nos parâmetros.
    return f"{Path(caminho).absolute().as_uri()}?mode={modo}"


class Pacote:
    """Um pacote aberto. Use `Pacote.criar` para um novo e `Pacote(caminho)` para um existente."""

    def __init__(self, caminho: Path, *, somente_leitura: bool = False, _novo: bool = False):
        self.caminho = Path(caminho).absolute()
        if not _novo and not eh_pacote(self.caminho):
            if not self.caminho.exists():
                raise ErroPacote(f"O arquivo não existe: {self.caminho}")
            raise ErroPacote(f"Este arquivo não é um projeto do EVR: {self.caminho.name}")
        try:
            self._con = sqlite3.connect(_uri(self.caminho, "ro" if somente_leitura else "rw"), uri=True,
                                        isolation_level=None, check_same_thread=False)
        except sqlite3.Error as exc:
            raise ErroPacote(f"Não foi possível abrir {self.caminho.name}: {exc}") from exc
        # Maiúsculas e minúsculas fora do ASCII também (o lower() do SQLite só conhece A-Z): "Ação" colide com "AÇÃO".
        self._con.create_function("dobrar", 1, lambda t: t.casefold() if isinstance(t, str) else t, deterministic=True)
        try:
            self._con.execute("PRAGMA synchronous=FULL")
            if not somente_leitura:
                self._con.execute("PRAGMA journal_mode=DELETE")
            if not _novo:
                self._conferir()
        except (sqlite3.Error, ErroPacote) as exc:
            self._con.close()
            if isinstance(exc, ErroPacote):
                raise
            raise ErroPacote(f"Não foi possível abrir {self.caminho.name}: {exc}") from exc
        self._identidade = self._ler_identidade()
        self._versao_dados = self._valor("PRAGMA data_version")

    @classmethod
    def criar(cls, caminho: Path, identificador: str | None = None) -> Pacote:
        """Um pacote vazio em `caminho`, que não pode existir: nada de ninguém é substituído."""
        caminho = Path(caminho).absolute()
        try:
            open(caminho, "xb").close()                  # reserva o nome; um arquivo vazio é um banco vazio
        except FileExistsError as exc:
            raise ErroPacote(f"Já existe um arquivo com esse nome: {caminho}") from exc
        except OSError as exc:
            raise ErroPacote(f"Não foi possível criar {caminho.name}: {exc}") from exc
        try:
            pacote = cls(caminho, _novo=True)
            try:
                with pacote._transacao(antes=("PRAGMA auto_vacuum=INCREMENTAL",)):
                    pacote._con.execute(f"PRAGMA application_id={APPLICATION_ID}")
                    pacote._con.execute(f"PRAGMA user_version={VERSAO}")
                    for comando in filter(str.strip, _ESQUEMA.split(";")):   # executescript faria commit sozinho
                        pacote._con.execute(comando)
                    pacote._con.execute("INSERT INTO metadados VALUES ('id', ?)", (identificador or uuid.uuid4().hex,))
            except BaseException:
                pacote.fechar()
                raise
        except BaseException:
            caminho.unlink(missing_ok=True)
            Path(f"{caminho}-journal").unlink(missing_ok=True)
            raise
        pacote._identidade = pacote._ler_identidade()
        return pacote

    # ------------------------------------------------------------------ abrir
    def _valor(self, sql: str, parametros: tuple = ()):
        linha = self._con.execute(sql, parametros).fetchone()
        return linha[0] if linha else None

    def _conferir(self) -> None:
        if self._valor("PRAGMA application_id") != APPLICATION_ID:
            raise ErroPacote(f"Este arquivo não é um projeto do EVR: {self.caminho.name}")
        if (versao := self._valor("PRAGMA user_version")) != VERSAO:
            raise ErroPacote(f"{self.caminho.name} é de outra versão do EVR ({versao}); esta abre só a versão {VERSAO}")
        if (resultado := self._valor("PRAGMA quick_check")) != "ok":
            raise ErroPacote(f"{self.caminho.name} está danificado ({resultado}). Nada foi alterado")
        tabelas = {t for (t,) in self._con.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")}
        if not {"sqlar", "metadados"} <= tabelas or self.identificador is None:
            raise ErroPacote(f"{self.caminho.name} está incompleto: faltam partes do projeto")

    def _ler_identidade(self) -> tuple[int, int] | None:
        try:
            info = os.stat(self.caminho)
        except OSError:
            return None
        return info.st_dev, info.st_ino

    # ------------------------------------------------------------------ mudanças de fora
    def mudou_por_fora(self) -> bool:
        """Outro programa gravou no pacote, ou o arquivo foi movido, apagado ou trocado por outro desde que o EVR
        o abriu ou gravou. Gravar por cima perderia essa mudança."""
        if self.trocado():
            return True
        try:
            return self._valor("PRAGMA data_version") != self._versao_dados
        except sqlite3.Error:
            return True

    def trocado(self) -> bool:
        """O arquivo no caminho do pacote não é mais o que foi aberto: movido, apagado ou substituído."""
        return self._ler_identidade() != self._identidade

    def _marcar_conhecido(self) -> None:
        self._versao_dados = self._valor("PRAGMA data_version")

    # ------------------------------------------------------------------ ler e gravar
    @property
    def identificador(self) -> str | None:
        """Identifica o projeto mesmo depois de movido ou renomeado (as cópias de segurança usam)."""
        return self._valor("SELECT valor FROM metadados WHERE chave = 'id'")

    def definir_identificador(self, identificador: str) -> None:
        with self._transacao():
            self._con.execute("INSERT OR REPLACE INTO metadados VALUES ('id', ?)", (identificador,))

    def ler(self, nome: str) -> bytes | None:
        linha = self._con.execute("SELECT data, sz FROM sqlar WHERE name = ?", (nome_interno(nome),)).fetchone()
        if linha is None:
            return None
        dados, tamanho = linha
        dados = bytes(dados or b"")
        if len(dados) != tamanho:                         # comprimido por outro programa: o EVR não lê pela metade
            raise ErroPacote(f"{nome} está comprimido dentro do projeto; o EVR só lê arquivos sem compressão")
        return dados

    def nomes(self) -> list[str]:
        """Os arquivos, sem as pastas."""
        return [n for (n,) in self._con.execute("SELECT name FROM sqlar WHERE mode & ? = ? ORDER BY name",
                                                (_TIPO, stat.S_IFREG))]

    def pastas(self) -> list[str]:
        """As pastas guardadas como pastas (as vazias e as criadas pela pessoa). Uma pasta também existe, sem linha
        própria, quando há arquivos dentro dela."""
        return [n for (n,) in self._con.execute("SELECT name FROM sqlar WHERE mode & ? = ? ORDER BY name",
                                                (_TIPO, stat.S_IFDIR))]

    def grafia(self, nome: str) -> str:
        """`nome` com as pastas que já existem escritas como estão no projeto: "pesquisa/x" vira "Pesquisa/x" se
        houver "Pesquisa". Sem isso, nasceriam duas pastas que só mudam nas maiúsculas (uma só no Windows)."""
        partes = nome_interno(nome).split("/")
        for i in range(1, len(partes)):
            parcial = "/".join(partes[:i])
            linha = self._con.execute("SELECT name FROM sqlar WHERE dobrar(name) = dobrar(?) OR dobrar(name) LIKE "
                                      "dobrar(?) ESCAPE '\\' LIMIT 1", (parcial, _como_prefixo(parcial))).fetchone()
            if linha is not None:
                partes[:i] = linha[0].split("/")[:i]
        return "/".join(partes)

    def criar_pasta(self, nome: str) -> str:
        """Cria a pasta e as que faltarem no caminho ("A/B/C"). Devolve o nome com a grafia do projeto."""
        nome = self.grafia(nome)
        with self._transacao():
            if self.existe(nome):
                raise ErroPacote(f"Já existe {nome} no projeto")
            self._conferir_livre(nome, nome, pasta=True)
            if self._con.execute("SELECT 1 FROM sqlar WHERE dobrar(name) LIKE dobrar(?) ESCAPE '\\' LIMIT 1",
                                 (_como_prefixo(nome),)).fetchone():
                raise ErroPacote(f"Já existe a pasta {nome} no projeto")
            # As pastas de cima existem por estarem no nome desta: uma linha só basta.
            self._con.execute("INSERT INTO sqlar VALUES (?, ?, ?, 0, NULL)", (nome, _MODO_PASTA, int(time.time())))
        return nome

    def gravar(self, nome: str, dados: bytes, *, mtime: float | None = None) -> None:
        """Grava (ou substitui) um arquivo, numa transação: ou entra inteiro, ou nada muda."""
        self.gravar_varios([(nome, dados, mtime)])

    def gravar_varios(self, arquivos: list[tuple[str, bytes | None, float | None]]) -> None:
        """Vários arquivos numa transação só: uma pasta trazida de fora entra inteira, ou nada entra. `None` no
        lugar dos dados cria uma pasta (vazia)."""
        with self._transacao():
            for nome, dados, mtime in arquivos:
                nome = nome_interno(nome)
                if dados is None:
                    self._conferir_livre(nome, nome, pasta=True)
                    self._con.execute("INSERT OR IGNORE INTO sqlar VALUES (?, ?, ?, 0, NULL)",
                                      (nome, _MODO_PASTA, int(time.time() if mtime is None else mtime)))
                    continue
                if len(dados) > TAMANHO_MAXIMO:
                    raise ErroPacote(f"{nome} tem {len(dados) / 1e9:.1f} GB; o limite por arquivo é 1 GB")
                self._conferir_livre(nome, nome)
                self._con.execute("INSERT OR REPLACE INTO sqlar VALUES (?, ?, ?, ?, ?)",
                                  (nome, _MODO_ARQUIVO, int(time.time() if mtime is None else mtime), len(dados),
                                   sqlite3.Binary(dados)))

    def _conferir_livre(self, nome: str, exceto: str, *, pasta: bool = False) -> None:
        """Nenhum outro arquivo com o mesmo nome a menos das maiúsculas (colidem no Windows e no macOS), e nenhum
        arquivo onde precisaria haver uma pasta, ou o contrário."""
        parecido = self._con.execute("SELECT name FROM sqlar WHERE dobrar(name) = dobrar(?) AND name <> ?",
                                     (nome, exceto)).fetchone()
        if parecido is not None:
            raise ErroPacote(f"Já existe {parecido[0]!r} no projeto; nomes que só mudam nas maiúsculas não valem")
        partes = nome.split("/")
        for i in range(1, len(partes)):
            if self._con.execute("SELECT 1 FROM sqlar WHERE dobrar(name) = dobrar(?) AND mode & ? = ?",
                                 ("/".join(partes[:i]), _TIPO, stat.S_IFREG)).fetchone():
                raise ErroPacote(f"{'/'.join(partes[:i])} é um arquivo, não uma pasta")
        if not pasta and self._con.execute("SELECT 1 FROM sqlar WHERE dobrar(name) LIKE dobrar(?) ESCAPE '\\' LIMIT 1",
                             (_como_prefixo(nome),)).fetchone():
            raise ErroPacote(f"{nome} é uma pasta no projeto")

    def existe(self, nome: str) -> bool:
        """Se há um arquivo, ou uma pasta, com esse nome (sem diferenciar maiúsculas)."""
        nome = nome_interno(nome)
        return self._con.execute("SELECT 1 FROM sqlar WHERE dobrar(name) = dobrar(?) OR dobrar(name) LIKE dobrar(?) "
                                 "ESCAPE '\\' LIMIT 1", (nome, _como_prefixo(nome))).fetchone() is not None

    def nome_livre(self, nome: str, *, reservados: set[str] = frozenset()) -> str:
        """`nome` ou, se ocupado, "BASE 2.EXT", "BASE 3.EXT"..."""
        nome = nome_interno(nome)
        pasta, _, arquivo = nome.rpartition("/")
        base, ponto, extensao = arquivo.rpartition(".") if "." in arquivo.lstrip(".") else (arquivo, "", "")
        ocupado = lambda n: self.existe(n) or n.casefold() in {r.casefold() for r in reservados}   # noqa: E731
        candidato, n = nome, 2
        while ocupado(candidato):
            candidato = f"{pasta}/" * bool(pasta) + f"{base} {n}{ponto}{extensao}"
            n += 1
        return candidato

    def renomear(self, origem: str, destino: str) -> None:
        """Muda o nome (ou a pasta) de um arquivo, ou de uma pasta inteira com o que há dentro."""
        origem, destino = nome_interno(origem), nome_interno(destino)
        if origem == destino:
            return
        if destino.casefold().startswith(origem.casefold() + "/"):
            raise ErroPacote("Uma pasta não pode ir para dentro dela mesma")
        with self._transacao():
            nomes = [n for (n,) in self._con.execute("SELECT name FROM sqlar WHERE name = ? OR name LIKE ? ESCAPE '\\'",
                                                     (origem, _como_prefixo(origem)))]
            if not nomes:
                raise ErroPacote(f"{origem} não existe no projeto")
            pastas = set(self.pastas())
            for nome in nomes:
                novo = destino + nome[len(origem):]
                self._conferir_livre(novo, nome, pasta=nome in pastas)
                self._con.execute("UPDATE sqlar SET name = ? WHERE name = ?", (novo, nome))
            self._manter_pasta(origem.rpartition("/")[0])

    def remover(self, nome: str) -> None:
        """Apaga um arquivo, ou uma pasta com tudo o que há dentro."""
        nome = nome_interno(nome)
        with self._transacao():
            self._con.execute("DELETE FROM sqlar WHERE name = ? OR name LIKE ? ESCAPE '\\'",
                              (nome, _como_prefixo(nome)))
            self._manter_pasta(nome.rpartition("/")[0])

    def _manter_pasta(self, pasta: str) -> None:
        """Uma pasta existe por ter algo dentro; se o último item saiu, ela passa a ser guardada como pasta vazia,
        como num sistema de arquivos (sem isso, sumiria sozinha)."""
        if pasta and not self._con.execute("SELECT 1 FROM sqlar WHERE name = ? OR name LIKE ? ESCAPE '\\' LIMIT 1",
                                           (pasta, _como_prefixo(pasta))).fetchone():
            self._con.execute("INSERT INTO sqlar VALUES (?, ?, ?, 0, NULL)", (pasta, _MODO_PASTA, int(time.time())))

    @contextmanager
    def _transacao(self, antes: tuple[str, ...] = ()):
        for comando in antes:                            # pragmas que só valem fora de uma transação
            self._con.execute(comando)
        self._con.execute("BEGIN IMMEDIATE")
        try:
            yield
            self._con.execute("COMMIT")
        except BaseException as exc:
            if self._con.in_transaction:
                self._con.execute("ROLLBACK")
            if isinstance(exc, sqlite3.Error):
                raise ErroPacote(f"Não foi possível gravar em {self.caminho.name}: {exc}") from exc
            raise
        self._marcar_conhecido()

    # ------------------------------------------------------------------ cópias, espaço e exportação
    def copiar_para(self, destino: Path) -> None:
        """Uma cópia íntegra do pacote em `destino`, que não pode existir. Usa a cópia do próprio SQLite: vale
        mesmo com o pacote aberto. Grava num temporário ao lado e só então dá o nome final."""
        destino = Path(destino).absolute()
        if destino.exists():
            raise ErroPacote(f"Já existe um arquivo com esse nome: {destino}")
        temporario = destino.with_name(f".{destino.name}.{uuid.uuid4().hex}.tmp")
        try:
            alvo = sqlite3.connect(_uri(temporario, "rwc"), uri=True)
            try:
                self._con.backup(alvo)
                alvo.execute("PRAGMA journal_mode=DELETE")
            finally:
                alvo.close()
            with open(temporario, "rb+") as f:
                os.fsync(f.fileno())
            _dar_nome(temporario, destino)
        except (OSError, sqlite3.Error) as exc:
            raise ErroPacote(f"Não foi possível copiar o projeto para {destino}: {exc}") from exc
        finally:
            temporario.unlink(missing_ok=True)
            Path(f"{temporario}-journal").unlink(missing_ok=True)

    def espaco_livre(self) -> int:
        """Bytes ocupados por dados apagados, que `recuperar_espaco` devolve ao disco."""
        return self._valor("PRAGMA freelist_count") * self._valor("PRAGMA page_size")

    def recuperar_espaco(self) -> None:
        # O SQLite libera uma página por passo: sem ler o resultado até o fim, quase nada volta ao disco.
        self._con.execute("PRAGMA incremental_vacuum").fetchall()
        self._marcar_conhecido()

    def verificar(self) -> str:
        """A verificação completa do SQLite. "ok" ou a lista de problemas."""
        return "\n".join(str(l) for (l,) in self._con.execute("PRAGMA integrity_check"))

    def exportar_pasta(self, destino: Path) -> None:
        """Os arquivos do projeto numa pasta nova (ou vazia). Monta tudo numa pasta temporária ao lado e só no fim
        dá o nome final: nunca deixa uma exportação pela metade com o nome certo."""
        destino = Path(destino).absolute()
        if destino.exists() and (not destino.is_dir() or any(destino.iterdir())):
            raise ErroPacote(f"Já existe {'uma pasta com conteúdo' if destino.is_dir() else 'um arquivo'} com esse "
                             f"nome: {destino}. Escolha outro nome")
        if not destino.parent.is_dir():
            raise ErroPacote(f"A pasta onde a exportação seria criada não existe: {destino.parent}")
        temporaria = destino.with_name(f".{destino.name}.{uuid.uuid4().hex}.tmp")
        try:
            temporaria.mkdir()
            for pasta in self.pastas():
                temporaria.joinpath(*nome_interno(pasta).split("/")).mkdir(parents=True, exist_ok=True)
            for nome in self.nomes():
                alvo = temporaria.joinpath(*nome_interno(nome).split("/"))
                alvo.parent.mkdir(parents=True, exist_ok=True)
                with open(alvo, "xb") as f:
                    f.write(self.ler(nome))
            if destino.exists():
                destino.rmdir()                           # vazia, conferido acima
            os.rename(temporaria, destino)
        except OSError as exc:
            raise ErroPacote(f"Não foi possível exportar para {destino}: {exc}") from exc
        finally:
            if temporaria.exists():
                for item in sorted(temporaria.rglob("*"), reverse=True):
                    item.unlink() if item.is_file() else item.rmdir()
                temporaria.rmdir()

    def exportar_selecao(self, nome: str, destino: Path) -> None:
        """Um arquivo, ou uma pasta com o que há dentro, extraído para dentro da pasta `destino` (que já existe)."""
        nome = nome_interno(nome)
        base = nome.rpartition("/")[0]
        dentro = lambda n: n == nome or n.startswith(nome + "/")   # noqa: E731
        selecionados = [n for n in self.nomes() if dentro(n)]
        pastas = [p for p in self.pastas() if dentro(p)]
        if not selecionados and not pastas:
            raise ErroPacote(f"{nome} não existe no projeto")
        for p in pastas:
            Path(destino).joinpath(*p[len(base) + 1 if base else 0:].split("/")).mkdir(parents=True, exist_ok=True)
        for n in selecionados:
            alvo = Path(destino).joinpath(*n[len(base) + 1 if base else 0:].split("/"))
            alvo.parent.mkdir(parents=True, exist_ok=True)
            with open(alvo, "xb") as f:
                f.write(self.ler(n))

    def fechar(self) -> None:
        self._con.close()


def _como_prefixo(pasta: str) -> str:
    """Padrão LIKE para tudo o que está dentro de `pasta`, protegendo `%`, `_` e `\\` do nome."""
    return pasta.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "/%"


def _dar_nome(origem: Path, destino: Path) -> None:
    """Dá o nome `destino` a `origem` sem nunca substituir um arquivo que apareceu nesse meio-tempo. O link é
    atômico e falha se o nome existir; em discos sem links (FAT, exFAT), confere e troca."""
    try:
        os.link(origem, destino)
    except FileExistsError:
        raise
    except OSError:
        if destino.exists():
            raise FileExistsError(destino) from None
        os.replace(origem, destino)
        return
    origem.unlink()

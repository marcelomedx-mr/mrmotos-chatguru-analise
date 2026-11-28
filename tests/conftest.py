# -*- coding: utf-8 -*-
"""Fixtures dos testes: uma cópia do código numa pasta temporária, com a base sintética."""

import importlib.util
import os
import sys

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)

import guarda_dados  # noqa: E402
import sintetico  # noqa: E402

# Nenhum teste grava no dados/ real do projeto (na máquina do dono, a produção): tests/guarda_dados.py
guarda_dados.ligar()


def pecas_do_app():
    """Os arquivos que saíram do app.js do painel (spec 019, frente H), na ordem do index.html: a lista é a de
    tests/fonte_do_painel.js, para não haver duas."""
    import re
    with open(os.path.join(AQUI, "fonte_do_painel.js"), encoding="utf-8") as f:
        bloco = re.search(r"const PECAS_DO_APP = \[(.*?)\];", f.read(), re.S).group(1)
    return re.findall(r"'([^']+)'", bloco)


def fonte_do_painel(pasta):
    """O texto do app.js e das telas que saíram dele, juntos na ordem do index.html de `pasta` (como o
    tests/fonte_do_painel.js). Na produção ainda sem a divisão, é só o app.js."""
    import re
    with open(os.path.join(pasta, "index.html"), encoding="utf-8") as f:
        scripts = re.findall(r'<script src="([^"?]+)', f.read())
    pecas = [s for s in scripts if s in pecas_do_app()]
    assert "app.js" in pecas, f"app.js fora do index.html de {pasta}"
    textos = []
    for s in pecas:
        with open(os.path.join(pasta, s), encoding="utf-8") as f:
            textos.append(f.read())
    return "\n".join(textos)


def carregar(caminho, nome=None):
    """Carrega um arquivo .py como módulo (os scripts começam com número)."""
    spec = importlib.util.spec_from_file_location(nome or os.path.basename(caminho)[:-3], caminho)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    guarda_dados.anotar_carregado(m)   # módulo da raiz: caminhos do dados/ real desviados neste teste
    return m


@pytest.fixture(scope="session", autouse=True)
def _guarda_do_dados_real():
    """No fim da sessão: falha se algum teste (ou subprocesso dele) gravou no dados/ real (tests/guarda_dados.py)."""
    yield
    guarda_dados.conferir_sessao()


@pytest.fixture(autouse=True)
def _dados_reais_desviados(monkeypatch, tmp_path_factory, request):
    """Caminhos do dados/ real nos módulos da raiz vão para uma pasta temporária; gravar lá faz o teste falhar."""
    with guarda_dados.desvio(monkeypatch, tmp_path_factory, request.node.nodeid):
        yield


@pytest.fixture(autouse=True)
def _fontes_de_estoque_e_vendas_so_do_teste(monkeypatch):
    """Com MRMOTOS_ESTOQUE_FONTE=api ou MRMOTOS_VENDAS_RM_FONTE=dossie no ambiente da máquina, os testes que não sobem
    um Dossiê falso consultavam o Dossiê de produção (porta 8765) e falhavam com o estoque real. Saem também
    MRMOTOS_DOSSIE_URL e a chave do histórico (MRMOTOS_ESTOQUE_HISTORICO_FONTE; o registro do Windows, onde o setx
    grava, fica de fora pelo MRMOTOS_SEM_REGISTRO=1 abaixo). Quem testa as rotas define as suas (test_estoque_rota.py,
    test_estoque_historico_dossie.py, test_vendas_rm.py)."""
    for nome in ("MRMOTOS_ESTOQUE_HISTORICO_FONTE", "MRMOTOS_ESTOQUE_FONTE", "MRMOTOS_VENDAS_RM_FONTE", "MRMOTOS_DOSSIE_URL"):
        monkeypatch.delenv(nome, raising=False)


@pytest.fixture
def projeto(tmp_path):
    """Cópia do código, sem dados. Os scripts usam a pasta onde estão: nada toca o projeto real."""
    return sintetico.copiar_projeto(str(tmp_path / "projeto"))


def montar_base_sem_chaves(destino, **kw):
    """sintetico.montar_base sem as chaves da máquina (ambiente, subprocessos e registro), como nos testes: uma
    fixture de sessão é montada antes das fixtures autouse de cada teste, e com o setx do dono (ex.:
    MRMOTOS_ESTOQUE_HISTORICO_FONTE=dossie) a base saía sem a idade e as saídas do estoque (2026-11-07)."""
    with pytest.MonkeyPatch.context() as mp:
        esconder_chaves_da_maquina(mp)
        return sintetico.montar_base(destino, **kw)


@pytest.fixture(scope="session")
def base_pronta(tmp_path_factory):
    """Pipeline completo (juntar → pré-processar → IA simulada → painel) sobre a base sintética."""
    return montar_base_sem_chaves(str(tmp_path_factory.mktemp("base") / "projeto"))


# Chaves que o dono define com setx (ambiente e registro do Windows) e que mudam o resultado dos testes
CHAVES_DA_MAQUINA = (
    "MRMOTOS_CHATGURU_CSV", "MRMOTOS_SELLFLUX_LEITURA", "MRMOTOS_ZERNIO_RESPOSTAS",
    # login único pelo veredus (acesso_cloudflare._var também lê o registro)
    "MRMOTOS_ACESSO_AUD", "MRMOTOS_ACCESS_AUD", "MRMOTOS_ACCESS_EQUIPE",
    # leitores únicos do Dossiê (specs 007 e 012): com elas, os testes de estoque e vendas liam o Dossiê de produção
    # (porta 8765) em vez dos dados de teste. Quem testa a rota define a chave e o endereço (test_estoque_rota.py,
    # test_vendas_rm.py)
    "MRMOTOS_ESTOQUE_FONTE", "MRMOTOS_VENDAS_RM_FONTE", "MRMOTOS_ESTOQUE_HISTORICO_FONTE", "MRMOTOS_DOSSIE_URL",
    # token com que o backup do Drive avisa a tela de Saúde (spec 016): quem testa a rota define o seu
    "MRMOTOS_SAUDE_TOKEN",
    # banco do Painel (spec 016, etapa 7a): quem testa o banco liga a chave no próprio teste
    "MRMOTOS_PAINEL_BANCO", "MRMOTOS_PAINEL_RODADA",
    # jogo do atendimento (gamificacao.py): quem testa o jogo liga a chave no próprio teste
    "MRMOTOS_GAMIFICACAO",
    # inteligência comercial (spec 019): sombra ou 0 no setx do dono tiravam o bloco do data.js dos testes
    "MRMOTOS_INTELIGENCIA",
)


def esconder_chaves_da_maquina(mp):
    """As chaves que valem do registro do Windows (atualizar.variavel, vendas_rm._variavel...) não podem mudar o
    resultado dos testes: com o setx do dono (ex.: MRMOTOS_CHATGURU_CSV=0), os testes do ChatGuru passariam a ignorar
    os CSVs; com MRMOTOS_ESTOQUE_FONTE=api, os do estoque liam a produção. Saem do ambiente (vale também para os
    subprocessos, que recebem MRMOTOS_SEM_REGISTRO=1) e da leitura do registro neste processo, mesmo nos leitores que
    não olham o MRMOTOS_SEM_REGISTRO. `mp` é um monkeypatch (o do teste ou um pytest.MonkeyPatch.context())."""
    mp.setenv("MRMOTOS_SEM_REGISTRO", "1")
    for nome in CHAVES_DA_MAQUINA:
        mp.setenv(nome, "")   # registra o estado de antes: o atualizar.main grava a chave resolvida no ambiente
        mp.delenv(nome)
    if sys.platform == "win32":
        import winreg
        original = winreg.QueryValueEx

        def consulta(chave, nome):
            if nome in CHAVES_DA_MAQUINA:
                raise FileNotFoundError(nome)
            return original(chave, nome)
        mp.setattr(winreg, "QueryValueEx", consulta)


@pytest.fixture(autouse=True)
def _chaves_da_maquina_fora(monkeypatch):
    """Cada teste roda sem as chaves da máquina (esconder_chaves_da_maquina)."""
    esconder_chaves_da_maquina(monkeypatch)

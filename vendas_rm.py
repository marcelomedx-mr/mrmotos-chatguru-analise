# -*- coding: utf-8 -*-
"""Vendas lançadas no RevendaMais, lidas dos alertas por e-mail, para ligar o comprador à conversa do WhatsApp.

O RevendaMais manda um e-mail a cada venda ("Venda - #<número> <veículo> - <placa>"), com vendedor, veículo,
valores e os dados do comprador. Daqui ficam só o dia, o vendedor, o veículo, o ano e uma impressão digital
do telefone do comprador (HMAC com uma chave local, em dados/): o bastante para reconhecer a mesma pessoa
numa conversa do ChatGuru, sem guardar o número. Nome, e-mail, telefone em claro, placa, valores e formas de
pagamento são descartados na leitura.

A leitura é direto no Gmail (IMAP, só leitura: não marca como lido nem apaga), com a conta e a senha de app
definidas pelo dono nas variáveis MRMOTOS_GMAIL_USUARIO e MRMOTOS_GMAIL_SENHA_APP.

Nada daqui vai para a IA: o cruzamento acontece no 03, depois da classificação.

De onde vêm as vendas (specs/007-leitor-unico-revendamais: o Dossiê é o único leitor do RevendaMais):
  MRMOTOS_VENDAS_RM_FONTE=dossie  lê GET /api/vendas-rm do Dossiê (MRMOTOS_DOSSIE_URL, padrão http://127.0.0.1:8765),
                                  que já traz o vendedor e a impressão do comprador (mesma chave, mesmo cálculo).
                                  Se a rota falhar, fica a última leitura gravada.
  sem a variável (padrão)         lê o Gmail, como sempre. É também o caminho para voltar atrás.
"""
import email
import email.policy
import email.utils
import hashlib
import hmac
import html
import imaplib
import json
import os
import re
import secrets
import ssl
import sys
import unicodedata
import urllib.request
from datetime import date, datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(BASE, "dados")
VENDAS_PATH = os.path.join(DADOS, "vendas_rm.json")
CHAVE_PATH = os.path.join(DADOS, "chave_telefones.bin")

REMETENTE = "info@revendamais.com.br"
ASSUNTO_VENDA = re.compile(r"^\s*Venda\s*-\s*#(\d+)\b", re.I)
MESES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
PRIMEIRA_LEITURA_DIAS = 120   # sem leitura anterior: os alertas dos últimos meses
FOLGA_RELEITURA_DIAS = 10     # depois: desde a última venda conhecida, com folga para alerta atrasado ou corrigido
# Conversa que começou mais de 3 dias depois da compra é atendimento pós-venda, não a venda feita pelo WhatsApp
FOLGA_PRIMEIRO_CONTATO_DIAS = 3
VENDEDORES_GENERICOS = {"", "mr motos"}


# ---------------------------------------------------------------- telefone

def normalizar_telefone(texto):
    """DDD + 8 últimos dígitos: '(62) 99563-1234', '5562995631234' e '556295631234' (WhatsApp antigo, sem o 9)
    viram o mesmo '6295631234'. Número que não tem cara de telefone brasileiro com DDD vira None."""
    digitos = re.sub(r"\D", "", str(texto or ""))
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) == 11 and digitos[2] == "9":
        digitos = digitos[:2] + digitos[3:]
    if len(digitos) != 10 or digitos[0] == "0":
        return None
    return digitos


def chave(caminho=None):
    """Chave local da impressão digital. Criada uma vez; sem ela, a impressão não revela o número."""
    caminho = caminho or CHAVE_PATH
    try:
        with open(caminho, "rb") as f:
            dados = f.read()
        if len(dados) >= 32:
            return dados
    except OSError:
        pass
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    dados = secrets.token_bytes(32)
    with open(caminho, "wb") as f:
        f.write(dados)
    return dados


def impressao(telefone, chave_bytes):
    numero = normalizar_telefone(telefone)
    if not numero:
        return None
    return hmac.new(chave_bytes, numero.encode("ascii"), hashlib.sha256).hexdigest()[:24]


# Variações de um número escrito à mão (pedido do dono em 2026-11-07: com DDD, sem DDD, com o 9 a mais e sem o 9).
# Valem dos dois lados: no telefone do e-mail da venda e nos números que o cliente digita na conversa.
DDDS_VALIDOS = frozenset((
    "11 12 13 14 15 16 17 18 19 21 22 24 27 28 31 32 33 34 35 37 38 41 42 43 44 45 46 47 48 49 51 53 54 55 "
    "61 62 63 64 65 66 67 68 69 71 73 74 75 77 79 81 82 83 84 85 86 87 88 89 91 92 93 94 95 96 97 98 99").split())
DDD_DA_LOJA = "62"   # número sem DDD é completado com o DDD da conversa e com o da loja (Goiânia)


def variacoes_telefone(texto, ddds=()):
    """Formas DDD + 8 últimos dígitos com que o número pode bater com outro: com DDD (com ou sem 55, com 0 de longa
    distância), sem DDD (completado com cada DDD de `ddds` e com o da loja), sem o 9, com o 9 e com um 9 a mais. Como a
    forma guarda só os 8 últimos dígitos, "acrescenta o 9" e "tira o 9" já dão o mesmo valor. O que não tem cara de
    telefone brasileiro (CPF, valor, protocolo) não gera forma nenhuma."""
    digitos = re.sub(r"\D", "", str(texto or ""))
    formas = {normalizar_telefone(digitos)} - {None}
    d = digitos.lstrip("0")
    if len(d) in (12, 13) and d.startswith("55") and d[2:4] in DDDS_VALIDOS:
        d = d[2:]
    if d[:2] in DDDS_VALIDOS and (len(d) == 10 or (len(d) in (11, 12) and d[2] == "9")):
        formas.add(d[:2] + d[-8:])        # com DDD; 12 dígitos = um 9 a mais
    elif len(d) == 8 or (len(d) == 9 and d[0] == "9"):
        for ddd in (*ddds, DDD_DA_LOJA):  # sem DDD
            if ddd in DDDS_VALIDOS:
                formas.add(ddd + d[-8:])
    return formas


def impressoes(texto, chave_bytes, ddds=()):
    """Impressões de todas as variações do número (variacoes_telefone)."""
    return {impressao(forma, chave_bytes) for forma in variacoes_telefone(texto, ddds)}


RE_CPF_ESCRITO = re.compile(r"\b\d{3}\.\d{3}\.\d{3}-\d{2}\b")
RE_NUMERO_DIGITADO = re.compile(
    r"(?<!\d)(?:\+?55[\s.-]*)?(?:\(?0?\d{2}\)?[\s.-]*)?(?:9[\s.-]*)?\d{4}[\s.-]?\d{4}(?!\d)")


def numeros_digitados(texto):
    """Números com cara de telefone escritos numa mensagem ("meu outro número é 9 9876-5432", vCard de contato)."""
    return RE_NUMERO_DIGITADO.findall(RE_CPF_ESCRITO.sub(" ", str(texto or "")[:CORPO_MAX]))


def textos_do_cliente(mensagens, transcricao=None):
    """O que o cliente escreveu (e falou, com `transcricao(link)` → texto) numa conversa: onde ele passa outro número."""
    for m in mensagens or []:
        if not m.get("is_lead"):
            continue
        if m.get("texto"):
            yield m["texto"]
        if transcricao and m.get("tipo") == "audio":
            falado = transcricao(m.get("link"))
            if falado:
                yield falado


def ficha_de_telefones(chat_id, telefone, textos, primeiro_dia, chave_bytes):
    """O que a cascata precisa de uma conversa para o nível "telefone": as impressões do contato e as dos números que o
    cliente digitou (sem DDD, completados com o DDD do contato e com o da loja)."""
    contato = normalizar_telefone(telefone) or min(variacoes_telefone(telefone), default=None)
    ddds = (contato[:2],) if contato else ()
    digitados = set()
    for texto in textos or ():
        for numero in numeros_digitados(texto):
            digitados |= impressoes(numero, chave_bytes, ddds)
    return {"chat_id": chat_id, "tels": impressoes(telefone, chave_bytes), "digitados": digitados,
            "primeiro_dia": primeiro_dia or ""}


# ---------------------------------------------------------------- leitura do e-mail

CORPO_MAX = 200_000   # caracteres lidos de cada e-mail; um alerta real tem poucos KB


def texto_plano(corpo):
    """Corpo do e-mail (HTML, Markdown ou texto) numa linha só, sem marcação.

    Lê só o começo (CORPO_MAX) e a etiqueta HTML não atravessa outro "<": assim o custo é linear no tamanho do
    e-mail (auditoria run-2, 2026-10-23)."""
    texto = re.sub(r"<[^<>]*>", " ", (corpo or "")[:CORPO_MAX])
    texto = html.unescape(texto)
    return re.sub(r"\s+", " ", re.sub(r"[*#`\\]", " ", texto)).strip()


def _campo(texto, padrao):
    m = re.search(padrao, texto, re.I)
    return m.group(1).strip() if m else ""


def ler_alerta(assunto, corpo):
    """Alerta de venda inteiro, com o telefone e o nome do comprador em claro: só para uso em memória (ler_venda reduz
    ao que fica guardado; scripts/ligar_vendas_rm.py compara o nome e as variações do número sem gravar nenhum dos dois).
    Outro tipo de alerta → None."""
    m = ASSUNTO_VENDA.match(assunto or "")
    if not m:
        return None
    texto = texto_plano(corpo)
    dia = _campo(texto, r"Data de Venda:\s*(\d{2}/\d{2}/\d{4})")
    try:
        data = datetime.strptime(dia, "%d/%m/%Y").date().isoformat()
    except ValueError:
        return None
    # Campos com tamanho máximo: um nome de vendedor ou de moto tem dezenas de caracteres, não milhares
    vendedor = _campo(texto, r"Vendedor:\s*(.{0,200}?)\s*-\s*Ve[ií]culo:")
    cliente = texto.split("Cliente", 1)[1] if "Cliente" in texto else ""
    return {
        "rm_id": m.group(1),
        "data": data,
        "vendedor": None if vendedor.casefold() in VENDEDORES_GENERICOS else vendedor,
        "veiculo": _campo(texto, r"Ve[ií]culo:\s*(.{1,200}?)\s*-\s*Ano:") or None,
        "ano": _campo(texto, r"\bAno:\s*(\d{4}(?:/\d{4})?)") or None,
        "telefone": _campo(cliente, r"Telefone:\s*([+\d()\s.-]*)"),
        "nome": _campo(cliente, r"Nome:\s*(.{1,120}?)\s*-\s*Telefone:"),
    }


def ler_venda(assunto, corpo, chave_bytes):
    """Alerta de venda → {rm_id, data, vendedor, veiculo, ano, tel}. Outro tipo de alerta → None."""
    alerta = ler_alerta(assunto, corpo)
    if not alerta:
        return None
    telefone = alerta.pop("telefone")
    alerta.pop("nome")
    return dict(alerta, tel=impressao(telefone, chave_bytes))


def credenciais():
    """Conta e senha de app do Gmail. O setx grava no registro do usuário, que terminais antigos não enxergam.
    Com MRMOTOS_SEM_REGISTRO=1 (os testes) só o ambiente vale: um teste nunca abre o Gmail de verdade."""
    nomes = ("MRMOTOS_GMAIL_USUARIO", "MRMOTOS_GMAIL_SENHA_APP")
    valores = [os.environ.get(n) for n in nomes]
    if not all(valores) and sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                valores = [v or winreg.QueryValueEx(k, n)[0] for v, n in zip(valores, nomes)]
        except OSError:
            pass
    return tuple(valores) if all(valores) else None


def _pasta_todos(caixa):
    """Os alertas costumam ser arquivados por filtro: a busca é em "Todos os e-mails", não na entrada."""
    _, linhas = caixa.list()
    for linha in linhas or []:
        texto = linha.decode("utf-8", "replace")
        if "\\All" in texto:
            return '"' + texto.rsplit(' "/" ', 1)[-1].strip().strip('"') + '"'
    return "INBOX"


def do_remetente(mensagem):
    """O endereço do From é o do RevendaMais (não basta o nome de exibição ou o texto conter o endereço)."""
    return email.utils.parseaddr(str(mensagem["from"] or ""))[1].strip().lower() == REMETENTE


SERVIDOR_QUE_AUTENTICA = "mx.google.com"


def autenticado_pelo_gmail(mensagem):
    """O Gmail confirmou que o e-mail veio mesmo do domínio do RevendaMais (DMARC aprovado).

    Vale só o primeiro Authentication-Results, que é o que o Gmail acrescenta no topo ao receber: um remetente
    falso pode escrever um cabeçalho desses no próprio e-mail, mas ele fica abaixo. O domínio publica DMARC
    p=NONE (não pede para recusar falsificação), então a conferência fica aqui. Os alertas reais conferidos em
    2026-10-23 trazem dmarc=pass com header.from=revendamais.com.br."""
    resultados = mensagem.get_all("Authentication-Results") or []
    if not resultados:
        return False
    servidor, _, metodos = str(resultados[0]).partition(";")
    if servidor.strip().lower() != SERVIDOR_QUE_AUTENTICA:
        return False
    dominio = REMETENTE.split("@", 1)[1]
    for metodo in metodos.split(";"):
        partes = metodo.lower().split()
        if partes and partes[0] == "dmarc=pass" and f"header.from={dominio}" in partes:
            return True
    return False


def buscar(usuario, senha, desde, chave_bytes, conectar=None, ignoradas=None, ler=None):
    """Alertas de venda recebidos desde o dia `desde`, já reduzidos ao que fica guardado (`ler`, padrão ler_venda:
    scripts/ligar_vendas_rm.py passa ler_alerta e fica com o alerta inteiro, só em memória).

    A busca do Gmail por FROM aceita o endereço em qualquer parte do cabeçalho; aqui o From de cada mensagem é
    conferido de novo (do_remetente) e o DMARC tem de ter passado no Gmail (autenticado_pelo_gmail). Uma mensagem que não dá para ler é pulada e contada em `ignoradas`, sem
    perder as outras (auditoria run-2, 2026-10-23).

    O contexto TLS é explícito: sem ele, o imaplib usa um contexto que não confere o certificado nem o nome
    do servidor, e a senha de app iria para quem estivesse no meio do caminho (auditoria run-2, 2026-10-23)."""
    caixa = (conectar or (lambda: imaplib.IMAP4_SSL("imap.gmail.com", timeout=60,
                                                    ssl_context=ssl.create_default_context())))()
    vendas = []
    try:
        caixa.login(usuario, senha.replace(" ", ""))
        caixa.select(_pasta_todos(caixa), readonly=True)
        _, achados = caixa.search(None, "FROM", f'"{REMETENTE}"', "SUBJECT", '"Venda"',
                                  "SINCE", f"{desde.day:02d}-{MESES[desde.month - 1]}-{desde.year}")
        for numero in (achados[0] or b"").split():
            _, partes = caixa.fetch(numero, "(BODY.PEEK[])")
            try:
                mensagem = email.message_from_bytes(partes[0][1], policy=email.policy.default)
                if not do_remetente(mensagem) or not autenticado_pelo_gmail(mensagem):
                    continue
                corpo = mensagem.get_body(preferencelist=("plain", "html"))
                assunto, texto = str(mensagem["subject"] or ""), corpo.get_content() if corpo else ""
                venda = ler(assunto, texto) if ler else ler_venda(assunto, texto, chave_bytes)
            except Exception as e:  # noqa: BLE001 - mensagem malformada (charset desconhecido, estrutura quebrada)
                if ignoradas is not None:
                    ignoradas.append(type(e).__name__)
                continue
            if venda:
                vendas.append(venda)
    finally:
        try:
            caixa.logout()
        except Exception:  # noqa: BLE001 - a conexão já pode ter caído
            pass
    return vendas


# ---------------------------------------------------------------- leitura pelo Dossiê

VERSAO_DOSSIE = 1
RE_IMPRESSAO = re.compile(r"^[0-9a-f]{24}$")
RE_DIA = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class DossieSemResposta(Exception):
    """A rota de vendas do Dossiê não respondeu ou respondeu algo que não dá para usar."""


def _variavel(nome):
    """Do ambiente ou, no Windows, do registro do usuário (o setx grava lá, e o servidor que já estava rodando não
    enxerga): assim a troca vale na próxima atualização, sem reiniciar o painel nem deslogar ninguém.
    Com MRMOTOS_SEM_REGISTRO=1 (os testes, tests/conftest.py) só o ambiente vale."""
    valor = os.environ.get(nome)
    if valor is None and sys.platform == "win32" and os.environ.get("MRMOTOS_SEM_REGISTRO") != "1":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                valor = winreg.QueryValueEx(k, nome)[0]
        except OSError:
            pass
    return (valor or "").strip()


def fonte():
    return "dossie" if _variavel("MRMOTOS_VENDAS_RM_FONTE").lower() == "dossie" else "gmail"


def url_dossie():
    return (os.environ.get("MRMOTOS_DOSSIE_URL") or "http://127.0.0.1:8765").rstrip("/")


def _texto(valor, limite=200):
    return valor.strip()[:limite] or None if isinstance(valor, str) else None


def ler_do_dossie(abrir=None, timeout=10):
    """Vendas publicadas pelo Dossiê, no formato do vendas_rm.json (com `id` opaco no lugar do número do RevendaMais).

    Venda com campo estranho é pulada (a impressão tem de ser 24 hexadecimais; o dia, AAAA-MM-DD): o Painel não
    confia às cegas no que chega pela rede. Qualquer falha da rota vira DossieSemResposta."""
    abrir = abrir or (lambda url: urllib.request.urlopen(url, timeout=timeout))
    try:
        with abrir(url_dossie() + "/api/vendas-rm") as r:
            dados = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError) as erro:   # urllib.error.URLError e timeout são OSError
        raise DossieSemResposta(f"o Dossiê não respondeu ({type(erro).__name__})") from None
    if not isinstance(dados, dict) or dados.get("versao") != VERSAO_DOSSIE or not isinstance(dados.get("vendas"), list):
        raise DossieSemResposta("a rota de vendas do Dossiê mudou de formato")
    vendas = []
    for v in dados["vendas"]:
        if not isinstance(v, dict) or not isinstance(v.get("data"), str) or not RE_DIA.match(v["data"]):
            continue
        tel = v.get("tel") if isinstance(v.get("tel"), str) and RE_IMPRESSAO.match(v["tel"]) else None
        vendas.append({"id": _texto(v.get("id"), 40), "data": v["data"], "vendedor": _texto(v.get("vendedor")),
                       "veiculo": _texto(v.get("veiculo")), "ano": _texto(v.get("ano"), 9), "tel": tel,
                       "codigo": _texto(v.get("codigo"), 10)})
    return vendas, bool(dados.get("com_impressao"))


def mesclar(antigas, novas):
    """Uma venda por (número no RevendaMais, dia): a leitura mais nova vale (o alerta pode ter sido corrigido)."""
    por_chave = {(v["rm_id"], v["data"]): v for v in antigas}
    por_chave.update({(v["rm_id"], v["data"]): v for v in novas})
    return sorted(por_chave.values(), key=lambda v: (v["data"], v["rm_id"]))


def _pedacos_veiculo(nome):
    """"YAMAHA MT-07" e "Yamaha MT07" viram {YAMAHA, MT, 7}: a escrita do Dossiê e a do e-mail variam."""
    t = "".join(c for c in unicodedata.normalize("NFD", nome or "") if not unicodedata.combining(c)).upper()
    return frozenset(str(int(p)) if p.isdigit() else p for p in re.findall(r"[A-Z]+|\d+", t))


def vendedor_das_vendas(vendas, emails):
    """Cópia de `vendas` (as do RevendaMais que o Dossiê lista, sem vendedor) com o vendedor do e-mail da mesma venda.

    O par é do mesmo dia: primeiro o veículo igual, depois um nome contido no outro, por fim o único e-mail do dia
    para a única venda do dia ainda sem par. Cada e-mail responde por uma venda só. Sem par seguro: vendedor None.
    Do e-mail só sai o vendedor (nada de número da venda nem impressão do telefone)."""
    saida = [dict(v, vendedor=None) for v in vendas or []]
    livres = {}
    for e in emails or []:
        livres.setdefault(e.get("data"), []).append(e)
    pedacos = [_pedacos_veiculo(v.get("veiculo")) for v in saida]

    def ligar(i, achados):
        if len(achados) == 1:
            saida[i]["vendedor"] = achados[0].get("vendedor")
            livres[saida[i]["data"]].remove(achados[0])
            return True
        return False

    sem_par = list(range(len(saida)))
    for regra in (lambda a, b: a == b, lambda a, b: bool(a) and bool(b) and (a <= b or b <= a)):
        sem_par = [i for i in sem_par
                   if not ligar(i, [e for e in livres.get(saida[i]["data"], []) if regra(pedacos[i], _pedacos_veiculo(e.get("veiculo")))])]
    por_dia = {}
    for i in sem_par:
        por_dia.setdefault(saida[i]["data"], []).append(i)
    for dia, indices in por_dia.items():
        if len(indices) == 1:
            ligar(indices[0], livres.get(dia, []))
    return saida


def ler_arquivo(caminho=None):
    try:
        with open(caminho or VENDAS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def inicio_da_leitura(anteriores, hoje=None):
    hoje = hoje or date.today()
    if not anteriores:
        return hoje - timedelta(days=PRIMEIRA_LEITURA_DIAS)
    ultima = date.fromisoformat(max(v["data"] for v in anteriores))
    return min(ultima, hoje) - timedelta(days=FOLGA_RELEITURA_DIAS)


# ---------------------------------------------------------------- cruzamento com as conversas

def _impressoes_de(valor):
    """Uma impressão (str) ou várias (lista, conjunto) → conjunto."""
    if not valor:
        return set()
    return {valor} if isinstance(valor, str) else {t for t in valor if t}


def _cruzar(conversas, vendas):
    """{chat_id: (venda, pos_venda)}: o caminho do telefone, com uma ou várias impressões de cada lado (o contato, os
    números digitados e as variações; na venda, "tel" e as variações em "tels")."""
    por_tel = {}
    for v in vendas:
        for tel in _impressoes_de(v.get("tel")) | _impressoes_de(v.get("tels")):
            por_tel.setdefault(tel, []).append(v)
    resultado = {}
    for chat_id, tels, primeiro_dia in conversas:
        achadas = {id(v): v for tel in _impressoes_de(tels) for v in por_tel.get(tel, ())}
        compras = sorted(achadas.values(), key=lambda v: v["data"])
        if not compras:
            continue
        limite = (date.fromisoformat(primeiro_dia) - timedelta(days=FOLGA_PRIMEIRO_CONTATO_DIAS)).isoformat() if primeiro_dia else ""
        depois = [v for v in compras if v["data"] >= limite]
        resultado[chat_id] = (depois[0], False) if depois else (compras[-1], True)
    return resultado


def _resumo_da_venda(venda):
    return {"data": venda["data"], "vendedor": venda.get("vendedor"), "veiculo": venda.get("veiculo"), "ano": venda.get("ano")}


def cruzar(conversas, vendas):
    """{chat_id: compra} para cada conversa cujo telefone é o de um comprador.

    `conversas`: (chat_id, impressão do telefone (ou conjunto de impressões), dia do 1º contato AAAA-MM-DD). Vale a 1ª
    compra a partir de 3 dias antes do 1º contato (venda feita pelo WhatsApp). Sem ela, mas com compra anterior, a
    conversa é de quem já comprou e voltou a escrever (pos_venda): não conta como venda do WhatsApp."""
    return {chat_id: dict(_resumo_da_venda(venda), pos_venda=pos_venda)
            for chat_id, (venda, pos_venda) in _cruzar(conversas, vendas).items()}


# ---------------------------------------------------------------- cascata venda ↔ conversa (2026-11-07)
#
# Para medir a conversão real por vendedor e por canal, cada venda do RevendaMais é ligada à conversa que a gerou:
#   telefone  a impressão de um número da conversa (contato ou digitado pelo cliente, com as variações) é a do
#             comprador (ou uma variação do número do e-mail, em dados/vendas_rm_variantes.json)  → certo
#   nome      o nome do comprador no e-mail parece o do contato, e a conversa estava ativa perto da data → forte
#   moto      a conversa cita a moto vendida, o vendedor da venda é o responsável e a conversa estava ativa entre 30
#             dias antes e 3 dias depois da venda, e é o único candidato → provável
#   revisado  alguém conferiu (o caso era ambíguo, ou corrigiu um provável)                          → certo
# Sem nenhum: venda de salão (o cliente foi direto à loja). Nome, moto e revisado vêm de dados/vendas_ligadas.json,
# gravado por scripts/ligar_vendas_rm.py (o nome do comprador só existe no e-mail, que a rodada não lê); o telefone é
# refeito a cada rodada. Conta como venda confirmada (regra de 16/10) só certo, forte e revisado; provável aparece
# como provável e fica fora das contas.

VARIANTES_PATH = os.path.join(DADOS, "vendas_rm_variantes.json")
LIGADAS_PATH = os.path.join(DADOS, "vendas_ligadas.json")
VERSAO_LIGACOES = 1
CONFIANCA_DO_METODO = {"revisado": "certo", "telefone": "certo", "nome": "forte", "moto": "provavel"}
ORDEM_DOS_METODOS = ("revisado", "telefone", "nome", "moto")   # na mesma conversa, vale o primeiro
CONTAM_COMO_VENDA = frozenset({"certo", "forte"})              # e o revisado
# Número digitado em mais conversas que isto é da loja ou de alguém da equipe, não de um cliente
MAX_CONVERSAS_POR_NUMERO_DIGITADO = 3
RE_ID_VENDA = re.compile(r"^v[0-9a-f]{12}$")


def id_venda(venda, chave_bytes):
    """Identificador opaco e estável de uma venda, sem o número do RevendaMais: HMAC (com a chave local) do número ou
    do id do Dossiê e do dia. É o que liga dados/vendas_ligadas.json e os lotes de revisão à venda."""
    base = venda.get("rm_id") or venda.get("id") or f"{venda.get('veiculo')}|{venda.get('ano')}"
    texto = f"venda|{base}|{venda.get('data') or ''}"
    return "v" + hmac.new(chave_bytes, texto.encode("utf-8"), hashlib.sha256).hexdigest()[:12]


def conta_como_venda(ligacao):
    """Regra de 16/10 estendida: só certo, forte e revisado contam como venda confirmada."""
    return bool(ligacao) and not ligacao.get("pos_venda") and (
        ligacao.get("metodo") == "revisado" or ligacao.get("confianca") in CONTAM_COMO_VENDA)


def ler_variantes(caminho=None):
    """{id_venda: {impressões}} de dados/vendas_rm_variantes.json (só impressões, nada em claro). Sem o arquivo: {}."""
    dados = ler_arquivo(caminho or VARIANTES_PATH) or {}
    saida = {}
    for venda, tels in (dados.get("vendas") or {}).items() if isinstance(dados, dict) else ():
        if RE_ID_VENDA.match(str(venda)) and isinstance(tels, list):
            saida[venda] = {t for t in tels if isinstance(t, str) and RE_IMPRESSAO.match(t)}
    return saida


def ler_ligadas(caminho=None):
    """{id_venda: {"chat_id", "metodo"}} de dados/vendas_ligadas.json: nome, moto e revisado. A confiança sai do método
    (o arquivo não promove um provável a certo); revisado sem chat_id é venda de salão conferida. Linha estranha: fora."""
    dados = ler_arquivo(caminho or LIGADAS_PATH) or {}
    saida = {}
    linhas = dados.get("ligacoes") if isinstance(dados, dict) else None
    for e in linhas if isinstance(linhas, list) else ():
        if not isinstance(e, dict) or not RE_ID_VENDA.match(str(e.get("venda"))):
            continue
        metodo, chat_id = e.get("metodo"), e.get("chat_id")
        if metodo not in ("nome", "moto", "revisado") or not (isinstance(chat_id, str) and chat_id or
                                                              chat_id is None and metodo == "revisado"):
            continue
        atual = saida.get(e["venda"])
        if atual is None or ORDEM_DOS_METODOS.index(metodo) < ORDEM_DOS_METODOS.index(atual["metodo"]):
            saida[e["venda"]] = {"chat_id": chat_id, "metodo": metodo}
    return saida


def ligar_conversas(fichas, vendas, chave_bytes, variantes=None, ligadas=None):
    """A cascata (veja acima) sobre as conversas da rodada.

    `fichas`: ficha_de_telefones de cada conversa. `variantes` e `ligadas`: ler_variantes e ler_ligadas.
    Devolve (compras, ligacoes, por_venda):
      compras   {chat_id: compra_rm}: o do telefone como antes ({data, vendedor, veiculo, ano, pos_venda}), mais as
                ligações que contam como venda (nome e revisado, com "metodo" e "confianca"); o provável não entra;
      ligacoes  {chat_id: venda_rm}: a venda que a conversa gerou, {data, vendedor, veiculo, ano, metodo, confianca}
                (quem já tinha comprado antes de escrever não ganha);
      por_venda {id_venda: {"metodo", "confianca", "chats"}} das vendas ligadas a alguma conversa."""
    variantes, ligadas = variantes or {}, ligadas or {}
    com_id = []
    for v in vendas or []:
        i = id_venda(v, chave_bytes)
        com_id.append(dict(v, _id=i, tels=_impressoes_de(v.get("tel")) | set(variantes.get(i, ()))))
    vezes = {}
    for f in fichas:
        for tel in set(f.get("digitados") or ()):
            vezes[tel] = vezes.get(tel, 0) + 1
    entradas = [(f["chat_id"], _impressoes_de(f.get("tels")) | {t for t in f.get("digitados") or () if
                                                                  vezes[t] <= MAX_CONVERSAS_POR_NUMERO_DIGITADO},
                 f.get("primeiro_dia")) for f in fichas]

    compras, ligacoes, por_venda = {}, {}, {}

    def ligar(chat_id, venda, metodo):
        item = dict(_resumo_da_venda(venda), metodo=metodo, confianca=CONFIANCA_DO_METODO[metodo])
        atual = ligacoes.get(chat_id)
        if atual is None or ORDEM_DOS_METODOS.index(metodo) < ORDEM_DOS_METODOS.index(atual["metodo"]):
            ligacoes[chat_id] = item
            if conta_como_venda(item) and (chat_id not in compras or compras[chat_id]["pos_venda"]
                                           or metodo == "revisado"):
                compras[chat_id] = dict(_resumo_da_venda(venda), pos_venda=False, metodo=metodo,
                                        confianca=item["confianca"])
        registro = por_venda.setdefault(venda["_id"], {"metodo": metodo, "confianca": item["confianca"], "chats": []})
        if chat_id not in registro["chats"]:
            registro["chats"].append(chat_id)

    for chat_id, (venda, pos_venda) in _cruzar(entradas, com_id).items():
        # compra_rm do telefone: o mesmo formato de antes da cascata (sem método nem confiança: é a certa)
        compras[chat_id] = dict(_resumo_da_venda(venda), pos_venda=pos_venda)
        if not pos_venda:
            ligar(chat_id, venda, "telefone")
    conhecidas = {f["chat_id"] for f in fichas}
    for venda in com_id:
        e = ligadas.get(venda["_id"])
        if not e or e["chat_id"] not in conhecidas:
            continue
        # O telefone é certo: nome e moto só valem para a venda que ele não ligou e para a conversa sem outra venda
        if e["metodo"] != "revisado" and (venda["_id"] in por_venda or e["chat_id"] in ligacoes):
            continue
        ligar(e["chat_id"], venda, e["metodo"])
    return compras, ligacoes, por_venda


def resumo_das_ligacoes(vendas, por_venda, chave_bytes):
    """Contagem por método e salão (sem dado pessoal): {"vendas", "telefone", "nome", "moto", "revisado", "salao"}."""
    r = {"vendas": len(vendas or []), "telefone": 0, "nome": 0, "moto": 0, "revisado": 0, "salao": 0}
    for v in vendas or []:
        i = id_venda(v, chave_bytes)
        if i in por_venda:
            r[por_venda[i]["metodo"]] += 1
        else:
            r["salao"] += 1
    return r

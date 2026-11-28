# -*- coding: utf-8 -*-
"""
servidor.py — publica o painel na rede com login, e guarda as retomadas e vendas registradas pelo time.

    python servidor.py --criar-usuario marcelo     # cria/troca a senha de um usuário (você digita a senha)
    python servidor.py --convidar-usuario aliny --vendedor aliny   # ela mesma escolhe a senha, pelo link
    python servidor.py --convidar-usuario marcelo --dias-convite 3   # link válido por menos tempo (padrão 7 dias)
    python servidor.py --vincular aliny aliny      # liga (ou troca) o vendedor de um login que já existe
    python servidor.py --escopo aliny equipe       # vendedor que pode ver a loja toda (sem isso, só a carteira dele)
    python servidor.py --gerente fulano sim        # metas, vendedores, transferência e a loja toda ("nao" desmarca)
    python servidor.py --listar-usuarios
    python servidor.py --remover-usuario marcelo
    python servidor.py                             # sobe em http://0.0.0.0:8080 (rede local)
    python servidor.py --porta 9000
    python servidor.py --so-local                  # só neste computador (127.0.0.1)
    python servidor.py --sem-vigia                 # não processa sozinho os CSVs que caírem em raw/
    python servidor.py --log                       # saída em dados/servidor.log (usado ao iniciar com o Windows)

Segurança:
    - Só a pasta dashboard/ é servida. dados/, CSVs e áudios nunca saem por aqui.
    - Todo acesso exige usuário e senha (senhas guardadas com PBKDF2, nunca em texto).
      Criar, trocar ou remover usuário vale na hora, sem reiniciar o servidor.
    - A senha trafega sem criptografia em HTTP puro: fora da rede da loja, use Tailscale ou
      Cloudflare Tunnel (que criptografam) — nunca abra a porta direto no roteador.

API usada pelo painel (POST só com Content-Type: application/json):
    GET  /api/eu          → {"usuario": "...", "vendedor": "..." ou null}
    GET  /api/status      → estado da última atualização automática (vigiar.py)
    GET  /api/historico-ia → histórico local paginado, filtros por data/tipo/resultado/busca (só gerente)
    GET  /api/retomadas   → {chat_id: [{"em", "por", "resultado", "proximo_em", "obs", "ultima_msg_iso"}, ...]}
    POST /api/retomadas   ← {"id", "resultado", "proximo_em", "obs", "ultima_msg_iso", "motivo"?} ou {"id", "desfazer": true}
                            (motivo só com "perdido": preco|outra_loja|credito_negado|sem_resposta|desistiu|outro)
                            (desfazer apaga o último registro de QUEM PEDIU, nunca o de outra pessoa)
    GET  /api/vendas      → {chat_id: {"status": "confirmada"|"negada", "moto", "valor", "data", "vendedor", "obs", "por", "em"}}
    POST /api/vendas      ← {"id", "status": "confirmada"|"negada"|null, "moto", "valor", "data", "vendedor", "obs"}
    GET  /api/metas       → {"AAAA-MM": {"loja": 20, "vendedores": {"nome": 8}}} (carteira: só a loja e a dela)
    GET  /data.js         → montado pelo servidor por papel (nunca o arquivo do disco): gerente e equipe recebem a
                            base da loja, a carteira só as conversas dela (etapa 7c da spec 016)
    GET  /api/conversa/ID → {"mensagens": [...]} só a conversa pedida; mensagens.js não sai para ninguém
    GET  /api/estoque     → o estoque de agora (mesma forma do bloco "estoque" do data.js), lido ao vivo do sistema
                            de Dossiê pela central (estoque_central.py); sem o Dossiê, só a última leitura do site
    GET  /api/visitas-site → {"lido_em", "motos": {slug: {visitas7d, whatsapp7d, simulacoes7d, ...30d}}, "erro"}
                            procura de cada anúncio no site (visitas_site.py), relida a cada 15 minutos
    GET  /api/instagram-estoque → {"lido_em", "motos": {codigo: {posts, views, alcance, dias_sem_post, ...}},
                            "por_anuncio", "erro"}: Instagram de cada moto, lido do ig-intel (instagram_estoque.py)
                            a cada 10 minutos
    GET  /api/instagram-estoque/MR21001/posts → {"codigo", "posts": [...], "erro"}: todos os posts da moto, para
                            a ficha da moto; o de maior alcance vem com "mais_visto"
    GET  /api/instagram-estoque/capa/ID → a capa (JPEG) de um post, pelo token do painel (que não vai ao navegador)
    GET  /api/dossie/SLUG/pdf → o PDF do dossiê aprovado da moto, conferido na hora (aprovado, no site, íntegro);
                            com ?abrir=1 abre no navegador em vez de baixar

O servidor também mantém o sistema de Dossiê ligado e em dia (dossie_motor.py): liga o painel dele se estiver fora
do ar e pede a conferência do site/RevendaMais e a rodada completa nos intervalos certos. /api/status mostra a situação.
    POST /api/metas       ← {"mes": "AAAA-MM", "loja": 20|null, "vendedores": {"nome": 8}}  (só gerente: --gerente USUARIO sim, ou o login do dono)
    GET  /api/vendedores  → {"nome do vendedor": {"desde": "AAAA-MM-DD", "por", "em"}}  só os desligados
    POST /api/vendedores  ← {"vendedor": "nome", "ativo": true|false}  (só gerente: --gerente USUARIO sim, ou o login do dono); a resposta
                            traz "logins_ligados": logins de painel que ainda apontam para o vendedor desligado
    POST /api/avaliacao/contestar ← {"evento": "<id de 12 letras>", "motivo": "até 300 caracteres"}: login ligado a
                            vendedor, só evento dele com falta, dentro do prazo (7 dias depois de a semana fechar) e um
                            pedido por evento (spec 018, seção 4)
    GET  /api/avaliacao/contestacoes → {id: {"evento", "vendedor", "motivo", "criado_em", "status", "decidido_por",
                            "decidido_em", "nota"}}: o gerente vê todas; o vendedor, as dele
    POST /api/avaliacao/decidir ← {"id", "decisao": "aceita"|"recusada", "nota"}: só gerente; vale na próxima rodada do 03
    GET  /api/primeiro-acesso?usuario=...&token=...  → {"usuario","vendedor"} se o convite valer (sem login)
    POST /api/primeiro-acesso ← {"usuario","token","senha"}  define a senha e consome o convite (sem login;
                                 veja --convidar-usuario). A senha antiga (se houver) continua valendo até aqui.

Spec 019 (autonomia do gerente e LGPD; contrato completo nos testes test_*_019.py):
    GET  /api/usuarios            → {login: {vendedor, gerente, escopo, ativo, convite_pendente, desligado_em, desligado_por}} (gerente)
    POST /api/usuarios/acesso     ← {"usuario", "ativo": bool}: desliga/religa sem apagar (gerente; nunca o próprio nem o do dono)
    GET  /api/horario-loja        → {"vigente", "proxima"} (todo login); POST ← {"dias": {"0": [8, 18], ..., "6": null}} (gerente;
                                    vale da próxima segunda). O data.js leva o mesmo em "horario_loja"
    GET  /api/folgas              → {"folgas": {vendedor: [dias]}}; POST ← {"vendedor", "adicionar": [...], "remover": [...]} (gerente)
    GET  /api/sem-dono            → {"itens", "total", "dias", "referencia"} (login com vendedor e gerente)
    POST /api/sem-dono/assumir    ← {"id"}: vira transferência para o vendedor do login, só se ainda sem dono
    GET  /api/redistribuir?vendedor=NOME[&para=NOME...] → prévia com "assinatura"; POST ← {"vendedor", "assinatura", "para"?} (gerente)
    GET  /api/atualizar-agora     → estado e o que vai rodar; POST ← {} ou {"confirmar_lote": true, "pendentes": N} (gerente)
    POST /api/mensagem-copiada    ← {"id", "origem", "modelo"?, "tela"?} (sem texto) → dados/mensagens_copiadas.jsonl
    POST /api/registro/exportou   ← {"tela", "linhas", "formato"?} → auditoria "exportou N linhas"
    Login sem vendedor e sem ser gerente: /api/eu escopo "time" e data.js sem conversas ("acesso", "resumo_loja").
    data.js: o bloco "inteligencia" (frente G) vai inteiro só ao gerente; os outros recebem inteligencia.bloco_da_carteira
    ({versao, gerado_em, resumo_8h: {como, dia, em, itens, total}, voltas}), a carteira cortada pelas conversas dela.
    Auditoria de leitura: abrir a conversa e o login (certo ou errado, com o IP) também vão para o registros_log.jsonl.

Toda mudança em retomadas e vendas também vai para dados/registros_log.jsonl (quem, quando, antes e
depois): o arquivo só cresce, serve de auditoria e para desfazer um engano à mão. Cada dossiê baixado
também fica registrado ali (quem e de qual moto).
"""

import argparse
import base64
import getpass
import gzip
import hashlib
import hmac
import http.server
import ipaddress
import json
import os
import re
import secrets
import socket
import sqlite3
import sys
import threading
import time
import unicodedata
from collections import OrderedDict
from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, quote, unquote, urlparse

import vigiar   # vigia da pasta raw/ (mesmo diretório)
import operacao_local
import historico_ia
import estoque_central
import visitas_site
import instagram_estoque   # Instagram de cada moto, lido do ig-intel (specs/008)
import vendas_rm   # vendedor de cada venda do RevendaMais (quadro de metas)
import dossie_motor
import acesso_cloudflare   # login único pelo veredus.com.br (specs/011)
import saude_geral   # tela de Saúde (spec 016, item 1)
import gamificacao   # jogo do atendimento: o login de carteira recebe só a própria entrada (2026-11-08)
import avaliacao     # avaliação do atendimento: filtro por papel e contestação (spec 018, 2026-11-08)
import inteligencia  # inteligência comercial: o bloco inteiro só para o gerente (spec 019, frente G)
import armazem   # dados/painel.db, etapa 7a da spec 016 (chave MRMOTOS_PAINEL_BANCO)
import venda_unica   # venda confirmada com o código MR (spec 016, item 3)

BASE = os.path.dirname(os.path.abspath(__file__))
DASHBOARD_DIR = os.path.join(BASE, "dashboard")
USUARIOS_PATH = os.path.join(BASE, "dados", "painel_usuarios.json")
RETOMADOS_PATH = os.path.join(BASE, "dados", "retomados.json")     # formato antigo (só "retomado sim/não")
RETOMADAS_PATH = os.path.join(BASE, "dados", "retomadas.json")     # histórico de retomadas com resultado
VENDAS_PATH = os.path.join(BASE, "dados", "vendas.json")           # vendas confirmadas / negadas pelo time
REGISTROS_LOG_PATH = os.path.join(BASE, "dados", "registros_log.jsonl")   # auditoria: toda mudança, sem apagar nada
METAS_PATH = os.path.join(BASE, "dados", "metas.json")             # metas de vendas do mês (loja e vendedor)
VENDEDORES_INATIVOS_PATH = os.path.join(BASE, "dados", "vendedores_inativos.json")   # quem saiu da loja: some dos rankings
# Contestações da avaliação do atendimento (spec 018): o vendedor pede, o gerente decide, o 03 aplica na rodada seguinte
AVALIACAO_CONTESTACOES_PATH = os.path.join(BASE, "dados", "avaliacao_contestacoes.json")
CONTESTACAO_RETENCAO_DIAS = 7 * 13   # decididas há mais de 13 semanas saem (a avaliação guarda 12): minimização LGPD
RE_MES = re.compile(r"^\d{4}-\d{2}$")
AJUSTES_PATH = os.path.join(BASE, 'dados', 'ajustes_leads.json')
# Spec 019 (autonomia do gerente): folgas registradas pela tela (o jogo lê, gamificacao.Escala) e o "copiou a mensagem
# sugerida" (só id da conversa e origem, nunca o texto; a frente de inteligência cruza com a resposta do cliente)
FOLGAS_PATH = os.path.join(BASE, "dados", "folgas.json")
MENSAGENS_COPIADAS_PATH = os.path.join(BASE, "dados", "mensagens_copiadas.jsonl")
# Horário da loja editável (spec 019): versões com a segunda em que começam a valer; o jogo lê o mesmo arquivo
# (gamificacao.ler_horario_loja) e a tela recebe o de hoje e o próximo no data.js (horario_loja) e em /api/horario-loja
HORARIO_LOJA_PATH = os.path.join(BASE, "dados", "horario_loja.json")
DADOS_DIR = os.path.join(BASE, "dados")   # leitura do site e histórico do estoque (a central junta com o Dossiê)
ESTOQUE_SEGUNDOS = 45                     # por quanto tempo uma leitura do Dossiê serve a todos os painéis abertos
_cookies = {}
COOKIE_SEGUNDOS = 8 * 60 * 60
# A sessão renova com o uso: quem está dentro ganha mais 8 h a cada pedido, e cai só depois de 8 h sem usar o painel.
# Antes as 8 h contavam do login: quem entrava às 8h caía às 16h no meio do expediente (bateria de usabilidade, F10-003,
# 2026-11-04). O cookie novo vai no máximo uma vez a cada RENOVAR_COOKIE_APOS, não em todo pedido
RENOVAR_COOKIE_APOS = 15 * 60
LOG_MAX_BYTES = 5_000_000

# pos_venda (2026-10-21): contato de pós-venda com quem já comprou; o painel só oferece para quem está na janela
RESULTADOS = {"tentativa", "respondeu", "retorno", "proposta", "visita", "perdido", "comprou", "fin_negado", "pos_venda"}
# Motivo de perda com código no registro "perdido" (spec 019, frente G: inteligencia.MOTIVOS_PERDA lê; sem motivo, o 03
# usa o gargalo da IA). Opcional enquanto a tela não pergunta; nos outros resultados é ignorado
MOTIVOS_PERDA = ("preco", "outra_loja", "credito_negado", "sem_resposta", "desistiu", "outro")
MAX_REGISTROS_POR_LEAD = 100
RE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
RE_DIA = re.compile(r"^\d{4}-\d{2}-\d{2}$")
RE_MINUTO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")

# PBKDF2-SHA256: 600 mil iterações (recomendação da OWASP, auditoria P-09 de 2026-11-01). Login guardado antes,
# sem o campo "iteracoes", usa as 200 mil de antes e é refeito com as 600 mil no próximo login certo (refazer_hash)
ITERACOES = 600_000
ITERACOES_LEGADO = 200_000
SALT_FALSO = "5a" * 16     # usuário que não existe também roda um PBKDF2: o tempo da resposta não entrega quem existe
DONO = "marcelo"           # o login do dono é gerente pelo nome (decisão de 2026-10-15), mesmo ligado a um vendedor
# Sobrevivem à troca de senha. "desligado" (spec 019): o gerente tirou o acesso pela tela; trocar a senha não religa
CAMPOS_DO_LOGIN = ("vendedor", "escopo", "gerente", "desligado", "desligado_em", "desligado_por")
MAX_FALHAS = 10            # tentativas erradas por IP...
JANELA_FALHAS = 10 * 60    # ...dentro de 10 minutos bloqueiam o IP pela janela
CONVITE_DIAS_PADRAO = 7    # validade do link de "criar minha senha" (--dias-convite muda por convite)

_lock = threading.Lock()
_falhas = {}               # ip → [timestamps]


# ──────────────────────────────────────────────
# USUÁRIOS
# ──────────────────────────────────────────────

def carregar(path, padrao):
    """Os arquivos que a equipe digita (vendas, retomadas, metas...) passam pelo armazém (banco ou arquivo, pela chave
    MRMOTOS_PAINEL_BANCO); o resto (usuários) segue só como arquivo."""
    return armazem.ler(path, padrao) if armazem.colecao(path) else armazem.ler_arquivo(path, padrao)


def salvar(path, dados):
    if armazem.colecao(path):
        return armazem.gravar(path, dados)
    armazem.gravar_arquivo(path, dados)


def hash_senha(senha, salt, iteracoes=None):
    return hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), bytes.fromhex(salt), iteracoes or ITERACOES).hex()


def iteracoes_do(u):
    """Iterações com que o hash deste login foi feito (sem o campo: as 200 mil de antes de 2026-11-01)."""
    n = u.get("iteracoes") if isinstance(u, dict) else None
    return n if isinstance(n, int) and not isinstance(n, bool) and n > 0 else ITERACOES_LEGADO


def registro_de_senha(senha, antigo=None):
    """Registro novo do login com a senha dada, guardando vendedor, escopo e marcação de gerente do antigo."""
    salt = secrets.token_hex(16)
    novo = {"salt": salt, "hash": hash_senha(senha, salt, ITERACOES), "iteracoes": ITERACOES,
            "criado_em": datetime.now().strftime("%Y-%m-%d %H:%M")}
    for campo in CAMPOS_DO_LOGIN:
        if (antigo or {}).get(campo):
            novo[campo] = antigo[campo]
    return novo


def eh_gerente(nome, u):
    """Gerente só com marcação explícita ("gerente": true, --gerente USUARIO sim) ou o login do dono. Antes, login
    sem vendedor ligado virava gerente sozinho (auditoria P-04, 2026-11-01)."""
    return nome == DONO or (isinstance(u, dict) and bool(u.get("gerente")))


def so_carteira(nome, u):
    """Login ligado a vendedor vê só a própria carteira, a não ser que seja gerente ou liberado com --escopo equipe.
    Antes, sem --escopo carteira, o vendedor via a loja toda, inclusive mensagens.js (auditoria P-04, 2026-11-01)."""
    if not isinstance(u, dict) or not u.get("vendedor") or eh_gerente(nome, u):
        return False
    return u.get("escopo") != "equipe"


def so_time(nome, u):
    """Login sem vendedor e sem ser gerente (decisão do dono, spec 019): não recebe as conversas da loja, só os números
    do time, até o gerente ligar o login a um vendedor. Antes ele via a loja toda, como a equipe."""
    return isinstance(u, dict) and not u.get("vendedor") and not eh_gerente(nome, u)


def desligado(u):
    """O gerente tirou o acesso deste login pela tela (spec 019): a senha e o resto ficam, mas ninguém entra com ele."""
    return isinstance(u, dict) and bool(u.get("desligado"))


def escopo_do_login(nome, u):
    """"equipe" (gerente também), "carteira" ou "time" (sem vendedor: só os números do time)."""
    if so_time(nome, u):
        return "time"
    return "carteira" if so_carteira(nome, u) else "equipe"


def login_para_tela(nome, u, usuarios=None):
    """O login como o gerente vê na tela de acessos: papel e situação, sem senha, sal nem convite."""
    return {"vendedor": u.get("vendedor"), "gerente": eh_gerente(nome, u), "escopo": escopo_do_login(nome, u),
            "ativo": not desligado(u), "convite_pendente": convite_no_prazo(u.get("convite")),
            "desligado_em": u.get("desligado_em"), "desligado_por": u.get("desligado_por")}


def convite_no_prazo(convite):
    """Convite de "criar minha senha" ainda não usado e dentro da validade (sem conferir o token)."""
    try:
        return isinstance(convite, dict) and datetime.now() <= datetime.strptime(convite["expira"], "%Y-%m-%dT%H:%M")
    except (KeyError, TypeError, ValueError):
        return False


def vendedores_conhecidos():
    """Nomes dos vendedores como aparecem no painel (dashboard/data.js)."""
    caminho = os.path.join(DASHBOARD_DIR, "data.js")
    if not os.path.exists(caminho):
        sys.exit("dashboard/data.js não existe ainda: rode o atualizar.py antes de ligar logins a vendedores.")
    with open(caminho, "r", encoding="utf-8") as f:
        texto = f.read()
    dados = json.loads(texto[texto.index("{"):texto.rstrip().rstrip(";").rindex("}") + 1])
    nomes = set()
    for c in dados.get("conversas", []):
        nomes.update(v for v in [c.get("vendedor_principal"), *(c.get("vendedores") or [])] if v and v != "Sem vendedor")
    return sorted(nomes)


def resolver_vendedor(busca):
    """Aceita parte do nome, sem acento e sem diferenciar maiúsculas ("aliny" → "ALINY GONÇALVES")."""
    norm = lambda t: " ".join(unicodedata.normalize("NFD", t).encode("ascii", "ignore").decode().lower().split())
    nomes = vendedores_conhecidos()
    exatos = [n for n in nomes if norm(n) == norm(busca)]
    achados = exatos or [n for n in nomes if norm(busca) in norm(n)]
    if len(achados) == 1:
        return achados[0]
    lista = "\n".join(f"  - {n}" for n in (achados or nomes))
    sys.exit(f"{'Mais de um' if achados else 'Nenhum'} vendedor com '{busca}'. Use parte de um destes nomes:\n{lista}")


def criar_usuario(nome, vendedor=None):
    usuarios = carregar(USUARIOS_PATH, {})
    vendedor = resolver_vendedor(vendedor) if vendedor else usuarios.get(nome, {}).get("vendedor")
    senha = getpass.getpass(f"Senha para '{nome}' (mín. 10 caracteres): ")
    if len(senha) < 10:
        sys.exit("Senha curta demais.")
    if senha != getpass.getpass("Repita a senha: "):
        sys.exit("As senhas não conferem.")
    usuarios = carregar(USUARIOS_PATH, {})
    usuarios[nome] = registro_de_senha(senha, dict(usuarios.get(nome, {}), vendedor=vendedor))
    salvar(USUARIOS_PATH, usuarios)
    print(f"Usuário '{nome}' salvo" + (f", ligado a {vendedor}" if vendedor else "") + f". Usuários: {', '.join(usuarios)}")


def montar_link_convite(nome, token, porta):
    """Endereço para enviar por WhatsApp etc.: usa o IP do Tailscale se este computador tiver um
    (funciona de fora da rede da loja); sem Tailscale, avisa para trocar à mão."""
    tailscale = next((ip for rotulo, ip in enderecos_locais() if "Tailscale" in rotulo), None)
    host = tailscale or "SEU-IP-OU-ENDERECO-TAILSCALE"
    return f"http://{host}:{porta}/primeiro-acesso.html?usuario={quote(nome)}&token={token}"


def convidar_usuario(nome, vendedor=None, dias=CONVITE_DIAS_PADRAO, porta=8080):
    """Convite: a pessoa mesma escolhe a senha pela URL, sem o gerente saber ou digitar por ela. Também serve
    para redefinir a senha de quem esqueceu — a senha antiga (se houver) continua valendo até o link ser usado."""
    usuarios = carregar(USUARIOS_PATH, {})
    vendedor = resolver_vendedor(vendedor) if vendedor else usuarios.get(nome, {}).get("vendedor")
    token = secrets.token_urlsafe(24)
    expira = datetime.now() + timedelta(days=dias)
    usuarios.setdefault(nome, {})
    usuarios[nome]["convite"] = {"hash": hashlib.sha256(token.encode("utf-8")).hexdigest(), "expira": expira.strftime("%Y-%m-%dT%H:%M")}
    if vendedor:
        usuarios[nome]["vendedor"] = vendedor
    salvar(USUARIOS_PATH, usuarios)
    link = montar_link_convite(nome, token, porta)
    print(f"Convite criado para '{nome}'" + (f", ligado a {vendedor}" if vendedor else "") + f". Vale até {expira:%d/%m %H:%M}, uma vez só.")
    print(f"Envie este link (por WhatsApp, por exemplo) — ela abre e escolhe a própria senha:\n  {link}")
    if "SEU-IP" in link:
        print("  (não achei um endereço Tailscale neste computador; troque o começo do link pelo endereço certo antes de enviar.)")
    return token


def convite_valido(usuarios, nome, token):
    """Convite existe, não venceu e o token bate (comparação sem vazar tempo). usuarios: painel_usuarios.json já carregado."""
    u = usuarios.get(nome) if isinstance(usuarios, dict) else None
    c = u.get("convite") if isinstance(u, dict) else None
    if not isinstance(c, dict) or not token:
        return False
    try:
        if datetime.now() > datetime.strptime(c["expira"], "%Y-%m-%dT%H:%M"):
            return False
    except (KeyError, ValueError):
        return False
    return hmac.compare_digest(hashlib.sha256(token.encode("utf-8")).hexdigest(), c.get("hash", ""))


def vincular(nome, vendedor):
    """Liga um login a um vendedor ('-' desliga): ao entrar, o painel abre na fila dele."""
    usuarios = carregar(USUARIOS_PATH, {})
    if nome not in usuarios:
        sys.exit(f"Usuário '{nome}' não existe. Crie com:  python servidor.py --criar-usuario {nome} --vendedor \"{vendedor}\"")
    if vendedor == "-":
        usuarios[nome].pop("vendedor", None)
    else:
        usuarios[nome]["vendedor"] = resolver_vendedor(vendedor)
    salvar(USUARIOS_PATH, usuarios)
    print(f"'{nome}' → {usuarios[nome].get('vendedor') or 'sem vendedor (só os números do time; gerente só com --gerente)'}")


def listar_usuarios():
    usuarios = carregar(USUARIOS_PATH, {})
    if not usuarios:
        print("Nenhum usuário cadastrado.")
    for nome, u in usuarios.items():
        pendente = " — convite pendente (ainda sem senha)" if not u.get("hash") else ""
        pendente += f" — DESLIGADO pela tela ({u.get('desligado_por')}, {u.get('desligado_em')})" if desligado(u) else ""
        papel = ("gerente" if eh_gerente(nome, u) else "só a carteira" if so_carteira(nome, u)
                 else "só os números do time (sem vendedor)" if so_time(nome, u) else "vê a equipe")
        print(f"  {nome:<16} {u.get('vendedor') or '(sem vendedor)'} — {papel}{pendente}")


def remover_usuario(nome):
    usuarios = carregar(USUARIOS_PATH, {})
    if usuarios.pop(nome, None) is None:
        sys.exit(f"Usuário '{nome}' não existe.")
    salvar(USUARIOS_PATH, usuarios)
    print(f"Usuário '{nome}' removido.")


_usuarios = {"assinatura": None, "dados": {}}


def usuarios_atuais():
    """Relê painel_usuarios.json quando ele muda: --criar-usuario / --remover-usuario valem na hora. A assinatura
    leva o tamanho junto da hora: no Windows, duas gravações seguidas podem sair com a mesma hora de modificação."""
    try:
        st = os.stat(USUARIOS_PATH)
        assinatura = (st.st_mtime_ns, st.st_size)
    except OSError:
        assinatura = None
    with _lock:
        if assinatura != _usuarios["assinatura"]:
            _usuarios["assinatura"] = assinatura
            _usuarios["dados"] = carregar(USUARIOS_PATH, {}) if assinatura else {}
        return _usuarios["dados"]


_sessoes = {}          # sha256(cabeçalho) → (usuário, validade, hash da senha): evita refazer o PBKDF2 a cada arquivo
SESSAO_SEGUNDOS = 10 * 60


def autenticar(cabecalho, usuarios):
    if not cabecalho or not cabecalho.startswith("Basic "):
        return None
    chave = hashlib.sha256(cabecalho.encode("utf-8")).hexdigest()
    with _lock:
        s = _sessoes.get(chave)
        # a sessão cai se o usuário for removido ou trocar de senha
        if s and s[1] > time.time() and usuarios.get(s[0], {}).get("hash") == s[2]:
            return s[0]
    try:
        nome, senha = base64.b64decode(cabecalho[6:]).decode("utf-8").split(":", 1)
    except Exception:
        return None
    u = usuarios.get(nome)
    if not (isinstance(u, dict) and u.get("hash") and u.get("salt")):
        hash_senha(senha, SALT_FALSO)          # mesmo custo de um login que existe: o tempo não entrega quem existe
        return None
    try:
        certo = hmac.compare_digest(hash_senha(senha, u["salt"], iteracoes_do(u)), u["hash"])
    except (ValueError, TypeError):            # salt ou hash corrompido no arquivo
        return None
    if not certo:
        return None
    novo_hash = refazer_hash(nome, senha, u) if iteracoes_do(u) < ITERACOES else u["hash"]
    with _lock:
        _sessoes[chave] = (nome, time.time() + SESSAO_SEGUNDOS, novo_hash)
    return nome


def refazer_hash(nome, senha, u):
    """Hash feito com menos iterações que ITERACOES: refaz com a senha certa que acabou de chegar (sem pedir senha
    nova). As sessões abertas com o hash antigo passam para o novo, para ninguém ser deslogado. Devolve o hash que vale."""
    with _lock:
        usuarios = carregar(USUARIOS_PATH, {})
        atual = usuarios.get(nome)
        if not isinstance(atual, dict) or atual.get("hash") != u["hash"]:
            return (atual or {}).get("hash") or u["hash"]      # trocou de senha no meio: vale o que está no arquivo
        salt = secrets.token_hex(16)
        atual.update(salt=salt, hash=hash_senha(senha, salt, ITERACOES), iteracoes=ITERACOES)
        salvar(USUARIOS_PATH, usuarios)
        for tabela in (_cookies, _sessoes):
            for chave, sessao in list(tabela.items()):
                if sessao[0] == nome and sessao[2] == u["hash"]:
                    tabela[chave] = (sessao[0], sessao[1], atual["hash"])
        return atual["hash"]


def migrar_retomados():
    """Marcações do formato antigo viram o primeiro registro de retomada (resultado "tentativa")."""
    if os.path.exists(RETOMADAS_PATH) or not os.path.exists(RETOMADOS_PATH):
        return
    antigos = carregar(RETOMADOS_PATH, {})
    salvar(RETOMADAS_PATH, {
        cid: [{"em": r.get("em") or r.get("ultima_msg_iso"), "por": r.get("por", ""), "resultado": "tentativa",
               "proximo_em": None, "obs": "", "ultima_msg_iso": r.get("ultima_msg_iso")}]
        for cid, r in antigos.items() if isinstance(r, dict)
    })


def auditar(tipo, chat_id, usuario, antes, depois):
    """Uma linha por mudança (chamar com _lock seguro): o que estava e o que ficou."""
    linha = {"em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "tipo": tipo, "id": chat_id, "por": usuario,
             "antes": antes, "depois": depois}
    armazem.registrar(REGISTROS_LOG_PATH, linha)


def texto(valor, limite):
    return ("" if valor is None else str(valor)).strip()[:limite]


def dia_valido(valor):
    """AAAA-MM-DD que existe no calendário."""
    if not isinstance(valor, str) or not RE_DIA.match(valor):
        return False
    try:
        datetime.strptime(valor, "%Y-%m-%d")
    except ValueError:
        return False
    return True


# Auditoria de leitura (spec 019, F): abrir a conversa vai para o registros_log.jsonl só com o id opaco da conversa do
# painel (um id que não é do painel pode ser um telefone digitado no endereço: vai só um hash curto). A mesma pessoa
# reabrindo a mesma conversa em LEITURA_REPETIDA_SEGUNDOS não gera outra linha (a ficha pede de novo ao navegar).
# Com teto (revisão adversarial da 019, achado 8): por login e minuto, só SUSPEITAS_POR_MINUTO leituras negadas ou de id
# fora do painel viram linha e, das de id fora do painel, só uma amostra (AMOSTRA_FORA_DO_PAINEL); as demais são só
# contadas e o total sai numa linha "leituras_poupadas" quando o minuto vira. A memória das leituras recentes guarda no
# máximo LEITURAS_MAX (as mais antigas saem).
LEITURA_REPETIDA_SEGUNDOS = 10 * 60
LEITURAS_MAX = 5000
SUSPEITAS_POR_MINUTO = 20
AMOSTRA_FORA_DO_PAINEL = 5
JANELA_SUSPEITAS_SEGUNDOS = 60
_leituras = OrderedDict()   # (tipo, login, id) → quando; a mais antiga primeiro
_suspeitas = {}             # login → {"inicio", "linhas", "fora", "poupadas"} do minuto em curso


def hash_curto(valor):
    return hashlib.sha256(str(valor).encode("utf-8")).hexdigest()[:16]


def _janela_de_suspeitas(usuario, agora):
    """O minuto em curso das leituras suspeitas do login (chamar com a _lock). Ao virar o minuto, o total do que não virou
    linha vai numa linha "leituras_poupadas"."""
    janela = _suspeitas.get(usuario)
    if janela is not None and agora - janela["inicio"] < JANELA_SUSPEITAS_SEGUNDOS:
        return janela
    if janela is not None and janela["poupadas"]:
        auditar("leituras_poupadas", None, usuario, None,
                {"poupadas": janela["poupadas"], "janela_s": JANELA_SUSPEITAS_SEGUNDOS})
    if len(_suspeitas) > 1000:
        _suspeitas.clear()
    janela = _suspeitas[usuario] = {"inicio": agora, "linhas": 0, "fora": 0, "poupadas": 0}
    return janela


def auditar_leitura(tipo, chat_id, usuario, conhecida, depois):
    """Uma linha por leitura (fora da _lock: esta função a usa). Devolve False quando a linha foi poupada (repetida ou
    acima do teto de leituras suspeitas do login: negada ou de id fora do painel)."""
    agora = time.monotonic()
    chave = (tipo, usuario, chat_id)
    with _lock:
        janela = _janela_de_suspeitas(usuario, agora)
        if agora - _leituras.get(chave, -LEITURA_REPETIDA_SEGUNDOS) < LEITURA_REPETIDA_SEGUNDOS:
            return False
        if tipo == "conversa_negada" or not conhecida:
            if (janela["linhas"] >= SUSPEITAS_POR_MINUTO
                    or (not conhecida and janela["fora"] >= AMOSTRA_FORA_DO_PAINEL)):
                janela["poupadas"] += 1
                return False
            janela["linhas"] += 1
            janela["fora"] += not conhecida
        _leituras[chave] = agora
        _leituras.move_to_end(chave)
        while len(_leituras) > LEITURAS_MAX:
            _leituras.popitem(last=False)
        auditar(tipo, chat_id if conhecida else None, usuario, None,
                dict(depois, **({} if conhecida else {"id_hash": impressao_do_id(chat_id)})))
    return True


def impressao_do_id(valor):
    """Hash curto de um id que não é do painel (pode ser um telefone digitado no endereço): com a chave das impressões
    de telefone (dados/chave_telefones.bin), um HMAC, que não se desfaz testando todos os números; sem ela, SHA-256."""
    chave = chave_telefones()
    if not chave:
        return hash_curto(valor)
    return hmac.new(chave, str(valor).encode("utf-8"), hashlib.sha256).hexdigest()[:16]


TELAS_EXPORTACAO = ("fila", "analise", "retomadas", "estoque", "vendas")   # POST /api/registro/exportou
FORMATOS_EXPORTACAO = ("csv", "xlsx", "copiar", "imprimir")


def horario_da_tela(versoes, hoje):
    """{"vigente": o horário que vale hoje, "proxima": o que começa numa segunda à frente ou None}, cada um com
    vale_desde (None = o de fábrica), os 7 dias, semana/sabado (o formato que a tela já usava) e o texto."""
    def bloco(vale_desde, horario):
        return {"vale_desde": None if vale_desde == date.min else vale_desde.isoformat(),
                **gamificacao.horario_curto(horario), "texto": gamificacao.texto_horario(horario)}
    vigente = next(((d, h) for d, h in versoes if d <= hoje), (date.min, gamificacao.HORARIO_PADRAO))
    futuras = sorted(((d, h) for d, h in versoes if d > hoje), key=lambda x: x[0])
    return {"vigente": bloco(*vigente), "proxima": bloco(*futuras[0]) if futuras else None}


# ── fila "Sem dono" e redistribuição da carteira de quem saiu (spec 019, decisões do dono de 08/11) ───────────────
SEM_DONO_DIAS = 7            # lead novo: chegou nos últimos 7 dias (lead antigo sem dono fica com o gerente)
REDISTRIBUIR_DIAS = 30       # conversa quente do desligado: mensagem nos últimos 30 dias...
PRIORIDADES_QUENTES = ("alta", "media")   # ...e prioridade alta ou média
RESULTADOS_QUE_ENCERRAM = ("comprou", "perdido", "pos_venda", "fin_negado")   # os mesmos do jogo
GARGALOS_ENCERRADOS = ("VENDA_FECHADA", "COMPROU_OUTRO_LUGAR")


def _sem_vendedor(nome):
    return not nome or nome == "Sem vendedor"


def responsavel_do_ajuste(ajustes, cid):
    return (((ajustes or {}).get(cid) or {}).get("campos") or {}).get("responsavel")


def dono_da_conversa(c, ajustes):
    """Quem é o dono hoje: a transferência registrada (ajustes_leads) ou, sem ela, quem atendeu por último."""
    return responsavel_do_ajuste(ajustes, c.get("id")) or c.get("vendedor_principal")


def ajuste_desatualizado(ajuste, c):
    """A conversa mudou depois da conferência (como `_ajusteDesatualizado` na tela, app.js): o total de mensagens ou a
    última mensagem não são mais os gravados no ajuste. As correções da análise deixam de valer; o responsável vale."""
    if not isinstance(ajuste, dict):
        return False
    return ((ajuste.get("total_msgs") is not None and ajuste.get("total_msgs") != c.get("total_msgs"))
            or (bool(ajuste.get("ultima_msg_iso")) and ajuste.get("ultima_msg_iso") != c.get("ultima_msg_iso")))


def campos_que_valem(ajustes, c):
    """As correções do ajuste que valem hoje para a conversa: com o ajuste desatualizado, só o responsável."""
    ajuste = (ajustes or {}).get(c.get("id")) or {}
    campos = ajuste.get("campos") or {}
    return {k: v for k, v in campos.items() if k == "responsavel"} if ajuste_desatualizado(ajuste, c) else campos


def ajuste_da_transferencia(antes, c, responsavel, por, agora, marca):
    """O ajuste depois de uma transferência (Assumir, Redistribuir): só o responsável muda, com responsavel_em,
    responsavel_por (quem transferiu) e a marca (assumido ou redistribuido_de). Com ajuste anterior, a conferência dele
    fica como estava (por, em, obs, total_msgs, ultima_msg_iso): uma correção desatualizada não volta a valer e a tela
    segue avisando que a conversa mudou. Sem ajuste, a conferência é a conversa de agora."""
    if isinstance(antes, dict):
        depois = dict(antes, campos=dict(antes.get("campos") or {}, responsavel=responsavel))
        for k in ("assumido", "redistribuido_de"):
            depois.pop(k, None)
    else:
        depois = {"campos": {"responsavel": responsavel}, "por": por, "em": agora, "obs": "",
                  "total_msgs": c.get("total_msgs"), "ultima_msg_iso": c.get("ultima_msg_iso")}
    depois.update(responsavel_em=agora, responsavel_por=por, **marca)
    return depois


def _prioridade(c, ajustes):
    p = campos_que_valem(ajustes, c).get("prioridade") or c.get("prioridade")
    return "media" if p == "média" else p


def _referencia(valor):
    """A data de referência dos dados (meta.data_referencia_iso do data.js); sem ela, agora."""
    try:
        return datetime.strptime(str(valor)[:16], "%Y-%m-%dT%H:%M")
    except (TypeError, ValueError):
        return datetime.now().replace(second=0, microsecond=0)


def _escreveu_de_novo(c, ajustes, inativos, corte):
    """Desde quando o cliente espera, se a conversa ficou sem dono por alguém sair (revisão adversarial da 019): o dono
    é um vendedor desligado (`inativos`) ou a redistribuição/o gerente a deixou "Sem vendedor", e o cliente escreveu
    depois disso (do desligamento ou da transferência), nos últimos SEM_DONO_DIAS dias, e ninguém respondeu. Senão None."""
    ajuste = (ajustes or {}).get(c.get("id")) or {}
    resp = responsavel_do_ajuste(ajustes, c.get("id"))
    if resp and _sem_vendedor(resp):
        marco = ajuste.get("responsavel_em") or ajuste.get("em") or ""
    elif (dono := dono_da_conversa(c, ajustes)) in (inativos or {}):
        info = inativos[dono]
        marco = (info.get("desde") if isinstance(info, dict) else None) or ""
    else:
        return None
    escreveu = c.get("ult_msg_cliente_iso") or ""
    if c.get("ultimo_autor") != "lead" or not escreveu or escreveu <= marco or escreveu[:10] < corte:
        return None
    return escreveu


def fila_sem_dono(conversas, ajustes, vendas, referencia, inativos=None):
    """Leads novos (chegaram nos últimos SEM_DONO_DIAS dias, contados por dia) sem resposta de ninguém do time
    (vendedor_principal "Sem vendedor"), sem transferência e sem venda confirmada; e o cliente de quem saiu que escreveu
    de novo (_escreveu_de_novo, `de_quem_saiu`, chegou_em = a mensagem nova). Quem espera há mais tempo primeiro.
    Só o que a tela precisa para decidir: sem nome nem telefone (quem assume passa a ver tudo na carteira)."""
    ref = _referencia(referencia)
    corte = (ref - timedelta(days=SEM_DONO_DIAS)).date().isoformat()
    fila = []
    for c in conversas or []:
        cid = c.get("id")
        if not cid or ((vendas or {}).get(cid) or {}).get("status") == "confirmada":
            continue
        item = {}
        if (_sem_vendedor(c.get("vendedor_principal")) and _sem_vendedor(responsavel_do_ajuste(ajustes, cid))
                and (c.get("primeira_msg_iso") or "")[:10] >= corte):
            chegou = c.get("primeira_msg_iso")
        elif (chegou := _escreveu_de_novo(c, ajustes, inativos, corte)) is not None:
            item = {"de_quem_saiu": True}
        else:
            continue
        fila.append({"id": cid, "chegou_em": chegou or None, "ultima_msg_iso": c.get("ultima_msg_iso"),
                     "canal": c.get("canal"), "marca": c.get("marca"), "modelo": c.get("modelo"),
                     "prioridade": _prioridade(c, ajustes), "funil": c.get("funil"), "msgs_lead": c.get("msgs_lead"), **item})
    fila.sort(key=lambda x: (x["chegou_em"] or "", x["id"]))
    return fila


def plano_redistribuicao(conversas, ajustes, vendas, retomadas, saiu, recebedores, referencia):
    """A carteira de `saiu` dividida em rodízio entre `recebedores` (já em ordem): só as abertas e quentes
    (prioridade alta ou média, mensagem nos últimos REDISTRIBUIR_DIAS dias, sem venda confirmada, sem retomada que
    encerrou e sem gargalo de venda fechada). Alta antes de média e, em cada uma, a mais recente primeiro. O resto das
    abertas (frias ou antigas) vai para "Sem vendedor" (`sem_dono`, decisão do dono na spec: o gerente vê e, se o cliente
    escrever de novo, ele aparece na fila Sem dono); as encerradas ficam no histórico de quem saiu. Sem recebedores, nada
    é dividido."""
    corte = (_referencia(referencia) - timedelta(days=REDISTRIBUIR_DIAS)).strftime("%Y-%m-%dT%H:%M")
    carteira = [c for c in conversas or [] if c.get("id") and dono_da_conversa(c, ajustes) == saiu]
    quentes, frias = [], []
    for c in carteira:
        cid, prioridade = c["id"], _prioridade(c, ajustes)
        lista = (retomadas or {}).get(cid) or []
        ultima_retomada = lista[-1] if lista and isinstance(lista[-1], dict) else {}
        gargalo = campos_que_valem(ajustes, c).get("gargalo_cod") or c.get("gargalo_cod")
        if (((vendas or {}).get(cid) or {}).get("status") == "confirmada"
                or ultima_retomada.get("resultado") in RESULTADOS_QUE_ENCERRAM or gargalo in GARGALOS_ENCERRADOS):
            continue   # encerrada: fica no histórico de quem saiu
        if prioridade in PRIORIDADES_QUENTES and (c.get("ultima_msg_iso") or "") >= corte:
            quentes.append((c, prioridade))
        else:
            frias.append((c, prioridade))
    quentes.sort(key=lambda x: x[0]["id"])
    quentes.sort(key=lambda x: x[0].get("ultima_msg_iso") or "", reverse=True)
    quentes.sort(key=lambda x: PRIORIDADES_QUENTES.index(x[1]))
    plano = [{"id": c["id"], "para": recebedores[i % len(recebedores)], "prioridade": p,
              "ultima_msg_iso": c.get("ultima_msg_iso"), "funil": c.get("funil")}
             for i, (c, p) in enumerate(quentes)] if recebedores else []
    sem_dono = [{"id": c["id"], "prioridade": p, "ultima_msg_iso": c.get("ultima_msg_iso"), "funil": c.get("funil")}
                for c, p in sorted(frias, key=lambda x: x[0]["id"])]
    return {"plano": plano, "total": len(plano), "sem_dono": sem_dono, "ficam_sem_dono": len(sem_dono),
            "encerradas": len(carteira) - len(quentes) - len(frias)}


def resumo_da_loja(conversas):
    """Números do time para o login sem vendedor (spec 019): só contagens, nenhuma conversa."""
    funil = {}
    for c in conversas or []:
        if c.get("funil"):
            funil[c["funil"]] = funil.get(c["funil"], 0) + 1
    return {"conversas": len(conversas or []), "funil": funil}


def contestacao_para_auditoria(contestacao):
    """A contestação no registros_log.jsonl, que não tem poda: o motivo e a nota (texto livre, pode trazer dado de
    cliente por engano) viram tamanho e um hash curto (para conferir que não mudaram); o texto fica só em
    dados/avaliacao_contestacoes.json, que guarda 13 semanas (LGPD)."""
    saida = {k: v for k, v in (contestacao or {}).items() if k not in ("motivo", "nota")}
    for campo in ("motivo", "nota"):
        valor = (contestacao or {}).get(campo) or ""
        saida[campo + "_tamanho"] = len(valor)
        if valor:
            saida[campo + "_hash"] = hashlib.sha256(valor.encode("utf-8")).hexdigest()[:12]
    return saida


_cache_mensagens = {"mtime": None, "dados": {}}
_cache_painel = {"assinatura": None, "dados": {"conversas": []}}
# Trava própria: ler ~10 MB do disco não pode segurar o login e as gravações, que usam a _lock
_lock_arquivos = threading.Lock()
# data.js da equipe já montado (normal e comprimido), refeito quando o arquivo de origem muda (etapa 7c)
_cache_data_js = {"assinatura": None, "corpo": None, "gz": None}


def corpo_data_js(dados):
    """O data.js que vai para o navegador, montado a partir dos dados já filtrados pelo papel."""
    return ("const DASHBOARD_DATA = " + json.dumps(dados, ensure_ascii=False) + ";").encode("utf-8")


def data_js_da_equipe(dados, assinatura):
    """data.js inteiro da loja (gerente e equipe), normal e comprimido. Montar e comprimir ~15 MB custa: guarda o
    resultado até o atualizar.py trocar o arquivo. `assinatura` None (o arquivo mudou durante a leitura) monta
    sem guardar."""
    with _lock_arquivos:
        if assinatura is not None and _cache_data_js["assinatura"] == assinatura:
            return _cache_data_js["corpo"], _cache_data_js["gz"]
    corpo = corpo_data_js(dados)
    gz = gzip.compress(corpo, compresslevel=6)
    if assinatura is not None:
        with _lock_arquivos:
            _cache_data_js.update(assinatura=assinatura, corpo=corpo, gz=gz)
    return corpo, gz


def metas_da_carteira(metas, vendedor):
    """Metas para login de carteira: a da loja e a do próprio vendedor, sem as dos colegas nem quem gravou
    (auditoria P-10, etapa 7c)."""
    saida = {}
    for mes, m in (metas or {}).items():
        if isinstance(m, dict):
            proprios = m.get("vendedores") or {}
            saida[mes] = {"loja": m.get("loja"),
                          "vendedores": {vendedor: proprios[vendedor]} if vendedor in proprios else {}}
    return saida


def _taxa(par):
    """[feitos, total] → taxa (None sem total)."""
    if isinstance(par, (list, tuple)) and len(par) == 2 and all(isinstance(x, (int, float)) for x in par) and par[1]:
        return round(par[0] / par[1], 3)
    return None


INFORMATIVOS_SO_DO_GERENTE = ("cordialidade", "clareza")   # notas da IA: só informação do gerente (spec 018, seção 3)


def avaliacao_da_carteira(bloco, vendedor):
    """O bloco `avaliacao` para quem não é gerente (spec 018, seção 9): semanas e regras; a própria entrada em
    `vendedores` (sem cordialidade e clareza); o time só em percentual (`percentual` em cada semana: resposta, retomada,
    atendimento, no_prazo, fila_noite, sem_resposta_1dia), sem contagens; com menos de 3 pessoas, nem o percentual (daria
    para deduzir o número do colega). Saem as entradas, os eventos e as contestações dos colegas e os nomes sem dono."""
    if not isinstance(bloco, dict):
        return bloco
    saida = {k: bloco[k] for k in ("versao", "gerado_em", "semanas", "regras") if k in bloco}
    poucos = len(bloco.get("vendedores") or {}) < 3
    semanas = []
    for s in (bloco.get("time") or {}).get("semanas") or []:
        if not isinstance(s, dict):
            continue
        linha = {"inicio": s.get("inicio"), "fechada": s.get("fechada")}
        if not poucos:
            at = s.get("atendimento") if isinstance(s.get("atendimento"), dict) else {}
            linha["percentual"] = {k: _taxa(s.get(k)) for k in ("resposta", "retomada", "no_prazo", "fila_noite",
                                                                 "sem_resposta_1dia")}
            linha["percentual"]["atendimento"] = _taxa([at.get("feitos"), at.get("aplicaveis")])
        semanas.append(linha)
    saida["time"] = {"semanas": semanas}
    proprio = (bloco.get("vendedores") or {}).get(vendedor) if vendedor else None
    if isinstance(proprio, dict):
        proprio = dict(proprio, semanas=[{k: x for k, x in s.items() if k not in INFORMATIVOS_SO_DO_GERENTE}
                                         for s in proprio.get("semanas") or [] if isinstance(s, dict)],
                       eventos=[e for e in proprio.get("eventos") or [] if isinstance(e, dict) and e.get("vendedor") == vendedor])
        saida["vendedores"] = {vendedor: proprio}
    else:
        saida["vendedores"] = {}
    return saida


def conversa_da_carteira(c, vendedor):
    """Conversa para quem não é gerente: do checklist por vendedor fica só o da própria pessoa; do crédito da venda, se
    foi ela quem fechou ou se ganhou assistência (o nome do colega e o "conferir" do gerente saem). Aplicar duas vezes
    dá o mesmo resultado."""
    if "roteiro_por_vendedor" not in c and "venda_credito" not in c:
        return c
    c = dict(c)
    rpv = c.pop("roteiro_por_vendedor", None)
    if isinstance(rpv, dict) and vendedor and vendedor in rpv:
        c["roteiro_por_vendedor"] = {vendedor: rpv[vendedor], "_fonte": rpv.get("_fonte")}
    vc = c.pop("venda_credito", None)
    if isinstance(vc, dict):
        fechou = vc.get("fechou")
        c["venda_credito"] = {"fechou": vendedor if vendedor and fechou == vendedor else None,
                              "fechou_colega": bool(vc.get("fechou_colega")) or (bool(fechou) and fechou != vendedor),
                              "assistencias": [vendedor] if vendedor and vendedor in (vc.get("assistencias") or []) else []}
    return c


def dados_sem_avaliacao_alheia(dados, vendedor, permitidos=None):
    """data.js da loja para quem não é gerente (escopo equipe, login sem vendedor ou carteira): as conversas seguem, mas
    a avaliação e o jogo saem só com a própria entrada e o time em percentual, e cada conversa só com o próprio
    checklist e o próprio crédito de venda (conversa_da_carteira). Da inteligência comercial (spec 019), só a foto das
    8h e as voltas do próprio vendedor; `permitidos` (ids da carteira) corta o que não é mais dele."""
    dados = dict(dados)
    dados["conversas"] = [conversa_da_carteira(c, vendedor) for c in dados.get("conversas") or []]
    if "avaliacao" in dados:
        dados["avaliacao"] = avaliacao_da_carteira(dados["avaliacao"], vendedor)
    if "gamificacao" in dados:
        dados["gamificacao"] = gamificacao.bloco_da_carteira(dados["gamificacao"], vendedor)
    if "inteligencia" in dados:
        dados["inteligencia"] = inteligencia.bloco_da_carteira(dados["inteligencia"], vendedor, permitidos)
    return dados


# data.js da equipe já filtrado por vendedor (escopo equipe sem ser gerente): poucas entradas, refeitas quando o arquivo muda
_cache_data_js_filtrado = {}


def data_js_filtrado(dados, assinatura, vendedor):
    chave = (assinatura, vendedor)
    with _lock_arquivos:
        if assinatura is not None and chave in _cache_data_js_filtrado:
            return _cache_data_js_filtrado[chave]
    corpo = corpo_data_js(dados_sem_avaliacao_alheia(dados, vendedor))
    gz = gzip.compress(corpo, compresslevel=6)
    if assinatura is not None:
        with _lock_arquivos:
            for velha in [k for k in _cache_data_js_filtrado if k[0] != assinatura]:
                _cache_data_js_filtrado.pop(velha, None)
            if len(_cache_data_js_filtrado) < 20:
                _cache_data_js_filtrado[chave] = (corpo, gz)
    return corpo, gz


def dados_painel():
    """O dashboard/data.js já interpretado, relido só quando o atualizar.py troca o arquivo. Antes era lido
    e interpretado a cada pedido de quem só vê a própria carteira (~12 MB por consulta).
    Devolve uma cópia rasa: quem filtra troca chaves do dicionário sem mexer no que está guardado."""
    caminho = os.path.join(DASHBOARD_DIR, "data.js")
    try:
        st = os.stat(caminho)
    except OSError:
        return {"conversas": []}
    assinatura = (caminho, st.st_mtime_ns, st.st_size)
    with _lock_arquivos:
        if _cache_painel["assinatura"] != assinatura:
            try:
                with open(caminho, encoding="utf-8") as f:
                    txt = f.read()
                dados = json.loads(txt[txt.index("{"):txt.rstrip().rstrip(";").rindex("}") + 1])
            except (OSError, ValueError):
                return {"conversas": []}
            _cache_painel.update(assinatura=assinatura, dados=dados)
        return dict(_cache_painel["dados"])


def meta_da_carteira(meta, conversas):
    """Contagens do topo do data.js refeitas só com as conversas da carteira. Com as da loja, o rodapé do vendedor
    dizia "174 de 58 conversas classificadas" e mostrava o tamanho da loja (bateria de usabilidade, 2026-11-03)."""
    return dict(meta, total_conversas=len(conversas),
                classificadas_por_ia=sum(c.get('fonte') == 'ia' for c in conversas),
                analises_desatualizadas=sum((c.get('validade_ia') or {}).get('estado') == 'desatualizada'
                                            for c in conversas))


def conversa(chat_id):
    """Mensagens de uma conversa, lidas do dashboard/mensagens.js (relido quando o atualizar.py troca o arquivo)."""
    caminho = os.path.join(DASHBOARD_DIR, "mensagens.js")
    try:
        mtime = os.path.getmtime(caminho)
    except OSError:
        return []
    with _lock_arquivos:
        if _cache_mensagens["mtime"] != mtime:
            with open(caminho, "r", encoding="utf-8") as f:
                texto = f.read()
            inicio = texto.index("{", texto.index("window.MENSAGENS"))
            _cache_mensagens.update(mtime=mtime, dados=json.loads(texto[inicio:texto.rstrip().rstrip(";").rindex("}") + 1]))
        return _cache_mensagens["dados"].get(chat_id, [])


# Código do painel (página, estilo, scripts, fonte) não tem dado pessoal: o navegador pode guardar a cópia, desde
# que confira com o servidor a cada uso e só baixe de novo quando o arquivo mudar. Os dados dos clientes
# (data.js, mensagens.js) e todas as respostas da API continuam sem cache nenhum.
EXTENSOES_DE_CODIGO = (".html", ".css", ".js", ".woff2")
ARQUIVOS_DE_DADOS = ("data.js", "mensagens.js")
# O que um login de carteira pode baixar da pasta do painel: lista fechada, para não sair uma cópia temporária
# (data.js.tmp), um fluxo do NTFS (data.js::$DATA) ou um rascunho esquecido na pasta. Arquivo novo do painel
# entra aqui (o teste confere com o que está no git). data.js sai filtrado; mensagens.js, nunca.
ARQUIVOS_DO_PAINEL = frozenset({
    "index.html", "style.css", "tema.js", "interface.js", "app.js", "estoque.js", "historico.js", "operacao.js",
    "login.html", "login.js", "primeiro-acesso.html", "primeiro-acesso.js", "vendor/chart.umd.min.js",
    "apple.css", "apple-shell.js", "cadencia_retomada.js",   # visual Apple e cartão "Quando retomar" (só agregados), 2026-10-22
    "saude.js",   # tela de Saúde (spec 016): o código vai a todos; os dados (/api/saude/geral) só ao gerente
    "apple-touch-icon.png", "favicon.png",   # ícone da tela inicial e da aba, sem dado nenhum (2026-11-04)
    "gamificacao.js",   # vista Desafio e mini-cartão do jogo: os números vêm do data.js já filtrado (2026-11-08)
    "gestos.js",   # gestos de toque do celular (spec 019, frente D): só código, sem dado nenhum
    "gerente.js",   # gestão do gerente, fila Sem dono e inteligência (spec 019): os dados vêm das rotas e do data.js filtrado
    # telas que saíram do app.js (spec 019, frente H): só código, como o app.js
    "visao.js", "fila.js", "atendimento.js", "motos.js", "funil.js", "leads.js", "ferramentas.js", "atender.js",
    "celular.js",
})
# Sem login: a página de criar a própria senha, a de entrar e o ícone (o Safari busca o ícone ao pôr o atalho)
ARQUIVOS_PUBLICOS = ("/primeiro-acesso.html", "/primeiro-acesso.js", "/login.html", "/login.js", "/style.css",
                     "/apple.css", "/tema.js", "/apple-touch-icon.png", "/favicon.png")
# --sem-senha: só pelo endereço local. Outro nome apontado para 127.0.0.1 (DNS rebinding) deixaria a página
# de qualquer site ler e gravar os dados como gerente
RE_HOST_LOCAL = re.compile(r'(?i)(localhost|127\.0\.0\.1|\[::1\])(:\d{1,5})?')
# Mascarado no servidor.log. "password" e "pass": com o login.js sem carregar, o formulário ia por GET com a senha
# no endereço (2026-10-23); hoje ele vai por POST, e isto fica de garantia
RE_SEGREDO_NA_URL = re.compile(r'(?i)\b(token|senha|password|pass)=[^&\s"]+')


def etag_codigo(caminho):
    """Marca de versão de um arquivo de código do painel; None para dados, pastas vazias e o que estiver fora dele."""
    real = os.path.realpath(caminho)
    if os.path.isdir(real):
        real = os.path.join(real, "index.html")
    painel = os.path.realpath(DASHBOARD_DIR)
    try:
        dentro = os.path.normcase(os.path.commonpath([real, painel])) == os.path.normcase(painel)
    except ValueError:      # discos diferentes
        dentro = False
    if not dentro or not real.endswith(EXTENSOES_DE_CODIGO) or os.path.basename(real) in ARQUIVOS_DE_DADOS:
        return None
    try:
        st = os.stat(real)
    except OSError:
        return None
    return f'W/"{st.st_mtime_ns:x}-{st.st_size:x}"'


def arquivo_do_painel(caminho):
    """Nome do arquivo pedido relativo à pasta do painel, com '/' ('index.html' para a raiz); None se estiver fora."""
    real = os.path.realpath(caminho)
    painel = os.path.realpath(DASHBOARD_DIR)
    if os.path.normcase(real) == os.path.normcase(painel):
        return "index.html"
    try:
        relativo = os.path.relpath(real, painel)
    except ValueError:      # discos diferentes
        return None
    if relativo == os.pardir or relativo.startswith(os.pardir + os.sep):
        return None
    return os.path.normcase(relativo).replace(os.sep, "/")


def caminho_suspeito(caminho):
    """':' (fluxo do NTFS, como data.js::$DATA) ou cópia temporária (.tmp): ninguém recebe."""
    nome = unquote(caminho).rstrip(". ").lower()
    return ":" in nome or nome.endswith(".tmp")


_cache_gzip = {}   # caminho real → (mtime, bytes comprimidos); o atualizar.py troca o arquivo e o mtime muda
CACHE_GZIP_MAX = 64   # o painel tem ~20 arquivos; acima disso sai o mais antigo


def comprimido(caminho):
    # Chave pelo caminho real e sem diferença de maiúsculas: no NTFS, "App.JS" e "app.js" são o mesmo arquivo e
    # antes cada grafia guardava uma cópia nova, sem limite (auditoria run-2, 2026-10-23)
    chave = os.path.normcase(os.path.realpath(caminho))
    mtime = os.path.getmtime(caminho)
    with _lock:
        em_cache = _cache_gzip.get(chave)
        if em_cache and em_cache[0] == mtime:
            return em_cache[1]
    with open(caminho, "rb") as f:
        corpo = gzip.compress(f.read(), compresslevel=6)
    with _lock:
        _cache_gzip.pop(chave, None)
        while len(_cache_gzip) >= CACHE_GZIP_MAX:
            _cache_gzip.pop(next(iter(_cache_gzip)))
        _cache_gzip[chave] = (mtime, corpo)
    return corpo


_estoque = {"ate": 0.0, "dados": None, "bom": None}   # última resposta e última feita com o Dossiê legível
_lock_estoque = threading.Lock()   # trava própria: ler o banco do Dossiê não pode segurar login nem gravações


VISITAS_SEGUNDOS = 15 * 60   # procura no site (visitas, WhatsApp, simulações): relida a cada 15 minutos
_visitas = {"ate": 0.0, "dados": None}
_lock_visitas = threading.Lock()


def visitas_ao_vivo():
    """Procura de cada anúncio no site (mrmotos.com.br/api/metricas), guardada em dados/visitas_site.json.
    Só contagens por anúncio. Sem a senha MRMOTOS_METRICAS_TOKEN ou sem internet: a última leitura guardada."""
    with _lock_visitas:
        if _visitas["dados"] is not None and time.monotonic() < _visitas["ate"]:
            return _visitas["dados"]
        dados, erro = visitas_site.atualizar(DADOS_DIR)
        resposta = dict(dados or {"lido_em": None, "motos": {}}, erro=erro)
        _visitas.update(ate=time.monotonic() + VISITAS_SEGUNDOS, dados=resposta)
        return resposta


# ── Instagram de cada moto, lido do ig-intel (specs/008): números do card, posts e capas da ficha da moto ──
# Só números e links públicos dos posts, ligados pelo código da moto: nenhum dado de cliente, placa ou rm_id.
# Token de leitura em MRMOTOS_IGINTEL_TOKEN_PAINEL (setx do dono). Sem ele ou com o ig-intel fora: a última leitura.
INSTAGRAM_SEGUNDOS = 10 * 60
_instagram = {"ate": 0.0, "dados": None}
_lock_instagram = threading.Lock()
POSTS_INSTAGRAM_SEGUNDOS, POSTS_INSTAGRAM_ERRO_SEGUNDOS = 10 * 60, 60   # a leitura que falhou tenta de novo em 1 minuto
CAPAS_INSTAGRAM_MAX, CAPAS_INSTAGRAM_SEGUNDOS = 300, 60 * 60
_posts_instagram, _capas_instagram = {}, {}
_lock_posts_instagram = threading.Lock()
RE_POSTS_INSTAGRAM = re.compile(r"^/api/instagram-estoque/(MR\d{5})/posts$")
RE_CAPA_INSTAGRAM = re.compile(r"^/api/instagram-estoque/capa/([1-9]\d{0,11})$")


def instagram_ao_vivo():
    """Instagram de cada moto do estoque, guardado em dados/instagram_estoque.json e relido a cada 10 minutos."""
    with _lock_instagram:
        if _instagram["dados"] is not None and time.monotonic() < _instagram["ate"]:
            return _instagram["dados"]
        dados, erro = instagram_estoque.atualizar(DADOS_DIR)
        resposta = dict(dados or {"lido_em": None, "motos": {}, "por_anuncio": {}}, erro=erro)
        _instagram.update(ate=time.monotonic() + INSTAGRAM_SEGUNDOS, dados=resposta)
        return resposta


def posts_instagram_ao_vivo(codigo):
    """Todos os posts de uma moto, lidos só quando alguém abre a ficha dela (nada vai para o disco)."""
    with _lock_posts_instagram:
        guardado = _posts_instagram.get(codigo)
        if guardado and time.monotonic() < guardado[0]:
            return guardado[1]
    dados, erro = instagram_estoque.posts_da_moto(codigo)
    resposta = dict(dados or {"codigo": codigo, "posts": []}, erro=erro)
    with _lock_posts_instagram:
        if len(_posts_instagram) > 500:
            _posts_instagram.clear()
        _posts_instagram[codigo] = (time.monotonic() + (POSTS_INSTAGRAM_ERRO_SEGUNDOS if erro else POSTS_INSTAGRAM_SEGUNDOS), resposta)
    return resposta


def capa_instagram_ao_vivo(post_id):
    """A capa de um post pelo ig-intel, guardada 1 hora na memória (no máximo CAPAS_INSTAGRAM_MAX capas)."""
    with _lock_posts_instagram:
        guardada = _capas_instagram.get(post_id)
        if guardada and time.monotonic() < guardada[0]:
            return guardada[1]
    chave = instagram_estoque.token()
    capa = instagram_estoque.buscar_capa(chave, post_id) if chave else None
    if capa:
        with _lock_posts_instagram:
            if len(_capas_instagram) >= CAPAS_INSTAGRAM_MAX:
                _capas_instagram.pop(next(iter(_capas_instagram)))   # sai a mais antiga
            _capas_instagram[post_id] = (time.monotonic() + CAPAS_INSTAGRAM_SEGUNDOS, capa)
    return capa


def estoque_ao_vivo():
    """O estoque de agora: banco do Dossiê (somente leitura) + leitura do site e histórico daqui.

    Uma leitura vale ESTOQUE_SEGUNDOS para todo mundo. Sem o Dossiê nesta máquina, responde só com o
    site ("ausente"); se o banco não pôde ser lido, repete a última leitura boa marcada como "erro"."""
    with _lock_estoque:
        if _estoque["dados"] is not None and time.monotonic() < _estoque["ate"]:
            return _estoque["dados"]
        if estoque_central.fonte_historico() == "dossie":
            # Histórico (dias no site, preços, saídas) pela rota do Dossiê, recopiado no máximo a cada 15 min;
            # se ela falhar, vale a última cópia, com o aviso da hora da falha (estoque_central.ler_historico)
            try:
                estoque_central.garantir_historico_dossie(DADOS_DIR)
            except OSError:
                pass
        try:
            central, erro = estoque_central.retrato(), False
        except (sqlite3.Error, OSError):
            central, erro = None, True
        saude_geral.marcar("estoque_dossie", ok=central is not None)
        if erro and _estoque["bom"]:
            dados = dict(_estoque["bom"], fontes=dict(_estoque["bom"]["fontes"], dossie="erro"))
        else:
            dados = estoque_central.montar(DADOS_DIR, central) or {
                "lido_em": None, "itens": [], "saidas": [], "faltam_no_site": [], "retirar_do_site": [], "vendas_rm": [], "devolucoes_rm": [],
                "cobertura_dossie": None, "gerado_em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
                "fontes": {"dossie": "ausente", "site_listado_em": None, "alertas_ate": None, "ultima_rodada_em": None, "site_painel_em": None}}
            # O Dossiê não guarda o vendedor: vem do e-mail da mesma venda (dados/vendas_rm.json), só o nome
            emails = vendas_rm.ler_arquivo(os.path.join(DADOS_DIR, "vendas_rm.json")) or {}
            dados["vendas_rm"] = vendas_rm.vendedor_das_vendas(dados.get("vendas_rm"), emails.get("vendas"))
            if erro:
                dados["fontes"]["dossie"] = "erro"
            elif central:
                _estoque["bom"] = dados
        _estoque.update(ate=time.monotonic() + ESTOQUE_SEGUNDOS, dados=dados)
        return dados


def saude_ao_vivo():
    """Tela de Saúde (spec 016): as fontes do Painel, o resumo do backup e a rota /api/saude do Dossiê, do IG Intel
    e o estoque público do site, 3 s cada. Uma consulta vale saude_geral.GERAL_SEGUNDOS para todos."""
    def montar():
        meta = dados_painel().get("meta") or {}
        locais = [saude_geral.fontes_painel(DADOS_DIR, meta, vigiar._atualizar.chatguru_csv_ligado(), vigiar.sellflux_ligado(),
                                            armazem.modo() != "json", armazem.modo_rodada() != "json"),
                  saude_geral.fontes_backup(DADOS_DIR)]
        consultas = {"dossie": lambda: saude_geral.consultar_dossie(estoque_central.url_dossie()),
                     "ig-intel": lambda: saude_geral.consultar_ig(instagram_estoque.API, instagram_estoque.token()),
                     "site": saude_geral.consultar_site}
        return saude_geral.geral(consultas, locais)
    return saude_geral.geral_guardado(montar)


def chave_telefones():
    """A chave da impressão do telefone (dados/chave_telefones.bin), só lida: sem ela, as rotas saem sem impressão."""
    try:
        with open(vendas_rm.CHAVE_PATH, "rb") as f:
            dados = f.read()
    except OSError:
        return None
    return dados if len(dados) >= 32 else None


def vendas_rm_locais():
    """As vendas do RevendaMais que o Painel já guardou (cópia da rota /api/vendas-rm do Dossiê)."""
    return (vendas_rm.ler_arquivo(os.path.join(DADOS_DIR, "vendas_rm.json")) or {}).get("vendas") or []


_ips_locais = {"ate": 0.0, "ips": set()}


def ips_deste_computador():
    """Endereços desta máquina (rede da loja, Tailscale...), para saber se quem pede está sentado nela."""
    if time.monotonic() >= _ips_locais["ate"]:
        ips = {"127.0.0.1", "::1"}
        try:
            ips.update(i[4][0] for i in socket.getaddrinfo(socket.gethostname(), None))
        except OSError:
            pass
        _ips_locais.update(ate=time.monotonic() + 300, ips=ips)
    return _ips_locais["ips"]


COOKIE_MAX_BYTES = 4096   # o painel só usa mrmotos_sessao (~45 caracteres); bem mais que isso não é do painel


def token_da_sessao(cabecalho):
    """Valor de mrmotos_sessao no cabeçalho Cookie, lido com um split simples (custo linear) e só até
    COOKIE_MAX_BYTES. O SimpleCookie da biblioteca padrão ficava lento com cabeçalhos grandes montados de
    propósito, antes do login (auditoria run-2, 2026-10-23). Cabeçalho maior que o limite: sem sessão."""
    if not cabecalho or len(cabecalho) > COOKIE_MAX_BYTES:
        return None
    for parte in cabecalho.split(";"):
        nome, sep, valor = parte.strip().partition("=")
        if sep and nome == "mrmotos_sessao":
            valor = valor.strip().strip('"')
            return valor or None
    return None


def ip_bloqueado(ip):
    agora = time.time()
    with _lock:
        _falhas[ip] = [t for t in _falhas.get(ip, []) if agora - t < JANELA_FALHAS]
        return len(_falhas[ip]) >= MAX_FALHAS


def registrar_falha(ip):
    with _lock:
        _falhas.setdefault(ip, []).append(time.time())


_tentativas = {}   # ip → tentativas de senha em andamento (já contam no limite)


def reservar_tentativa(ip):
    """Reserva a vez de conferir uma senha. Conta as falhas da janela mais as conferências em andamento, então
    pedidos simultâneos não passam do MAX_FALHAS enquanto o PBKDF2 roda (auditoria run-2, 2026-10-23)."""
    agora = time.time()
    with _lock:
        _falhas[ip] = [t for t in _falhas.get(ip, []) if agora - t < JANELA_FALHAS]
        if len(_falhas[ip]) + _tentativas.get(ip, 0) >= MAX_FALHAS:
            return False
        _tentativas[ip] = _tentativas.get(ip, 0) + 1
        return True


def encerrar_tentativa(ip, falhou):
    """Devolve a reserva; se a senha estava errada, ela vira falha registrada."""
    with _lock:
        restantes = _tentativas.get(ip, 0) - 1
        if restantes > 0:
            _tentativas[ip] = restantes
        else:
            _tentativas.pop(ip, None)
        if falhou:
            _falhas.setdefault(ip, []).append(time.time())


# ──────────────────────────────────────────────
# HTTP
# ──────────────────────────────────────────────

# Content-Security-Policy: só scripts do próprio painel (nada embutido no HTML, nada de terceiros);
# estilos e fontes do Google Fonts; fotos do estoque vêm do site da loja (https)
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src 'self' https://fonts.gstatic.com; img-src 'self' data: https:; connect-src 'self'; "
       "object-src 'none'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
# Recursos do navegador que o painel não usa ficam desligados para a página e para o que ela embutir (P-10).
# Só nomes que o Chromium conhece: nome desconhecido vira erro no console
PERMISSIONS_POLICY = "camera=(), microphone=(), geolocation=(), payment=(), usb=(), display-capture=()"
LENTO_SEGUNDOS = 2.0   # resposta que demora isso ou mais vai para o log com o tempo (log_request)
# Consultas que cada aba aberta faz a cada minuto: com resposta normal, não vão para o log
CONSULTAS_ROTINA = ("/api/status", "/api/retomadas", "/api/vendas", "/api/eu", "/api/metas", "/api/vendedores", "/api/estoque",
                    "/api/visitas-site", "/api/instagram-estoque", "/api/saude/geral",
                    "/api/sem-dono", "/api/horario-loja", "/api/atualizar-agora")   # spec 019: a tela consulta de tempo em tempo
# A ficha da moto pede os posts e uma capa por post: também não vão para o log quando dão certo
CONSULTAS_ROTINA_PREFIXOS = ("/api/instagram-estoque/",)
# Rotas de gravação da spec 019 (autonomia do gerente, auditoria): caminho → método do PainelHandler. Todas exigem
# login, corpo JSON (CSRF) de até 10 kB e passam pela mesma trava e auditoria das outras gravações
ROTAS_POST_019 = {
    "/api/registro/exportou": "_post_exportou",
    "/api/usuarios/acesso": "_post_acesso",
    "/api/folgas": "_post_folgas",
    "/api/mensagem-copiada": "_post_mensagem_copiada",
    "/api/horario-loja": "_post_horario",
    "/api/sem-dono/assumir": "_post_assumir",
    "/api/redistribuir": "_post_redistribuir",
    "/api/atualizar-agora": "_post_atualizar",
}
ROTAS_GET_019 = {
    "/api/usuarios": "_get_usuarios",
    "/api/folgas": "_get_folgas",
    "/api/horario-loja": "_get_horario",
    "/api/sem-dono": "_get_sem_dono",
    "/api/redistribuir": "_get_redistribuir",
    "/api/atualizar-agora": "_get_atualizar",
}
FOLGA_DIAS_ANTES, FOLGA_DIAS_DEPOIS, FOLGAS_MAX = 60, 366, 400   # janela das folgas e teto por pessoa
# "copiou a mensagem sugerida": de onde veio a mensagem (sem o texto) e em que tela foi copiada
ORIGENS_MENSAGEM = ("ia", "pos_venda", "chegou", "dossie", "baixa_preco", "recontato", "sem_anuncio", "objecao",
                    "modelo", "outra")
TELAS_MENSAGEM = ("fila", "atender", "ficha", "retomadas", "hoje", "estoque")
RE_MODELO_MENSAGEM = re.compile(r"^[A-Za-z0-9_.-]{1,40}$")
COPIA_REPETIDA_SEGUNDOS = 120
_copias = {}


class ServidorPainel(http.server.ThreadingHTTPServer):
    """Uma thread por conexão, com teto: além do limite, a conexão nova é fechada na hora. Junto com o prazo
    do PainelHandler para o pedido chegar, impede que alguém abra conexões sem mandar nada e prenda todas
    as threads (slowloris), derrubando o painel, a vigia e o Dossiê que rodam no mesmo processo."""
    MAX_CONEXOES = 200
    # Fila de conexões esperando o accept. O padrão do Python é 5: o proxy do Tailscale pede os ~15 arquivos da página
    # de uma vez, o Windows recusava o excesso e o proxy devolvia 502; com um script faltando, o painel ficava parado
    # em "Carregando os dados" (2026-10-23: 2 de 15 pedidos simultâneos com 502, 31 de 60)
    request_queue_size = 128
    # Conexões abertas ao mesmo tempo por endereço (auditoria run-2, 2026-10-23): um aparelho sozinho não ocupa
    # todas as vagas. Um navegador abre ~6 por site. O loopback fica fora: pelo tailscale serve, toda a equipe
    # chega como 127.0.0.1.
    MAX_POR_ENDERECO = 30
    LOOPBACK = ("127.0.0.1", "::1")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._vagas = threading.BoundedSemaphore(self.MAX_CONEXOES)
        self._por_endereco = {}
        self._trava_enderecos = threading.Lock()

    def reservar_endereco(self, ip):
        if ip in self.LOOPBACK:
            return True
        with self._trava_enderecos:
            abertas = self._por_endereco.get(ip, 0)
            if abertas >= self.MAX_POR_ENDERECO:
                return False
            self._por_endereco[ip] = abertas + 1
            return True

    def liberar_endereco(self, ip):
        if ip in self.LOOPBACK:
            return
        with self._trava_enderecos:
            abertas = self._por_endereco.get(ip, 0) - 1
            if abertas > 0:
                self._por_endereco[ip] = abertas
            else:
                self._por_endereco.pop(ip, None)

    def process_request(self, request, client_address):
        ip = client_address[0]
        if not self.reservar_endereco(ip):
            return self.shutdown_request(request)
        if not self._vagas.acquire(blocking=False):
            self.liberar_endereco(ip)
            return self.shutdown_request(request)
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._vagas.release()
            self.liberar_endereco(ip)
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._vagas.release()
            self.liberar_endereco(client_address[0])


class PainelHandler(http.server.SimpleHTTPRequestHandler):
    sem_senha = False
    # Prazo para cada pedido chegar (linha e cabeçalhos), também entre pedidos na mesma conexão. Folgado de
    # propósito: conexão parada quem fecha primeiro é o navegador ou o Tailscale (90 s), sem cortar um POST no meio
    timeout = 120

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=DASHBOARD_DIR, **kwargs)

    def handle_one_request(self):
        self.connection.settimeout(self.timeout)
        super().handle_one_request()

    def version_string(self):
        """Cabeçalho Server sem o nome e a versão do Python ("SimpleHTTP/0.6 Python/3.x" ajudava quem procura falha
        conhecida de uma versão, spec 019 F)."""
        return "Painel"

    def parse_request(self):
        self._inicio = time.monotonic()   # a partir daqui o pedido chegou: o que vier é demora do servidor
        if not super().parse_request():
            return False
        # O prazo vale para o pedido chegar; a resposta (data.js comprimido tem ~2 MB) pode demorar num celular lento
        self.connection.settimeout(None)
        if self.sem_senha and not RE_HOST_LOCAL.fullmatch((self.headers.get("Host") or "").strip()):
            self.send_error(403, "Sem senha, o painel só atende pelo endereço local (localhost).")
            return False
        return True

    def log_request(self, code="-", size="-"):
        # Pedido que levou LENTO_SEGUNDOS ou mais até a resposta sair vai para o log com o tempo, mesmo sendo de
        # rotina: o dono relatou o painel demorando "às vezes" ao atualizar (2026-10-22) e o log não mostrava onde
        demora = time.monotonic() - getattr(self, "_inicio", time.monotonic())
        if demora >= LENTO_SEGUNDOS:
            return self.log_message('"%s" %s %s (lento: %.1f s)', self.requestline, str(code), str(size), demora)
        # Pedido malformado chega aqui sem command nem path: só olha a rota de um GET
        rota = getattr(self, "path", "").split("?")[0] if self.command == "GET" else ""
        if rota and (rota in CONSULTAS_ROTINA or rota.startswith(CONSULTAS_ROTINA_PREFIXOS)) and str(code).startswith(("2", "3")):
            return
        super().log_request(code, size)

    def log_message(self, fmt, *args):
        # O link de convite leva o token na URL: quem lesse o servidor.log poderia usar um convite ainda válido
        linha = RE_SEGREDO_NA_URL.sub(r'\1=***', fmt % args)
        sys.stderr.write(f"[{datetime.now():%d/%m %H:%M:%S}] {self.origem()} {getattr(self, 'usuario', '-')} {linha}\n")

    def origem(self):
        """Quem está acessando, para contar senhas erradas. Pelo Tailscale (tailscale serve), todo acesso
        chega do próprio computador (127.0.0.1); aí vale o aparelho (X-Forwarded-For) ou a conta
        (Tailscale-User-Login) que o Tailscale repassa, para uma pessoa errando a senha não bloquear o
        time todo. Esses cabeçalhos só valem em conexões locais: de fora, ninguém consegue forjá-los."""
        ip = self.client_address[0]
        # Pedido malformado ou que estourou o prazo é registrado antes de existir self.headers
        if ip in ("127.0.0.1", "::1") and getattr(self, "headers", None) is not None:
            # O último endereço é o que o próprio Tailscale acrescentou; os anteriores vêm do cliente
            aparelho = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
            conta = (self.headers.get("Tailscale-User-Login") or "").strip()
            if aparelho or conta:
                return f"tailscale:{aparelho or conta}"
        return ip

    def cookie_da_sessao(self, token, segundos=COOKIE_SEGUNDOS):
        # Tailscale termina TLS na máquina local. Não confia no cabeçalho de um cliente externo.
        seguro = self.client_address[0] in ('127.0.0.1', '::1') and self.headers.get('X-Forwarded-Proto') == 'https'
        return f'mrmotos_sessao={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={segundos}' + ('; Secure' if seguro else '')

    def end_headers(self):
        renovar, self._renovar_cookie = getattr(self, "_renovar_cookie", None), None
        if renovar:
            self.send_header('Set-Cookie', self.cookie_da_sessao(renovar))
        etag, self._etag = getattr(self, "_etag", None), None
        if etag:                                               # código do painel: guarda, mas confere a cada uso
            self.send_header("Cache-Control", "no-cache, private")
            self.send_header("ETag", etag)
            self.send_header("Vary", "Accept-Encoding")
        else:
            self.send_header("Cache-Control", "no-store")      # dados pessoais: nada em cache
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        # Outro site não consegue embutir o painel (clique enganado) nem carregar data.js como script
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Permissions-Policy", PERMISSIONS_POLICY)
        if self._atras_de_https():
            self.send_header("Strict-Transport-Security", "max-age=31536000")
        # O PDF aberto direto numa aba é mostrado pelo leitor do navegador, que a política das páginas do painel
        # (object-src 'none') pode barrar; um PDF não é página: segue sem ela, com os demais cabeçalhos
        if not getattr(self, "_pdf_em_aba", False):
            self.send_header("Content-Security-Policy", CSP)
        self._pdf_em_aba = False
        super().end_headers()

    def _atras_de_https(self):
        """O pedido chegou por https (túnel da Cloudflare ou tailscale serve, que conectam por localhost e avisam
        com X-Forwarded-Proto). De fora do computador o cabeçalho não vale: qualquer um o escreveria."""
        cabecalhos = getattr(self, "headers", None)
        return (self.client_address[0] in ("127.0.0.1", "::1") and cabecalhos is not None
                and cabecalhos.get("X-Forwarded-Proto") == "https")

    def _checar_acesso(self):
        if self.sem_senha:
            self.usuario = "local"
            return True
        if acesso_cloudflare.host_publico(self.headers.get("Host")):
            # O cloudflared entrega pelo localhost. Host veredus vindo de outra máquina é alguém da rede batendo
            # direto na 8080 com um login assinado copiado (auditoria P-07, 2026-11-01): recusado
            if not acesso_cloudflare.conexao_do_tunel(self.client_address[0]):
                self.usuario = None
                self.send_error(403, "Entre pelo login da MR Motos em veredus.com.br.")
                return False
            entrou = self._acesso_veredus()
            if entrou is not None:          # True: entrou pelo e-mail; False: recusado (resposta já enviada)
                return entrou               # None: e-mail sem usuário ligado, segue para a senha do painel
        ip = self.origem()
        if ip_bloqueado(ip):
            self.send_error(429, "Muitas tentativas. Aguarde alguns minutos.")
            return False
        usuarios = usuarios_atuais()
        token = token_da_sessao(self.headers.get('Cookie'))
        self._renovar_cookie = None
        with _lock:
            sessao = _cookies.get(token or '')
            agora = time.time()
            # login desligado pelo gerente (spec 019) cai na hora, mesmo com a sessão aberta
            self.usuario = sessao[0] if (sessao and sessao[1] > agora and usuarios.get(sessao[0], {}).get('hash') == sessao[2]
                                         and not desligado(usuarios.get(sessao[0]))) else None
            if self.usuario and sessao[1] - agora < COOKIE_SEGUNDOS - RENOVAR_COOKIE_APOS:
                _cookies[token] = (sessao[0], agora + COOKIE_SEGUNDOS, sessao[2])
                self._renovar_cookie = token   # end_headers manda o cookie com o prazo novo
        # Navegadores usam só cookie: credenciais Basic guardadas pela versão antiga
        # não podem reabrir a sessão automaticamente depois de clicar em Sair.
        if not self.usuario and not self.headers.get('Sec-Fetch-Mode') and self.headers.get("Authorization"):
            if not reservar_tentativa(ip):
                self.send_error(429, "Muitas tentativas. Aguarde alguns minutos.")
                return False
            falhou = True
            try:
                self.usuario = autenticar(self.headers.get("Authorization"), usuarios)
                falhou = not self.usuario
            finally:
                encerrar_tentativa(ip, falhou)
            if falhou:
                time.sleep(1)
            elif desligado(usuarios.get(self.usuario)):
                self.usuario = None   # senha certa, mas o gerente desligou o login (spec 019)
        if self.usuario:
            return True
        self.send_response(401 if self.path.startswith('/api/') else 303)
        if not self.path.startswith('/api/'):
            self.send_header('Location', '/login.html')
        self.send_header("Content-Length", "0")
        self.end_headers()
        return False

    def _acesso_veredus(self):
        """Login único (specs/011): pelo veredus.com.br vale o login assinado da Cloudflare, sem a senha do painel."""
        self.usuario = None
        if acesso_cloudflare.pedido_de_outro_site(self.command, self.headers):
            self.send_error(403, "Pedido de outro site recusado.")
            return False
        try:
            email = acesso_cloudflare.conferir(self.headers.get("Cf-Access-Jwt-Assertion")).get("email")
        except acesso_cloudflare.LoginInvalido:
            self.send_error(403, "Entre pelo login da MR Motos em veredus.com.br.")
            return False
        usuario = acesso_cloudflare.usuario_do_email(email)
        u = usuarios_atuais().get(usuario, {}) if usuario else {}
        if usuario and desligado(u):
            self.send_error(403, "Seu acesso ao painel foi desligado pelo gerente.")
            return False
        if usuario and u.get("hash"):
            self.usuario = usuario
            return True
        return None

    def _json(self, codigo, dados):
        corpo = json.dumps(dados, ensure_ascii=False).encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(corpo)

    def _capa_instagram(self, post_id):
        """A capa do post na ficha da moto; sem capa (ig-intel fora, sem token), 404 e a ficha mostra o ícone."""
        imagem = capa_instagram_ao_vivo(post_id)
        if not imagem:
            return self._json(404, {"erro": "capa indisponível"})
        self.send_response(200)
        self.send_header("Content-Type", "image/jpeg")
        self.send_header("Content-Length", str(len(imagem)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(imagem)

    def list_directory(self, path):
        self.send_error(404)          # sem listagem de pastas
        return None

    def do_GET(self):
        caminho = self.path.split("?")[0]
        if caminho == "/api/primeiro-acesso":
            return self._get_primeiro_acesso()
        # A página de entrar e a de criar a própria senha são públicas: quem chega aqui ainda não tem login. Vão junto
        # os estilos e scripts que elas pedem (sem o apple.css, voltava 303 e a página aparecia sem o visual, 2026-11-04)
        # e o ícone da tela inicial (ARQUIVOS_PUBLICOS)
        if caminho in ARQUIVOS_PUBLICOS:
            return self._estatico()
        if not self._checar_acesso():
            return
        if self.path == "/api/eu":
            vendedor = usuarios_atuais().get(self.usuario, {}).get("vendedor")
            return self._json(200, {"usuario": self.usuario, "vendedor": vendedor, "gerente": self._eh_gerente(),
                                    "escopo": self._escopo()})
        if caminho in ROTAS_GET_019:
            return getattr(self, ROTAS_GET_019[caminho])()
        if caminho == '/api/ajustes':
            return self._json(200, self._filtrar_registros(carregar(AJUSTES_PATH, {})))
        if caminho == '/api/uso-tokens':
            if not self._eh_gerente():
                return self._json(403, {'erro': 'somente o gerente consulta o consumo'})
            return self._json(200, operacao_local.resumo_uso())
        if caminho == '/api/historico-ia':
            if not self._eh_gerente():
                return self._json(403, {'erro': 'Somente o gerente consulta o histórico da IA.'})
            params = parse_qs(urlparse(self.path).query, keep_blank_values=True)
            if any(len(v) != 1 for v in params.values()):
                return self._json(400, {'erro': 'Filtros repetidos.'})
            try:
                dados = historico_ia.consultar(BASE, {k: v[0] for k, v in params.items()})
            except json.JSONDecodeError:
                return self._json(503, {'erro': 'Um arquivo do histórico está incompleto. Aguarde a atualização e tente novamente.'})
            except ValueError:
                return self._json(400, {'erro': 'Confira a cotação, as datas, filtros e paginação.'})
            except OSError:
                return self._json(503, {'erro': 'Não foi possível ler o histórico local. Tente novamente.'})
            return self._json(200, dados)
        if self.path == "/api/retomadas":
            with _lock:
                dados = carregar(RETOMADAS_PATH, {})
            return self._json(200, self._filtrar_registros(dados))
        if self.path == "/api/vendas":
            with _lock:
                dados = carregar(VENDAS_PATH, {})
            return self._json(200, self._filtrar_registros(dados))
        if self.path == "/api/metas":
            with _lock:
                metas = carregar(METAS_PATH, {})
            if self._carteira():
                metas = metas_da_carteira(metas, usuarios_atuais().get(self.usuario, {}).get("vendedor"))
            return self._json(200, metas)
        if self.path == "/api/vendedores":
            with _lock:
                return self._json(200, carregar(VENDEDORES_INATIVOS_PATH, {}))
        if caminho == "/api/avaliacao/contestacoes":
            return self._get_contestacoes()
        if self.path.startswith("/api/conversa/"):
            chat_id = self.path[len("/api/conversa/"):]
            if not RE_ID.match(chat_id):
                return self._json(400, {"erro": "conversa inválida"})
            conhecida = any(c.get("id") == chat_id for c in self._dados_painel().get("conversas") or [])
            if not self._pode_lead(chat_id):
                auditar_leitura("conversa_negada", chat_id, self.usuario, conhecida, {})
                return self._json(403, {'erro': 'conversa fora da sua carteira'})
            mensagens = conversa(chat_id)
            auditar_leitura("conversa_aberta", chat_id, self.usuario, conhecida, {"mensagens": len(mensagens)})
            return self._json(200, {"mensagens": mensagens})
        if caminho == "/api/estoque":
            return self._json(200, dict(estoque_ao_vivo(), painel_dossie=self._painel_dossie()))
        if caminho == "/api/visitas-site":
            return self._json(200, visitas_ao_vivo())
        if caminho == "/api/instagram-estoque":
            return self._json(200, instagram_ao_vivo())
        rota = RE_POSTS_INSTAGRAM.match(caminho)
        if rota:
            return self._json(200, posts_instagram_ao_vivo(rota[1]))
        rota = RE_CAPA_INSTAGRAM.match(caminho)
        if rota:
            return self._capa_instagram(int(rota[1]))
        if caminho.startswith("/api/instagram-estoque"):
            return self._json(404, {"erro": "endereço do Instagram inválido"})
        if caminho.startswith("/api/dossie/"):
            return self._get_dossie(caminho)
        if caminho in ("/api/vendas/confirmadas", "/api/vendas/conferencia"):
            return self._get_venda_unica(caminho)
        if caminho == "/api/saude/geral":
            if not self._eh_gerente():
                return self._json(403, {"erro": "Somente o gerente consulta a saúde dos sistemas."})
            return self._json(200, saude_ao_vivo())
        if self.path == "/api/status":
            # ultima_execucao: etapas e avisos da última rodada (também quando o atualizar.py foi rodado à mão)
            return self._json(200, dict(vigiar.ler_status(), ultima_execucao=vigiar.ler_json(vigiar.ETAPAS_PATH), monitoramento=vigiar.monitoramento(),
                                        dossie=dossie_motor.estado()))
        if caminho_suspeito(caminho):
            return self.send_error(404)
        nome = arquivo_do_painel(self.translate_path(self.path))
        # Etapa 7c (spec 016): os dados dos clientes saem só por rota, pelo papel. mensagens.js tem as conversas de
        # todos os clientes e não sai para ninguém (a ficha pede a conversa aberta em /api/conversa/ID).
        if nome == 'mensagens.js':
            return self._json(403, {'erro': 'use a ficha da conversa'})
        if nome == 'data.js':
            return self._enviar_data_js()
        if self._carteira() and nome not in ARQUIVOS_DO_PAINEL:
            return self.send_error(404)
        return self._estatico()

    def _enviar_data_js(self):
        """data.js montado pelo servidor, nunca o arquivo direto do disco: gerente e equipe recebem a base da loja,
        a carteira só as conversas dela, sem os modelos de retomada da loja (etapa 7c da spec 016)."""
        antes = _cache_painel["assinatura"]
        dados = self._dados_painel()
        # Só guarda a montagem quando os dados lidos são os da versão marcada: o arquivo pode ter mudado no meio
        assinatura = antes if antes == _cache_painel["assinatura"] else None
        # Horário da loja (spec 019): vai para todo papel; a montagem guardada vale só para o mesmo horário
        dados['horario_loja'] = self._horario_hoje()
        if assinatura is not None:
            assinatura = (assinatura, json.dumps(dados['horario_loja'], sort_keys=True))
        permitidos = self._ids_carteira(dados)
        vendedor = usuarios_atuais().get(self.usuario, {}).get('vendedor')
        if self._so_time():
            # Login sem vendedor e sem ser gerente (spec 019): nenhuma conversa, só os números do time e o estoque
            resumo = resumo_da_loja(dados.get('conversas'))
            dados['conversas'], dados['templates_retomada'] = [], []
            dados = dados_sem_avaliacao_alheia(dados, None)
            dados.update(acesso={'escopo': 'time', 'conversas': False}, resumo_loja=resumo)
            corpo, gz = corpo_data_js(dados), None
        elif permitidos is None and (self._eh_gerente() or not ('avaliacao' in dados or 'gamificacao' in dados
                                                               or 'inteligencia' in dados)):
            corpo, gz = data_js_da_equipe(dados, assinatura)
        elif permitidos is None:
            # Vê a loja sem ser gerente: as conversas da loja, mas a avaliação, o jogo e a inteligência só com a própria parte
            corpo, gz = data_js_filtrado(dados, assinatura, vendedor)
        else:
            dados['conversas'] = [conversa_da_carteira(c, vendedor) for c in dados.get('conversas', []) if c['id'] in permitidos]
            dados['templates_retomada'] = []
            dados['meta'] = meta_da_carteira(dados.get('meta', {}), dados['conversas'])
            dados = dados_sem_avaliacao_alheia(dados, vendedor, permitidos)   # avaliação, jogo e inteligência: só a própria parte
            corpo, gz = corpo_data_js(dados), None
        comprimir = "gzip" in self.headers.get("Accept-Encoding", "")
        if comprimir:
            corpo = gz if gz is not None else gzip.compress(corpo, compresslevel=6)
        self.send_response(200)
        self.send_header('Content-Type', 'application/javascript; charset=utf-8')
        if comprimir:
            self.send_header('Content-Encoding', 'gzip')
        self.send_header('Content-Length', str(len(corpo)))
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(corpo)

    def _estatico(self):
        """Arquivo da pasta do painel. Código sem dado pessoal responde 304 quando o navegador já tem a versão atual."""
        etag = etag_codigo(self.translate_path(self.path))
        if etag:
            self._etag = etag
            if etag in [e.strip() for e in self.headers.get("If-None-Match", "").split(",")]:
                self.send_response(304)
                self.end_headers()
                return
        if "gzip" in self.headers.get("Accept-Encoding", "") and self._enviar_comprimido():
            return
        caminho = self.translate_path(self.path)
        if os.path.basename(caminho).lower() in ("data.js", "mensagens.js"):
            return self._enviar_da_memoria(caminho)
        return super().do_GET()

    def _enviar_da_memoria(self, caminho):
        """data.js e mensagens.js sem gzip: lidos inteiros e o arquivo fechado antes de enviar. O envio direto do
        http.server segurava o arquivo aberto enquanto o cliente lia, e no Windows o os.replace do 03 falhava se o
        cliente parasse de ler (auditoria run-2, 2026-10-23)."""
        try:
            with open(caminho, "rb") as f:
                corpo = f.read()
        except OSError:
            return self.send_error(404, "Arquivo não encontrado")
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(caminho))
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)

    def _get_primeiro_acesso(self):
        """Confere o link antes da página mostrar o formulário (não bloqueia por IP aqui: recarregar a
        página depois de já ter criado a senha não pode contar como tentativa errada)."""
        if ip_bloqueado(self.origem()):
            return self._json(429, {"erro": "Muitas tentativas. Aguarde alguns minutos."})
        qs = parse_qs(urlparse(self.path).query)
        nome, token = qs.get("usuario", [""])[0], qs.get("token", [""])[0]
        usuarios = usuarios_atuais()
        if not convite_valido(usuarios, nome, token):
            return self._json(400, {"erro": "Link inválido ou já usado. Peça um novo convite."})
        return self._json(200, {"usuario": nome, "vendedor": usuarios[nome].get("vendedor")})

    def _get_dossie(self, caminho):
        """PDF do dossiê aprovado, para o vendedor anexar na conversa com o cliente. O endereço só leva o
        identificador da moto: o arquivo é o que o banco do Dossiê aponta como aprovado, conferido agora
        (aprovado, moto no site, mesmo conteúdo da aprovação) — os bytes enviados são os conferidos."""
        partes = caminho.split("/")   # ['', 'api', 'dossie', <moto>, 'pdf']
        if len(partes) != 5 or partes[4] != "pdf":
            return self._json(404, {"erro": "Endereço inválido."})
        # ?abrir=1: o PDF abre numa aba do navegador (de onde dá para ver, baixar ou compartilhar); sem isso, baixa
        abrir = parse_qs(urlparse(self.path).query).get("abrir") == ["1"]
        recusar = self._texto if abrir else lambda codigo, erro: self._json(codigo, {"erro": erro})
        try:
            nome, corpo = estoque_central.pdf_aprovado(partes[3])
        except estoque_central.DossieIndisponivel as e:
            return recusar({"invalido": 400, "alterado": 409}.get(e.codigo, 404), str(e))
        except (sqlite3.Error, OSError):
            return recusar(503, "Não foi possível ler o Dossiê agora. Tente de novo em instantes.")
        with _lock:
            auditar("dossie_baixado", partes[3], self.usuario, None, {"arquivo": nome})
        # Cabeçalho HTTP é latin-1: nome simples para todo navegador, e o nome real em UTF-8 para os atuais
        simples = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
        simples = re.sub(r"[^A-Za-z0-9 ._()-]", "_", simples).strip() or "dossie.pdf"
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(corpo)))
        self._pdf_em_aba = abrir
        self.send_header("Content-Disposition", f"{'inline' if abrir else 'attachment'}; filename=\"{simples}\"; filename*=UTF-8''{quote(nome)}")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def _texto(self, codigo, mensagem):
        """Resposta para quem abriu o endereço direto numa aba: uma frase legível, não um JSON."""
        corpo = mensagem.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(corpo)

    def _neste_computador(self):
        """O pedido vem deste computador? Pelo Tailscale tudo chega de 127.0.0.1; aí vale o aparelho que ele
        repassa (o último do X-Forwarded-For é o que o próprio Tailscale acrescentou)."""
        ip = self.client_address[0]
        if ip in ("127.0.0.1", "::1"):
            repassado = (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
            return not repassado or repassado in ips_deste_computador()
        return ip in ips_deste_computador()

    def _painel_dossie(self):
        """Endereço do painel do Dossiê para os cards do estoque abrirem a moto lá. Neste computador é o
        endereço local; para os outros aparelhos, o que foi publicado na rede do Tailscale (descoberto sozinho)
        ou o da variável MRMOTOS_DOSSIE_URL. Sem publicação, quem está em outro aparelho não recebe endereço."""
        url = os.environ.get("MRMOTOS_DOSSIE_URL") or (f"http://localhost:{dossie_motor.PORTA}" if self._neste_computador()
                                                       else dossie_motor.url_publicada())
        return {"url": url.rstrip("/") if url else None, "no_ar": dossie_motor.painel_no_ar()}

    def _enviar_comprimido(self):
        """data.js e mensagens.js têm ~5 MB cada; comprimidos caem para ~1 MB (importa no celular)."""
        caminho = self.translate_path(self.path)
        if os.path.isdir(caminho):
            caminho = os.path.join(caminho, "index.html")
        if not caminho.endswith((".js", ".css", ".html")) or not os.path.isfile(caminho):
            return False
        corpo = comprimido(caminho)
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(caminho))
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(corpo)))
        self.end_headers()
        self.wfile.write(corpo)
        return True

    def do_HEAD(self):
        if self._checar_acesso():
            if self._carteira() or arquivo_do_painel(self.translate_path(self.path)) in ARQUIVOS_DE_DADOS:
                return self.do_GET()
            super().do_HEAD()

    def _carteira(self):
        """Acesso restrito: a carteira do vendedor ou, sem vendedor e sem ser gerente, só os números do time. Os dois
        recebem só a lista fechada de arquivos do painel e as metas da loja (e a própria, se tiver vendedor)."""
        u = usuarios_atuais().get(self.usuario, {})
        return so_carteira(self.usuario, u) or self._so_time(u)

    def _so_time(self, u=None):
        """Sem vendedor e sem ser gerente (so_time). --sem-senha (testes locais) vê tudo, como gerente."""
        if self.sem_senha:
            return False
        return so_time(self.usuario, usuarios_atuais().get(self.usuario, {}) if u is None else u)

    def _escopo(self):
        """Para a tela (/api/eu): "carteira", "equipe" (gerente também) ou "time" (sem vendedor: só os números)."""
        if self.sem_senha:
            return "equipe"
        return escopo_do_login(self.usuario, usuarios_atuais().get(self.usuario, {}))

    def _eh_gerente(self, u=None):
        """Gerente: marcado como gerente ou o login do dono, mesmo ligado a um vendedor (eh_gerente)."""
        if self.sem_senha:      # --sem-senha (só localhost, para testes): como antes, vê e faz tudo
            return True
        if u is None:
            u = usuarios_atuais().get(self.usuario, {})
        return eh_gerente(self.usuario, u)

    def _dados_painel(self):
        return dados_painel()

    def _ids_carteira(self, dados=None):
        u = usuarios_atuais().get(self.usuario, {})
        if self._so_time(u):
            return set()       # sem vendedor e sem ser gerente: nenhuma conversa (spec 019)
        if not so_carteira(self.usuario, u):
            return None
        ajustes = carregar(AJUSTES_PATH, {})
        return {c['id'] for c in (dados or self._dados_painel()).get('conversas', [])
                if (ajustes.get(c['id'], {}).get('campos', {}).get('responsavel') or c.get('vendedor_principal')) == u['vendedor']}

    def _pode_lead(self, cid):
        permitidos = self._ids_carteira()
        return permitidos is None or cid in permitidos

    def _lead_existe(self, cid):
        """Gravação só para conversa que está no painel, ou que já tem registro (para poder corrigir ou apagar).
        Sem isso, qualquer login criava chaves sem fim e cada gravação regravava o arquivo inteiro sob a trava
        global (auditoria run-2, 2026-10-23). Sem dados no painel (data.js ausente), não há com o que conferir."""
        conversas = self._dados_painel().get('conversas') or []
        if not conversas or any(c.get('id') == cid for c in conversas):
            return True
        caminho = {'/api/ajustes': AJUSTES_PATH, '/api/retomadas': RETOMADAS_PATH, '/api/vendas': VENDAS_PATH}.get(self.path)
        return bool(caminho) and cid in carregar(caminho, {})

    def _filtrar_registros(self, registros):
        permitidos = self._ids_carteira()
        if permitidos is None:
            return registros
        return {k: v for k, v in registros.items() if k in permitidos}

    def do_POST(self):
        if self.path not in ("/api/retomadas", "/api/vendas", "/api/metas", "/api/vendedores", "/api/primeiro-acesso", '/api/ajustes', '/api/login', '/api/sair',
                             "/api/saude/backup", "/api/avaliacao/contestar", "/api/avaliacao/decidir") + tuple(ROTAS_POST_019):
            return self.send_error(404)
        # Criar a própria senha é o único POST que não exige login (a pessoa ainda não tem um)
        publico = self.path in ("/api/primeiro-acesso", '/api/login')
        # O backup do Drive avisa daqui mesmo, sem login: só deste computador e com o token MRMOTOS_SAUDE_TOKEN
        backup = self.path == "/api/saude/backup"
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
        except ValueError:
            tamanho = -1
        if not 0 <= tamanho <= 10_000:
            return self.send_error(413)
        # Consome o corpo limitado antes de rejeitar (falta de login, outro site, 415): fechar com bytes ainda chegando
        # pode resetar o TCP no Windows e fazer o cliente perder a resposta (o 403 de outro site se perdeu em 08/11)
        self.connection.settimeout(10)
        try:
            corpo = self.rfile.read(tamanho)
        except OSError:
            return self._json(400, {'erro': 'requisição incompleta'})
        if not publico and not backup and not self._checar_acesso():
            return
        if backup and not self._backup_autorizado():
            return
        # Formulário de outro site não consegue mandar JSON sem pré-verificação (CSRF).
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            return self._json(415, {"erro": "envie JSON"})
        try:
            req = json.loads(corpo or b"{}")
        except ValueError:
            req = None
        if not isinstance(req, dict):
            return self._json(400, {"erro": "requisição inválida"})
        if backup:
            try:
                saude_geral.gravar_backup(req, DADOS_DIR)
            except ValueError:
                return self._json(400, {"erro": "resumo fora do formato de saúde (saude.v1, sistema backup)"})
            except OSError:
                return self._json(503, {"erro": "não consegui guardar o resumo; tente de novo"})
            return self._json(200, {"ok": True})
        if self.path == '/api/login':
            return self._post_login(req)
        if self.path == '/api/sair':
            token = token_da_sessao(self.headers.get('Cookie'))
            self._renovar_cookie = None   # quem sai não pode receber o cookie renovado junto com o que apaga
            with _lock:
                if token:
                    _cookies.pop(token, None)
            # Pelo veredus, o login da Cloudflare entraria de novo sozinho: o painel manda para o logout dela
            # (auditoria P-08, 2026-11-01). Pelo endereço local e Tailscale, volta para a tela de senha.
            destino = '/cdn-cgi/access/logout' if acesso_cloudflare.host_publico(self.headers.get('Host')) else '/login.html'
            corpo = json.dumps({'ok': True, 'destino': destino}).encode('utf-8')
            self.send_response(200)
            self.send_header('Set-Cookie', 'mrmotos_sessao=; Path=/; HttpOnly; SameSite=Strict; Max-Age=0')
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
            return
        if publico:
            return self._post_primeiro_acesso(req)
        if self.path == "/api/metas":
            return self._post_metas(req)
        if self.path == "/api/vendedores":
            return self._post_vendedores(req)
        if self.path == "/api/avaliacao/contestar":
            return self._post_contestar(req)
        if self.path == "/api/avaliacao/decidir":
            return self._post_decidir(req)
        if self.path in ROTAS_POST_019:
            return getattr(self, ROTAS_POST_019[self.path])(req)
        if not RE_ID.match(str(req.get("id", ""))):
            return self._json(400, {"erro": "requisição inválida"})
        chat_id = str(req["id"])
        if not self._pode_lead(chat_id):
            return self._json(403, {'erro': 'conversa fora da sua carteira'})
        if not self._lead_existe(chat_id):
            return self._json(404, {'erro': 'conversa não encontrada no painel'})
        agora = datetime.now().strftime("%Y-%m-%dT%H:%M")
        if self.path == '/api/ajustes':
            return self._post_ajustes(chat_id, req, agora)
        if self.path == "/api/retomadas":
            return self._post_retomada(chat_id, req, agora)
        return self._post_venda(chat_id, req, agora)

    def _backup_autorizado(self):
        """Só um programa rodando neste computador, falando direto com a porta (sem Tailscale nem túnel da
        Cloudflare no caminho), e com o token certo. Responde o erro e devolve False quando não vale."""
        repassado = any(self.headers.get(h) for h in ("X-Forwarded-For", "Forwarded", "Cf-Connecting-Ip", "Cf-Ray",
                                                        "Cf-Access-Jwt-Assertion", "Tailscale-User-Login"))
        if self.client_address[0] not in ("127.0.0.1", "::1") or repassado or acesso_cloudflare.host_publico(self.headers.get("Host")):
            self._json(403, {"erro": "só deste computador"})
            return False
        esperado = saude_geral.token_backup()
        if not esperado:
            self._json(503, {"erro": "MRMOTOS_SAUDE_TOKEN não definido neste computador"})
            return False
        if not saude_geral.token_confere(self.headers.get("Authorization"), esperado):
            time.sleep(0.5)
            self._json(401, {"erro": "token inválido"})
            return False
        return True

    def _pedido_de_outro_site(self):
        """O POST veio de uma página de outro site? Vale o Sec-Fetch-Site do navegador (same-origin ou none); sem ele
        (navegador antigo), o Origin tem de ser este endereço: o Host ou, atrás do Tailscale ou do túnel (conexão
        local), o X-Forwarded-Host que eles repassam. Sem Origin nenhum não é navegador: segue (spec 019, F)."""
        sec = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if sec:
            return sec not in ("same-origin", "none")
        origem = (self.headers.get("Origin") or "").strip()
        if not origem:
            return False
        if origem.lower() == "null":
            return True
        aceitos = {(self.headers.get("Host") or "").strip().lower()}
        if self.client_address[0] in ("127.0.0.1", "::1"):
            aceitos.add((self.headers.get("X-Forwarded-Host") or "").split(",")[-1].strip().lower())
        return urlparse(origem).netloc.lower() not in aceitos - {""}

    def _post_login(self, req):
        if self._pedido_de_outro_site():
            return self._json(403, {'erro': 'Pedido de outro site recusado. Entre pela página do painel.'})
        if ip_bloqueado(self.origem()):
            return self._json(429, {'erro': 'Muitas tentativas. Aguarde alguns minutos.'})
        nome, senha = req.get('usuario'), req.get('senha')
        if not isinstance(nome, str) or not isinstance(senha, str) or len(nome) > 100 or len(senha) > 512:
            return self._json(400, {'erro': 'login inválido'})
        cabecalho = 'Basic ' + base64.b64encode(f'{nome}:{senha}'.encode('utf-8')).decode()
        usuarios = usuarios_atuais()
        ip = self.origem()
        if not reservar_tentativa(ip):
            return self._json(429, {'erro': 'Muitas tentativas. Aguarde alguns minutos.'})
        usuario = None
        try:
            usuario = autenticar(cabecalho, usuarios)
        finally:
            encerrar_tentativa(ip, falhou=not usuario)
        # Auditoria do login com o IP (spec 019, F). Nome que não existe pode ser a senha digitada no campo errado:
        # fica de fora do registro
        existe = isinstance(usuarios.get(nome), dict)
        fora = bool(usuario) and desligado(usuarios.get(usuario))   # senha certa, login desligado pelo gerente
        with _lock:
            auditar("login", None, nome if existe else None, None,
                    {"ok": bool(usuario) and not fora, "ip": ip, **({} if existe else {"usuario_existe": False}),
                     **({"motivo": "desligado"} if fora else {})})
        if fora:
            return self._json(403, {'erro': 'Seu acesso ao painel foi desligado pelo gerente. Fale com ele.'})
        if not usuario:
            return self._json(401, {'erro': 'Usuário ou senha inválidos.'})
        token = secrets.token_urlsafe(32)
        # hash relido: o login pode ter acabado de refazer o hash antigo (refazer_hash). Fora da _lock (não é reentrante)
        hash_atual = usuarios_atuais().get(usuario, {}).get('hash')
        with _lock:
            for chave, sessao in list(_cookies.items()):
                if sessao[1] <= time.time():
                    _cookies.pop(chave, None)
            _cookies[token] = (usuario, time.time() + COOKIE_SEGUNDOS, hash_atual)
        self.send_response(200)
        self.send_header('Set-Cookie', self.cookie_da_sessao(token))
        self.send_header('Content-Length', '0')
        self.end_headers()

    def _post_exportou(self, req):
        """A tela avisa que exportou uma lista (spec 019, F): fica no registro quem, de que tela e quantas linhas,
        sem o conteúdo."""
        tela, linhas, formato = req.get("tela"), req.get("linhas"), req.get("formato", "csv")
        if (tela not in TELAS_EXPORTACAO or formato not in FORMATOS_EXPORTACAO or isinstance(linhas, bool)
                or not isinstance(linhas, int) or not 0 <= linhas <= 1_000_000):
            return self._json(400, {"erro": "registro de exportação inválido"})
        with _lock:
            auditar("exportou", None, self.usuario, None, {"tela": tela, "linhas": linhas, "formato": formato})
        self._json(200, {"ok": True})

    # ── autonomia do gerente (spec 019, frente E) ──────────────────────────────────────────────────────────────────

    def _so_gerente(self, mensagem):
        """True se quem pediu é gerente; senão responde 403 com a mensagem e devolve False."""
        if self._eh_gerente():
            return True
        self._json(403, {"erro": mensagem})
        return False

    def _vendedores_do_painel(self):
        """Nomes de vendedor que o painel conhece: os das conversas e os dos logins ligados."""
        nomes = {v for c in self._dados_painel().get("conversas") or []
                 for v in [c.get("vendedor_principal"), *(c.get("vendedores") or [])] if v and v != "Sem vendedor"}
        nomes |= {u.get("vendedor") for u in usuarios_atuais().values() if isinstance(u, dict) and u.get("vendedor")}
        return nomes

    def _get_usuarios(self):
        """Logins para a tela de acessos do gerente: papel e situação, sem senha nem convite."""
        if not self._so_gerente("Somente o gerente vê os acessos."):
            return
        usuarios = usuarios_atuais()
        self._json(200, {n: login_para_tela(n, u) for n, u in sorted(usuarios.items()) if isinstance(u, dict)})

    def _post_acesso(self, req):
        """Desliga ou religa um login pela tela, sem apagar nada (senha, vendedor, papel ficam). Ninguém desliga o
        próprio login nem o do dono; o acesso de outro gerente só o dono muda."""
        if not self._so_gerente("Somente o gerente desliga ou religa um acesso."):
            return
        nome, ativo = req.get("usuario"), req.get("ativo")
        if not isinstance(nome, str) or not 0 < len(nome) <= 100 or not isinstance(ativo, bool):
            return self._json(400, {"erro": "pedido inválido: informe o login e se fica ligado"})
        alvo = usuarios_atuais().get(nome)
        if not isinstance(alvo, dict):
            return self._json(404, {"erro": "login não encontrado"})
        if not ativo and nome == self.usuario:
            return self._json(409, {"erro": "você não pode desligar o seu próprio acesso"})
        if not ativo and nome == DONO:
            return self._json(403, {"erro": "o acesso do dono não sai pela tela"})
        if eh_gerente(nome, alvo) and self.usuario != DONO:
            return self._json(403, {"erro": "o acesso de outro gerente só o dono muda"})
        agora = datetime.now().strftime("%Y-%m-%dT%H:%M")
        with _lock:
            usuarios = carregar(USUARIOS_PATH, {})
            u = usuarios.get(nome)
            if not isinstance(u, dict):
                return self._json(404, {"erro": "login não encontrado"})
            antes = not desligado(u)
            if antes != ativo:
                if ativo:
                    for campo in ("desligado", "desligado_em", "desligado_por"):
                        u.pop(campo, None)
                else:
                    u.update(desligado=True, desligado_em=agora, desligado_por=self.usuario)
                salvar(USUARIOS_PATH, usuarios)
                auditar("login_acesso", nome, self.usuario, {"ativo": antes}, {"ativo": ativo})
                if not ativo:   # as sessões abertas dele saem da memória (a conferência por pedido já as recusa)
                    for tabela in (_cookies, _sessoes):
                        for chave, sessao in list(tabela.items()):
                            if sessao[0] == nome:
                                tabela.pop(chave, None)
        self._json(200, {"ok": True, "usuario": dict(login_para_tela(nome, u), login=nome)})

    def _folgas_validas(self):
        """dados/folgas.json limpo: {vendedor: [AAAA-MM-DD] em ordem}, sem o que estiver fora do formato."""
        bruto = carregar(FOLGAS_PATH, {})
        saida = {}
        for vendedor, dias in (bruto.items() if isinstance(bruto, dict) else []):
            validos = sorted({d for d in (dias if isinstance(dias, list) else []) if isinstance(d, str) and dia_valido(d)})
            if isinstance(vendedor, str) and validos:
                saida[vendedor] = validos
        return saida

    def _get_folgas(self):
        if not self._so_gerente("Somente o gerente vê as folgas."):
            return
        with _lock:
            folgas = self._folgas_validas()
        self._json(200, {"folgas": folgas})

    def _post_folgas(self, req):
        """Folgas pela tela (o jogo e a avaliação contam: de folga, a falta fica com o time). Só o gerente."""
        if not self._so_gerente("Somente o gerente registra folgas."):
            return
        vendedor, adicionar, remover = req.get("vendedor"), req.get("adicionar", []), req.get("remover", [])
        if not isinstance(vendedor, str) or not 0 < len(vendedor.strip()) <= 80:
            return self._json(400, {"erro": "informe o vendedor"})
        vendedor = vendedor.strip()
        if (not isinstance(adicionar, list) or not isinstance(remover, list) or not (adicionar or remover)
                or len(adicionar) > FOLGAS_MAX or len(remover) > FOLGAS_MAX
                or not all(isinstance(d, str) and dia_valido(d) for d in adicionar + remover)):
            return self._json(400, {"erro": "informe os dias no formato AAAA-MM-DD"})
        hoje = datetime.now().date()
        if any(not (hoje - timedelta(days=FOLGA_DIAS_ANTES) <= datetime.strptime(d, "%Y-%m-%d").date()
                    <= hoje + timedelta(days=FOLGA_DIAS_DEPOIS)) for d in adicionar):
            return self._json(400, {"erro": f"folga só de {FOLGA_DIAS_ANTES} dias atrás até 1 ano à frente"})
        conhecidos = self._vendedores_do_painel()
        with _lock:
            folgas = self._folgas_validas()
            if vendedor not in conhecidos and vendedor not in folgas:
                return self._json(400, {"erro": "vendedor desconhecido"})
            antes = folgas.get(vendedor, [])
            depois = sorted((set(antes) | set(adicionar)) - set(remover))
            if len(depois) > FOLGAS_MAX:
                return self._json(400, {"erro": f"no máximo {FOLGAS_MAX} folgas por pessoa"})
            if depois != antes:
                if depois:
                    folgas[vendedor] = depois
                else:
                    folgas.pop(vendedor, None)
                salvar(FOLGAS_PATH, folgas)
                auditar("folgas", vendedor, self.usuario, antes, depois)
        self._json(200, {"ok": True, "folgas": folgas})

    def _referencia_do_painel(self, dados=None):
        meta = (dados or self._dados_painel()).get("meta") or {}
        return _referencia(meta.get("data_referencia_iso")).strftime("%Y-%m-%dT%H:%M")

    def _get_sem_dono(self):
        """Fila "Sem dono" (spec 019): o vendedor (carteira ou equipe) e o gerente veem; login sem vendedor não."""
        if self._so_time():
            return self._json(403, {"erro": "Peça ao gerente para ligar o seu login a um vendedor."})
        dados = self._dados_painel()
        referencia = self._referencia_do_painel(dados)
        with _lock:
            ajustes, vendas = carregar(AJUSTES_PATH, {}), carregar(VENDAS_PATH, {})
            inativos = carregar(VENDEDORES_INATIVOS_PATH, {})
        fila = fila_sem_dono(dados.get("conversas"), ajustes, vendas, referencia, inativos)
        self._json(200, {"itens": fila, "total": len(fila), "dias": SEM_DONO_DIAS, "referencia": referencia})

    def _post_assumir(self, req):
        """O vendedor assume um lead da fila "Sem dono": vira transferência registrada (ajustes_leads com responsavel =
        o vendedor do login e responsavel_em, autor = o próprio login), que a avaliação e o jogo contam (R2). Só se o
        lead ainda estiver na fila; as correções que já existiam no ajuste ficam."""
        u = usuarios_atuais().get(self.usuario, {})
        vendedor = None if self.sem_senha else u.get("vendedor")
        if not vendedor:
            return self._json(403, {"erro": "Só um login ligado a vendedor assume um cliente."})
        cid = req.get("id")
        if not isinstance(cid, str) or not RE_ID.match(cid):
            return self._json(400, {"erro": "cliente inválido"})
        dados = self._dados_painel()
        c = next((x for x in dados.get("conversas") or [] if x.get("id") == cid), None)
        if c is None:
            return self._json(404, {"erro": "conversa não encontrada no painel"})
        referencia = self._referencia_do_painel(dados)
        agora = datetime.now().strftime("%Y-%m-%dT%H:%M")
        with _lock:
            inativos = carregar(VENDEDORES_INATIVOS_PATH, {})
            if vendedor in inativos:
                return self._json(403, {"erro": "Seu vendedor está desligado: fale com o gerente."})
            ajustes, vendas = carregar(AJUSTES_PATH, {}), carregar(VENDAS_PATH, {})
            if not fila_sem_dono([c], ajustes, vendas, referencia, inativos):
                dono = dono_da_conversa(c, ajustes)
                return self._json(409, {"erro": (f"{dono} já está com este cliente." if not _sem_vendedor(dono) else
                                                 "Este cliente não está mais na fila Sem dono: fale com o gerente.")})
            antes = ajustes.get(cid)
            depois = ajuste_da_transferencia(antes, c, vendedor, self.usuario, agora, {"assumido": True})
            auditar("lead_assumido", cid, self.usuario, antes, depois)
            ajustes[cid] = depois
            salvar(AJUSTES_PATH, ajustes)
        self._json(200, {"ok": True, "ajuste": depois})

    def _recebedores(self, saiu, usuarios, inativos):
        """Quem trabalha e pode receber a carteira: vendedor ligado a um login ligado, que não saiu da loja."""
        return sorted({u["vendedor"] for u in usuarios.values() if isinstance(u, dict) and u.get("vendedor")
                       and not desligado(u) and u["vendedor"] != saiu and u["vendedor"] not in inativos})

    def _previa_redistribuicao(self, saiu, para, usuarios):
        """(código, corpo) da prévia; chamar com a _lock (lê os registros da equipe)."""
        inativos = carregar(VENDEDORES_INATIVOS_PATH, {})
        if saiu not in inativos:
            return 409, {"erro": "Desligue o vendedor antes de redistribuir a carteira dele."}
        candidatos = self._recebedores(saiu, usuarios, inativos)
        if para is not None and (not isinstance(para, list) or not para or len(set(para)) != len(para)
                                 or any(p not in candidatos for p in para)):
            return 400, {"erro": "Escolha quem recebe entre os vendedores que trabalham."}
        escolhidos = sorted(para) if para is not None else candidatos
        dados = self._dados_painel()
        r = plano_redistribuicao(dados.get("conversas"), carregar(AJUSTES_PATH, {}), carregar(VENDAS_PATH, {}),
                                 carregar(RETOMADAS_PATH, {}), saiu, escolhidos, self._referencia_do_painel(dados))
        corpo = {"vendedor": saiu, "candidatos": candidatos, "para": escolhidos, **r,
                 "regra": {"prioridades": list(PRIORIDADES_QUENTES), "dias": REDISTRIBUIR_DIAS}}
        corpo["assinatura"] = hash_curto(json.dumps({k: corpo[k] for k in ("vendedor", "para", "plano", "sem_dono")},
                                                    sort_keys=True))
        return 200, corpo

    def _get_redistribuir(self):
        """Prévia da redistribuição (só gerente): ?vendedor=NOME[&para=NOME&para=NOME]."""
        if not self._so_gerente("Somente o gerente redistribui uma carteira."):
            return
        params = parse_qs(urlparse(self.path).query)
        saiu = params.get("vendedor") or []
        if len(saiu) != 1 or not 0 < len(saiu[0]) <= 80:
            return self._json(400, {"erro": "informe o vendedor que saiu"})
        usuarios = usuarios_atuais()
        with _lock:
            codigo, corpo = self._previa_redistribuicao(saiu[0], params.get("para"), usuarios)
        self._json(codigo, corpo)

    def _post_redistribuir(self, req):
        """Grava a redistribuição da prévia: uma transferência (ajustes_leads com responsavel_em) por conversa, cada
        uma auditada. Se a carteira mudou desde a prévia (assinatura diferente), não grava e devolve a nova."""
        if not self._so_gerente("Somente o gerente redistribui uma carteira."):
            return
        saiu, assinatura, para = req.get("vendedor"), req.get("assinatura"), req.get("para")
        if (not isinstance(saiu, str) or not 0 < len(saiu) <= 80 or not isinstance(assinatura, str)
                or not re.fullmatch(r"[0-9a-f]{16}", assinatura)):
            return self._json(400, {"erro": "informe o vendedor e a assinatura da prévia"})
        usuarios = usuarios_atuais()
        agora = datetime.now().strftime("%Y-%m-%dT%H:%M")
        with _lock:
            codigo, previa = self._previa_redistribuicao(saiu, para, usuarios)
            if codigo != 200:
                return self._json(codigo, previa)
            if not previa["para"]:
                return self._json(409, {"erro": "Ninguém ativo para receber: religue um vendedor ou um login.", "previa": previa})
            if previa["assinatura"] != assinatura:
                return self._json(409, {"erro": "A carteira mudou desde a prévia: confira de novo.", "previa": previa})
            ajustes = carregar(AJUSTES_PATH, {})
            conversas = {c.get("id"): c for c in self._dados_painel().get("conversas") or []}
            # as quentes para quem recebe; as abertas frias ou antigas para "Sem vendedor" (a fila Sem dono as traz de
            # volta se o cliente escrever)
            for item in previa["plano"] + [dict(s, para="Sem vendedor") for s in previa["sem_dono"]]:
                cid, c, antes = item["id"], conversas.get(item["id"]) or {}, ajustes.get(item["id"])
                depois = ajuste_da_transferencia(antes, c, item["para"], self.usuario, agora, {"redistribuido_de": saiu})
                auditar("redistribuicao", cid, self.usuario, antes, depois)
                ajustes[cid] = depois
            if previa["plano"] or previa["sem_dono"]:
                salvar(AJUSTES_PATH, ajustes)
        self._json(200, {"ok": True, "transferidas": previa["total"], "ficam_sem_dono": previa["ficam_sem_dono"],
                         "encerradas": previa["encerradas"], "plano": previa["plano"]})

    # ── "Atualizar agora" (spec 019): pede uma rodada leve à vigia que roda dentro deste servidor ──────────────────
    # Só a vigia que está olhando a pasta (monitorando) ou rodando (processando) atende o pedido. Esperando a trava de
    # outra cópia, sem sinal, parada ou com falha, o pedido ficaria preso na fila: o POST recusa com o motivo (revisão
    # adversarial da 019, achado 7).
    VIGIA_ATENDE = ("monitorando", "processando")
    MOTIVOS_VIGIA = {
        "parado": "A vigia está parada: reinicie o painel para atualizar.",
        "falha": "A vigia está parada (falhou): reinicie o painel para atualizar.",
        "aguardando_trava": ("A vigia deste painel espera outra cópia dela liberar a pasta (outro painel ou vigiar.py "
                             "aberto): feche a outra cópia ou reinicie o painel no computador da loja."),
        "sem_informacao": ("A vigia não dá sinal há mais de um minuto: espere um pouco e tente de novo; se continuar, "
                           "reinicie o painel."),
    }

    def _motivo_da_vigia(self, estado):
        """None quando a vigia atende o pedido; senão o motivo, em português, para a tela."""
        if estado in self.VIGIA_ATENDE:
            return None
        return self.MOTIVOS_VIGIA.get(estado, "A vigia ainda não está pronta: tente de novo em instantes.")

    def _estado_atualizar(self):
        """O que a tela do gerente mostra: a vigia, o pedido (esperando, rodando, o último), a rodada em curso, o que
        vai rodar e se a IA espera a confirmação de um lote pago (com o número da última rodada)."""
        status = vigiar.ler_status()
        monitor = vigiar.monitoramento()
        pedido = vigiar.estado_pedido()
        espera = vigiar.ia_aguardando()   # o 02 parou acima do limite: até confirmar, toda rodada da vigia leva o limite
        esperando_ia = espera is not None
        pendentes = espera.get("pendentes") if esperando_ia else None
        limite = vigiar.LIMITE_IA_SEM_CONFIRMAR
        ia = {"limite_sem_confirmar": limite, "aguardando_confirmacao": pendentes}
        if esperando_ia and pendentes is None:
            ia["sem_contagem"] = True   # um lote ainda na fila do Google: não deu para contar; tente mais tarde
        vai_rodar = ((["Leitura do SellFlux agora"] if vigiar.sellflux_ligado() else [])
                     + ["Conversas novas: áudios e organização",
                        f"IA: só se forem até {limite} conversas; acima disso ela espera você confirmar o lote",
                        "Painel atualizado (fila, números e jogo)"])
        com_confirmacao = ([f"IA: lote de {pendentes} conversas (pago; até {vigiar.folga_confirmada(pendentes)} se "
                            "chegarem mais)"] if pendentes is not None else [])
        motivo = self._motivo_da_vigia(monitor.get("estado"))
        return {"vigia": monitor, "motivo_vigia": motivo,
                "pode_pedir": motivo is None and not pedido["aguardando"] and not pedido["rodando"],
                "pedido": pedido, "ia": ia, "vai_rodar": vai_rodar, "vai_rodar_com_confirmacao": com_confirmacao,
                "nao_roda": ["Estoque do site, Dossiê e vendas do Gmail (ficam para a rodada normal)",
                             "Cartão \"Quando retomar\" e backup (ficam para a rodada normal)"],
                "rodada": {k: status.get(k) for k in ("em_andamento", "iniciado_em", "concluido_em", "ok", "resumo",
                                                      "aguardando_outra")}}

    def _get_atualizar(self):
        if not self._so_gerente("Somente o gerente pede a atualização."):
            return
        self._json(200, self._estado_atualizar())

    def _post_atualizar(self, req):
        """Pede a rodada leve. {"confirmar_lote": true, "pendentes": N} libera a IA para o lote que a última rodada
        deixou esperando, só com o mesmo N que o gerente viu."""
        if not self._so_gerente("Somente o gerente pede a atualização."):
            return
        confirmar, pendentes = req.get("confirmar_lote", False), req.get("pendentes")
        if not isinstance(confirmar, bool) or (confirmar and (isinstance(pendentes, bool) or not isinstance(pendentes, int)
                                                             or pendentes < 0)):
            return self._json(400, {"erro": "pedido inválido: para confirmar o lote, informe o número de conversas"})
        estado = self._estado_atualizar()
        if estado["motivo_vigia"]:
            return self._json(503, {"erro": estado["motivo_vigia"], **estado})
        if confirmar:
            esperado = estado["ia"]["aguardando_confirmacao"]
            if esperado is None:
                return self._json(409, {"erro": "Não há lote da IA esperando confirmação.", **estado})
            if pendentes != esperado:
                return self._json(409, {"erro": "O número de conversas mudou: confira de novo.", **estado})
        ok, pedido = vigiar.pedir_rodada(self.usuario, confirmar, pendentes if confirmar else None)
        if not ok:
            return self._json(409, {"erro": "Já tem uma atualização pedida ou rodando: aguarde.", **estado})
        with _lock:
            auditar("atualizar_agora", None, self.usuario, None,
                    {"confirmar_lote": confirmar, "pendentes": pendentes if confirmar else None,
                     "limite_ia": pedido["aguardando"]["limite_ia"]})
        self._json(202, {"ok": True, **self._estado_atualizar()})

    def _horario_hoje(self):
        return horario_da_tela(gamificacao.ler_horario_loja(HORARIO_LOJA_PATH), datetime.now().date())

    def _get_horario(self):
        """Horário da loja para a tela: todo login lê (a fila e o jogo usam)."""
        self._json(200, self._horario_hoje())

    def _post_horario(self, req):
        """O gerente muda o horário da loja: vale da próxima segunda em diante (regra nova só na segunda). A versão que
        já vale fica no arquivo (as semanas passadas não mudam); uma mudança ainda pendente é trocada pela nova, e voltar
        ao horário de hoje a cancela."""
        if not self._so_gerente("Somente o gerente muda o horário da loja."):
            return
        try:
            novo = gamificacao.validar_dias(req.get("dias"))
        except ValueError as e:
            return self._json(400, {"erro": str(e)})
        hoje = datetime.now().date()
        segunda = hoje + timedelta(days=7 - hoje.weekday())        # a próxima, nunca hoje
        agora = datetime.now().strftime("%Y-%m-%dT%H:%M")

        def inicio(v):
            try:
                gamificacao.validar_dias(v["dias"])
                return gamificacao.segunda_de_vigencia(date.fromisoformat(v["vale_desde"]))
            except (KeyError, TypeError, ValueError, AttributeError):
                return None
        with _lock:
            bruto = carregar(HORARIO_LOJA_PATH, {})
            lista = [v for v in ((bruto.get("versoes") if isinstance(bruto, dict) else None) or []) if isinstance(v, dict)]
            ja_valem = [v for v in lista if inicio(v) is not None and inicio(v) <= hoje]
            pendentes = sorted((v for v in lista if inicio(v) is not None and inicio(v) > hoje), key=inicio)
            vigente = max(ja_valem, key=inicio, default=None)
            horario_hoje = gamificacao.validar_dias(vigente["dias"]) if vigente else gamificacao.HORARIO_PADRAO
            antes = gamificacao.dias_para_json(gamificacao.validar_dias(pendentes[0]["dias"])) if pendentes else None
            depois = None if novo == horario_hoje else gamificacao.dias_para_json(novo)
            if antes != depois or len(pendentes) > 1:
                versoes = ja_valem + ([{"vale_desde": segunda.isoformat(), "dias": depois, "por": self.usuario, "em": agora}]
                                      if depois else [])
                salvar(HORARIO_LOJA_PATH, {"versoes": versoes})
                auditar("horario_loja", None, self.usuario, {"proxima": antes},
                        {"proxima": depois, "vale_desde": segunda.isoformat() if depois else None})
        self._json(200, {"ok": True, **self._horario_hoje()})

    def _post_mensagem_copiada(self, req):
        """O vendedor copiou a mensagem sugerida de uma conversa (spec 019): vai para dados/mensagens_copiadas.jsonl
        quem, quando, a origem da mensagem e como a conversa estava (última mensagem, quantas do cliente), sem o
        texto, para cruzar depois com a resposta do cliente."""
        if set(req) - {"id", "origem", "modelo", "tela"}:
            return self._json(400, {"erro": "envie só o id da conversa, a origem, o modelo e a tela"})
        cid, origem, modelo, tela = req.get("id"), req.get("origem"), req.get("modelo"), req.get("tela")
        if (not isinstance(cid, str) or not RE_ID.match(cid) or origem not in ORIGENS_MENSAGEM
                or (modelo is not None and (not isinstance(modelo, str) or not RE_MODELO_MENSAGEM.match(modelo)))
                or (tela is not None and tela not in TELAS_MENSAGEM)):
            return self._json(400, {"erro": "registro inválido"})
        if not self._pode_lead(cid):
            return self._json(403, {"erro": "conversa fora da sua carteira"})
        c = next((c for c in self._dados_painel().get("conversas") or [] if c.get("id") == cid), None)
        if c is None:
            return self._json(404, {"erro": "conversa não encontrada no painel"})
        agora = time.monotonic()
        chave = (self.usuario, cid, origem, modelo)
        vendedor = usuarios_atuais().get(self.usuario, {}).get("vendedor")
        linha = {"em": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), "id": cid, "por": self.usuario,
                 "vendedor": vendedor, "origem": origem, "modelo": modelo, "tela": tela,
                 "ultima_msg_iso": c.get("ultima_msg_iso"), "msgs_lead": c.get("msgs_lead"),
                 "ultimo_autor": c.get("ultimo_autor")}
        with _lock:
            if agora - _copias.get(chave, -COPIA_REPETIDA_SEGUNDOS) < COPIA_REPETIDA_SEGUNDOS:
                return self._json(200, {"ok": True, "repetido": True})
            if len(_copias) > 5000:
                _copias.clear()
            _copias[chave] = agora
            os.makedirs(os.path.dirname(MENSAGENS_COPIADAS_PATH), exist_ok=True)
            with open(MENSAGENS_COPIADAS_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(linha, ensure_ascii=False) + "\n")
        self._json(200, {"ok": True})

    def _post_ajustes(self, cid, req, agora):
        campos = req.get('campos')
        u = usuarios_atuais().get(self.usuario, {})
        eh_gerente = self._eh_gerente(u)
        conversa_atual = next((c for c in self._dados_painel().get('conversas', []) if c['id'] == cid), {})
        enums = {'funil': {'sem_atendimento', 'primeiro_contato', 'sondagem', 'simulacao', 'proposta', 'negociacao', 'fechamento'},
                 'prioridade': {'alta', 'media', 'baixa', 'nenhuma'},
                 'gargalo_cod': {'SEM_RESPOSTA_LEAD', 'SEM_ESTOQUE', 'VEND_NAO_SEGUIU', 'FRETE_DISTANCIA', 'NAO_IDENTIFICADO',
                                 'FIN_REPROVADO', 'VENDA_FECHADA', 'SEM_RESPOSTA_VEND', 'APENAS_CONSULTA', 'SEM_ENTRADA',
                                 'COND_PAGTO', 'PRECO_ALTO', 'CONSORCIO', 'SEM_INTERESSE', 'AVALIACAO_TROCA', 'COMPROU_OUTRO_LUGAR'}}
        permitidos = set(enums) | {'modelo', 'marca', 'responsavel'}
        if not isinstance(campos, dict) or set(campos) - permitidos:
            return self._json(400, {'erro': 'campos de correção inválidos'})
        for k, v in campos.items():
            if not isinstance(v, str) or not v.strip() or len(v) > 100 or (k in enums and v not in enums[k]):
                return self._json(400, {'erro': 'valor de correção inválido'})
        if 'responsavel' in campos and not eh_gerente:
            return self._json(403, {'erro': 'somente o gerente transfere a carteira'})
        if 'responsavel' in campos:
            conhecidos = {v for c in self._dados_painel().get('conversas', []) for v in c.get('vendedores', [])}
            if campos['responsavel'] not in conhecidos | {'Sem vendedor'}:
                return self._json(400, {'erro': 'vendedor desconhecido'})
        with _lock:
            ajustes = carregar(AJUSTES_PATH, {})
            antes = ajustes.get(cid)
            # Vendedor pode corrigir análise, mas não apagar uma transferência definida pelo gerente.
            if not eh_gerente and (antes or {}).get('campos', {}).get('responsavel'):
                campos['responsavel'] = antes['campos']['responsavel']
            depois = {'campos': campos, 'por': self.usuario, 'em': agora,
                      'obs': texto(req.get('obs'), 300), 'total_msgs': conversa_atual.get('total_msgs'),
                      'ultima_msg_iso': conversa_atual.get('ultima_msg_iso')} if campos else None
            # Desde quando vale a transferência (a avaliação e o jogo contam dela): só muda quando o responsável muda.
            # O `em` muda a cada correção; ajuste antigo, sem o campo, guarda o `em` de antes
            if depois and campos.get('responsavel'):
                mesmo = (antes or {}).get('campos', {}).get('responsavel') == campos['responsavel']
                depois['responsavel_em'] = ((antes.get('responsavel_em') or antes.get('em')) if mesmo else None) or agora
                # quem transferiu (Assumir, Redistribuir ou a ficha) fica enquanto o responsável for o mesmo
                transferencia = {k: antes[k] for k in ('responsavel_por', 'assumido', 'redistribuido_de')
                                 if k in antes} if mesmo else {'responsavel_por': self.usuario}
                depois.update(transferencia)
            # Nada mudou: não regrava o arquivo nem o registro de auditoria
            if (antes is None and depois is None) or (antes and depois and antes.get('campos') == depois['campos']
                                                      and antes.get('obs') == depois['obs']):
                return self._json(200, {'ajuste': antes})
            auditar('ajuste_lead', cid, self.usuario, antes, depois)
            if depois:
                ajustes[cid] = depois
            else:
                ajustes.pop(cid, None)
            salvar(AJUSTES_PATH, ajustes)
        return self._json(200, {'ajuste': depois})

    def _post_primeiro_acesso(self, req):
        """Consome o convite e define a senha escolhida pela própria pessoa. Uso único: o convite some do
        registro assim que a senha é gravada."""
        ip = self.origem()
        if ip_bloqueado(ip):
            return self._json(429, {"erro": "Muitas tentativas. Aguarde alguns minutos."})
        nome, token, senha = str(req.get("usuario") or ""), str(req.get("token") or ""), req.get("senha")
        if not isinstance(senha, str) or len(senha) < 10:
            return self._json(400, {"erro": "A senha precisa ter pelo menos 10 caracteres."})
        # registrar_falha também usa _lock: chamar fora do "with" (o Lock não é reentrante)
        with _lock:
            usuarios = carregar(USUARIOS_PATH, {})
            valido = convite_valido(usuarios, nome, token)
            if valido:
                usuarios[nome] = registro_de_senha(senha, usuarios[nome])
                salvar(USUARIOS_PATH, usuarios)
                auditar("usuario_senha_definida", nome, nome, None, {"em": usuarios[nome]["criado_em"]})
        if not valido:
            registrar_falha(ip)
            return self._json(400, {"erro": "Link inválido ou já usado. Peça um novo convite."})
        self._json(200, {"ok": True})

    def _post_retomada(self, chat_id, req, agora):
        if not req.get("desfazer"):
            operacao_id = req.get("operacao_id")
            if operacao_id is not None and (not isinstance(operacao_id, str)
                    or not re.fullmatch(r"[A-Za-z0-9_-]{16,80}", operacao_id)):
                return self._json(400, {"erro": "identificador da operação inválido"})
            resultado = req.get("resultado")
            proximo = req.get("proximo_em") or None
            ultima = req.get("ultima_msg_iso") or None
            if resultado not in RESULTADOS:
                return self._json(400, {"erro": "resultado inválido"})
            if proximo is not None and not RE_DIA.match(str(proximo)):
                return self._json(400, {"erro": "data do próximo contato inválida"})
            if resultado in ("retorno", "visita") and not proximo:
                return self._json(400, {"erro": "informe a data"})
            if ultima is not None and not RE_MINUTO.match(str(ultima)):
                return self._json(400, {"erro": "data da última mensagem inválida"})
            motivo = req.get("motivo") if resultado == "perdido" else None
            if motivo is not None and motivo not in MOTIVOS_PERDA:
                return self._json(400, {"erro": "motivo da perda inválido"})
            registro = {"em": agora, "por": self.usuario, "resultado": resultado, "proximo_em": proximo,
                        "obs": texto(req.get("obs"), 300), "ultima_msg_iso": ultima}
            if motivo is not None:
                registro["motivo"] = motivo
            if operacao_id is not None:
                registro["operacao_id"] = operacao_id
        with _lock:
            dados = carregar(RETOMADAS_PATH, {})
            lista = dados.get(chat_id, [])
            if req.get("desfazer"):
                # Só o último registro de quem pediu: com duas pessoas no mesmo lead, uma não apaga a outra
                meus = [i for i, r in enumerate(lista) if r.get("por") == self.usuario]
                if not meus:
                    return self._json(409, {"erro": "não há registro seu neste cliente para apagar"})
                removido = lista[meus[-1]]
                lista = lista[:meus[-1]] + lista[meus[-1] + 1:]
                auditar("retomada_apagada", chat_id, self.usuario, removido, None)
            else:
                # Um reenvio após perda da resposta confirma o registro já salvo.
                # A chave vale para este usuário/cliente enquanto o registro for mantido.
                if operacao_id is not None:
                    anterior = next((r for r in lista if r.get("por") == self.usuario
                                     and r.get("operacao_id") == operacao_id), None)
                    if anterior is not None:
                        campos = ("resultado", "proximo_em", "obs", "ultima_msg_iso", "motivo")
                        if any(anterior.get(c) != registro.get(c) for c in campos):
                            return self._json(409, {"erro": "esta operação já foi usada com outro conteúdo"})
                        return self._json(200, {"ok": True, "registros": lista, "repetida": True})
                lista = (lista + [registro])[-MAX_REGISTROS_POR_LEAD:]
                auditar("retomada", chat_id, self.usuario, None, registro)
            if lista:
                dados[chat_id] = lista
            else:
                dados.pop(chat_id, None)
            salvar(RETOMADAS_PATH, dados)
        self._json(200, {"ok": True, "registros": lista})

    def _post_metas(self, req):
        # Meta é decisão de gestão: vendedor comum só vê
        if not self._eh_gerente():
            return self._json(403, {"erro": "só o gerente define metas"})
        mes, loja, vendedores = str(req.get("mes", "")), req.get("loja"), req.get("vendedores") or {}
        inteiro = lambda v, maximo: v is None or (isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= maximo)
        if (not RE_MES.match(mes) or not inteiro(loja, 100_000) or not isinstance(vendedores, dict) or len(vendedores) > 50
                or not all(isinstance(k, str) and 0 < len(k) <= 80 and inteiro(v, 10_000) for k, v in vendedores.items())):
            return self._json(400, {"erro": "metas inválidas"})
        meta = {"loja": loja, "vendedores": {k: v for k, v in vendedores.items() if v is not None},
                "por": self.usuario, "em": datetime.now().strftime("%Y-%m-%dT%H:%M")}
        with _lock:
            dados = carregar(METAS_PATH, {})
            auditar("metas", mes, self.usuario, dados.get(mes), meta)
            dados[mes] = meta
            salvar(METAS_PATH, dados)
        self._json(200, {"ok": True, "metas": dados})

    # ── contestação da avaliação do atendimento (spec 018, seção 4; LGPD art. 20: revisão humana) ──────────────────

    def _get_contestacoes(self):
        """O gerente vê todas; o login ligado a vendedor, só as dele; os outros, nenhuma."""
        with _lock:
            dados = avaliacao.validar_contestacoes(carregar(AVALIACAO_CONTESTACOES_PATH, {}))
        if self._eh_gerente():
            return self._json(200, dados)
        vendedor = usuarios_atuais().get(self.usuario, {}).get("vendedor")
        return self._json(200, {k: c for k, c in dados.items() if vendedor and c["vendedor"] == vendedor})

    def _evento_da_avaliacao(self, vendedor, evento_id):
        """O evento (das 2 últimas semanas, as que ainda podem ser contestadas) na entrada do vendedor no data.js."""
        entrada = ((self._dados_painel().get("avaliacao") or {}).get("vendedores") or {}).get(vendedor) or {}
        return next((e for e in entrada.get("eventos") or [] if isinstance(e, dict) and e.get("id") == evento_id
                     and e.get("vendedor") == vendedor), None)

    def _post_contestar(self, req):
        vendedor = usuarios_atuais().get(self.usuario, {}).get("vendedor")
        if not vendedor:
            return self._json(403, {"erro": "só um login ligado a vendedor contesta um evento"})
        evento_id, motivo = req.get("evento"), req.get("motivo")
        if not isinstance(evento_id, str) or not re.fullmatch(r"[0-9a-f]{12}", evento_id):
            return self._json(400, {"erro": "evento inválido"})
        if not isinstance(motivo, str) or not motivo.strip() or len(motivo) > avaliacao.TEXTO_MAX:
            return self._json(400, {"erro": f"escreva o motivo em até {avaliacao.TEXTO_MAX} caracteres"})
        evento = self._evento_da_avaliacao(vendedor, evento_id)
        if evento is None:
            return self._json(404, {"erro": "evento não encontrado entre os seus das 2 últimas semanas"})
        agora = datetime.now()
        limpo = {k: v for k, v in evento.items() if k not in ("contestacao", "contestavel")}
        with _lock:
            dados = avaliacao.validar_contestacoes(carregar(AVALIACAO_CONTESTACOES_PATH, {}))
            if any(c["evento"] == evento_id and c["vendedor"] == vendedor for c in dados.values()):
                return self._json(409, {"erro": "este evento já foi contestado"})
            if not avaliacao.contestavel(limpo, agora):
                return self._json(409, {"erro": "este evento não pode ser contestado (sem falta ou fora do prazo de "
                                                f"{avaliacao.CONTESTACAO_DIAS} dias depois de a semana fechar)"})
            limite = (agora - timedelta(days=CONTESTACAO_RETENCAO_DIAS)).strftime("%Y-%m-%dT%H:%M")
            dados = {k: c for k, c in dados.items() if c["status"] == "pendente" or c["criado_em"] >= limite}
            cid = "c" + secrets.token_hex(6)
            registro = {"evento": evento_id, "vendedor": vendedor, "motivo": motivo.strip(),
                        "criado_em": agora.strftime("%Y-%m-%dT%H:%M"), "status": "pendente", "decidido_por": None,
                        "decidido_em": None, "nota": ""}
            dados[cid] = registro
            auditar("avaliacao_contestacao", evento_id, self.usuario, None, contestacao_para_auditoria({"id": cid, **registro}))
            salvar(AVALIACAO_CONTESTACOES_PATH, dados)
        self._json(200, {"ok": True, "id": cid, "contestacao": registro})

    def _post_decidir(self, req):
        if not self._eh_gerente():
            return self._json(403, {"erro": "só o gerente decide a contestação"})
        cid, decisao, nota = req.get("id"), req.get("decisao"), req.get("nota")
        if not isinstance(cid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", cid) or decisao not in ("aceita", "recusada"):
            return self._json(400, {"erro": "pedido inválido"})
        if nota is not None and (not isinstance(nota, str) or len(nota) > avaliacao.TEXTO_MAX):
            return self._json(400, {"erro": f"a nota tem no máximo {avaliacao.TEXTO_MAX} caracteres"})
        agora = datetime.now().strftime("%Y-%m-%dT%H:%M")
        meu_vendedor = usuarios_atuais().get(self.usuario, {}).get("vendedor")   # fora da trava: usuarios_atuais usa a _lock
        with _lock:
            dados = avaliacao.validar_contestacoes(carregar(AVALIACAO_CONTESTACOES_PATH, {}))
            antes = dados.get(cid)
            if antes is None:
                return self._json(404, {"erro": "contestação não encontrada"})
            if antes["status"] != "pendente":
                return self._json(409, {"erro": "esta contestação já foi decidida"})
            # Revisão humana é de outra pessoa (LGPD art. 20): o gerente que também atende não decide o próprio pedido
            if meu_vendedor and antes["vendedor"] == meu_vendedor:
                return self._json(403, {"erro": "a contestação é sua: outro gerente decide"})
            depois = dict(antes, status=decisao, decidido_por=self.usuario, decidido_em=agora, nota=(nota or "").strip())
            dados[cid] = depois
            auditar("avaliacao_decisao", antes["evento"], self.usuario, contestacao_para_auditoria({"id": cid, **antes}),
                    contestacao_para_auditoria({"id": cid, **depois}))
            salvar(AVALIACAO_CONTESTACOES_PATH, dados)
        self._json(200, {"ok": True, "contestacao": depois,
                         "aviso": "vale na próxima atualização do painel (a semana corrigida fica marcada)"})

    def _post_vendedores(self, req):
        """Liga/desliga um vendedor (quem saiu da loja deixa de aparecer nos rankings e no placar; as
        conversas dele continuam nos números da loja). Decisão de gestão: só o gerente."""
        if not self._eh_gerente():
            return self._json(403, {"erro": "só o gerente liga e desliga vendedores"})
        vendedor, ativo = req.get("vendedor"), req.get("ativo")
        if not isinstance(vendedor, str) or not 0 < len(vendedor.strip()) <= 80 or not isinstance(ativo, bool):
            return self._json(400, {"erro": "vendedor inválido"})
        vendedor = vendedor.strip()
        agora = datetime.now()
        with _lock:
            dados = carregar(VENDEDORES_INATIVOS_PATH, {})
            antes = dados.get(vendedor)
            if ativo:
                dados.pop(vendedor, None)
            elif antes is None:
                if len(dados) >= 200:
                    return self._json(400, {"erro": "lista de desligados cheia"})
                dados[vendedor] = {"desde": agora.strftime("%Y-%m-%d"), "por": self.usuario, "em": agora.strftime("%Y-%m-%dT%H:%M")}
            if dados.get(vendedor) != antes:   # ligar quem já está ligado não é mudança: sem ruído na auditoria
                auditar("vendedor_ativo", vendedor, self.usuario, antes, dados.get(vendedor))
                salvar(VENDEDORES_INATIVOS_PATH, dados)
        # Desligar o vendedor não tira o acesso dele ao painel: avisa se ainda há login ligado a ele
        logins = [] if ativo else sorted(n for n, u in usuarios_atuais().items() if u.get("vendedor") == vendedor)
        self._json(200, {"ok": True, "inativos": dados, "logins_ligados": logins})

    def _get_venda_unica(self, caminho):
        """Venda única (spec 016, item 3), só o gerente. Nenhuma das duas leva nome, telefone ou valor."""
        if not self._eh_gerente():
            return self._json(403, {"erro": "Somente o gerente consulta as vendas confirmadas."})
        params = parse_qs(urlparse(self.path).query)
        if any(len(v) != 1 for v in params.values()):
            return self._json(400, {"erro": "Filtros repetidos."})
        with _lock:
            vendas = carregar(VENDAS_PATH, {})
        try:
            if caminho == "/api/vendas/confirmadas":
                return self._json(200, venda_unica.confirmadas(vendas, dados_painel().get("conversas"), chave_telefones(),
                                                                vendas_rm.impressao, (params.get("desde") or [None])[0]))
            mes = (params.get("mes") or [datetime.now().strftime("%Y-%m")])[0]
            return self._json(200, venda_unica.conferencia(vendas, vendas_rm_locais(), mes))
        except ValueError:
            return self._json(400, {"erro": "Use desde=AAAA-MM-DD ou mes=AAAA-MM."})

    def _post_venda(self, chat_id, req, agora):
        status = req.get("status")
        venda = None
        if status == "confirmada":
            moto, dia = texto(req.get("moto"), 120), str(req.get("data") or "")
            valor = req.get("valor")
            if not moto or not RE_DIA.match(dia):
                return self._json(400, {"erro": "informe a moto e a data da venda"})
            if valor is not None and (isinstance(valor, bool) or not isinstance(valor, (int, float)) or not 0 < valor < 10_000_000):
                return self._json(400, {"erro": "valor inválido"})
            try:
                codigo = venda_unica.codigo_valido(req.get("codigo"))   # código MR da moto (spec 016, item 3)
            except ValueError:
                return self._json(400, {"erro": "código da moto inválido: use MR e 5 números (ex.: MR21001)"})
            venda = {"status": status, "moto": moto, "codigo": codigo, "valor": valor, "data": dia,
                     "vendedor": texto(req.get("vendedor"), 80), "obs": texto(req.get("obs"), 300), "por": self.usuario,
                     "em": agora}
        elif status == "negada":
            venda = {"status": status, "obs": texto(req.get("obs"), 300), "por": self.usuario, "em": agora}
        elif status is not None:
            return self._json(400, {"erro": "status inválido"})
        with _lock:
            dados = carregar(VENDAS_PATH, {})
            if venda is None and chat_id not in dados:
                return self._json(200, {"ok": True, "venda": None})   # nada a apagar: não regrava nem audita
            auditar("venda", chat_id, self.usuario, dados.get(chat_id), venda)
            if venda:
                dados[chat_id] = venda
            else:
                dados.pop(chat_id, None)
            salvar(VENDAS_PATH, dados)
        self._json(200, {"ok": True, "venda": venda})


class LogRotativo:
    """Arquivo de log que passa para .1 ao chegar em LOG_MAX_BYTES, também com o servidor rodando
    há semanas (antes só trocava ao iniciar)."""

    ESPERA_NOVA_ROTACAO = 60   # segundos até tentar girar de novo quando a troca falhou

    def __init__(self, caminho):
        self.caminho = caminho
        self.trava = threading.Lock()
        self.proxima_rotacao = 0.0
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        self.f = open(caminho, "a", encoding="utf-8", buffering=1)

    def write(self, texto):
        with self.trava:
            if self.f.tell() > LOG_MAX_BYTES and time.monotonic() >= self.proxima_rotacao:
                self.f.close()
                try:
                    os.replace(self.caminho, self.caminho + ".1")
                except OSError:
                    # Outro programa com o .log ou o .1 aberto (Windows): segue no mesmo arquivo. Antes o arquivo
                    # ficava fechado e toda resposta e a vigia caíam no print seguinte (auditoria run-2, 2026-10-23).
                    self.proxima_rotacao = time.monotonic() + self.ESPERA_NOVA_ROTACAO
                self.f = open(self.caminho, "a", encoding="utf-8", buffering=1)
            return self.f.write(texto)

    def flush(self):
        with self.trava:
            self.f.flush()


def enderecos_locais():
    """(rótulo, ip) da rede da loja e do Tailscale. Ignora adaptadores virtuais que não são rede de verdade
    (ex.: o "Topaz Loopback" do módulo de segurança de banco anuncia um IP público)."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    saida = []
    for ip in sorted(ips):
        end = ipaddress.ip_address(ip)
        if end in ipaddress.ip_network("100.64.0.0/10"):
            saida.append(("Pelo Tailscale:  ", ip))
        elif end.is_private and not end.is_loopback and not end.is_link_local:
            saida.append(("Na rede local:   ", ip))
    return saida


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")   # console do Windows às vezes não mostra ✅ → ⚠️ etc.
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Servidor do painel MR Motos")
    ap.add_argument("--porta", type=int, default=8080)
    ap.add_argument("--so-local", action="store_true", help="aceita conexões só deste computador")
    ap.add_argument("--sem-senha", action="store_true", help="dispensa login (só com --so-local, para testes)")
    ap.add_argument("--sem-vigia", action="store_true", help="não roda o atualizar.py quando um CSV cair em raw/")
    ap.add_argument("--log", action="store_true", help="grava a saída em dados/servidor.log (para rodar sem janela)")
    ap.add_argument("--criar-usuario", metavar="NOME")
    ap.add_argument("--convidar-usuario", metavar="NOME", help="cria um convite: ela mesma escolhe a senha pela URL "
                     "(serve também para redefinir a senha de quem já tem login; a antiga continua valendo até o link ser usado)")
    ap.add_argument("--dias-convite", type=int, default=CONVITE_DIAS_PADRAO, metavar="N", help=f"validade do link, em dias (padrão {CONVITE_DIAS_PADRAO})")
    ap.add_argument("--vendedor", help="com --criar-usuario ou --convidar-usuario: liga o login a um vendedor (parte do nome basta)")
    ap.add_argument("--vincular", nargs=2, metavar=("USUARIO", "VENDEDOR"), help="liga um login existente a um vendedor ('-' desliga)")
    ap.add_argument("--listar-usuarios", action="store_true")
    ap.add_argument("--remover-usuario", metavar="NOME")
    ap.add_argument('--escopo', nargs=2, metavar=('USUARIO', 'carteira|equipe'), help='restringe um login à carteira no servidor ou libera a equipe')
    ap.add_argument('--gerente', nargs=2, metavar=('USUARIO', 'sim|nao'),
                    help='marca (ou desmarca) um login como gerente: metas, vendedores, transferência e a loja toda')
    args = ap.parse_args()

    if args.gerente:
        nome, valor = args.gerente
        usuarios = carregar(USUARIOS_PATH, {})
        if nome not in usuarios or valor not in ('sim', 'nao'):
            sys.exit('Informe um usuário existente e sim ou nao.')
        if valor == 'sim':
            usuarios[nome]['gerente'] = True
        else:
            usuarios[nome].pop('gerente', None)
        salvar(USUARIOS_PATH, usuarios)
        aviso = ' (o login do dono continua gerente pelo nome)' if nome == DONO and valor == 'nao' else ''
        print(f"{nome}: {'gerente' if valor == 'sim' else 'não é gerente'}{aviso}. Vale na hora, sem reiniciar.")
        return

    if args.escopo:
        nome, escopo = args.escopo
        usuarios = carregar(USUARIOS_PATH, {})
        if nome not in usuarios or escopo not in ('carteira', 'equipe'):
            sys.exit('Informe um usuário existente e escopo carteira ou equipe.')
        if escopo == 'carteira' and not usuarios[nome].get('vendedor'):
            sys.exit('Vincule o usuário a um vendedor antes de restringir a carteira.')
        usuarios[nome]['escopo'] = escopo
        salvar(USUARIOS_PATH, usuarios)
        print(f'Escopo de {nome}: {escopo}. Recarregue o painel para aplicar a carteira.')
        return

    if args.criar_usuario:
        return criar_usuario(args.criar_usuario, args.vendedor)
    if args.convidar_usuario:
        return convidar_usuario(args.convidar_usuario, args.vendedor, dias=args.dias_convite, porta=args.porta)
    if args.vincular:
        return vincular(*args.vincular)
    if args.listar_usuarios:
        return listar_usuarios()
    if args.remover_usuario:
        return remover_usuario(args.remover_usuario)

    if args.log:
        # Rodando sem janela (tarefa do Windows): saída num arquivo, trocado por .1 a cada 5 MB
        sys.stdout = sys.stderr = LogRotativo(os.path.join(BASE, "dados", "servidor.log"))
        print(f"\n=== {datetime.now():%d/%m/%Y %H:%M:%S} servidor iniciado ===")

    if args.sem_senha and not args.so_local:
        sys.exit("--sem-senha só é permitido junto com --so-local.")
    PainelHandler.sem_senha = args.sem_senha
    usuarios = usuarios_atuais()
    if not usuarios and not args.sem_senha:
        # Sobe mesmo assim (ninguém entra até existir um login): usuário novo vale na hora, sem reiniciar
        print("⚠️  Nenhum usuário cadastrado ainda: ninguém consegue entrar. Crie com:  python servidor.py --criar-usuario seu_nome")
    migrar_retomados()

    host = "127.0.0.1" if args.so_local else "0.0.0.0"
    srv = ServidorPainel((host, args.porta), PainelHandler)
    print(f"Painel no ar (Ctrl+C para parar). Usuários: {', '.join(usuarios) or ('— (sem senha)' if args.sem_senha else 'nenhum ainda')}")
    print(f"  Neste computador: http://localhost:{args.porta}")
    if not args.so_local:
        for rotulo, ip in enderecos_locais():
            print(f"  {rotulo} http://{ip}:{args.porta}")
    parar_vigia = threading.Event()
    if not args.sem_vigia:
        # Processa sozinho as exportações salvas em raw/ (os links de áudio expiram em 10 min)
        threading.Thread(target=vigiar.vigiar, args=(parar_vigia,), kwargs={"avisar": lambda m: print(m, flush=True)},
                         daemon=True).start()
        if dossie_motor.ATIVO:
            # Mantém o sistema de Dossiê ligado e em dia: é dele que vem o estoque de agora
            threading.Thread(target=dossie_motor.manter, args=(parar_vigia,), kwargs={"avisar": lambda m: print(m, flush=True)},
                             daemon=True).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor parado.")


if __name__ == "__main__":
    main()

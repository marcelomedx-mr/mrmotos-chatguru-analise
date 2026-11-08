# -*- coding: utf-8 -*-
"""
backup.py — cópia criptografada (7-Zip, AES-256) do que não dá para recriar.

    python backup.py              # faz o backup agora
    python backup.py --se-vencido # só se o último tiver mais de 7 dias (o atualizar.py usa este)
    python backup.py --listar     # mostra os backups existentes

O que entra: exportações do ChatGuru (csv_processados/), classificações da IA e transcrições
(foram pagas), áudios (os links expiram: não dá para baixar de novo), retomados do time,
logins do painel, estoque e seu histórico, retomadas registradas, vendas confirmadas e a auditoria
das mudanças. O que o pipeline recria sozinho (conversas_processadas.json,
analise_completa.json, dashboard/data.js) fica de fora. O banco do Painel (dados/painel.db, spec 016) entra por
uma cópia consistente feita pela API de backup do SQLite (adicionar_banco).

Configuração (variáveis de ambiente do usuário, via setx):
    MRMOTOS_BACKUP_SENHA    senha do arquivo — OBRIGATÓRIA. Sem ela o backup não abre: guarde num cofre de senhas.
    MRMOTOS_BACKUP_DESTINO  pasta de destino (padrão: E:\\Backups MR Motos ChatGuru, o disco "MED - Backup")

    MRMOTOS_BACKUP_DESTINO_SECUNDARIO  segunda pasta (opcional), com a mesma poda do principal

Para restaurar: abra o .7z com o 7-Zip, digite a senha e extraia na pasta do projeto. Depois rode
`python scripts/excluir_titular.py --reaplicar --executar` com o dados/exclusoes_titulares.jsonl mais novo (LGPD).

Segurança (auditoria 015, 01/11/2026):
  - a senha vai ao 7-Zip pela entrada padrão, não pela linha de comando (T-09);
  - a pasta em claro do teste (scratch/restauracao-*) nasce com uma marca de posse; no começo do teste seguinte, as
    sobras marcadas de testes que caíram são apagadas; sem marca, ficam e são avisadas (T-11);
  - a poda (principal e secundário, P-06) só apaga numa pasta com a marca MARCA_DESTINO do backup.py, arquivo comum
    com o nome no padrão; senão recusa e avisa (T-12). Pasta que já existia: `python backup.py --adotar-destino`.
"""

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DESTINO_PADRAO = r"E:\Backups MR Motos ChatGuru"
MANTER = 8                      # quantos backups antigos guardar
INTERVALO = timedelta(days=7)   # para --se-vencido
PREFIXO = "mrmotos_chatguru_"
PADRAO = re.compile(r"^mrmotos_chatguru_\d{4}-\d{2}-\d{2}_\d{4}\.7z$")   # o nome que fazer_backup grava

# Posse (auditoria T-11 e T-12): o script só apaga o que ele mesmo marcou como seu
DONO = "backup.py"
MARCA_DESTINO = ".mrmotos-backup"        # na pasta de destino (principal e secundário)
MARCA_TEMP = ".mrmotos-backup-temp"      # dentro de cada scratch/restauracao-*
SOBRA = re.compile(r"^restauracao-[A-Za-z0-9_]+$")
SOBRA_VIVA_HORAS = 24

# Módulos da raiz que o 01 e o 03 importam: entram no backup e na reconstrução isolada
MODULOS_PIPELINE = ('operacao_local.py', 'estoque_central.py', 'vendas_rm.py', 'armazem.py', 'revisao_classificacao.py',
                    'gamificacao.py', 'avaliacao.py', 'inteligencia.py', 'historico_ia.py', 'custos_ia.py')

# Caminhos relativos à pasta do projeto
INCLUIR = [
    'scripts', 'dashboard', 'atualizar.py', 'vigiar.py', 'servidor.py', *MODULOS_PIPELINE, 'dossie_motor.py',
    'backup.py', 'iniciar_com_windows.py', 'COMO_USAR.md', 'requirements.txt',
    # módulos da raiz que o servidor.py e os scripts importam (sem eles, um servidor restaurado só do .7z não abre)
    'acesso_cloudflare.py', 'instagram_estoque.py', 'midia_segura.py', 'saude_geral.py', 'venda_unica.py',
    'visitas_site.py', 'servidor_sandbox.py',
    'raw',
    "csv_processados",
    os.path.join("dados", "classificacao_ia.json"),
    os.path.join("dados", "transcricoes.json"),
    os.path.join("dados", "audios"),
    os.path.join("dados", "retomados.json"),
    os.path.join("dados", "retomadas.json"),
    os.path.join("dados", "vendas.json"),
    os.path.join("dados", "revisao_classificacao.json"),   # vereditos dos revisores: não dá para refazer sem reler tudo
    os.path.join("dados", "painel_usuarios.json"),
    os.path.join("dados", "estoque.json"),
    os.path.join("dados", "estoque_historico.json"),   # dias em estoque e preços: não dá para reconstruir
    os.path.join("dados", "registros_log.jsonl"),       # auditoria de vendas, retomadas e metas
    os.path.join("dados", "vendas_rm.json"),            # vendas do RevendaMais (o Gmail só é relido nos últimos meses)
    os.path.join("dados", "chave_telefones.bin"),       # sem ela, as impressões de telefone acima não servem mais
    os.path.join("dados", "vendas_ligadas.json"),       # vendas ligadas pelo nome e revisadas (scripts/ligar_vendas_rm.py)
    os.path.join("dados", "vendas_rm_variantes.json"),  # variações do número do e-mail (só se refazem relendo o Gmail)
    os.path.join("dados", "metas.json"),
    os.path.join("dados", "vendedores_inativos.json"),
    os.path.join('dados', 'ajustes_leads.json'),
    os.path.join('dados', 'uso_tokens.jsonl'),
    os.path.join('dados', 'operacao_config.json'),
    os.path.join('dados', 'exclusoes_titulares.jsonl'),   # pedidos de exclusão (só impressões): reaplicar ao restaurar
    os.path.join('dados', 'gamificacao_estado.json'),   # jogo do atendimento: semanas fechadas e sequências não se refazem
    os.path.join('dados', 'gamificacao_config.json'),
    os.path.join('dados', 'folgas.json'),               # escala do jogo (folgas registradas pelo gerente)
    os.path.join('dados', 'horario_loja.json'),         # horário da loja por versão (spec 019): as semanas passadas usam o delas
    os.path.join('dados', 'mensagens_copiadas.jsonl'),  # "copiou a mensagem sugerida" (spec 019), sem texto: não se refaz
    # avaliação do atendimento (spec 018): 12 semanas congeladas, contestações e o mapa de nomes que o gerente edita
    os.path.join('dados', 'avaliacao_estado.json'),
    os.path.join('dados', 'avaliacao_contestacoes.json'),
    os.path.join('dados', 'vendedores_nomes.json'),
    # inteligência comercial (spec 019, frente G): a foto das 8h da fila (não se refaz: a fila muda) e o registro de
    # mensagens copiadas no painel (gravado pelo servidor)
    os.path.join('dados', 'inteligencia_estado.json'),
    os.path.join('dados', 'mensagens_copiadas.json'),
]


# ---------- posse (auditoria T-11 e T-12) ----------

def _ler_json(caminho):
    try:
        with open(caminho, encoding='utf-8') as f:
            dados = json.load(f)
        return dados if isinstance(dados, dict) else {}
    except (OSError, ValueError):
        return {}


def _e_link(caminho):
    isjunction = getattr(os.path, 'isjunction', None)
    return os.path.islink(caminho) or bool(isjunction and isjunction(caminho))


def _abs(caminho):
    return os.path.normcase(os.path.abspath(caminho))


def marcar_destino(destino, motivo):
    with open(os.path.join(destino, MARCA_DESTINO), 'w', encoding='utf-8') as f:
        json.dump({'dono': DONO, 'pasta': os.path.abspath(destino), 'motivo': motivo,
                   'criado_em': datetime.now().astimezone().isoformat(timespec='seconds')}, f, ensure_ascii=False)


def _marca_valida(destino):
    marca = os.path.join(destino, MARCA_DESTINO)
    return os.path.isfile(marca) and not _e_link(marca) and _ler_json(marca).get('dono') == DONO


def preparar_destino(destino):
    """Cria a pasta; se ela é nova ou está vazia, grava a marca de posse. Pasta com conteúdo: só à mão."""
    try:
        nova = not os.path.exists(destino) or not os.listdir(destino)
    except OSError:
        nova = False
    os.makedirs(destino, exist_ok=True)
    if nova and not os.path.exists(os.path.join(destino, MARCA_DESTINO)):
        marcar_destino(destino, 'pasta nova criada pelo backup.py')


def _recusa_apagar(destino, arquivo):
    """Motivo para NÃO apagar, ou None: raiz permitida (pasta com a marca, nunca a raiz de um disco),
    profundidade (arquivo direto da pasta) e posse (a marca, lida agora, antes de apagar)."""
    raiz = _abs(destino)
    if os.path.dirname(raiz) == raiz:
        return 'o destino é a raiz de um disco'
    if _e_link(destino):
        return 'o destino é um link'
    if not _marca_valida(destino):
        return f'a pasta não tem a marca {MARCA_DESTINO} do backup.py (rode: python backup.py --adotar-destino)'
    if _abs(os.path.dirname(arquivo)) != raiz:
        return 'fora da pasta de destino'
    if not PADRAO.match(os.path.basename(arquivo)):
        return 'nome fora do padrão'
    if _e_link(arquivo) or not os.path.isfile(arquivo):
        return 'não é um arquivo comum'
    return None


def podar(destino):
    """(apagados, recusados): mantém os MANTER mais novos, cada apagamento pela regra de posse."""
    apagados = recusados = 0
    nomes = sorted(n for n in os.listdir(destino) if PADRAO.match(n)) if os.path.isdir(destino) else []
    for nome in nomes[:-MANTER]:
        arquivo = os.path.join(destino, nome)
        motivo = _recusa_apagar(destino, arquivo)
        if motivo:
            recusados += 1
            print(f'⚠️  Rodízio recusado para {nome}: {motivo}')
            continue
        os.remove(arquivo)
        apagados += 1
    return apagados, recusados


def _processo_vivo(pid):
    """Sem os.kill no Windows (lá ele encerra o processo). Na dúvida, vivo."""
    if pid == os.getpid():
        return True
    if sys.platform == 'win32':
        import ctypes
        k = ctypes.WinDLL('kernel32', use_last_error=True)
        h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5     # acesso negado: existe
        try:
            codigo = ctypes.c_ulong()
            return bool(k.GetExitCodeProcess(h, ctypes.byref(codigo))) and codigo.value == 259  # STILL_ACTIVE
        finally:
            k.CloseHandle(h)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OverflowError):
        return True
    return True


def _recusa_sobra(item):
    if _e_link(item) or not os.path.isdir(item):
        return 'não é uma pasta comum'
    dados = _ler_json(os.path.join(item, MARCA_TEMP))
    if dados.get('dono') != DONO or not isinstance(dados.get('pid'), int):
        return 'sem a marca de posse do backup.py (apagar à mão depois de conferir)'
    if _processo_vivo(dados['pid']):
        try:
            idade = (datetime.now() - datetime.fromisoformat(dados.get('criado_em', ''))).total_seconds()
        except (TypeError, ValueError):
            idade = 0
        if idade < SOBRA_VIVA_HORAS * 3600:
            return 'em uso por outra execução'
    return None


def limpar_sobras():
    """Apaga as cópias em claro que um teste de restauração que caiu deixou em scratch/ (T-11): só o nível 1, só o
    prefixo do script e só com a marca que ele grava. O rmtree não segue link nem junction (Python 3.8+)."""
    scratch = os.path.join(BASE, 'scratch')
    apagadas = recusadas = 0
    if not os.path.isdir(scratch):
        return {'apagadas': 0, 'recusadas': 0}
    for nome in sorted(os.listdir(scratch)):
        if not SOBRA.match(nome):
            continue
        item = os.path.join(scratch, nome)
        motivo = _recusa_sobra(item)
        if motivo is None:
            try:
                shutil.rmtree(item)
                apagadas += 1
                continue
            except OSError as erro:
                motivo = f'não consegui apagar ({type(erro).__name__})'
        recusadas += 1
        print(f'⚠️  Sobra em claro scratch/{nome} não apagada: {motivo}')
    return {'apagadas': apagadas, 'recusadas': recusadas}


# ---------- 7-Zip (auditoria T-09) ----------

def _pagina_oem():
    if sys.platform == 'win32':
        import ctypes
        return f'cp{ctypes.windll.kernel32.GetOEMCP()}'
    return 'utf-8'


def rodar_7zip(sete_zip, senha, argumentos, **kw):
    """A senha vai pela entrada padrão, na página de código OEM (como o 7-Zip 26.04 lê, também sem console):
    ao criar ("a"), `-p` sem valor faz o 7-Zip pedir; ao abrir, sem `-p` (vazio seria "senha vazia").
    Senha com caractere fora da página OEM: linha de comando, como antes."""
    try:
        entrada = (senha + '\n').encode(_pagina_oem())
        chave = ['-p'] if argumentos[0] == 'a' else []
    except (UnicodeEncodeError, LookupError):
        entrada, chave = b'', [f'-p{senha}']
    r = subprocess.run([sete_zip, argumentos[0], *chave, *argumentos[1:]], input=entrada, capture_output=True,
                       creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0), **kw)
    return subprocess.CompletedProcess(r.args, r.returncode, (r.stdout or b'').decode('utf-8', errors='replace'),
                                       (r.stderr or b'').decode('utf-8', errors='replace'))


def validar_restaurado(pasta):
    """Lê os dados restaurados; não substitui nada na produção."""
    caminho = os.path.join(pasta, 'dados', 'classificacao_ia.json')
    with open(caminho, encoding='utf-8') as f:
        cache = json.load(f)
    if not isinstance(cache, dict) or any(not isinstance(v, dict) or not isinstance(v.get('classificacao'), dict) for v in cache.values()):
        raise ValueError('Cache de IA restaurado está incompleto.')
    for nome in ('transcricoes.json', 'painel_usuarios.json', 'retomadas.json', 'vendas.json', 'ajustes_leads.json'):
        path = os.path.join(pasta, 'dados', nome)
        if os.path.exists(path):
            with open(path, encoding='utf-8') as f:
                if not isinstance(json.load(f), dict):
                    raise ValueError(f'{nome} restaurado é inválido.')
    banco = os.path.join(pasta, 'dados', 'painel.db')
    if os.path.exists(banco):   # spec 016, etapa 7d: o banco do Painel restaurado precisa abrir inteiro
        conn = sqlite3.connect(banco)
        try:
            if conn.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('painel.db restaurado não passou na conferência do SQLite.')
        finally:
            conn.close()
    return len(cache)


def testar_restauracao(arquivo, senha, sete_zip):
    """Extrai em pasta isolada e reconstrói o painel com o código local, sem nenhuma API."""
    listar_arq = rodar_7zip(sete_zip, senha, ['l', '-slt', '-ba', arquivo])
    if listar_arq.returncode:
        raise ValueError('Não foi possível ler o backup com a senha configurada.')
    for linha in listar_arq.stdout.splitlines():
        if linha.startswith(('Symbolic Link = ', 'Hard Link = ')):
            raise ValueError('Backup contém links; restauração recusada.')
        if linha.startswith('Path = '):
            p = linha[7:].replace('\\', '/')
            if p.startswith('/') or ':' in p or '..' in p.split('/'):
                raise ValueError('Backup contém caminho fora da pasta isolada.')
    scratch = os.path.join(BASE, 'scratch')
    os.makedirs(scratch, exist_ok=True)
    limpar_sobras()   # um teste anterior que caiu deixou tudo em claro em scratch/ (T-11)
    with tempfile.TemporaryDirectory(prefix='restauracao-', dir=scratch) as pasta:
        with open(os.path.join(pasta, MARCA_TEMP), 'w', encoding='utf-8') as f:
            json.dump({'dono': DONO, 'pid': os.getpid(), 'criado_em': datetime.now().isoformat(timespec='seconds')}, f)
        r = rodar_7zip(sete_zip, senha, ['x', '-y', f'-o{pasta}', arquivo])
        if r.returncode:
            raise ValueError('A extração isolada do backup falhou.')
        quantidade = validar_restaurado(pasta)
        ignorar = shutil.ignore_patterns('__pycache__', 'data.js', 'mensagens.js', '*.tmp')
        for nome in ('scripts', 'dashboard'):
            shutil.copytree(os.path.join(BASE, nome), os.path.join(pasta, nome), dirs_exist_ok=True, ignore=ignorar)
        for nome in MODULOS_PIPELINE:
            shutil.copy2(os.path.join(BASE, nome), pasta)
        env = dict(os.environ, MRMOTOS_SEM_IA='1', PYTHONIOENCODING='utf-8')
        env.pop('MRMOTOS_ARQUIVOS_RAW', None)
        for script in ('01_preprocessar.py', '03_analisar_conversas.py'):
            r = subprocess.run([sys.executable, os.path.join(pasta, 'scripts', script)], cwd=pasta,
                               env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode:
                raise ValueError(f'Reconstrução local falhou em {script}; produção intacta.')
        with open(os.path.join(pasta, 'dashboard', 'data.js'), encoding='utf-8') as f:
            txt = f.read()
        dados = json.loads(txt[txt.index('{'):txt.rstrip().rstrip(';').rindex('}') + 1])
        if not dados.get('conversas'):
            raise ValueError('Painel restaurado não tem conversas.')
        resultado = {'testado_em': datetime.now().isoformat(timespec='seconds'), 'arquivo': os.path.basename(arquivo),
                     'classificacoes': quantidade, 'conversas': len(dados['conversas']), 'ok': True, 'chamadas_ia': 0}
    path = os.path.join(BASE, 'dados', 'backup_restauracao.json')
    with open(path + '.tmp', 'w', encoding='utf-8') as f:
        json.dump(resultado, f, ensure_ascii=False, indent=2)
    os.replace(path + '.tmp', path)
    print(f"✅ Restauração isolada conferida: {quantidade} análises, {resultado['conversas']} conversas no painel. Sem IA.")
    return resultado


def copiar_secundario(arquivo, destino):
    """Segunda cópia conferida pelo hash e, depois, a mesma poda do principal (P-06)."""
    if os.path.realpath(os.path.dirname(arquivo)) == os.path.realpath(destino):
        raise ValueError('O destino secundário precisa ser diferente do principal.')
    preparar_destino(destino)
    alvo = os.path.join(destino, os.path.basename(arquivo))
    shutil.copy2(arquivo, alvo + '.parcial')

    def digest(p):
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for bloco in iter(lambda: f.read(1024 * 1024), b''):
                h.update(bloco)
        return h.digest()
    if digest(arquivo) != digest(alvo + '.parcial'):
        raise ValueError('A cópia secundária não passou na conferência.')
    os.replace(alvo + '.parcial', alvo)
    print('✅ Segunda cópia criptografada conferida.')
    apagados, _ = podar(destino)
    if apagados:
        print(f"   {apagados} backup(s) antigo(s) removido(s) da segunda cópia; mantidos os {MANTER} mais recentes.")


def var_usuario(nome):
    """setx grava no registro do usuário; terminais abertos antes não enxergam a variável."""
    if os.environ.get(nome):
        return os.environ[nome]
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
                return winreg.QueryValueEx(k, nome)[0]
        except OSError:
            pass
    return None


def achar_7zip():
    for c in (shutil.which("7z"), r"C:\Program Files\7-Zip\7z.exe", r"C:\Program Files (x86)\7-Zip\7z.exe"):
        if c and os.path.exists(c):
            return c
    return None


def listar(destino):
    return sorted(glob.glob(os.path.join(destino, PREFIXO + "*.7z")))


def _armazem():
    """O armazem.py desta pasta (carregado pelo caminho: o backup também roda numa cópia isolada do projeto)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location('armazem_do_backup', os.path.join(BASE, 'armazem.py'))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def adicionar_banco(arquivo, senha, sete_zip):
    """dados/painel.db no backup (spec 016, etapa 7d). Copiar o arquivo direto, com o servidor gravando no WAL,
    pode levar um banco pela metade: a cópia sai pela API de backup do SQLite (conferida com integrity_check) numa
    pasta dentro de dados/, onde o banco já fica, entra no .7z como dados/painel.db e é apagada em seguida.
    Sem banco (chaves MRMOTOS_PAINEL_* nunca ligadas), não faz nada. Devolve o caminho no backup, ou None."""
    dados = os.path.join(BASE, 'dados')
    if not os.path.exists(os.path.join(dados, 'painel.db')):
        return None
    pasta = os.path.join(dados, '.copia-banco-backup')
    shutil.rmtree(pasta, ignore_errors=True)
    try:
        _armazem().copiar_banco(dados, os.path.join(pasta, 'dados', 'painel.db'))
        r = rodar_7zip(sete_zip, senha, ["a", "-t7z", "-mx=5", "-mhe=on", arquivo, os.path.join('dados', 'painel.db')],
                       cwd=pasta)
        if r.returncode != 0:
            raise ValueError(f"7-Zip falhou ao juntar o painel.db (código {r.returncode})")
    finally:
        shutil.rmtree(pasta, ignore_errors=True)
    return os.path.join('dados', 'painel.db')


def fazer_backup(destino, senha, sete_zip):
    itens = [p for p in INCLUIR if os.path.exists(os.path.join(BASE, p))]
    if not itens:
        sys.exit("Nada para copiar.")
    preparar_destino(destino)
    nome = os.path.join(destino, f"{PREFIXO}{datetime.now():%Y-%m-%d_%H%M}.7z")
    temporario = nome + ".parcial"

    # A lista de arquivos vai por arquivo e a senha pela entrada padrão (nada disso na linha de comando);
    # -mhe=on criptografa também os nomes dos arquivos
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as lista:
        lista.write("\n".join(itens))
    try:
        r = rodar_7zip(sete_zip, senha, ["a", "-t7z", "-mx=5", "-mhe=on", temporario, f"@{lista.name}"], cwd=BASE)
        if r.returncode != 0:
            if os.path.exists(temporario):
                os.remove(temporario)
            sys.exit(f"❌ 7-Zip falhou (código {r.returncode}):\n{(r.stderr or r.stdout)[-800:]}")
        try:
            banco = adicionar_banco(temporario, senha, sete_zip)
        except (ValueError, OSError, sqlite3.Error) as erro:
            os.remove(temporario)
            sys.exit(f"❌ A cópia do banco do Painel (painel.db) falhou ({type(erro).__name__}); nada foi substituído.")
        if banco:
            itens.append(banco)
        # Confere se o arquivo abre com a senha antes de considerar o backup feito
        t = rodar_7zip(sete_zip, senha, ["t", temporario])
        if t.returncode != 0:
            os.remove(temporario)
            sys.exit("❌ O arquivo criado não passou no teste de integridade; nada foi substituído.")
        os.replace(temporario, nome)
    finally:
        os.remove(lista.name)

    print(f"✅ Backup criado e conferido: {nome} ({os.path.getsize(nome) / 1e6:.0f} MB)")
    print(f"   Conteúdo: {', '.join(itens)}")
    # A rodada semanal também prova que os dados restaurados conseguem gerar o painel.
    # Só depois desse teste é permitido eliminar os backups mais antigos.
    testar_restauracao(nome, senha, sete_zip)
    apagados, _ = podar(destino)
    if apagados:
        print(f"   {apagados} backup(s) antigo(s) removido(s); mantidos os {MANTER} mais recentes.")
    secundario = var_usuario('MRMOTOS_BACKUP_DESTINO_SECUNDARIO')
    if secundario:
        copiar_secundario(nome, secundario)
    return nome


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    ap = argparse.ArgumentParser(description="Backup criptografado dos dados do painel")
    ap.add_argument("--se-vencido", action="store_true", help="só faz se o último backup tiver mais de 7 dias")
    ap.add_argument("--listar", action="store_true")
    ap.add_argument("--destino")
    ap.add_argument('--testar-restauracao', action='store_true', help='extrai o último backup e reconstrói o painel em pasta isolada, sem API')
    ap.add_argument('--adotar-destino', action='store_true',
                    help='marca as pastas de destino (principal e secundária) como do backup, para a poda poder apagar')
    args = ap.parse_args()

    destino = args.destino or var_usuario("MRMOTOS_BACKUP_DESTINO") or DESTINO_PADRAO
    if args.adotar_destino:
        for pasta in (destino, var_usuario('MRMOTOS_BACKUP_DESTINO_SECUNDARIO')):
            if not pasta:
                continue
            if not os.path.isdir(pasta):
                print(f"⚠️  {pasta} não existe; nada marcado.")
                continue
            if not _marca_valida(pasta):
                marcar_destino(pasta, 'adotada à mão com --adotar-destino')
            copias = len([n for n in os.listdir(pasta) if PADRAO.match(n)])
            print(f"✅ {pasta} marcada como destino do backup ({copias} cópia(s)).")
        return
    if args.listar:
        for b in listar(destino):
            print(f"{os.path.basename(b)}  {os.path.getsize(b) / 1e6:.0f} MB")
        return

    # Códigos de saída que o atualizar.py mostra como aviso: 2 = falta a senha, 3 = disco ausente
    if not os.path.isdir(os.path.splitdrive(destino)[0] + os.sep):
        print(f"⚠️  Destino indisponível ({destino}). O disco de backup está conectado?")
        sys.exit(3)
    if args.se_vencido and not args.testar_restauracao:
        existentes = listar(destino)
        if existentes and datetime.now() - datetime.fromtimestamp(os.path.getmtime(existentes[-1])) < INTERVALO:
            print(f"Backup em dia (último: {os.path.basename(existentes[-1])}).")
            return

    senha = var_usuario("MRMOTOS_BACKUP_SENHA")
    if not senha:
        print("⚠️  Defina a senha do backup antes (uma vez), num terminal:\n"
              '       setx MRMOTOS_BACKUP_SENHA "uma-senha-forte"\n'
              "   Guarde essa senha num cofre de senhas: sem ela o backup não abre.")
        sys.exit(2)
    sete_zip = achar_7zip()
    if not sete_zip:
        sys.exit("⚠️  7-Zip não encontrado. Instale em https://www.7-zip.org")
    if args.testar_restauracao:
        backups = listar(destino)
        if not backups:
            sys.exit('Nenhum backup para testar.')
        return testar_restauracao(backups[-1], senha, sete_zip)
    fazer_backup(destino, senha, sete_zip)


if __name__ == "__main__":
    main()

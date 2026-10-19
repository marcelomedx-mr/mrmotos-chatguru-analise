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
analise_completa.json, dashboard/data.js) fica de fora.

Configuração (variáveis de ambiente do usuário, via setx):
    MRMOTOS_BACKUP_SENHA    senha do arquivo — OBRIGATÓRIA. Sem ela o backup não abre: guarde num cofre de senhas.
    MRMOTOS_BACKUP_DESTINO  pasta de destino (padrão: E:\\Backups MR Motos ChatGuru, o disco "MED - Backup")

Para restaurar: abra o .7z com o 7-Zip, digite a senha e extraia na pasta do projeto.
"""

import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timedelta

BASE = os.path.dirname(os.path.abspath(__file__))
DESTINO_PADRAO = r"E:\Backups MR Motos ChatGuru"
MANTER = 8                      # quantos backups antigos guardar
INTERVALO = timedelta(days=7)   # para --se-vencido
PREFIXO = "mrmotos_chatguru_"

# Módulos da raiz que o 01 e o 03 importam: entram no backup e na reconstrução isolada
MODULOS_PIPELINE = ('operacao_local.py', 'estoque_central.py', 'vendas_rm.py')

# Caminhos relativos à pasta do projeto
INCLUIR = [
    'scripts', 'dashboard', 'atualizar.py', 'vigiar.py', 'servidor.py', *MODULOS_PIPELINE, 'dossie_motor.py', 'historico_ia.py', 'custos_ia.py',
    'backup.py', 'iniciar_com_windows.py', 'COMO_USAR.md', 'requirements.txt',
    'raw',
    "csv_processados",
    os.path.join("dados", "classificacao_ia.json"),
    os.path.join("dados", "transcricoes.json"),
    os.path.join("dados", "audios"),
    os.path.join("dados", "retomados.json"),
    os.path.join("dados", "retomadas.json"),
    os.path.join("dados", "vendas.json"),
    os.path.join("dados", "painel_usuarios.json"),
    os.path.join("dados", "estoque.json"),
    os.path.join("dados", "estoque_historico.json"),   # dias em estoque e preços: não dá para reconstruir
    os.path.join("dados", "registros_log.jsonl"),       # auditoria de vendas, retomadas e metas
    os.path.join("dados", "vendas_rm.json"),            # vendas do RevendaMais (o Gmail só é relido nos últimos meses)
    os.path.join("dados", "chave_telefones.bin"),       # sem ela, as impressões de telefone acima não servem mais
    os.path.join("dados", "metas.json"),
    os.path.join("dados", "vendedores_inativos.json"),
    os.path.join('dados', 'ajustes_leads.json'),
    os.path.join('dados', 'uso_tokens.jsonl'),
    os.path.join('dados', 'operacao_config.json'),
]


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
    return len(cache)


def testar_restauracao(arquivo, senha, sete_zip):
    """Extrai em pasta isolada e reconstrói o painel com o código local, sem nenhuma API."""
    listar_arq = subprocess.run([sete_zip, 'l', '-slt', '-ba', f'-p{senha}', arquivo],
                               capture_output=True, text=True, encoding='utf-8', errors='replace')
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
    with tempfile.TemporaryDirectory(prefix='restauracao-', dir=scratch) as pasta:
        r = subprocess.run([sete_zip, 'x', '-y', f'-p{senha}', f'-o{pasta}', arquivo],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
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
    if os.path.realpath(os.path.dirname(arquivo)) == os.path.realpath(destino):
        raise ValueError('O destino secundário precisa ser diferente do principal.')
    os.makedirs(destino, exist_ok=True)
    alvo = os.path.join(destino, os.path.basename(arquivo))
    shutil.copy2(arquivo, alvo + '.parcial')
    import hashlib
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


def fazer_backup(destino, senha, sete_zip):
    itens = [p for p in INCLUIR if os.path.exists(os.path.join(BASE, p))]
    if not itens:
        sys.exit("Nada para copiar.")
    os.makedirs(destino, exist_ok=True)
    nome = os.path.join(destino, f"{PREFIXO}{datetime.now():%Y-%m-%d_%H%M}.7z")
    temporario = nome + ".parcial"

    # A lista de arquivos vai por arquivo (não pela linha de comando) e a senha por -p;
    # -mhe=on criptografa também os nomes dos arquivos
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8") as lista:
        lista.write("\n".join(itens))
    try:
        r = subprocess.run([sete_zip, "a", "-t7z", "-mx=5", "-mhe=on", f"-p{senha}", temporario, f"@{lista.name}"],
                           cwd=BASE, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode != 0:
            if os.path.exists(temporario):
                os.remove(temporario)
            sys.exit(f"❌ 7-Zip falhou (código {r.returncode}):\n{(r.stderr or r.stdout)[-800:]}")
        # Confere se o arquivo abre com a senha antes de considerar o backup feito
        t = subprocess.run([sete_zip, "t", f"-p{senha}", temporario], capture_output=True, text=True, encoding="utf-8", errors="replace")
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
    antigos = listar(destino)[:-MANTER]
    for a in antigos:
        os.remove(a)
    if antigos:
        print(f"   {len(antigos)} backup(s) antigo(s) removido(s); mantidos os {MANTER} mais recentes.")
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
    args = ap.parse_args()

    destino = args.destino or var_usuario("MRMOTOS_BACKUP_DESTINO") or DESTINO_PADRAO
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

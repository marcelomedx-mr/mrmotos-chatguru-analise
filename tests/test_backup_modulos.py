import os
import re

from conftest import carregar


def test_restauracao_leva_todo_modulo_da_raiz_que_o_pipeline_importa(projeto):
    """Em 18/10 o 03 passou a importar vendas_rm.py, que o teste de restauração não copiava: o backup
    saiu, mas a rodada acusou 'backup falhou'. Todo módulo da raiz importado pelo 01 ou pelo 03 precisa
    estar no backup e na reconstrução isolada."""
    m = carregar(os.path.join(projeto, 'backup.py'))
    raiz = {n[:-3] for n in os.listdir(projeto) if n.endswith('.py')}
    importados = set()
    for script in ('01_preprocessar.py', '03_analisar_conversas.py'):
        with open(os.path.join(projeto, 'scripts', script), encoding='utf-8') as f:
            for linha in f:
                achou = re.match(r'\s*(?:import|from)\s+(\w+)', linha)
                if achou and achou.group(1) in raiz:
                    importados.add(achou.group(1) + '.py')
    assert importados, 'nenhum módulo da raiz encontrado: a busca do teste quebrou'
    assert importados <= set(m.MODULOS_PIPELINE)
    assert set(m.MODULOS_PIPELINE) <= set(m.INCLUIR)


def test_backup_leva_todo_modulo_python_da_raiz(projeto):
    """Em 08/11 o servidor.py importava visitas_site, saude_geral e acesso_cloudflare, e o 00_audios importava
    midia_segura, mas nenhum deles ia no .7z: um servidor restaurado só do backup não abria. Todo .py da raiz
    entra no backup."""
    m = carregar(os.path.join(projeto, 'backup.py'))
    raiz = {n for n in os.listdir(projeto) if n.endswith('.py')}
    faltam = sorted(raiz - set(m.INCLUIR))
    assert not faltam, f'módulos da raiz fora do backup: {faltam}'

import json
import os

import pytest
from conftest import carregar


def test_restauracao_valida_json_e_recusa_cache_corrompido(projeto, tmp_path):
    m = carregar(os.path.join(projeto, 'backup.py'))
    dados = tmp_path / 'dados'; dados.mkdir()
    (dados / 'classificacao_ia.json').write_text(json.dumps({'abc': {'classificacao': {'resumo': 'teste'}}}), encoding='utf-8')
    assert m.validar_restaurado(str(tmp_path)) == 1
    (dados / 'retomadas.json').write_text('[]', encoding='utf-8')
    with pytest.raises(ValueError):
        m.validar_restaurado(str(tmp_path))


def test_segunda_copia_confere_conteudo(projeto, tmp_path):
    m = carregar(os.path.join(projeto, 'backup.py'))
    arquivo = tmp_path / 'origem.7z'; arquivo.write_bytes(b'backup criptografado ficticio')
    m.copiar_secundario(str(arquivo), str(tmp_path / 'segundo'))
    assert (tmp_path / 'segundo' / arquivo.name).read_bytes() == arquivo.read_bytes()
    with pytest.raises(ValueError):
        m.copiar_secundario(str(arquivo), str(tmp_path))

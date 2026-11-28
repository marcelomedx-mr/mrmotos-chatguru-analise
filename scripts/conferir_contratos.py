"""Confere as rotas reais que o Painel lê contra os contratos de tests/contratos/ (spec 016, item 4).

Só leitura e só por /api/* (regra do ../DADOS.md: nunca abrir arquivo ou banco de outro sistema).
Imprime só a rota, ok/erro e o caminho de cada problema: nenhum valor das respostas aparece na tela.

Uso:  python -I scripts/conferir_contratos.py         (MRMOTOS_DOSSIE_URL, padrão http://127.0.0.1:8765)
Saída: 0 = tudo cumpre o contrato; 1 = alguma rota fora do contrato ou sem resposta.
"""
import json
import os
import sys
import urllib.request

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(AQUI), "tests"))
import contrato  # noqa: E402

DOSSIE = (os.environ.get("MRMOTOS_DOSSIE_URL") or "http://127.0.0.1:8765").rstrip("/")

ROTAS = [
    (DOSSIE + "/api/estoque", "estoque.v2.json"),
    (DOSSIE + "/api/estoque/historico", "estoque-historico.v1.json"),
    (DOSSIE + "/api/vendas-rm", "vendas-rm.v1.json"),
]


def conferir(url, arquivo, abrir=None, timeout=10):
    """Lista de problemas da rota (vazia = cumpre). A falha de rede vira um problema, nunca uma exceção."""
    abrir = abrir or (lambda u: urllib.request.urlopen(u, timeout=timeout))
    try:
        with abrir(url) as r:
            corpo = json.loads(r.read().decode("utf-8"))
    except (OSError, ValueError) as erro:
        return [f"não respondeu ({type(erro).__name__})"]
    return contrato.validar(corpo, contrato.carregar(arquivo))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    falhou = False
    for url, arquivo in ROTAS:
        problemas = conferir(url, arquivo)
        rota = url.split("://", 1)[-1].split("/", 1)[-1]
        print(f"{'ok  ' if not problemas else 'ERRO'} /{rota}  ({arquivo})")
        for p in problemas[:20]:
            print(f"       {p}")
        if len(problemas) > 20:
            print(f"       … e mais {len(problemas) - 20}")
        falhou = falhou or bool(problemas)
    return 1 if falhou else 0


if __name__ == "__main__":
    sys.exit(main())

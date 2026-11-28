"""Validador dos contratos copiados em tests/contratos/ (spec 016, item 4; original: Dossiê, tests/contrato.py). Só biblioteca padrão.

Entende o subconjunto de JSON Schema usado nos contratos: type, required, properties, items, additionalProperties,
enum, const e $ref para #/definitions/<nome>. A chave x-proibidos lista nomes de campo que não podem aparecer em
nenhum nível da resposta. O mesmo arquivo é copiado para os testes de quem lê a rota.

As mensagens dizem só o caminho e o tipo do problema, nunca o valor que veio: o script do Painel roda contra as
rotas reais e não pode imprimir dado de produção.
"""
import json
from pathlib import Path

PASTA = Path(__file__).resolve().parent / "contratos"   # cópias iguais às de docs/contratos/ de quem publica

TIPOS = {
    "object": lambda v: isinstance(v, dict),
    "array": lambda v: isinstance(v, list),
    "string": lambda v: isinstance(v, str),
    "integer": lambda v: isinstance(v, int) and not isinstance(v, bool),
    "number": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
    "boolean": lambda v: isinstance(v, bool),
    "null": lambda v: v is None,
}


def carregar(nome):
    return json.loads((PASTA / nome).read_text(encoding="utf-8"))


def _resolver(esquema, raiz):
    while "$ref" in esquema:
        esquema = raiz["definitions"][esquema["$ref"].rsplit("/", 1)[-1]]
    return esquema


def _validar(valor, esquema, raiz, caminho, erros):
    esquema = _resolver(esquema, raiz)
    if "const" in esquema and valor != esquema["const"]:
        erros.append(f"{caminho}: esperado {esquema['const']!r}")
        return
    if "enum" in esquema and valor not in esquema["enum"]:
        erros.append(f"{caminho}: valor fora de {esquema['enum']}")
        return
    tipos = esquema.get("type")
    if tipos is not None:
        tipos = [tipos] if isinstance(tipos, str) else tipos
        if not any(TIPOS[t](valor) for t in tipos):
            erros.append(f"{caminho}: tipo {type(valor).__name__}, esperado {'/'.join(tipos)}")
            return
    if isinstance(valor, dict):
        props = esquema.get("properties", {})
        for campo in esquema.get("required", []):
            if campo not in valor:
                erros.append(f"{caminho}: falta o campo {campo!r}")
        extra = esquema.get("additionalProperties", True)
        for campo, sub in valor.items():
            if campo in props:
                _validar(sub, props[campo], raiz, f"{caminho}.{campo}", erros)
            elif extra is False:
                erros.append(f"{caminho}: campo novo {campo!r} (o contrato não deixa)")
            elif isinstance(extra, dict):
                _validar(sub, extra, raiz, f"{caminho}[{campo!r}]", erros)
    elif isinstance(valor, list) and "items" in esquema:
        for i, item in enumerate(valor):
            _validar(item, esquema["items"], raiz, f"{caminho}[{i}]", erros)


def _proibidos(valor, nomes, caminho, erros):
    if isinstance(valor, dict):
        for campo, sub in valor.items():
            if str(campo).lower() in nomes:
                erros.append(f"{caminho}: campo proibido {campo!r}")
            _proibidos(sub, nomes, f"{caminho}.{campo}", erros)
    elif isinstance(valor, list):
        for i, item in enumerate(valor):
            _proibidos(item, nomes, f"{caminho}[{i}]", erros)


def validar(resposta, esquema):
    """Lista de problemas (vazia = a resposta cumpre o contrato)."""
    erros = []
    _validar(resposta, esquema, esquema, "$", erros)
    _proibidos(resposta, {n.lower() for n in esquema.get("x-proibidos", [])}, "$", erros)
    if isinstance(resposta, dict) and "x-versao" in esquema and resposta.get("versao") != esquema["x-versao"]:
        erros.append(f"$.versao: o contrato é da versão {esquema['x-versao']}")
    return erros

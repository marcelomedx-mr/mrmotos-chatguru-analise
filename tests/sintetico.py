# -*- coding: utf-8 -*-
"""
tests/sintetico.py — base inventada para testar o pipeline e ver o painel sem os dados reais.

Nada aqui é real: nomes, telefones, conversas e motos são gerados por sorteio (com semente fixa,
então a base é sempre a mesma). O formato imita a exportação do ChatGuru: um arquivo com as
mensagens ENVIADAS (vendedores) e outro com as RECEBIDAS (clientes).

    python tests/sintetico.py PASTA          # copia o código para PASTA, gera a base e roda o pipeline
    python tests/sintetico.py PASTA --servir # ... e sobe o painel em http://localhost:8799 (sem senha)

A classificação da IA é simulada (regras do 03 + sorteio), sem chamar o Gemini.
"""

import csv
import hashlib
import importlib.util
import json
import os
import random
import shutil
import subprocess
import sys
from datetime import datetime, timedelta

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REF = datetime(2026, 9, 22, 17, 22)   # última mensagem da base
COLUNAS = ['Autor', 'Chat', 'Nº do Chat', 'Chat_ID', 'Tipo', 'Status', 'Criado em', 'Enviado em', 'Texto', 'Link']

VENDEDORES = ['Bruna Costa - Consultora de Vendas MR Motos', 'Rafael Dias - Consultor de Vendas', 'Caio Mendes Vendedor']
NOMES = ['Ana', 'Bruno', 'Carla', 'Diego', 'Elaine', 'Felipe', 'Gabriela', 'Hugo', 'Isabela', 'João', 'Karina', 'Lucas',
         'Marina', 'Nelson', 'Otávio', 'Patrícia', 'Renato', 'Sabrina', 'Tiago', 'Vanessa', 'Wagner', 'Yuri']
SOBRENOMES = ['Silva', 'Souza', 'Oliveira', 'Pereira', 'Almeida', 'Ribeiro', 'Carvalho', 'Gomes', 'Martins', 'Rocha']
DDDS = ['62', '62', '62', '64', '61', '11', '34', '65']

# (marca, modelo como o cliente escreve, ano, preço de referência)
MOTOS = [
    ('Yamaha', 'MT-07', 2022, 46900), ('Yamaha', 'MT-03', 2023, 29900), ('Yamaha', 'Fazer 250', 2021, 19900),
    ('Yamaha', 'NMAX 160', 2023, 17900), ('Honda', 'CB 500F', 2021, 33900), ('Honda', 'XRE 300', 2022, 25900),
    ('Honda', 'CB 650R', 2022, 52900), ('Kawasaki', 'Ninja 400', 2021, 31900), ('Kawasaki', 'Z900', 2020, 49900),
    ('Triumph', 'Tiger 900', 2022, 69900), ('BMW', 'R 1250 GS', 2021, 99900), ('BMW', 'G 310 GS', 2022, 29900),
    ('Suzuki', 'V-Strom 650', 2020, 44900), ('Harley-Davidson', 'Iron 883', 2019, 54900),
]
# Motos no site (algumas procuradas não estão: geram perdas "sem estoque")
ESTOQUE = [
    ('YAMAHA', 'Yamaha', 'MT-07 ABS', 2021, 2022, 47900), ('YAMAHA', 'Yamaha', 'MT-03 ABS', 2022, 2023, 30900),
    ('HONDA', 'Honda', 'CB 500F', 2020, 2021, 34500), ('HONDA', 'Honda', 'XRE 300 Rally', 2022, 2022, 26900),
    ('KAWASAKI', 'Kawasaki', 'Ninja 400 ABS', 2021, 2021, 32900), ('TRIUMPH', 'Triumph', 'Tiger 900 GT', 2021, 2022, 71900),
    ('BMW', 'BMW', 'G 310 GS', 2022, 2022, 30500), ('HONDA', 'Honda', 'PCX 160', 2023, 2023, 18900),
    ('YAMAHA', 'Yamaha', 'Fazer 250', 2020, 2021, 18500), ('SUZUKI', 'Suzuki', 'V-Strom 650 XT', 2019, 2020, 43900),
]

# Nomes com aspas e tags: o painel precisa mostrar como texto, nunca executar
NOMES_MALICIOSOS = ['Joao" onmouseover="window.__pwned=1" x="', "Maria' onfocus='window.__pwned=2' autofocus x='",
                    '<img src=x onerror="window.__pwned=3">']


def _dt(d):
    return d.strftime('%d-%m-%Y %H:%M:%S')


# ── Casos fixos das melhorias de venda (2026-10-21) ──────────────────────────────────────────────────────────────
# Uma conversa por caso, com identificador fixo, gerada depois de todas as outras (não muda o sorteio da base).
# A IA simulada recebe para ela o que a regra precisa (CASOS: motivo de perda, orçamento). As datas contam de REF;
# o teste de navegador do sandbox fixa o relógio do navegador em REF + 18 min (terça, loja aberta).
def _id_caso(nome):
    return hashlib.md5(('caso-sintetico-' + nome).encode()).hexdigest()[:24]


CASOS = {
    'quente': {},                                                        # escreveu às 17h22: aviso de quente às 17h40
    'baixou_mt03': {'gargalo': 'PRECO_ALTO'},                            # achou caro; a MT-03 baixou há 3 dias
    'falta_mt07': {'gargalo': 'SEM_ESTOQUE'},                            # perdeu por falta e a MT-07 está na loja
    'falta_cb650_a': {'gargalo': 'SEM_ESTOQUE'},                         # duas perdas de CB 650R: "comprar"
    'falta_cb650_b': {'gargalo': 'SEM_ESTOQUE'},
    'parecida_gs': {'gargalo': 'SEM_ESTOQUE', 'orcamento_max': 80000},   # queria R 1250 GS; chegou Trail parecida
    'credito': {'gargalo': 'FIN_REPROVADO', 'financiamento_status': 'reprovado'},   # 35 dias parado
    'pesquisando': {'gargalo': 'APENAS_CONSULTA'},                       # 70 dias parado
    'compra_9': {}, 'compra_37': {}, 'compra_400': {},                   # pós-venda: satisfação, indicação, troca
}
CASOS_ID = {_id_caso(k): k for k in CASOS}
# Compras confirmadas pelo time (dados/vendas.json): (caso, dias antes de REF, moto, valor)
COMPRAS_TIME = [('compra_9', 9, 'HONDA CB 500F 2021', 33900), ('compra_37', 37, 'YAMAHA FAZER 250 2021', 19900),
                ('compra_400', 400, 'HONDA XRE 300 2021', 23900)]


def _casos_fixos(rng):
    convs = []

    def nova(caso, nome, dias, hora=10):
        c = Conversa(rng, 2000 + len(convs))
        c.id, c.nome = _id_caso(caso), nome
        c.t = (REF - timedelta(days=dias)).replace(hour=hora, minute=0, second=0)
        convs.append(c)
        return c

    c = nova('quente', 'Otávio Quente', 0)
    c.lead('Oi, vi a MT-07 no site, ainda está disponível?').avanca(5).vend('Temos sim! Está R$ 47.900, revisada.')
    c.t = REF
    c.lead('Consigo passar aí hoje às 18h para ver?')
    nova('baixou_mt03', 'Karina Baixou', 8).lead('Quanto está a MT-03?').avanca(4).vend('Está R$ 31.900.').avanca(20).lead('Achei caro, vou pensar')
    nova('falta_mt07', 'Lucas Falta', 25).lead('Vocês têm MT-07?').avanca(6).vend('No momento não temos, assim que chegar te aviso.')
    nova('falta_cb650_a', 'Marina Falta', 30).lead('Tem CB 650R?').avanca(8).vend('Não temos no momento.')
    nova('falta_cb650_b', 'Nelson Falta', 40).lead('Procuro uma CB 650R 2022').avanca(8).vend('No momento não temos.')
    nova('parecida_gs', 'Sabrina Parecida', 20).lead('Procuro uma R 1250 GS').avanca(7).vend('Não temos agora, mas aviso quando chegar.')
    c = nova('credito', 'Tiago Credito', 35)
    c.lead('Quero financiar a Fazer 250').avanca(10).vend('Enviei para o banco.').avanca(60).vend('O banco não aprovou o financiamento.')
    c.avanca(5).lead('Que pena')
    nova('pesquisando', 'Yuri Pesquisa', 70).lead('Só estou pesquisando o preço da NMAX 160').avanca(9).vend('Fica R$ 17.900.')
    for caso, dias, moto, valor in COMPRAS_TIME:
        nome = {'compra_9': 'Wagner Comprou', 'compra_37': 'Elaine Comprou', 'compra_400': 'Felipe Voltou'}[caso]
        if caso == 'compra_400':   # comprou há mais de um ano e voltou a conversar
            nova(caso, nome, 10).lead('Oi! Comprei uma XRE com vocês ano passado, tudo certo com ela.').avanca(10).vend('Que bom!')
        else:
            c = nova(caso, nome, dias + 3)
            c.lead(f'Quero a {moto.title()}').avanca(15).vend(f'Fica R$ {valor:,.0f}'.replace(',', '.'))
            c.t = (REF - timedelta(days=dias)).replace(hour=11, minute=0)
            c.lead('Fechado, vou fazer o pix do sinal').avanca(20).vend('Negócio fechado! Pix recebido.')
    return convs


def gravar_vendas_time(destino):
    """dados/vendas.json como o painel grava ao confirmar uma venda: as compras do pós-venda (9, 37 e 400 dias)."""
    vendas = {_id_caso(caso): {'status': 'confirmada', 'moto': moto, 'valor': valor,
                               'data': (REF - timedelta(days=dias)).date().isoformat(), 'vendedor': None, 'obs': '',
                               'por': 'sintetico', 'em': (REF - timedelta(days=dias)).strftime('%Y-%m-%d %H:%M')}
              for caso, dias, moto, valor in COMPRAS_TIME}
    with open(os.path.join(destino, 'dados', 'vendas.json'), 'w', encoding='utf-8') as f:
        json.dump(vendas, f, ensure_ascii=False, indent=1)


def _hex(rng, n=24):
    return ''.join(rng.choice('0123456789abcdef') for _ in range(n))


def _link_audio(rng, quando):
    # assinatura vencida: o 00_audios pula sem tentar baixar (teste não usa a rede)
    return (f"https://chatguru-media.s3.amazonaws.com/audios/{_hex(rng, 32)}.ogg"
            f"?X-Amz-Date={quando:%Y%m%dT%H%M%S}Z&X-Amz-Expires=600&X-Amz-Signature={_hex(rng, 16)}")


class Conversa:
    def __init__(self, rng, i):
        self.rng = rng
        self.id = _hex(rng)
        self.telefone = '55' + rng.choice(DDDS) + '9' + ''.join(rng.choice('0123456789') for _ in range(8))
        self.nome = f"{rng.choice(NOMES)} {rng.choice(SOBRENOMES)}"
        self.vendedor = rng.choice(VENDEDORES)
        self.msgs = []
        self.t = REF - timedelta(days=rng.uniform(0, 75))
        self.t = self.t.replace(hour=rng.choice([8, 9, 10, 11, 14, 15, 16, 17, 19, 20, 21, 22]), minute=rng.randint(0, 59), second=rng.randint(0, 59))
        self.tags = ''

    def avanca(self, minutos):
        self.t += timedelta(minutes=minutos)
        return self

    def lead(self, texto, tipo='chat', link=''):
        self.msgs.append({'Autor': 'N/D', 'Tipo': tipo, 'Status': 'Recebida', 'Criado em': _dt(self.t),
                          'Enviado em': _dt(self.t), 'Texto': texto, 'Link': link})
        return self

    def vend(self, texto, tipo='chat', status='Enviada', autor=None, link=''):
        autor = autor or self.vendedor
        prefixo = f"*{autor.split(' - ')[0]}:*\n" if tipo == 'chat' else ''
        self.msgs.append({'Autor': autor, 'Tipo': tipo, 'Status': status, 'Criado em': _dt(self.t),
                          'Enviado em': _dt(self.t) if status != 'Erro' else '', 'Texto': prefixo + texto if texto else texto, 'Link': link})
        return self

    def linhas(self):
        chat = self.nome + (f" - {self.tags}" if self.tags else '')
        # Conversa que passaria da data de referência é empurrada para trás inteira (a base termina em REF)
        ultimo = max(datetime.strptime(m['Criado em'], '%d-%m-%Y %H:%M:%S') for m in self.msgs)
        recuo = max(timedelta(0), ultimo - REF + timedelta(minutes=self.rng.randint(1, 600)) if ultimo > REF else timedelta(0))

        def mover(v):
            return _dt(datetime.strptime(v, '%d-%m-%Y %H:%M:%S') - recuo) if v else v
        return [{**m, 'Criado em': mover(m['Criado em']), 'Enviado em': mover(m['Enviado em']),
                 'Chat': chat, 'Nº do Chat': self.telefone, 'Chat_ID': self.id} for m in self.msgs]


def gerar_conversas(n=160, seed=7):
    """Conversas com os casos que o painel precisa tratar: espera, follow-up, erro de envio, venda,
    cliente querendo vender, troca, áudio, retomada com e sem resposta, nome com aspas."""
    rng = random.Random(seed)
    convs = []
    for i in range(n):
        c = Conversa(rng, i)
        marca, modelo, ano, preco = rng.choice(MOTOS)
        cenario = rng.choices(
            ['sem_resposta', 'sondagem', 'proposta', 'negociacao', 'venda', 'quer_vender', 'troca', 'aguardando', 'erro_envio'],
            weights=[8, 14, 22, 12, 7, 6, 8, 16, 4])[0]
        abertura = rng.choice([
            f"Olá MR Motos, estou interessado no modelo: {marca} {modelo} {ano}",
            f"Boa tarde, a {modelo} {ano} ainda está disponível?",
            f"Vi no Instagram a {modelo}, qual o valor?",
            f"Oi, vocês tem {modelo}?",
        ])
        if cenario == 'quer_vender':
            abertura = f"Quero vender minha {modelo} {ano - 2} com {rng.randint(8, 40)} mil km, vocês compram?"
            c.tags = f"QUER VENDER {modelo}"
        elif cenario == 'troca':
            c.tags = f"TROCA - {modelo}"
        elif rng.random() < 0.4:
            c.tags = f"QUER {modelo} {ano}/{ano}"
        c.lead(abertura)
        if rng.random() < 0.15:
            c.avanca(1).lead('', tipo='audio', link=_link_audio(rng, c.t))
        if cenario == 'sem_resposta':
            c.avanca(1).vend('Olá! Recebemos sua mensagem. Em breve um consultor vai te atender.', tipo='template')
            convs.append(c)
            continue
        c.avanca(rng.choice([2, 4, 9, 25, 70, 240, 900])).vend(f"Olá {c.nome.split()[0]}, tudo bem? Sou da MR Motos. Qual seria a forma de pagamento?")
        c.avanca(rng.randint(3, 120)).lead(rng.choice(['Financiamento', 'À vista no pix', 'Tenho uma moto pra dar na troca e o resto financiado']))
        if cenario == 'sondagem':
            convs.append(c)
            continue
        if cenario == 'erro_envio':
            c.avanca(30).lead('Consegue me mandar as fotos?')
            c.avanca(90).vend('Segue as fotos', status='Erro')
            convs.append(c)
            continue
        c.avanca(rng.randint(5, 180)).vend('', tipo='image', link=f"https://chatguru-media.s3.amazonaws.com/img/{_hex(rng, 20)}.jpg")
        c.avanca(1).vend(f"Ela fica R$ {preco:,.0f}".replace(',', '.') + f" à vista ou entrada de R$ 10.000 + 36x de R$ {preco // 40:,}".replace(',', '.'))
        if cenario == 'troca':
            c.avanca(40).lead(f"Tenho uma Fazer 250 2019 para dar na troca, quanto vocês pagam nela?")
            c.avanca(60).vend('Consigo avaliar em R$ 12.000 na troca.')
            c.avanca(200).lead('Achei baixo, esperava 15 mil')
        if cenario in ('negociacao', 'venda'):
            c.avanca(rng.randint(30, 600)).lead(f"Consegue fazer {preco // 1000 - 2} mil?")
            c.avanca(rng.randint(10, 120)).vend(f"O melhor que consigo é R$ {preco - 1000:,.0f}".replace(',', '.'))
        if cenario == 'venda':
            c.avanca(rng.randint(60, 1440)).lead('Fechado, vou fazer o pix do sinal')
            c.avanca(20).vend('Negócio fechado! Pix recebido, pode retirar amanhã.')
            c.tags = f"COMPROU {modelo}"
            convs.append(c)
            continue
        if cenario == 'aguardando':
            c.avanca(rng.randint(30, 300)).lead(rng.choice(['E a documentação, está ok?', 'Vocês entregam em Uberlândia?', 'Aceita cartão?']))
            convs.append(c)
            continue
        # Vendedor falou por último; às vezes vem uma retomada por template dias depois
        if rng.random() < 0.5:
            c.avanca(rng.randint(26, 96) * 60).vend(f"Oi {c.nome.split()[0]}! Ainda tem interesse na {modelo}? Posso te ajudar com a simulação.", tipo='template')
            if rng.random() < 0.6:
                c.avanca(rng.randint(10, 600)).lead('Tenho sim, me manda a simulação')
                c.avanca(rng.randint(5, 60)).vend('Claro! Me passa seu CPF 123.456.789-09 e data de nascimento 01/02/1990 para simular')
        convs.append(c)

    # Casos fixos para os testes de interface
    for i, nome in enumerate(NOMES_MALICIOSOS):
        c = Conversa(rng, 1000 + i)
        c.nome = nome
        c.t = REF - timedelta(days=1, hours=i)
        c.lead(f'Quero a MT-07 "zero bala" <b>hoje</b>')
        c.avanca(5).vend('Temos sim, R$ 47.900.')
        c.avanca(30).lead('Faz 45 "mil"?')
        convs.append(c)
    convs.extend(_casos_fixos(random.Random(2026)))   # sorteio próprio: o da base continua igual
    return convs


def gravar_exportacao(convs, raw_dir, hora=None):
    """As duas metades da exportação, como o ChatGuru gera."""
    os.makedirs(raw_dir, exist_ok=True)
    hora = hora or REF + timedelta(minutes=5)
    linhas = [l for c in convs for l in c.linhas()]
    enviadas = [l for l in linhas if l['Autor'] != 'N/D']
    recebidas = [l for l in linhas if l['Autor'] == 'N/D']
    caminhos = []
    for nome, grupo, seg in (('enviadas', enviadas, 0), ('recebidas', recebidas, 3)):
        h = hora + timedelta(seconds=seg)
        caminho = os.path.join(raw_dir, f"ChatGuru_messages_{nome}_{h:%Y-%m-%dT%Hh%Mm%Ss}.csv")
        with open(caminho, 'w', encoding='utf-8', newline='') as f:
            w = csv.DictWriter(f, fieldnames=COLUNAS)
            w.writeheader()
            w.writerows(grupo)
        caminhos.append(caminho)
    return caminhos


# Histórico do estoque: (dias no site, reduções de preço em R$) de cada moto atual, na ordem de ESTOQUE.
# None = já estava na 1ª leitura do histórico (idade real desconhecida). Um 3º item dá os dias de cada baixa
# (sem ele, a cada 10 dias desde a entrada): a MT-03 baixou há 3 dias, para o grupo "Baixou o preço".
IDADES = [(None, []), (70, [1000], [3]), (50, [1500]), (3, []), (60, [1000, 900]), (5, []), (80, []), (15, []), (40, []), (90, [2000])]
# Motos que saíram do site: (nome, marca, ano, preço final, dias no site, saiu há N dias)
SAIDAS = [("YAMAHA MT-07 ABS 2020/2021", "Yamaha", 2021, 44900, 25, 10), ("HONDA XRE 300 2021/2021", "Honda", 2021, 23900, 12, 20),
          ("KAWASAKI Z900 2020/2020", "Kawasaki", 2020, 48900, 40, 30), ("BMW R 1250 GS 2021/2021", "BMW", 2021, 98900, 60, 45),
          ("HONDA CB 650R 2022/2022", "Honda", 2022, 51900, 18, 5), ("YAMAHA FAZER 250 2019/2020", "Yamaha", 2020, 16900, 8, 60)]


def _brl(v):
    return f"R$ {v:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')


def gravar_estoque(caminho, dias_atras=0):
    """dados/estoque.json (leitura do site) e dados/estoque_historico.json (idades, preços, saídas)."""
    dia = lambda n: (REF - timedelta(days=n)).strftime('%Y-%m-%d')
    inicio = dia(100)
    itens, motos = [], {}
    for (sigla, marca, modelo, fab, mod, preco), (idade, reducoes, *quando) in zip(ESTOQUE, IDADES):
        slug = f"{marca}-{modelo}-{fab}-{mod}".lower().replace(' ', '-')
        url = f"https://mrmotos.com.br/produtos/{slug}/"
        itens.append({"nome": f"{sigla} {modelo} {fab}/{mod}", "marca": marca, "ano_fabricacao": fab, "ano_modelo": mod,
                      "preco": float(preco), "preco_texto": _brl(preco), "url": url, "imagem": None})
        idade_real = idade or 100
        precos, valor = [], preco + sum(reducoes)
        precos.append([dia(idade_real), float(valor)])
        for i, r in enumerate(reducoes):
            valor -= r
            precos.append([dia(quando[0][i] if quando else max(1, idade_real - 10 * (i + 1))), float(valor)])
        motos[url] = {"nome": itens[-1]["nome"], "marca": marca, "ano_modelo": mod, "primeira_vez": dia(idade_real),
                      "ultima_vez": dia(0), "precos": precos, "ausente_desde": None, "ausente_ate": None}
    for nome, marca, ano, preco, ficou, saiu_ha in SAIDAS:
        url = "https://mrmotos.com.br/produtos/" + nome.lower().replace(' ', '-').replace('/', '-') + "/"
        motos[url] = {"nome": nome, "marca": marca, "ano_modelo": ano, "primeira_vez": dia(saiu_ha + ficou),
                      "ultima_vez": dia(saiu_ha + 1), "precos": [[dia(saiu_ha + ficou), float(preco)]],
                      "ausente_desde": dia(saiu_ha), "ausente_ate": dia(max(0, saiu_ha - 2))}
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump({"lido_em": (REF - timedelta(days=dias_atras)).strftime('%Y-%m-%dT%H:%M'), "fonte": "sintético",
                   "paginas": 1, "itens": itens}, f, ensure_ascii=False, indent=1)
    with open(os.path.join(os.path.dirname(caminho), 'estoque_historico.json'), 'w', encoding='utf-8') as f:
        json.dump({"inicio": inicio, "atualizado_em": dia(0), "motos": motos}, f, ensure_ascii=False, indent=1)


def gravar_central(caminho):
    """dados/estoque_central.json: o retrato que o 00c gravaria a partir do sistema de Dossiê (site + RevendaMais).
    A 1ª moto tem dossiê aprovado; há uma moto em estoque sem anúncio e uma vendida ainda anunciada.
    Sem fotos: os testes de navegador não podem depender da internet."""
    dia = lambda n: (REF - timedelta(days=n)).strftime('%Y-%m-%d')
    listado = (REF + timedelta(minutes=5)).strftime('%Y-%m-%dT%H:%M:%S')   # o Dossiê leu o site depois do painel
    motos = []
    for i, (sigla, marca, modelo, fab, mod, preco) in enumerate(ESTOQUE):
        slug = f"{marca}-{modelo}-{fab}-{mod}".lower().replace(' ', '-')
        aprovado = i == 0
        motos.append({
            "slug": slug, "url": f"https://mrmotos.com.br/produtos/{slug}/", "titulo": f"{sigla} {modelo} {fab}/{mod}",
            "marca": marca, "preco": float(preco), "thumb": None, "status": "aprovado" if aprovado else "rascunho",
            "na_ultima_listagem": True, "criado_em": dia(30) + "T10:00:00", "entrada_rm": dia(40) if i < 3 else None,
            "cor": "PRETO" if i < 3 else None,
            "dossie": {"estado": "aprovado" if aprovado else "em_revisao", "aprovado_em": dia(2) + "T11:00:00" if aprovado else None,
                       "mensagem": f"Olá! Segue o dossiê da {marca} {modelo} {fab}/{mod}." if aprovado else None,
                       "preco": float(preco) if aprovado else None},
        })
    nome, marca, _ano, _preco, _ficou, saiu_ha = SAIDAS[0]
    vendida = "https://mrmotos.com.br/produtos/" + nome.lower().replace(' ', '-').replace('/', '-') + "/"
    central = {
        "versao": 1, "gerado_em": listado,
        "fontes": {"dossie": "ok", "site_listado_em": listado, "alertas_ate": dia(0), "ultima_rodada_em": listado},
        "motos": motos,
        "faltam_no_site": [{"veiculo": "YAMAHA MT09 TRACER", "ano": "2023", "cor": "CINZA", "km": 12500, "entrada": dia(6)}],
        "retirar_do_site": [{"slug": "vendida-sintetica", "url": vendida, "titulo": nome, "motivo": "venda",
                             "data": dia(saiu_ha), "origem": "revendamais"}],
        "saidas": {vendida: {"motivo": "venda", "data": dia(saiu_ha), "fonte": "revendamais", "slug": "vendida-sintetica",
                             "titulo": nome, "marca": marca, "thumb": None, "entrada_rm": dia(saiu_ha + 30)}},
        "vendas_rm": [{"veiculo": nome.rsplit(' ', 1)[0], "ano": nome.rsplit(' ', 1)[1], "data": dia(saiu_ha), "url": vendida},
                      {"veiculo": "HONDA CB 500F", "ano": "2021", "data": dia(3), "url": None}],
        "fora_do_site": [],
        "cobertura_dossie": {"aprovados": 1, "disponiveis": len(motos)},
    }
    with open(caminho, 'w', encoding='utf-8') as f:
        json.dump(central, f, ensure_ascii=False, indent=1)


def _modulo(base, nome_arquivo):
    spec = importlib.util.spec_from_file_location(nome_arquivo.replace('.py', ''), os.path.join(base, 'scripts', nome_arquivo))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def gerar_ia_simulada(base, seed=11):
    """dados/classificacao_ia.json com a mesma forma da resposta do Gemini, a partir das regras do 03."""
    rng = random.Random(seed)
    regras = _modulo(base, '03_analisar_conversas.py')
    classificador = _modulo(base, '02_classificar_ia.py')
    with open(os.path.join(base, 'dados', 'conversas_processadas.json'), encoding='utf-8') as f:
        conversas = json.load(f)['conversas']
    saida = {}
    rng_base = rng
    for conv in conversas:
        caso = CASOS.get(CASOS_ID.get(conv['chat_id']))
        # Casos fixos com sorteio próprio, para não mudar a classificação simulada das outras conversas
        rng = random.Random(conv['chat_id']) if caso is not None else rng_base
        funil = regras.classify_funnel_stage(conv)
        gargalo = regras.classify_bottleneck(conv, funil)['codigo']
        interesse = regras.extract_main_interest(conv)
        nome_chat = conv['chat_name'].upper()
        tipo = ('venda_para_loja' if 'VENDER' in nome_chat else 'troca' if 'TROCA' in nome_chat else 'compra')
        ultimo = conv['metricas'].get('ultimo_autor')
        if funil == 'fechamento':
            prio = 'nenhuma'
        elif ultimo == 'lead' and funil not in ('sem_atendimento', 'primeiro_contato'):
            prio = 'alta'
        elif funil in ('proposta', 'negociacao', 'simulacao'):
            prio = rng.choice(['alta', 'media', 'media'])
        else:
            prio = rng.choice(['media', 'baixa', 'baixa'])
        respondeu = conv['metricas'].get('tempo_primeira_resposta_min') is not None
        nota = (lambda: rng.randint(4, 9)) if respondeu else (lambda: 0)
        classificacao = {
            'tipo_negocio': tipo, 'estagio_funil': funil, 'gargalo': gargalo,
            'gargalo_descricao': regras.GARGALO_DESCRICOES.get(gargalo, gargalo),
            'interesse': {'marca': interesse.get('marca'), 'modelo': interesse.get('modelo'), 'ano': interesse.get('ano'),
                          'categoria': interesse.get('categoria') or 'Não identificada'},
            'forma_pagamento': rng.choice(['Financiamento', 'À vista', 'Financiamento + Troca', 'Não identificada']),
            'financiamento_status': rng.choice(['nao_solicitado', 'em_analise', 'aprovado', 'reprovado']),
            'urgencia': rng.choice(['Alta', 'Média', 'Baixa']), 'sentimento': rng.choice(['Positivo', 'Neutro', 'Negativo']),
            'cidade_lead': None, 'cordialidade': nota(), 'proatividade': nota(), 'clareza': nota(),
            'comentario_atendimento': 'Respondeu com preço e condições, mas não fez follow-up.' if respondeu else 'Sem atendimento humano.',
            'prioridade_retomada': prio,
            'resumo': f"Cliente quer {interesse.get('modelo') or 'uma moto'}; conversa parou em {funil}.",
            'proximo_passo': 'Nenhuma ação' if prio == 'nenhuma' else 'Enviar simulação atualizada e convidar para test ride',
        }
        # Campos v3 em ~80% (o resto simula classificações v2 que ainda não foram refeitas)
        if rng.random() < 0.8:
            sn = lambda p=0.6: 'nao_se_aplica' if not respondeu else ('sim' if rng.random() < p else 'nao')
            objecao = rng.choice(['PRECO', 'ENTRADA', 'TROCA', 'PRAZO_DECISAO', 'NENHUMA', 'NENHUMA'])
            primeiro = conv['chat_name'].split()[0] if conv['chat_name'] else 'cliente'
            quer_vender = tipo in ('venda_para_loja', 'troca')
            classificacao.update({
                'evidencia': (conv['texto_lead'] or '')[:120] or 'sem mensagem do cliente',
                'criterios': {'orcamento_max': rng.choice([None, None, 30000, 45000, 60000]), 'entrada': rng.choice([None, 5000, 10000]),
                              'parcela_max': rng.choice([None, 900, 1300]), 'ano_minimo': rng.choice([None, 2019, 2021])},
                'moto_do_cliente': {'marca': 'Yamaha' if quer_vender else None, 'modelo': rng.choice(['Fazer 250', 'MT-03', 'CB 500F']) if quer_vender else None,
                                    'ano': '2019' if quer_vender else None, 'km': rng.choice([12000, 25000]) if quer_vender else None,
                                    'valor_pedido': rng.choice([15000, 22000, 30000]) if quer_vender else None, 'valor_oferecido_loja': None},
                'roteiro': {k: sn() for k in ('se_apresentou', 'qualificou_pagamento', 'apresentou_a_moto', 'ofereceu_simulacao',
                                              'ofereceu_alternativa', 'convidou_visita', 'pediu_fechamento', 'fez_follow_up')},
                'financeira': rng.choice([None, None, 'Santander', 'BV', 'Omni']),
                'objecao': objecao,
                'resposta_objecao': '' if objecao == 'NENHUMA' else rng.choice([
                    'Consigo fazer 36x com entrada menor, te mando a simulação agora.',
                    'Essa está revisada e com garantia de 3 meses, por isso o valor. Quer ver um vídeo dela?',
                    'Avalio sua moto na troca pela tabela e cubro a diferença no financiamento.']),
                'objecao_contornada': rng.random() < 0.5,
                'mensagem_retomada': '' if prio == 'nenhuma' else f"Oi {primeiro}! Conseguiu pensar na {interesse.get('modelo') or 'moto'}? Posso te mandar uma simulação atualizada hoje.",
            })
        if caso is not None:
            # Caso fixo: compra (não troca nem venda para a loja) e o que a regra do caso precisa
            classificacao['tipo_negocio'] = 'compra'
            if 'gargalo' in caso:
                classificacao['gargalo'] = caso['gargalo']
                classificacao['gargalo_descricao'] = regras.GARGALO_DESCRICOES.get(caso['gargalo'], caso['gargalo'])
            if 'financiamento_status' in caso:
                classificacao['financiamento_status'] = caso['financiamento_status']
            if 'orcamento_max' in caso:
                classificacao.setdefault('criterios', {})['orcamento_max'] = caso['orcamento_max']
        saida[conv['chat_id']] = {'hash': classificador.hash_conversa(classificador.formatar_conversa(conv, 'simulada'), 'simulado'), 'modelo': 'simulado',
                                  'classificado_em': REF.strftime('%Y-%m-%dT%H:%M'), 'tokens': {}, 'classificacao': classificacao}
    with open(os.path.join(base, 'dados', 'classificacao_ia.json'), 'w', encoding='utf-8') as f:
        json.dump(saida, f, ensure_ascii=False, indent=1)
    return saida


def copiar_projeto(destino):
    """Cópia do código (sem dados) para rodar o pipeline sem tocar na pasta do projeto."""
    # cadencia_retomada.js é saída da base real (fora do git): a base sintética gera o seu, como no CI
    ignorar = shutil.ignore_patterns('__pycache__', 'data.js', 'mensagens.js', '*.tmp', 'cadencia_retomada.js')
    os.makedirs(destino, exist_ok=True)
    for item in ('scripts', 'dashboard'):
        shutil.copytree(os.path.join(RAIZ, item), os.path.join(destino, item), ignore=ignorar, dirs_exist_ok=True)
    for arq in os.listdir(RAIZ):
        if arq.endswith('.py'):
            shutil.copy2(os.path.join(RAIZ, arq), destino)
    return destino


def rodar(base, script, *args):
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    env.pop('MRMOTOS_ARQUIVOS_RAW', None)
    return subprocess.run([sys.executable, os.path.join(base, 'scripts', script), *args], cwd=os.path.join(base, 'scripts'),
                          env=env, capture_output=True, text=True, encoding='utf-8', errors='replace')


def gravar_vendas_rm(destino, convs):
    """dados/vendas_rm.json como o 00d gravaria: a 1ª conversa comprou 5 dias depois do 1º contato (venda pelo
    WhatsApp, telefone escrito com máscara); a 2ª tinha comprado 40 dias antes de escrever (pós-venda, telefone
    no formato antigo, sem o 9); mais uma venda de quem não tem conversa e uma sem telefone (balcão)."""
    spec = importlib.util.spec_from_file_location('vendas_rm_sintetico', os.path.join(destino, 'vendas_rm.py'))
    vr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(vr)
    chave = vr.chave(os.path.join(destino, 'dados', 'chave_telefones.bin'))
    # Sem chamar linhas(): ela sorteia o recuo e mudaria a base. O recuo só antecipa o 1º contato em poucos dias
    primeiro = lambda c: min(datetime.strptime(m['Criado em'], '%d-%m-%Y %H:%M:%S') for m in c.msgs).date()
    a, b = convs[0], convs[1]
    tel_a = f"({a.telefone[2:4]}) {a.telefone[4:9]}-{a.telefone[9:]}"
    tel_b = '55' + b.telefone[2:4] + b.telefone[5:]
    vendas = [
        {'rm_id': '900001', 'data': (primeiro(a) + timedelta(days=5)).isoformat(), 'vendedor': 'VENDEDOR SINTETICO',
         'veiculo': 'HONDA CB 500F', 'ano': '2022/2022', 'tel': vr.impressao(tel_a, chave)},
        {'rm_id': '900002', 'data': (primeiro(b) - timedelta(days=40)).isoformat(), 'vendedor': 'VENDEDOR SINTETICO',
         'veiculo': 'YAMAHA MT 07', 'ano': '2021/2021', 'tel': vr.impressao(tel_b, chave)},
        {'rm_id': '900003', 'data': (REF - timedelta(days=3)).date().isoformat(), 'vendedor': None,
         'veiculo': 'KAWASAKI Z900', 'ano': '2020/2020', 'tel': vr.impressao('(62) 90000-0000', chave)},
        {'rm_id': '900004', 'data': (REF - timedelta(days=2)).date().isoformat(), 'vendedor': 'VENDEDOR SINTETICO',
         'veiculo': 'HONDA XRE 300', 'ano': '2023/2023', 'tel': None},
    ]
    with open(os.path.join(destino, 'dados', 'vendas_rm.json'), 'w', encoding='utf-8') as f:
        json.dump({'lido_em': REF.strftime('%Y-%m-%dT%H:%M:%S'), 'vendas': vendas}, f, ensure_ascii=False)
    return a.id, b.id


# ── SellFlux (spec 010): o leitor scripts/00s_sellflux.py contra respostas inventadas ─────────────────────────────
# Mesma forma das ferramentas de leitura da conta real (conferida em 29/10/2026): chatList, chatGet, chatMessages
# (mais nova primeiro, 60 por página), leadActivityDigest e teamList. Nomes e textos inventados.
SF_EQUIPE = {7: 'Bruna SellFlux', 8: 'Rafael SellFlux'}
SF_FOTO = 'https://lookaside.fbsbx.com/ig_messaging_cdn/?asset_id=1111&signature=abc'
SF_AUDIO = 'https://lookaside.fbsbx.com/ig_messaging_cdn/?asset_id=2222&signature=def'
SF_REEL = 'https://www.instagram.com/reel/DAbCdEf123/&type=file.mp4'


def sf_iso(dt):
    """Horário como o SellFlux devolve (UTC, com milissegundos)."""
    return dt.strftime('%Y-%m-%dT%H:%M:%S.') + f'{dt.microsecond // 1000:03d}Z'


class SellFluxFalso:
    """Faz o papel do ClienteSellFlux: chamar(ferramenta, argumentos) devolve o `data` de cada ferramenta e
    tipo_do_link(url) o Content-Type. `conversas` = {chat_id: {lead, attendance_id, status, criado, canal, mensagens}};
    `mensagens` = [{id, quando (datetime UTC sem fuso), from, user_id, internal, message, send_error}]."""

    def __init__(self, conversas, equipe=None, tipos=None, falhar_em=None, erro=RuntimeError):
        self.conversas = conversas
        self.equipe = SF_EQUIPE if equipe is None else equipe
        self.tipos = tipos or {SF_FOTO: 'image/jpeg', SF_AUDIO: 'audio/mpeg'}
        self.falhar_em = falhar_em       # nome da ferramenta que falha (simula chave recusada)
        self.erro = erro                 # a exceção do leitor (ErroSellFlux)
        self.chamadas = []

    def _pagina(self, itens, argumentos, padrao=30):
        pagina, limite = int(argumentos.get('page', 1)), int(argumentos.get('limit', padrao))
        return {'data': itens[(pagina - 1) * limite:pagina * limite], 'total': len(itens), 'page': pagina, 'limit': limite}

    def chamar(self, ferramenta, argumentos=None):
        argumentos = argumentos or {}
        self.chamadas.append((ferramenta, dict(argumentos)))
        if ferramenta == self.falhar_em:
            raise self.erro(f'{ferramenta}: Chave não encontrada')
        if ferramenta == 'chatList':
            itens = []
            for cid, c in self.conversas.items():
                if 'start_date' in argumentos:
                    dia = c['criado'].date().isoformat()
                    if not (argumentos['start_date'] <= dia <= argumentos['end_date']):
                        continue
                elif c.get('status', 1) == 3:
                    continue
                itens.append({'id': str(cid), 'attendance_id': c['attendance_id'], 'from': c.get('ig_from', 'ig_1_2'), 'to': 'ig_1_3',
                              'status': c.get('status', 1), 'attendant_kind': 'queue', 'user_attending': None,
                              'lead_id': str(c['lead']['id']), 'created_at': sf_iso(c['criado'])})
            return self._pagina(itens, argumentos)
        if ferramenta == 'chatMessages':
            c = self.conversas[int(argumentos['chat_id'])]
            msgs = sorted(c['mensagens'], key=lambda m: m['quando'], reverse=True)
            itens = [{'id': str(m['id']), 'created_at': sf_iso(m['quando']), 'from': m['from'], 'user_id': m.get('user_id'),
                      'internal': bool(m.get('internal')), 'message': m.get('message', ''), 'send_error': m.get('send_error')}
                     for m in msgs]
            return dict(self._pagina(itens, argumentos, 30), summary_text='')
        if ferramenta == 'chatGet':
            c = self.conversas[int(argumentos['id'])]
            return {'id': str(argumentos['id']), 'attendance_id': c['attendance_id'], 'status': c.get('status', 1),
                    'lead': dict({'email': None, 'phone': None}, **c['lead']), 'department': {'id': 1, 'name': 'Comercial'},
                    'device': {'id': 9, 'name': 'mrmotos', 'type': c.get('canal', 'instagram'), 'status': 1},
                    'created_at': sf_iso(c['criado'])}
        if ferramenta == 'leadActivityDigest':
            itens = []
            for lead_id in argumentos['lead_ids']:
                c = next((c for c in self.conversas.values() if c['lead']['id'] == int(lead_id)), None)
                if not c:
                    continue
                cli = [m['quando'] for m in c['mensagens'] if m['from'] == 'client']
                eqp = [m['quando'] for m in c['mensagens'] if m['from'] == 'team']
                itens.append({'lead_id': int(lead_id), 'msgs': {'client': len(cli), 'team': len(eqp), 'bot': 0},
                              'last_client_at': sf_iso(max(cli)) if cli else None,
                              'last_team_at': sf_iso(max(eqp)) if eqp else None})
            return {'data': itens, 'totals': {}}
        if ferramenta == 'teamList':
            return self._pagina([{'id': i, 'name': n, 'email': f'equipe{i}@exemplo.invalid', 'is_superuser': False}
                                 for i, n in self.equipe.items()], argumentos)
        raise AssertionError(f'ferramenta inesperada no teste: {ferramenta}')

    def tipo_do_link(self, url):
        return self.tipos.get(url)


class IgIntelFalso:
    """Faz o papel do ClienteIgIntel do 00s: respostas(desde) devolve o corpo de GET /api/inbox/respostas do ig-intel
    (as mensagens ENVIADAS pela conta no Instagram, lidas do Zernio). `respostas` = [{id, igsid, quando (datetime UTC sem
    fuso), texto, anexos}]. Textos inventados."""

    def __init__(self, respostas=None, erro=None):
        self.respostas_dadas = list(respostas or [])
        self.erro = erro                 # exceção a levantar (ig-intel fora do ar, token recusado)
        self.chamadas = []

    def respostas(self, desde):
        self.chamadas.append(desde)
        if self.erro is not None:
            raise self.erro
        corte = datetime.combine(desde, datetime.min.time())
        itens = [{'id': r['id'], 'participant_id': r['igsid'], 'participant_username': f"user_{r['igsid']}",
                  'created_at': sf_iso(r['quando']), 'text': r.get('texto', ''), 'text_truncated': r.get('cortado', False),
                  'attachments': [{'type': t, 'original_type': None} for t in r.get('anexos', [])], 'sent_via': None}
                 for r in sorted(self.respostas_dadas, key=lambda r: r['quando']) if r['quando'] >= corte]
        return {'desde': desde.isoformat(), 'source': 'zernio', 'conversations': len({i['participant_id'] for i in itens}),
                'items': itens}


def sellflux_conversas(agora):
    """Quatro conversas do Instagram com todos os casos do leitor (agora = datetime UTC sem fuso)."""
    t = lambda minutos: agora - timedelta(minutes=minutos)
    return {
        101: {'lead': {'id': 5001, 'name': 'Ana Teste', 'code': 'AAAA0001'}, 'attendance_id': 9001, 'criado': t(300),
              'mensagens': [
                  {'id': 1, 'quando': t(300), 'from': 'client', 'message': 'Oi, a MT-07 ainda está aí?'},
                  {'id': 2, 'quando': t(299), 'from': 'bot', 'message': 'Olá! Já vou te passar para um consultor.'},
                  {'id': 3, 'quando': t(298), 'from': 'internal', 'internal': True, 'user_id': 7, 'message': 'nota da equipe'},
                  {'id': 4, 'quando': t(290), 'from': 'team', 'user_id': 7, 'message': 'Está sim! Quer ver hoje?'},
                  {'id': 5, 'quando': t(280), 'from': 'client', 'message': SF_FOTO},
                  {'id': 6, 'quando': t(279), 'from': 'client', 'message': SF_AUDIO},
                  {'id': 7, 'quando': t(278), 'from': 'client', 'message': SF_REEL},
                  {'id': 8, 'quando': t(270), 'from': 'client', 'message': 'x' * 500},
              ]},
        102: {'lead': {'id': 5002, 'name': 'Bruno - Quer | MT 03*', 'code': 'AAAA0002'}, 'attendance_id': 9002, 'criado': t(10),
              'mensagens': [{'id': 21, 'quando': t(10), 'from': 'client', 'message': 'Boa tarde'}]},
        103: {'lead': {'id': 5003, 'name': '', 'code': 'AAAA0003'}, 'attendance_id': 9003, 'criado': t(200),
              'mensagens': [
                  {'id': 31, 'quando': t(200), 'from': 'client', 'message': 'Tem financiamento?'},
                  {'id': 32, 'quando': t(190), 'from': 'device', 'message': 'Temos sim, respondi pelo app'},
                  {'id': 33, 'quando': t(180), 'from': 'team', 'user_id': 99, 'message': 'Segue a simulação', 'send_error': 'falhou'},
              ]},
        104: {'lead': {'id': 5004, 'name': 'Carla Antiga', 'code': 'AAAA0004'}, 'attendance_id': 9004, 'criado': t(60 * 24 * 40),
              'mensagens': [{'id': 41, 'quando': t(60 * 24 * 40), 'from': 'client', 'message': 'Mensagem antiga demais'}]},
    }


def montar_base(destino, n=160, com_ia=True):
    """Pipeline completo sobre a base inventada: juntar → pré-processar → IA simulada → painel."""
    copiar_projeto(destino)
    convs = gerar_conversas(n)
    gravar_exportacao(convs, os.path.join(destino, 'raw'))
    gravar_vendas_rm(destino, convs)
    gravar_vendas_time(destino)
    gravar_estoque(os.path.join(destino, 'dados', 'estoque.json'))
    gravar_central(os.path.join(destino, 'dados', 'estoque_central.json'))
    for script in ('00a_juntar_exportacoes.py', '01_preprocessar.py'):
        r = rodar(destino, script)
        if r.returncode != 0:
            raise RuntimeError(f"{script} falhou:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    if com_ia:
        gerar_ia_simulada(destino)
    r = rodar(destino, '03_analisar_conversas.py')
    if r.returncode != 0:
        raise RuntimeError(f"03 falhou:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    # Cartão "Quando retomar" (dashboard/cadencia_retomada.js): fica fora do git, então a base o gera como a produção
    # o tem. Sem ele o painel recebia 404 no script e os testes de navegador acusavam erro no console (CI, 2026-10-22)
    r = rodar(destino, 'cadencia_retomada.py', '--painel')
    if r.returncode != 0:
        raise RuntimeError(f"cadencia_retomada falhou:\n{r.stdout[-2000:]}\n{r.stderr[-2000:]}")
    return destino


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    pasta = os.path.abspath(sys.argv[1])
    montar_base(pasta)
    print(f"Base sintética pronta em {pasta}")
    if '--servir' in sys.argv:
        subprocess.run([sys.executable, os.path.join(pasta, 'servidor.py'), '--so-local', '--sem-senha', '--sem-vigia', '--porta', '8799'])

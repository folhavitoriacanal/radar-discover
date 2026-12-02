# -*- coding: utf-8 -*-
"""
RADAR DISCOVER
Coleta assuntos em alta (Google Trends, Google Notícias, sites que performam bem
no Discover, Wikipedia) no Brasil e no exterior, cruza tudo e gera um relatório
HTML com as pautas de maior potencial.

Como rodar:  py radar_discover.py        (ou dê dois cliques em RODAR_RADAR.bat)
Opções:      --sem-abrir                  (não abre o navegador no final)
             --site                       (também grava site/index.html, usado no painel online)
"""
import csv
import html
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.parse
import urllib.request
import webbrowser
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

# =============================================================================
# CONFIGURAÇÃO - pode editar à vontade
# =============================================================================

# Só considera notícias publicadas nas últimas X horas
JANELA_HORAS = 36

# Quantos assuntos mostrar em cada seção do relatório
MAX_POR_SECAO = 40

# Fontes monitoradas: (nome, país, tipo, endereço do feed RSS)
#   tipo "trends" = Google Trends "Em alta agora" daquele país
#   tipo "gnews"  = destaques do Google Notícias daquele país
#   tipo "site"   = feed RSS de um site de notícias
# Para adicionar um site, copie uma linha e troque nome/país/endereço.
# Para desligar uma fonte, coloque # no começo da linha.
FONTES = [
    # ---- Google Trends: buscas explodindo agora ----
    ("Trends Brasil",        "BR", "trends", "https://trends.google.com/trending/rss?geo=BR"),
    ("Trends EUA",           "US", "trends", "https://trends.google.com/trending/rss?geo=US"),
    ("Trends Reino Unido",   "GB", "trends", "https://trends.google.com/trending/rss?geo=GB"),
    ("Trends Portugal",      "PT", "trends", "https://trends.google.com/trending/rss?geo=PT"),
    ("Trends Espanha",       "ES", "trends", "https://trends.google.com/trending/rss?geo=ES"),
    ("Trends México",        "MX", "trends", "https://trends.google.com/trending/rss?geo=MX"),
    ("Trends Argentina",     "AR", "trends", "https://trends.google.com/trending/rss?geo=AR"),

    # ---- Google Notícias: o que o próprio Google está destacando ----
    ("Google Notícias BR",   "BR", "gnews", "https://news.google.com/rss?hl=pt-BR&gl=BR&ceid=BR:pt-419"),
    ("Google Notícias EUA",  "US", "gnews", "https://news.google.com/rss?hl=en-US&gl=US&ceid=US:en"),
    ("Google Notícias UK",   "GB", "gnews", "https://news.google.com/rss?hl=en-GB&gl=GB&ceid=GB:en"),
    ("Google Notícias ES",   "ES", "gnews", "https://news.google.com/rss?hl=es&gl=ES&ceid=ES:es"),
    ("Google Notícias PT",   "PT", "gnews", "https://news.google.com/rss?hl=pt-PT&gl=PT&ceid=PT:pt-150"),

    # ---- EUA: tabloides, celebridades e curiosidades (fortes no Discover) ----
    ("New York Post",        "US", "site", "https://nypost.com/feed/"),
    ("Newsweek",             "US", "site", "https://www.newsweek.com/rss"),
    ("Fox News",             "US", "site", "https://moxie.foxnews.com/google-publisher/latest.xml"),
    ("BuzzFeed",             "US", "site", "https://www.buzzfeed.com/index.xml"),
    ("TMZ",                  "US", "site", "https://www.tmz.com/rss.xml"),
    ("ScienceAlert",         "US", "site", "https://www.sciencealert.com/feed"),
    ("Live Science",         "US", "site", "https://www.livescience.com/feeds/all"),
    # Reddit bloqueia acessos automáticos com frequência (erro 429); ligue se quiser testar
    # ("Reddit (r/all)",     "US", "site", "https://www.reddit.com/r/all/top/.rss?t=day&limit=50"),

    # ---- Reino Unido: os maiores especialistas em Discover do mundo ----
    ("Daily Mail",           "GB", "site", "https://www.dailymail.co.uk/articles.rss"),
    ("Mirror",               "GB", "site", "https://www.mirror.co.uk/?service=rss"),
    ("Express",              "GB", "site", "https://www.express.co.uk/posts/rss/1/news"),
    ("BBC",                  "GB", "site", "https://feeds.bbci.co.uk/news/rss.xml"),

    # ---- Espanhol ----
    ("Infobae",              "AR", "site", "https://www.infobae.com/arc/outboundfeeds/rss/?outputType=xml"),
    ("Clarín",               "AR", "site", "https://www.clarin.com/rss/lo-ultimo/"),
    ("El País",              "ES", "site", "https://feeds.elpais.com/mrss-s/pages/ep/site/elpais.com/portada"),
    ("20minutos",            "ES", "site", "https://www.20minutos.es/rss/"),

    # ---- Portugal (mesmo idioma, fácil de adaptar) ----
    ("Correio da Manhã",     "PT", "site", "https://www.cmjornal.pt/rss"),
    ("Notícias ao Minuto",   "PT", "site", "https://www.noticiasaominuto.com/rss/ultima-hora"),

    # ---- Brasil: para saber se o assunto JÁ foi coberto aqui ----
    ("G1",                   "BR", "site", "https://g1.globo.com/rss/g1/"),
    ("Metrópoles",           "BR", "site", "https://www.metropoles.com/feed"),
    ("CNN Brasil",           "BR", "site", "https://www.cnnbrasil.com.br/feed/"),
    ("Estadão",              "BR", "site", "https://www.estadao.com.br/arc/outboundfeeds/feeds/rss/sections/ultimas/?body=%7B%22layout%22:%22google-news%22%7D"),
    ("Folha de S.Paulo",     "BR", "site", "https://feeds.folha.uol.com.br/emcimadahora/rss091.xml"),
    ("iG",                   "BR", "site", "https://ultimosegundo.ig.com.br/rss.xml"),
    ("TecMundo",             "BR", "site", "https://rss.tecmundo.com.br/feed"),
    ("Olhar Digital",        "BR", "site", "https://olhardigital.com.br/feed/"),
    ("A Gazeta (ES)",        "BR", "site", "https://www.agazeta.com.br/rss"),
    ("Tribuna Online (ES)",  "BR", "site", "https://tribunaonline.com.br/feed"),
]

# Wikipedia: artigos cuja audiência disparou de um dia para o outro
WIKIPEDIAS = [
    ("pt.wikipedia", "Wikipedia PT"),
    ("en.wikipedia", "Wikipedia EN"),
    ("es.wikipedia", "Wikipedia ES"),
]

NOMES_PAISES = {
    "BR": "Brasil", "US": "EUA", "GB": "Reino Unido", "ES": "Espanha",
    "PT": "Portugal", "AR": "Argentina", "MX": "México",
}

# Palavras que aparecem com letra maiúscula mas não são assunto
PALAVRAS_IGNORADAS = set("""
the a an o os as el la los las um uma un una this that these those what why how when who where which
here there new news breaking live watch video videos fotos foto veja assista exclusive exclusivo urgente
update updates opinion review analysis report says said after before from with para como por que sobre
mais menos ao vivo i im it its we you he she they my our his her their mr mrs ms dr sr sra dra
segunda terca quarta quinta sexta sabado domingo monday tuesday wednesday thursday friday saturday sunday
lunes martes miercoles jueves viernes
janeiro fevereiro marco abril maio junho julho agosto setembro outubro novembro dezembro
january february march april may june july august september october november december
enero febrero marzo mayo junio julio septiembre octubre noviembre diciembre
brasil brazil eua usa us uk estados unidos united states espana spain portugal mexico argentina
governo government presidente president policia police
g1 globo cnn bbc fox fox news daily mail mirror express newsweek tmz buzzfeed metropoles folha estadao
infobae clarin el pais reuters ap afp getty images getty shutterstock instagram reprodução reproducao
divulgacao divulgação x twitter facebook tiktok youtube
""".split())
PALAVRAS_IGNORADAS |= {"ao vivo", "fox news", "daily mail", "estados unidos", "united states",
                       "el pais", "getty images"}

CONECTORES = {"de", "da", "do", "dos", "das", "del", "la", "van", "von", "of", "di", "du", "le"}
ARTIGOS_INICIO = {"the", "a", "o", "os", "as", "el", "la", "los", "las", "um", "uma", "un", "una"}

# =============================================================================
# Daqui para baixo é o funcionamento do radar
# =============================================================================

PASTA = os.path.dirname(os.path.abspath(__file__))
PASTA_RELATORIOS = os.path.join(PASTA, "relatorios")
PASTA_DADOS = os.path.join(PASTA, "dados")
ARQ_HISTORICO = os.path.join(PASTA_DADOS, "historico.json")

UA_NAVEGADOR = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")
UA_WIKIPEDIA = "RadarDiscover/1.0 (ferramenta interna de redacao)"

AGORA = datetime.now(timezone.utc)


def baixar(url, ua=UA_NAVEGADOR, tentativas=2):
    erro = None
    for _ in range(tentativas):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": ua, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8"})
            with urllib.request.urlopen(req, timeout=25) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            erro = e
            time.sleep(1.5)
    raise erro


def normalizar(texto):
    texto = unicodedata.normalize("NFKD", (texto or "").lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return " ".join(texto.split())


def limpar(texto):
    texto = texto or ""
    texto = texto.replace("<![CDATA[", "").replace("]]>", "")
    texto = html.unescape(re.sub(r"<[^>]+>", " ", texto))
    return " ".join(texto.split())


def local(tag):
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def ler_data(texto):
    texto = (texto or "").strip()
    if not texto:
        return None
    dt = None
    try:
        dt = parsedate_to_datetime(texto)
    except Exception:  # noqa: BLE001
        try:
            dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        except Exception:  # noqa: BLE001
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def ler_trafego(texto):
    t = (texto or "").upper().replace(",", "").replace(".", "").replace("+", "").strip()
    mult = 1
    if t.endswith("K"):
        mult, t = 1000, t[:-1]
    elif t.endswith("M"):
        mult, t = 1000000, t[:-1]
    try:
        return int(float(t) * mult)
    except ValueError:
        return 0


def formatar_trafego(n):
    if n >= 1000000:
        return f"{n // 1000000} mi+"
    if n >= 1000:
        return f"{n // 1000} mil+"
    return f"{n}+"


def tempo_atras(dt):
    if not dt:
        return ""
    seg = max(0, (AGORA - dt).total_seconds())
    if seg < 3600:
        return f"há {int(seg // 60)} min"
    if seg < 86400:
        return f"há {int(seg // 3600)} h"
    return f"há {int(seg // 86400)} d"


# ----------------------------------------------------------------- coleta ----

def coletar_fonte(fonte):
    nome, pais, tipo, url = fonte
    try:
        dados = baixar(url).lstrip(b"\xef\xbb\xbf \t\r\n")
        raiz = ET.fromstring(dados)
    except Exception as e:  # noqa: BLE001
        return fonte, [], f"{type(e).__name__}: {e}"

    itens = []
    for el in raiz.iter():
        if local(el.tag) not in ("item", "entry"):
            continue
        d = {"titulo": "", "link": "", "data": None, "trafego": 0, "noticias": []}
        for c in el:
            n = local(c.tag)
            if n == "title":
                d["titulo"] = limpar(c.text)
            elif n == "link" and not d["link"]:
                d["link"] = (c.text or c.get("href") or "").strip()
            elif n in ("pubDate", "published", "updated", "date") and not d["data"]:
                d["data"] = ler_data(c.text)
            elif n == "approx_traffic":
                d["trafego"] = ler_trafego(c.text)
            elif n == "news_item":
                sub = {local(x.tag): limpar(x.text) for x in c}
                d["noticias"].append({
                    "titulo": sub.get("news_item_title", ""),
                    "link": sub.get("news_item_url", ""),
                    "fonte": sub.get("news_item_source", ""),
                })
        if not d["titulo"]:
            continue
        if tipo == "gnews" and " - " in d["titulo"]:
            d["titulo"], d["veiculo"] = d["titulo"].rsplit(" - ", 1)
        itens.append(d)
    return fonte, itens, None


def wiki_top(projeto, dia):
    url = (f"https://wikimedia.org/api/rest_v1/metrics/pageviews/top/{projeto}/all-access/"
           f"{dia:%Y}/{dia:%m}/{dia:%d}")
    dados = json.loads(baixar(url, ua=UA_WIKIPEDIA, tentativas=1))
    return {a["article"]: a["views"] for a in dados["items"][0]["articles"]}


def coletar_wiki(entrada):
    projeto, nome = entrada
    for atraso in (1, 2):
        dia = AGORA - timedelta(days=atraso)
        try:
            ontem = wiki_top(projeto, dia)
        except Exception:  # noqa: BLE001
            continue
        try:
            anteontem = wiki_top(projeto, dia - timedelta(days=1))
        except Exception:  # noqa: BLE001
            anteontem = {}
        break
    else:
        return entrada, [], "Wikipedia não respondeu"

    piso = min(anteontem.values()) if anteontem else 0
    picos = []
    for pos, (artigo, views) in enumerate(sorted(ontem.items(), key=lambda x: -x[1])):
        if pos >= 300:
            break
        if ":" in artigo or artigo in ("Main_Page", "-") or "Página_principal" in artigo:
            continue
        antes = anteontem.get(artigo)
        if antes is None:
            crescimento = views / piso if piso else 0
        else:
            crescimento = views / max(antes, 1)
        if crescimento >= 3:
            nome_artigo = artigo.replace("_", " ")
            picos.append({
                "artigo": nome_artigo,
                "norm": normalizar(re.sub(r"\(.*?\)", "", nome_artigo)),
                "views": views,
                "antes": antes,
                "crescimento": crescimento,
                "wiki": nome,
                "link": f"https://{projeto}.org/wiki/{urllib.parse.quote(artigo)}",
            })
    return entrada, picos, None


# ---------------------------------------------------- extração de assuntos ----

def nomes_proprios(titulo):
    """Sequências de palavras com inicial maiúscula (nomes, lugares, marcas)."""
    brutos = titulo.split()
    grandes = [t for t in brutos if len(t) > 3]
    if grandes and sum(t[0].isupper() for t in grandes) / len(grandes) > 0.6:
        return []  # título Todo Em Maiúsculas: não dá para distinguir nomes
    pontuacao = "\"'“”‘’()[]«»:,;!?.|"
    resultado, atual, inicio = [], [], 0

    def fechar():
        while atual and normalizar(atual[-1]) in CONECTORES:
            atual.pop()
        while atual and normalizar(atual[0]) in ARTIGOS_INICIO:
            atual.pop(0)
        if atual and not (len(atual) == 1 and inicio == 0) and len(atual) <= 4:
            chave = normalizar(" ".join(atual))
            if len(chave) >= 4 and chave not in PALAVRAS_IGNORADAS and not chave.isdigit():
                resultado.append((chave, " ".join(atual)))
        atual.clear()

    for i, bruto in enumerate(brutos):
        nucleo = bruto.strip(pontuacao)
        if not nucleo:
            fechar()
            continue
        gritado = nucleo.isupper() and len(nucleo) > 4  # "YOUR", "SHOCK": ênfase, não nome
        maiuscula = nucleo[0].isupper() and not gritado and normalizar(nucleo) not in PALAVRAS_IGNORADAS
        if maiuscula:
            if not atual:
                inicio = i
            atual.append(nucleo)
        elif atual and nucleo.lower() in CONECTORES:
            atual.append(nucleo)
        else:
            fechar()
        if bruto and bruto[-1] in ",:;!?|" or bruto[:1] in "\"“‘(":
            fechar()
    fechar()
    return resultado


def carregar_historico():
    try:
        with open(ARQ_HISTORICO, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return []


def salvar_historico(historico, chaves):
    historico.append({"data": AGORA.isoformat(), "chaves": chaves})
    historico = historico[-40:]
    os.makedirs(PASTA_DADOS, exist_ok=True)
    with open(ARQ_HISTORICO, "w", encoding="utf-8") as f:
        json.dump(historico, f, ensure_ascii=False)


def analisar(manchetes, tendencias, picos_wiki, historico):
    # índice palavra -> manchetes
    indice = {}
    for i, m in enumerate(manchetes):
        for p in set(m["norm"].split()):
            indice.setdefault(p, set()).add(i)

    def achar(chave):
        conjuntos = [indice.get(p) for p in chave.split()]
        if not all(conjuntos):
            return []
        return [i for i in set.intersection(*conjuntos) if f" {chave} " in manchetes[i]["pad"]]

    def contem(a, b):
        return f" {a} " in f" {b} "

    # palavras que aparecem em minúscula nas manchetes são palavras comuns
    # ("casa", "star", "will"), não nomes próprios
    minusculas, maiusculas = {}, {}
    for m in manchetes:
        for bruto in m["titulo"].split()[1:]:
            nucleo = bruto.strip("\"'“”‘’()[]«»:,;!?.|")
            if not nucleo:
                continue
            p = normalizar(nucleo)
            alvo = maiusculas if nucleo[0].isupper() else minusculas
            alvo[p] = alvo.get(p, 0) + 1

    def palavra_comum(p):
        baixo = minusculas.get(p, 0)
        return baixo >= 3 or baixo >= 0.25 * (baixo + maiusculas.get(p, 0))

    # 1) candidatos
    candidatos = {}
    for t in tendencias:
        candidatos.setdefault(t["norm"], t["termo"].title())
    for w in picos_wiki:
        if len(w["norm"]) >= 4:
            candidatos.setdefault(w["norm"], re.sub(r"\s*\(.*?\)", "", w["artigo"]))
    for m in manchetes:
        for chave, rotulo in nomes_proprios(m["titulo"]):
            if chave in candidatos:
                continue
            palavras = [p for p in chave.split() if p not in CONECTORES]
            if all(palavra_comum(p) for p in palavras):
                continue
            candidatos[chave] = rotulo

    # 2) monta cada assunto
    anteriores = [set(h["chaves"]) for h in historico[-12:]]
    ultimo = anteriores[-1] if anteriores else None
    topicos = []
    for chave, rotulo in candidatos.items():
        if not chave or chave in PALAVRAS_IGNORADAS:
            continue
        idx = achar(chave)
        trs = [j for j, t in enumerate(tendencias)
               if chave == t["norm"] or (len(chave) >= 5 and contem(chave, t["norm"]))
               or contem(t["norm"], chave)]
        wks = [j for j, w in enumerate(picos_wiki)
               if w["norm"] and (chave == w["norm"] or (len(chave) >= 5 and contem(chave, w["norm"])))]
        fontes = {manchetes[i]["fonte"] for i in idx}
        if len(fontes) < 2 and not trs and not wks:
            continue

        fontes_br = {manchetes[i]["fonte"] for i in idx if manchetes[i]["pais"] == "BR"}
        fontes_ext = fontes - fontes_br
        paises_ext = {manchetes[i]["pais"] for i in idx if manchetes[i]["pais"] != "BR"}
        paises_ext |= {tendencias[j]["pais"] for j in trs if tendencias[j]["pais"] != "BR"}
        trends_br = any(tendencias[j]["pais"] == "BR" for j in trs)
        wiki_pt = any(picos_wiki[j]["wiki"] == "Wikipedia PT" for j in wks)
        no_gnews = any(manchetes[i]["tipo"] == "gnews" for i in idx)
        recentes = sum(1 for i in idx if manchetes[i]["data"]
                       and (AGORA - manchetes[i]["data"]).total_seconds() < 6 * 3600)

        pontos = 2.0 * len(fontes_ext) + 1.5 * len(fontes_br) + 1.0 * len(paises_ext)
        for j in trs:
            pontos += 3 + math.log10(max(tendencias[j]["trafego"], 100))
        for j in wks:
            pontos += 2 + math.log10(max(picos_wiki[j]["views"], 10)) / 2
        pontos += min(recentes, 10) * 0.5
        if no_gnews:
            pontos += 1.5

        frequencia = (sum(chave in a for a in anteriores) / len(anteriores)) if anteriores else 0
        pontos *= 1 - 0.5 * frequencia  # assunto que aparece sempre (ex.: Trump) perde força

        forte_ext = len(fontes_ext) >= 2 or any(tendencias[j]["pais"] != "BR" for j in trs) \
            or any(picos_wiki[j]["wiki"] != "Wikipedia PT" for j in wks)
        forte_br = len(fontes_br) >= 2 or trends_br or wiki_pt
        if forte_ext and len(fontes_br) <= 1 and not trends_br:
            categoria = "oportunidade"
        elif forte_ext and forte_br:
            categoria = "global"
        elif forte_br:
            categoria = "brasil"
        else:
            continue

        topicos.append({
            "chave": chave, "rotulo": rotulo, "pontos": round(pontos, 1),
            "categoria": categoria, "itens": idx, "trends": trs, "wiki": wks,
            "fontes_br": sorted(fontes_br), "fontes_ext": sorted(fontes_ext),
            "paises_ext": sorted(paises_ext), "trends_br": trends_br,
            "novo": ultimo is not None and chave not in ultimo,
            "recorrente": frequencia >= 0.5, "parecidos": [],
            "assinatura": set(idx) | {("T", j) for j in trs} | {("W", j) for j in wks},
        })

    # 3) junta assuntos repetidos (ex.: "Murdaugh" e "Alex Murdaugh")
    topicos.sort(key=lambda t: -t["pontos"])
    escolhidos = []
    for t in topicos:
        for e in escolhidos:
            comum = len(t["assinatura"] & e["assinatura"])
            if comum and comum >= 0.75 * min(len(t["assinatura"]), len(e["assinatura"])):
                if t["rotulo"].lower() != e["rotulo"].lower() and len(e["parecidos"]) < 5:
                    e["parecidos"].append(t["rotulo"])
                break
        else:
            escolhidos.append(t)
    return escolhidos


# --------------------------------------------------------------- relatório ----

CSS = """
:root{--bg:#f6f7f9;--card:#fff;--txt:#1d2330;--sub:#5b6474;--borda:#e2e5ea;--azul:#1f5fd6;
--verde:#13804a;--laranja:#c25a00;--roxo:#6b3fc4;--chip:#eef1f5}
@media (prefers-color-scheme:dark){:root{--bg:#14171c;--card:#1d2128;--txt:#e7e9ee;--sub:#9aa3b2;
--borda:#2c323c;--azul:#6ea0ff;--verde:#4cc488;--laranja:#ff9a4a;--roxo:#a98bff;--chip:#272c35}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--txt);
font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.wrap{max-width:1100px;margin:0 auto;padding:20px 16px 60px}
h1{font-size:26px;margin:0 0 4px}h2{font-size:20px;margin:36px 0 6px}
.sub{color:var(--sub);font-size:13px}nav{display:flex;flex-wrap:wrap;gap:8px;margin:16px 0}
nav a{background:var(--card);border:1px solid var(--borda);padding:6px 12px;border-radius:20px;
color:var(--txt);text-decoration:none;font-size:14px}
.explica{color:var(--sub);font-size:14px;margin:0 0 14px}
.card{background:var(--card);border:1px solid var(--borda);border-radius:10px;padding:14px 16px;margin:10px 0}
.topo{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.titulo{font-size:18px;font-weight:650}.pts{margin-left:auto;font-weight:700;color:var(--azul)}
.chip{background:var(--chip);border-radius:6px;padding:1px 8px;font-size:12px;color:var(--sub)}
.novo{background:var(--verde);color:#fff}.rec{background:var(--chip);color:var(--laranja)}
.linha{font-size:13px;color:var(--sub);margin-top:6px}
ul{margin:8px 0 0;padding-left:18px}li{margin:3px 0;font-size:14px}
li .f{color:var(--sub);font-size:12px}a{color:var(--azul)}
.acoes{margin-top:8px;font-size:13px;display:flex;gap:14px;flex-wrap:wrap}
table{width:100%;border-collapse:collapse;background:var(--card);border:1px solid var(--borda);
border-radius:10px;overflow:hidden;font-size:14px}th,td{padding:7px 10px;border-bottom:1px solid var(--borda);
text-align:left;vertical-align:top}th{font-size:12px;color:var(--sub);text-transform:uppercase}
.tabela{overflow-x:auto}details{background:var(--card);border:1px solid var(--borda);border-radius:10px;
padding:8px 14px;margin:6px 0}summary{cursor:pointer;font-weight:600}
.erro{color:var(--laranja)}
.cabeca{display:flex;flex-wrap:wrap;align-items:flex-start;gap:12px}
.btn-atualizar{margin-left:auto;background:var(--azul);color:var(--card);border:0;border-radius:20px;
padding:8px 18px;font:inherit;font-weight:600;cursor:pointer}.btn-atualizar:disabled{opacity:.6;cursor:default}
#aviso{color:var(--sub);font-size:13px;margin-top:6px}#aviso:empty{display:none}
"""

# Botão "Atualizar assuntos": só funciona com o painel hospedado (ver TUTORIAL_HOSPEDAGEM.txt).
# Aberto direto do computador (file://), o botão fica escondido.
JS = """
(function(){
var btn=document.getElementById("atualizar"),aviso=document.getElementById("aviso");
if(location.protocol==="file:"){btn.hidden=true;return;}
var API="/api/atualizar",inicio=0;
function msg(t){aviso.textContent=t;}
function liberar(t){msg(t);btn.disabled=false;}
function esperar(){
  fetch(API,{cache:"no-store"}).then(function(r){return r.json();}).then(function(d){
    var u=d.ultima;
    if(u&&Date.parse(u.criada)>=inicio-120000&&u.status==="completed"){
      if(u.conclusao==="success"){msg("Pronto! Carregando os novos assuntos...");
        setTimeout(function(){location.reload();},4000);}
      else liberar("A coleta falhou. Tente de novo em alguns minutos.");
      return;
    }
    setTimeout(esperar,15000);
  }).catch(function(){setTimeout(esperar,15000);});
}
btn.addEventListener("click",function(){
  btn.disabled=true;msg("Pedindo nova coleta...");
  fetch(API,{method:"POST"}).then(function(r){return r.json();}).then(function(d){
    if(d.estado==="iniciado"||d.estado==="rodando"){
      inicio=d.estado==="rodando"?Date.parse(d.ultima.criada):Date.now();
      msg("Coletando assuntos (leva de 2 a 4 minutos). Pode continuar lendo: a página recarrega sozinha.");
      setTimeout(esperar,20000);
    }else liberar(d.mensagem||"Não foi possível atualizar agora.");
  }).catch(function(){liberar("Sem conexão com o servidor. Tente de novo.");});
});
})();
"""


def e(texto):
    return html.escape(str(texto or ""))


def link_gnews_br(termo):
    return ("https://news.google.com/search?hl=pt-BR&gl=BR&ceid=BR:pt-419&q="
            + urllib.parse.quote(termo))


def link_trends(termo, geo="BR"):
    return ("https://trends.google.com/trends/explore?date=now%207-d&geo=" + geo
            + "&q=" + urllib.parse.quote(termo))


def cartao(t, manchetes, tendencias, picos_wiki):
    selos = []
    if t["novo"]:
        selos.append('<span class="chip novo">NOVO</span>')
    if t["recorrente"]:
        selos.append('<span class="chip rec">recorrente</span>')
    paises = ", ".join(NOMES_PAISES.get(p, p) for p in t["paises_ext"])
    linhas = []
    if paises:
        linhas.append(f"<b>Exterior:</b> {e(paises)} — {len(t['fontes_ext'])} fonte(s)")
    linhas.append(f"<b>Brasil:</b> {len(t['fontes_br'])} fonte(s)"
                  + (f" ({e(', '.join(t['fontes_br']))})" if t["fontes_br"] else " — ninguém publicou ainda"))
    for j in t["trends"]:
        tr = tendencias[j]
        linhas.append(f"<b>Google Trends {e(NOMES_PAISES.get(tr['pais'], tr['pais']))}:</b> "
                      f"“{e(tr['termo'])}” com {formatar_trafego(tr['trafego'])} buscas")
    for j in t["wiki"]:
        w = picos_wiki[j]
        cresc = f"{w['crescimento']:.0f}x" if w["antes"] else "entrou no top"
        linhas.append(f"<b>{e(w['wiki'])}:</b> <a href='{e(w['link'])}' target='_blank'>{e(w['artigo'])}</a>"
                      f" — {w['views']:,} visitas ontem ({cresc})".replace(",", "."))
    if t["parecidos"]:
        linhas.append("<b>Também aparece como:</b> " + e(", ".join(t["parecidos"])))

    # manchetes: uma por fonte primeiro, as mais recentes antes
    vistos, lista = set(), []
    ordem = sorted(t["itens"], key=lambda i: manchetes[i]["data"] or datetime.min.replace(tzinfo=timezone.utc),
                   reverse=True)
    for i in ordem:
        if manchetes[i]["fonte"] not in vistos:
            vistos.add(manchetes[i]["fonte"])
            lista.append(i)
    lista = lista[:8]
    itens_html = []
    for i in lista:
        m = manchetes[i]
        fonte = m["fonte"] + (f" / {m['veiculo']}" if m.get("veiculo") else "")
        itens_html.append(f"<li><a href='{e(m['link'])}' target='_blank'>{e(m['titulo'])}</a> "
                          f"<span class='f'>{e(fonte)} · {tempo_atras(m['data'])}</span></li>")
    if not itens_html:
        for j in t["trends"]:
            for n in tendencias[j]["noticias"][:3]:
                itens_html.append(f"<li><a href='{e(n['link'])}' target='_blank'>{e(n['titulo'])}</a> "
                                  f"<span class='f'>{e(n['fonte'])}</span></li>")

    return f"""<div class="card"><div class="topo"><span class="titulo">{e(t['rotulo'])}</span>{''.join(selos)}
<span class="pts">{t['pontos']} pts</span></div>
<div class="linha">{'<br>'.join(linhas)}</div><ul>{''.join(itens_html)}</ul>
<div class="acoes"><a href="{e(link_gnews_br(t['rotulo']))}" target="_blank">Ver cobertura no Brasil</a>
<a href="{e(link_trends(t['rotulo']))}" target="_blank">Google Trends Brasil</a>
<a href="{e(link_trends(t['rotulo'], ''))}" target="_blank">Google Trends mundo</a></div></div>"""


def gerar_html(topicos, manchetes, tendencias, picos_wiki, status):
    secoes = [
        ("oportunidade", "Oportunidades: viral lá fora, pouco coberto no Brasil",
         "Assuntos fortes no exterior que quase nenhum site brasileiro publicou. É a janela para sair na frente. "
         "Adapte com ângulo brasileiro/capixaba; não traduza a matéria."),
        ("global", "Em alta no Brasil e no exterior",
         "Assuntos fortes nos dois lados. Concorrência maior, mas o interesse é comprovado."),
        ("brasil", "Em alta no Brasil",
         "Assuntos fortes só aqui. Bons para ângulos locais e de serviço."),
    ]
    data_local = datetime.now().strftime("%d/%m/%Y %H:%M")
    partes = [f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Radar Discover {data_local}</title>
<style>{CSS}</style></head><body><div class="wrap"><div class="cabeca"><div><h1>Radar Discover</h1>
<div class="sub">Gerado em {data_local} · {len(manchetes)} manchetes de {sum(1 for s in status if s[1] is None)} fontes ·
notícias das últimas {JANELA_HORAS} h</div></div>
<button id="atualizar" class="btn-atualizar" type="button">Atualizar assuntos</button></div>
<div id="aviso" role="status"></div><nav>"""]
    for chave, titulo, _ in secoes:
        n = sum(1 for t in topicos if t["categoria"] == chave)
        partes.append(f'<a href="#{chave}">{e(titulo.split(":")[0])} ({min(n, MAX_POR_SECAO)})</a>')
    partes.append('<a href="#trends">Google Trends</a><a href="#wiki">Wikipedia</a>'
                  '<a href="#fontes">Manchetes por fonte</a></nav>')

    for chave, titulo, explica in secoes:
        lista = [t for t in topicos if t["categoria"] == chave][:MAX_POR_SECAO]
        partes.append(f'<h2 id="{chave}">{e(titulo)}</h2><p class="explica">{e(explica)}</p>')
        if not lista:
            partes.append('<p class="explica">Nada nesta categoria agora.</p>')
        partes.extend(cartao(t, manchetes, tendencias, picos_wiki) for t in lista)

    # Trends por país
    partes.append('<h2 id="trends">Google Trends: em alta agora por país</h2>'
                  '<p class="explica">Os termos que mais cresceram nas buscas nas últimas horas.</p>'
                  '<div class="tabela"><table><tr><th>País</th><th>Termo</th><th>Buscas</th><th>Notícia relacionada</th></tr>')
    for t in sorted(tendencias, key=lambda x: (x["pais"] != "BR", x["pais"], -x["trafego"])):
        n = t["noticias"][0] if t["noticias"] else None
        noticia = f"<a href='{e(n['link'])}' target='_blank'>{e(n['titulo'])}</a> <span class='sub'>{e(n['fonte'])}</span>" if n else ""
        partes.append(f"<tr><td>{e(NOMES_PAISES.get(t['pais'], t['pais']))}</td>"
                      f"<td><a href='{e(link_trends(t['termo'], t['pais']))}' target='_blank'>{e(t['termo'])}</a></td>"
                      f"<td>{formatar_trafego(t['trafego'])}</td><td>{noticia}</td></tr>")
    partes.append("</table></div>")

    # Wikipedia
    partes.append('<h2 id="wiki">Wikipedia: curiosidade disparando</h2>'
                  '<p class="explica">Artigos com 3x ou mais visitas que no dia anterior. Mostra o que as pessoas '
                  'querem entender, um tipo de interesse que costuma render no Discover.</p>'
                  '<div class="tabela"><table><tr><th>Wikipedia</th><th>Artigo</th><th>Visitas ontem</th><th>Crescimento</th></tr>')
    for w in sorted(picos_wiki, key=lambda x: -x["views"])[:60]:
        cresc = f"{w['crescimento']:.0f}x" if w["antes"] else "novo no top"
        partes.append(f"<tr><td>{e(w['wiki'])}</td><td><a href='{e(w['link'])}' target='_blank'>{e(w['artigo'])}</a></td>"
                      f"<td>{w['views']:,}</td><td>{cresc}</td></tr>".replace(",", "."))
    partes.append("</table></div>")

    # Manchetes por fonte
    partes.append('<h2 id="fontes">Manchetes por fonte</h2><p class="explica">Tudo o que foi coletado, para consulta.</p>')
    por_fonte = {}
    for m in manchetes:
        por_fonte.setdefault((m["pais"], m["fonte"]), []).append(m)
    for (pais, fonte), ms in sorted(por_fonte.items()):
        ms.sort(key=lambda m: m["data"] or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        itens = "".join(f"<li><a href='{e(m['link'])}' target='_blank'>{e(m['titulo'])}</a> "
                        f"<span class='f'>{tempo_atras(m['data'])}</span></li>" for m in ms[:40])
        partes.append(f"<details><summary>{e(NOMES_PAISES.get(pais, pais))} · {e(fonte)} ({len(ms)})</summary><ul>{itens}</ul></details>")

    falhas = [s for s in status if s[1]]
    if falhas:
        partes.append('<h2>Fontes que falharam nesta coleta</h2><ul>')
        partes.extend(f"<li class='erro'>{e(n)}: {e(err)}</li>" for n, err in falhas)
        partes.append("</ul>")
    partes.append(f"</div><script>{JS}</script></body></html>")
    return "".join(partes)


def salvar_csv(caminho, topicos, tendencias):
    nomes_cat = {"oportunidade": "Oportunidade (exterior)", "global": "Brasil + exterior", "brasil": "Brasil"}
    with open(caminho, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Categoria", "Assunto", "Pontos", "Novo", "Fontes exterior", "Fontes Brasil",
                    "Países", "Trends (buscas)"])
        for t in topicos:
            w.writerow([nomes_cat[t["categoria"]], t["rotulo"], str(t["pontos"]).replace(".", ","),
                        "sim" if t["novo"] else "", len(t["fontes_ext"]), len(t["fontes_br"]),
                        ", ".join(NOMES_PAISES.get(p, p) for p in t["paises_ext"]),
                        " | ".join(f"{tendencias[j]['pais']}: {formatar_trafego(tendencias[j]['trafego'])}"
                                   for j in t["trends"])])


# -------------------------------------------------------------------- main ----

def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print("Radar Discover: coletando fontes, aguarde (1 a 2 minutos)...")

    with ThreadPoolExecutor(max_workers=12) as ex:
        res_feeds = list(ex.map(coletar_fonte, FONTES))
        res_wiki = list(ex.map(coletar_wiki, WIKIPEDIAS))

    limite = AGORA - timedelta(hours=JANELA_HORAS)
    manchetes, tendencias, picos_wiki, status = [], [], [], []
    for (nome, pais, tipo, _), itens, erro in res_feeds:
        status.append((nome, erro or (None if itens else "feed vazio")))
        for d in itens:
            if tipo == "trends":
                tendencias.append({"pais": pais, "termo": d["titulo"], "norm": normalizar(d["titulo"]),
                                   "trafego": d["trafego"], "noticias": d["noticias"]})
                continue
            if d["data"] and d["data"] < limite:
                continue
            norm = normalizar(d["titulo"])
            manchetes.append({**d, "fonte": nome, "pais": pais, "tipo": tipo,
                              "norm": norm, "pad": f" {norm} "})
    for (_, nome), picos, erro in res_wiki:
        status.append((nome, erro))
        picos_wiki.extend(picos)

    ok = sum(1 for s in status if s[1] is None)
    print(f"  {ok} de {len(status)} fontes OK · {len(manchetes)} manchetes · "
          f"{len(tendencias)} termos do Trends · {len(picos_wiki)} picos na Wikipedia")
    for nome, erro in status:
        if erro:
            print(f"  [falhou] {nome}: {erro}")

    historico = carregar_historico()
    print("Analisando assuntos...")
    topicos = analisar(manchetes, tendencias, picos_wiki, historico)
    salvar_historico(historico, [t["chave"] for t in topicos[:300]])

    os.makedirs(PASTA_RELATORIOS, exist_ok=True)
    carimbo = datetime.now().strftime("%Y-%m-%d_%Hh%M")
    arq_html = os.path.join(PASTA_RELATORIOS, f"radar_{carimbo}.html")
    arq_csv = os.path.join(PASTA_RELATORIOS, f"radar_{carimbo}.csv")
    pagina = gerar_html(topicos, manchetes, tendencias, picos_wiki, status)
    with open(arq_html, "w", encoding="utf-8") as f:
        f.write(pagina)
    salvar_csv(arq_csv, topicos, tendencias)
    if "--site" in sys.argv:
        # Versão hospedada: o painel online sempre mostra site/index.html
        os.makedirs(os.path.join(PASTA, "site"), exist_ok=True)
        with open(os.path.join(PASTA, "site", "index.html"), "w", encoding="utf-8") as f:
            f.write(pagina)

    print("\nTOP 10 OPORTUNIDADES (viral lá fora, pouco coberto no Brasil):")
    for t in [t for t in topicos if t["categoria"] == "oportunidade"][:10]:
        print(f"  {t['pontos']:>5}  {t['rotulo']}  ({', '.join(t['paises_ext'])})")
    print("\nTOP 10 EM ALTA NO BRASIL:")
    for t in [t for t in topicos if t["categoria"] in ("brasil", "global")][:10]:
        print(f"  {t['pontos']:>5}  {t['rotulo']}")
    print(f"\nRelatório: {arq_html}\nPlanilha:  {arq_csv}")

    if "--sem-abrir" not in sys.argv:
        webbrowser.open("file:///" + arq_html.replace("\\", "/"))


if __name__ == "__main__":
    main()

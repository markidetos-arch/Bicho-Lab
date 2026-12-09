#!/usr/bin/env python3
"""Bicho Stats Lab · coletor de resultados (roda na GitHub Action).

Lê as páginas configuradas em coleta/bancas.json no site Deu no Poste, extrai as
extrações (data, horário e as 5 milhares) e junta em dados/bicho.json.

Segurança:
- só biblioteca padrão do Python (nenhum pacote de terceiros);
- só acessa https://deunopostenacional.com.br, em páginas com nome validado
  (nada de URL livre vinda de arquivo), e respeita o robots.txt;
- limite de tamanho e de tempo em cada download, sem seguir redirecionamento
  para outro site;
- tudo que entra no JSON é validado (data, horário, milhares, grupo);
- nunca sobrescreve uma extração já salva: se vier diferente, registra e mantém a antiga;
- grava de forma atômica (arquivo temporário + rename); se nada der certo, não mexe no arquivo.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import urllib.robotparser
from zoneinfo import ZoneInfo

HOST = "deunopostenacional.com.br"
BASE = f"https://{HOST}"
UA = "BichoStatsLab/1.0 (coleta pessoal para estudo estatistico; 1 acesso por pagina)"
MAX_BYTES = 3_000_000
TIMEOUT = 20
PAUSA = 3  # segundos entre páginas, para não sobrecarregar o site
DIAS_ACEITOS = 10  # só aceita extrações de até 10 dias atrás (a página mostra hoje/ontem)
MAX_EXTRACOES = 200_000
TZ = ZoneInfo("America/Sao_Paulo")

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG = os.path.join(RAIZ, "coleta", "bancas.json")
SAIDA = os.path.join(RAIZ, "dados", "bicho.json")

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+){0,10}$")
NOME_RE = re.compile(r"^[A-Z0-9 ._-]{1,20}$")
DATA_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def log(*a):
    print(*a, flush=True)


def sem_acento(s):
    return unicodedata.normalize("NFD", s).encode("ascii", "ignore").decode()


def nome_limpo(v):
    s = re.sub(r"[^A-Z0-9 ._-]", "", sem_acento(str(v)).upper())
    return re.sub(r"\s+", " ", s).strip()[:20]


def grupo(m):
    d = m % 100
    return 25 if d == 0 else (d + 3) // 4


# ---------------------------------------------------------------- download
class SemRedirecionarParaFora(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).hostname != HOST or not newurl.startswith("https://"):
            raise urllib.error.HTTPError(newurl, code, "redirecionamento para fora do site bloqueado", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(SemRedirecionarParaFora())


def baixa(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    with OPENER.open(req, timeout=TIMEOUT) as r:
        if r.status != 200:
            raise RuntimeError(f"HTTP {r.status}")
        if "text/html" not in r.headers.get("Content-Type", ""):
            raise RuntimeError("resposta não é HTML")
        data = r.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise RuntimeError("página grande demais")
        return data.decode("utf-8", "replace")


def robots():
    rp = urllib.robotparser.RobotFileParser()
    try:
        txt = baixa_texto_simples(f"{BASE}/robots.txt")
        rp.parse(txt.splitlines())
    except Exception as e:  # sem robots.txt = sem restrições declaradas
        log(f"robots.txt indisponível ({e}); seguindo com cuidado")
        rp.parse([])
    return rp


def baixa_texto_simples(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with OPENER.open(req, timeout=TIMEOUT) as r:
            return r.read(200_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ""
        raise


# ---------------------------------------------------------------- leitura da página
def html_para_linhas(h):
    h = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", h)
    h = re.sub(r"(?i)</t[dh]>", " | ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(tr|p|div|li|h[1-6]|table|section|article)>", "\n", h)
    h = re.sub(r"<[^>]+>", " ", h)
    h = html.unescape(h).replace("\xa0", " ")
    return [re.sub(r"[ \t]+", " ", l).strip() for l in h.split("\n") if l.strip()]


HORA_RE = re.compile(r"(?:SORTEIO|EXTRACAO|RESULTADO|HORARIO)[^0-9]{0,15}(\d{1,2})\s*(?:H\b|HS\b|HORAS?\b|:\d{2})")
DATA_BR_RE = re.compile(r"(\d{2})/(\d{2})/(\d{4})")
PREMIO_RE = re.compile(r"^\s*(\d{1,2})\s*[º°oª]?\s*(?:pr[eê]mio)?\s*[|:;\-–]?\s*(\d{3,6})\b(.*)$", re.I)


def le_blocos(linhas, banca):
    """Mesma lógica do app: cabeçalho com horário, linha com a data e linhas '1º | 1680 | Peru (20)'."""
    out, avisos = [], []
    data = hora = None
    pr, grupo_ok = {}, True

    def fecha():
        nonlocal pr, grupo_ok
        if data and hora is not None and all(i in pr for i in range(5)):
            if grupo_ok:
                out.append({"d": data, "b": banca, "e": f"{hora:02d}H", "p": [pr[i] for i in range(5)]})
            else:
                avisos.append(f"{data} {hora:02d}H descartada: grupo escrito não bate com a milhar")
        pr, grupo_ok = {}, True

    for l in linhas:
        sa = sem_acento(l).upper()
        hm = HORA_RE.search(sa)
        if hm:
            fecha()
            hora = int(hm.group(1)) if int(hm.group(1)) <= 23 else None
        dm = DATA_BR_RE.search(l)
        if dm and not re.match(r"^\s*\d{1,2}\s*[º°oª]", l):
            try:
                x = dt.date(int(dm.group(3)), int(dm.group(2)), int(dm.group(1))).isoformat()
                if pr:
                    fecha()
                data = x
            except ValueError:
                pass
        pm = PREMIO_RE.match(l)
        if pm and 1 <= int(pm.group(1)) <= 5:
            k, m = int(pm.group(1)) - 1, int(pm.group(2)) % 10000
            gm = re.search(r"\((\d{1,2})\)", pm.group(3)) or re.match(r"^\s*[|;\-–]?\s*(\d{1,2})\b", pm.group(3))
            if gm and int(gm.group(1)) != grupo(m):
                grupo_ok = False
            pr[k] = m
            if k == 4:
                fecha()
    fecha()
    return out, avisos


# ---------------------------------------------------------------- validação
def extracao_valida(x, hoje=None):
    if not isinstance(x, dict):
        return None
    d, b, e, p = x.get("d"), x.get("b"), x.get("e"), x.get("p")
    if not (isinstance(d, str) and DATA_RE.match(d)):
        return None
    try:
        dd = dt.date.fromisoformat(d)
    except ValueError:
        return None
    if hoje and not (hoje - dt.timedelta(days=DIAS_ACEITOS) <= dd <= hoje + dt.timedelta(days=1)):
        return None
    if not (isinstance(b, str) and NOME_RE.match(b) and isinstance(e, str) and NOME_RE.match(e)):
        return None
    if not (isinstance(p, list) and len(p) == 5 and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 9999 for v in p)):
        return None
    return {"d": d, "b": b, "e": e, "p": p}


def carrega_config():
    with open(CONFIG, encoding="utf-8") as f:
        cfg = json.load(f)
    fontes = []
    for x in cfg.get("fontes", []):
        pg, bc = str(x.get("pagina", "")), nome_limpo(x.get("banca", ""))
        if SLUG_RE.match(pg) and bc and NOME_RE.match(bc):
            fontes.append((pg, bc))
        else:
            log(f"config ignorada (nome inválido): {x!r}")
    if not fontes or len(fontes) > 30:
        raise SystemExit("coleta/bancas.json: precisa de 1 a 30 fontes válidas")
    return fontes


def carrega_saida():
    try:
        with open(SAIDA, encoding="utf-8") as f:
            o = json.load(f)
    except FileNotFoundError:
        return []
    lst = o.get("extracoes", []) if isinstance(o, dict) else []
    return [v for v in (extracao_valida(x) for x in lst) if v]


def main():
    hoje = dt.datetime.now(TZ).date()
    fontes = carrega_config()
    rp = robots()
    atuais = carrega_saida()
    chave = lambda x: f"{x['d']}|{x['b']}|{x['e']}"
    por_chave = {chave(x): x for x in atuais}
    novas = conflitos = sucesso = 0

    for i, (pagina, banca) in enumerate(fontes):
        url = f"{BASE}/{pagina}/"
        if not rp.can_fetch(UA, url):
            log(f"{url}: bloqueada pelo robots.txt, pulando")
            continue
        if i:
            time.sleep(PAUSA)
        try:
            linhas = html_para_linhas(baixa(url))
        except Exception as e:
            log(f"{url}: falhou ({e})")
            continue
        achadas, avisos = le_blocos(linhas, banca)
        for a in avisos:
            log(f"{url}: {a}")
        ok = [v for v in (extracao_valida(x, hoje) for x in achadas) if v]
        sucesso += 1
        log(f"{url}: {len(ok)} extração(ões) válida(s)")
        for x in ok:
            k = chave(x)
            if k not in por_chave:
                por_chave[k] = x
                novas += 1
            elif por_chave[k]["p"] != x["p"]:
                conflitos += 1
                log(f"conflito em {k}: mantive {por_chave[k]['p']}, a página mostra {x['p']}")

    if not sucesso:
        log("nenhuma página foi lida; dados/bicho.json não foi alterado")
        return 1
    if not novas:
        log("sem extrações novas")
        return 0

    lista = sorted(por_chave.values(), key=lambda x: (x["b"], x["e"], x["d"]))[-MAX_EXTRACOES:]
    saida = {"versao": 1, "fonte": BASE, "gerado": dt.datetime.now(TZ).isoformat(timespec="seconds"), "extracoes": lista}
    os.makedirs(os.path.dirname(SAIDA), exist_ok=True)
    tmp = SAIDA + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, SAIDA)
    log(f"gravado: {novas} nova(s), {conflitos} conflito(s), {len(lista)} no total")
    return 0


if __name__ == "__main__":
    sys.exit(main())

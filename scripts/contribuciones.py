"""Genera un mapa de calor (SVG) con los commits de todos los repos de una organización.

Uso: ORG=mrDesing502 GH_TOKEN=... python scripts/contribuciones.py profile/contribuciones.svg
Con GITHUB_TOKEN solo se ven los repos públicos; con un token con acceso a la org
(secreto ORG_TOKEN) se cuentan también los privados. Solo se publican conteos por día.
"""
import json
import os
import sys
import urllib.request
from datetime import date, datetime, timedelta, timezone

ORG = os.environ.get("ORG", "mrDesing502")
TOKEN = os.environ.get("GH_TOKEN", "")
TZ = timezone(timedelta(hours=int(os.environ.get("TZ_OFFSET", "-6"))))  # Guatemala
API = "https://api.github.com"


def get(url):
    """GET paginado a la API de GitHub; devuelve la lista completa."""
    items = []
    while url:
        req = urllib.request.Request(url, headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "org-contribuciones",
            **({"Authorization": f"Bearer {TOKEN}"} if TOKEN else {}),
        })
        try:
            with urllib.request.urlopen(req) as res:
                data = json.load(res)
                link = res.headers.get("Link", "")
        except urllib.error.HTTPError as err:
            if err.code == 409:  # repo vacío
                return items
            raise
        items.extend(data)
        url = next((p.split(";")[0].strip(" <>") for p in link.split(",") if 'rel="next"' in p), None)
    return items


def contar(desde):
    por_dia, vistos = {}, set()
    repos = get(f"{API}/orgs/{ORG}/repos?type=all&per_page=100")
    for repo in repos:
        if repo["name"] == ".github" or repo.get("fork"):
            continue
        for rama in get(f"{API}/repos/{ORG}/{repo['name']}/branches?per_page=100"):
            url = (f"{API}/repos/{ORG}/{repo['name']}/commits?per_page=100"
                   f"&sha={rama['name']}&since={desde.isoformat()}T00:00:00Z")
            for c in get(url):
                autor = (c.get("author") or {}).get("type")
                if c["sha"] in vistos or autor == "Bot" or len(c.get("parents", [])) > 1:
                    continue
                vistos.add(c["sha"])
                fecha = datetime.fromisoformat(c["commit"]["author"]["date"].replace("Z", "+00:00"))
                dia = fecha.astimezone(TZ).date()
                por_dia[dia] = por_dia.get(dia, 0) + 1
    return por_dia, len(repos) - 1


MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
COLORES = ["#161b2233", "#0e4429", "#006d32", "#26a641", "#39d353"]


def nivel(n, maximo):
    if n == 0:
        return 0
    return min(4, 1 + int(3 * n / max(maximo, 1)))


def svg(por_dia, hoy):
    celda, paso, izq, arriba = 11, 14, 32, 34
    inicio = hoy - timedelta(days=364)
    inicio -= timedelta(days=(inicio.weekday() + 1) % 7)  # semanas empiezan en domingo
    semanas = (hoy - inicio).days // 7 + 1
    ancho, alto = izq + semanas * paso + 10, arriba + 7 * paso + 34
    maximo = max(por_dia.values(), default=0)
    total = sum(n for d, n in por_dia.items() if d >= hoy - timedelta(days=364))
    activos = sum(1 for d, n in por_dia.items() if n and d >= hoy - timedelta(days=364))

    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{ancho}" height="{alto}" '
           f'viewBox="0 0 {ancho} {alto}" font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif">',
           '<style>text{fill:#8b949e;font-size:10px}.t{font-size:13px;font-weight:600;fill:#58a6ff}</style>',
           f'<text class="t" x="{izq}" y="14">{total} commits en {activos} días · último año · {ORG}</text>']
    mes_previo = None
    for s in range(semanas):
        dia0 = inicio + timedelta(days=7 * s)
        if dia0.month != mes_previo and dia0.day <= 7 and s < semanas - 2:
            out.append(f'<text x="{izq + s * paso}" y="{arriba - 6}">{MESES[dia0.month - 1]}</text>')
            mes_previo = dia0.month
        for d in range(7):
            dia = dia0 + timedelta(days=d)
            if dia > hoy:
                continue
            n = por_dia.get(dia, 0)
            out.append(f'<rect x="{izq + s * paso}" y="{arriba + d * paso}" width="{celda}" height="{celda}" '
                       f'rx="2" fill="{COLORES[nivel(n, maximo)]}"><title>{n} commits el {dia.isoformat()}</title></rect>')
    for d, nombre in ((1, "lun"), (3, "mié"), (5, "vie")):
        out.append(f'<text x="0" y="{arriba + d * paso + 9}">{nombre}</text>')
    y = arriba + 7 * paso + 16
    x = ancho - 10 - 5 * paso - 60
    out.append(f'<text x="{x}" y="{y + 9}">Menos</text>')
    for i, color in enumerate(COLORES):
        out.append(f'<rect x="{x + 34 + i * paso}" y="{y}" width="{celda}" height="{celda}" rx="2" fill="{color}"/>')
    out.append(f'<text x="{x + 34 + 5 * paso + 2}" y="{y + 9}">Más</text>')
    out.append(f'<text x="{izq}" y="{y + 9}">Actualizado {hoy.isoformat()}</text>')
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    destino = sys.argv[1] if len(sys.argv) > 1 else "profile/contribuciones.svg"
    hoy = datetime.now(TZ).date()
    por_dia, n_repos = contar(hoy - timedelta(days=371))
    os.makedirs(os.path.dirname(destino) or ".", exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        f.write(svg(por_dia, hoy))
    print(f"{n_repos} repos, {sum(por_dia.values())} commits -> {destino}")

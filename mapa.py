import json
from functools import lru_cache
from pathlib import Path

import plotly.graph_objects as go

from ibge import ESTADOS

ARQUIVO_MALHA = Path(__file__).with_name("dados") / "estados-brasil.geojson"


@lru_cache(maxsize=1)
def carregar_malha() -> dict:
    with ARQUIVO_MALHA.open(encoding="utf-8") as arquivo:
        return json.load(arquivo)


def mapa_por_estado(
    nome: str, frequencias: dict[str, int], maximo: int, escala: tuple[str, str]
) -> go.Figure:
    mapa = go.Figure()
    for com_dados in (False, True):
        codigos = [codigo for codigo in ESTADOS if (codigo in frequencias) == com_dados]
        if not codigos:
            continue
        malha = {
            "type": "FeatureCollection",
            "features": [
                feicao for feicao in carregar_malha()["features"]
                if feicao["properties"]["codarea"] in codigos
            ],
        }
        if com_dados:
            cores = [[0, escala[0]], [1, escala[1]]]
            hover = "%{text}<br>%{meta}: %{z:,.0f} pessoas<extra></extra>"
        else:
            cores = [[0, "#d5dbe0"], [1, "#d5dbe0"]]
            hover = "%{text}<br>Sem frequência divulgada<extra></extra>"
        mapa.add_choroplethmap(
            geojson=malha,
            featureidkey="properties.codarea",
            locations=codigos,
            z=[frequencias[codigo] for codigo in codigos] if com_dados else [0] * len(codigos),
            text=[ESTADOS[codigo] for codigo in codigos],
            meta=nome,
            hovertemplate=hover,
            marker=dict(line=dict(color="#ffffff", width=0.7)),
            colorscale=cores,
            zmin=0,
            zmax=max(1, maximo),
            showscale=com_dados,
            colorbar=dict(
                title=dict(text="Pessoas", side="top"),
                orientation="h",
                x=0.5,
                y=0,
                yanchor="top",
                len=0.38,
                thickness=8,
                nticks=4,
                tickformat=",.0f",
            ),
        )
    mapa.update_layout(
        map=dict(style="white-bg", center=dict(lat=-14.5, lon=-53), zoom=2.65),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        height=490,
        margin=dict(l=0, r=0, t=0, b=65),
        separators=",.",
        dragmode="pan",
    )
    return mapa

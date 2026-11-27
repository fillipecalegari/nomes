import json
from pathlib import Path

import pytest
import requests
import streamlit as st
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[1] / "app.py"


@pytest.fixture
def app():
    st.cache_data.clear()
    return AppTest.from_file(str(APP)).run()


def pesquisar(app, primeiro="", segundo=""):
    app.text_input[0].set_value(primeiro)
    if segundo:
        app.button[1].click().run()
        app.text_input[1].set_value(segundo)
    return app.button[0].click().run()


def dados_nacionais(*frequencias):
    return [{
        "localidade": "BR",
        "res": [
            {"periodo": f"[{ano},{ano + 10}[", "frequencia": valor}
            for ano, valor in frequencias
        ],
    }]


def test_campo_de_comparacao_so_aparece_apos_clicar(app, http):
    assert app.title[0].value == "Nomes no Brasil"
    assert "por década de nascimento e por estado" in app.markdown[0].value
    assert len(app.text_input) == 1
    assert app.button[1].label == "Comparar nomes"

    app.text_input[0].set_value("Maria")
    app.button[1].click().run()
    assert [campo.label for campo in app.text_input] == ["Primeiro nome", "Nome para comparar"]
    assert app.text_input[0].value == "Maria"
    assert "campo.focus()" in app.get("html")[0].proto.body

    app.text_input[1].set_value("José")
    app.button[1].click().run()
    assert len(app.text_input) == 1
    assert app.text_input[0].value == "Maria"

    app.button[1].click().run()
    assert app.text_input[1].value == ""
    http.assert_not_called()


def test_pesquisa_individual_exibe_total_grafico_e_estados(app, http, resposta):
    http.side_effect = [
        resposta(dados_nacionais((1950, 1000), (1960, 1200))),
        resposta([
            {"localidade": "22", "res": [{"frequencia": 400}]},
            {"localidade": "35", "res": [{"frequencia": 700}]},
        ]),
    ]

    pesquisar(app, "Maria")

    assert not app.exception
    assert not app.text_input
    assert [titulo.value for titulo in app.title] == ["Maria"]
    assert not any("Descubra quantas" in texto.value for texto in app.markdown)
    assert [botao.label for botao in app.button] == [
        "Buscar outro nome", "Comparar nomes", "Por época"
    ]
    assert (app.metric[0].label, app.metric[0].value) == ("Maria", "2.200")
    assert (app.metric[1].label, app.metric[1].value) == ("UFs com dados", "2/27")
    assert app.metric[1].proto.show_border
    grafico = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert grafico["data"][0]["y"][2] is None
    assert max(valor for valor in grafico["data"][0]["y"] if valor is not None) == 1200
    mapa = json.loads(app.get("plotly_chart")[1].proto.spec)
    sem_dados, com_dados = mapa["data"]
    assert com_dados["type"] == "choroplethmap"
    assert com_dados["featureidkey"] == "properties.codarea"
    assert dict(zip(com_dados["locations"], com_dados["z"])) == {"22": 400, "35": 700}
    assert len(sem_dados["locations"]) == 25
    assert "Sem frequência divulgada" in sem_dados["hovertemplate"]
    for camada in mapa["data"]:
        assert set(camada["locations"]) == {
            feicao["properties"]["codarea"] for feicao in camada["geojson"]["features"]
        }
    tabela = app.dataframe[0].value
    assert tabela["Unidade da Federação"].head(2).tolist() == ["São Paulo", "Piauí"]
    assert tabela["Pessoas"].isna().sum() == 25


def test_compara_na_propria_tela_e_pode_buscar_outro_nome(app, http, resposta):
    http.side_effect = [
        resposta(dados_nacionais((1950, 1000))),
        resposta([{"localidade": "35", "res": [{"frequencia": 700}]}]),
        resposta(dados_nacionais((1960, 800))),
        resposta([{"localidade": "35", "res": [{"frequencia": 400}]}]),
    ]
    pesquisar(app, "Maria")

    app.button[1].click().run()
    assert [campo.label for campo in app.text_input] == ["Nome para comparar"]
    assert "campo.focus()" in app.get("html")[0].proto.body
    assert app.title[0].value == "Maria"
    assert app.metric[0].label == "Maria"
    assert len(app.dataframe) == 1
    assert http.call_count == 2

    app.text_input[0].set_value("Maria")
    app.button[2].click().run()
    assert "dois nomes diferentes" in app.warning[0].value
    assert app.metric[0].label == "Maria"
    assert all("campo.focus()" not in bloco.proto.body for bloco in app.get("html"))
    assert http.call_count == 2

    app.text_input[0].set_value("José")
    app.button[2].click().run()
    assert not app.text_input
    assert app.title[0].value == "Maria vs José"
    assert [metrica.label for metrica in app.metric[:2]] == ["Maria", "José"]

    app.button[0].click().run()
    assert [campo.value for campo in app.text_input] == [""]
    assert app.title[0].value == "Nomes no Brasil"
    assert not app.metric


def test_compara_totais_series_e_estados(app, http, resposta):
    http.side_effect = [
        resposta(dados_nacionais((1950, 1000))),
        resposta(dados_nacionais((1960, 800))),
        resposta([{"localidade": "35", "res": [{"frequencia": 700}]}]),
        resposta([
            {"localidade": "22", "res": [{"frequencia": 400}]},
            {"localidade": "35", "res": [{"frequencia": 300}]},
        ]),
    ]

    pesquisar(app, "Maria", "José")

    assert not app.exception
    assert [titulo.value for titulo in app.title] == ["Maria vs José"]
    assert [(item.label, item.value) for item in app.metric] == [
        ("Maria", "1.000"), ("José", "800"),
        ("Maria · UFs com dados", "1/27"), ("José · UFs com dados", "2/27"),
    ]
    grafico = json.loads(app.get("plotly_chart")[0].proto.spec)
    assert [serie["name"] for serie in grafico["data"]] == ["Maria", "José"]
    assert len(app.dataframe) == 1
    tabela = app.dataframe[0].value
    assert tabela.columns.tolist() == ["Unidade da Federação", "Maria", "José"]
    assert tabela.iloc[0].tolist() == ["São Paulo", 700, 300]
    assert tabela.iloc[1]["Unidade da Federação"] == "Piauí"
    assert tabela.iloc[1]["José"] == 400
    assert tabela["Maria"].isna().iloc[1]

    mapa_maria = json.loads(app.get("plotly_chart")[1].proto.spec)
    assert mapa_maria["data"][-1]["meta"] == "Maria"
    assert app.radio[0].options == ["Maria", "José"]
    app.radio[0].set_value("José").run()
    assert not app.exception
    mapa_jose = json.loads(app.get("plotly_chart")[1].proto.spec)
    assert mapa_jose["data"][-1]["meta"] == "José"
    assert mapa_maria["data"][-1]["zmax"] == 700
    assert mapa_jose["data"][-1]["zmax"] == 400
    assert mapa_maria["data"][-1]["colorscale"] == [[0, "#c6e9e4"], [1, "#00665d"]]
    assert mapa_jose["data"][-1]["colorscale"] == [
        [0, "#f8d7c7"], [1, grafico["data"][1]["marker"]["color"]]
    ]
    assert dict(zip(mapa_jose["data"][-1]["locations"], mapa_jose["data"][-1]["z"])) == {
        "22": 400, "35": 300
    }
    assert http.call_count == 4


def test_linha_do_tempo_atualiza_mapa_sem_nova_requisicao_por_decada(app, http, resposta):
    def responder(url, *, params, timeout):
        if params is None:
            return resposta(dados_nacionais((1980, 1000), (2000, 1500)))
        if params == {"groupBy": "UF"}:
            return resposta([{"localidade": "35", "res": [{"frequencia": 2500}]}])
        if params == {"localidade": "35"}:
            return resposta([{"localidade": "35", "res": dados_nacionais(
                (1980, 1000), (2000, 1500)
            )[0]["res"]}])
        if params == {"localidade": "22"}:
            raise requests.Timeout()
        return resposta([])

    http.side_effect = responder
    pesquisar(app, "Maria")
    assert not app.select_slider
    assert http.call_count == 2

    app.button[2].click().run()
    assert not app.exception
    assert app.select_slider[0].options[0] == "Antes de 1930"
    assert app.select_slider[0].value == 2000
    assert app.button[2].label == "Todos os períodos"
    assert "1 de 27 UFs" in app.warning[0].value
    mapa = json.loads(app.get("plotly_chart")[1].proto.spec)["data"][-1]
    assert mapa["locations"] == ["35"]
    assert mapa["z"] == [1500]
    assert mapa["zmax"] == 1500
    assert http.call_count == 29

    app.select_slider[0].set_value(1980).run()
    mapa = json.loads(app.get("plotly_chart")[1].proto.spec)["data"][-1]
    assert mapa["z"] == [1000]
    assert mapa["zmax"] == 1500
    assert app.dataframe[0].value.iloc[0]["Pessoas"] == 2500
    assert http.call_count == 29

    app.button[2].click().run()
    assert not app.select_slider
    mapa = json.loads(app.get("plotly_chart")[1].proto.spec)["data"][-1]
    assert mapa["z"] == [2500]
    assert http.call_count == 29


@pytest.mark.parametrize(
    ("primeiro", "segundo", "mensagem"),
    [
        ("", "Maria", "Informe o primeiro nome"),
        ("José", "jose", "dois nomes diferentes"),
        ("Maria", "42", "apenas um primeiro nome"),
    ],
)
def test_valida_campos_sem_consultar_api(app, http, primeiro, segundo, mensagem):
    pesquisar(app, primeiro, segundo)

    assert mensagem in app.warning[0].value
    assert not app.metric
    http.assert_not_called()


def test_preserva_resultado_quando_segundo_nome_nao_e_encontrado(app, http, resposta):
    http.side_effect = [
        resposta(dados_nacionais((1950, 1000))),
        resposta([]),
        resposta([]),
    ]

    pesquisar(app, "Maria", "Nomesemregistro")

    assert app.metric[0].label == "Maria"
    assert "Nome não encontrado" in app.warning[0].value
    assert "frequências por estado" in app.warning[1].value
    assert len(app.get("plotly_chart")) == 1


def test_mostra_falha_de_conexao(app, http):
    http.side_effect = requests.ConnectionError

    pesquisar(app, "Maria")

    assert "Não foi possível conectar" in app.error[0].value
    assert not app.exception
    assert not app.metric

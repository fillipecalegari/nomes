import pytest
import requests

from ibge import (
    ESTADOS,
    TEMPO_LIMITE,
    URL_NOMES,
    ErroIBGE,
    SemDados,
    consultar_decadas,
    consultar_decadas_por_uf,
    consultar_estados,
    normalizar_nome,
)


@pytest.mark.parametrize(
    ("entrada", "esperado"),
    [(" José ", "JOSE"), ("Ísis", "ISIS"), ("Jose\u0301", "JOSE")],
)
def test_normaliza_nome(entrada, esperado):
    assert normalizar_nome(entrada) == esperado


@pytest.mark.parametrize("entrada", ["", "   ", "123", "Maria Clara", "José/João", "Ana-"])
def test_rejeita_entrada_invalida(entrada):
    with pytest.raises(ValueError, match="primeiro nome"):
        normalizar_nome(entrada)


def test_consulta_nacional_preserva_periodo_aberto_e_lacuna(http, resposta):
    http.return_value = resposta([
        {"localidade": "BR", "res": [
            {"periodo": "1930[", "frequencia": 300},
            {"periodo": "[1940,1950[", "frequencia": 500},
        ]}
    ])

    assert consultar_decadas("MARIA") == {0: 300, 1940: 500}
    http.assert_called_once_with(f"{URL_NOMES}/MARIA", params=None, timeout=TEMPO_LIMITE)


def test_consulta_geografica_usa_agrupamento_por_uf(http, resposta):
    http.return_value = resposta([
        {"localidade": "35", "res": [{"frequencia": 700, "proporcao": 1.2}]},
        {"localidade": "22", "res": [{"frequencia": 400, "proporcao": 2.1}]},
    ])

    assert consultar_estados("MARIA") == {"35": 700, "22": 400}
    http.assert_called_once_with(
        f"{URL_NOMES}/MARIA", params={"groupBy": "UF"}, timeout=TEMPO_LIMITE
    )


def test_consulta_decadas_por_uf_separa_falhas_e_frequencias_omitidas(http, resposta):
    def responder(url, *, params, timeout):
        uf = params["localidade"]
        if uf == "22":
            raise requests.Timeout()
        if uf == "33":
            return resposta([{"localidade": "BR", "res": []}])
        if uf == "35":
            return resposta([{
                "localidade": "35",
                "res": [
                    {"periodo": "1930[", "frequencia": 300},
                    {"periodo": "[1950,1960[", "frequencia": 500},
                ],
            }])
        return resposta([])

    http.side_effect = responder
    series, falhas = consultar_decadas_por_uf("MARIA")

    assert series == {"35": {0: 300, 1950: 500}}
    assert falhas == ["22", "33"]
    assert sorted(chamada.kwargs["params"]["localidade"] for chamada in http.call_args_list) == sorted(ESTADOS)


@pytest.mark.parametrize(
    ("dados", "mensagem"),
    [
        ([], "Nome não encontrado"),
        ([{"localidade": "BR", "res": []}], "não disponibilizou frequências"),
    ],
)
def test_consulta_sem_dados(http, resposta, dados, mensagem):
    http.return_value = resposta(dados)
    with pytest.raises(SemDados, match=mensagem):
        consultar_decadas("MARIA")


def test_estados_sem_dados(http, resposta):
    http.return_value = resposta([])
    with pytest.raises(SemDados, match="frequências por estado"):
        consultar_estados("MARIA")


@pytest.mark.parametrize(
    ("conteudo", "mensagem"),
    [
        (b"", "resposta vazia"),
        (b" ", "resposta vazia"),
        (b"{", "JSON inválido"),
        (b"{}", "formato inesperado"),
        (b'[{"localidade":"BR","res":[{"periodo":"[1930,1940[","frequencia":true}]}]',
         "formato inesperado"),
    ],
)
def test_trata_respostas_invalidas(http, resposta, conteudo, mensagem):
    http.return_value = resposta(conteudo=conteudo)
    with pytest.raises(ErroIBGE, match=mensagem):
        consultar_decadas("MARIA")


def test_trata_falha_http(http, resposta):
    http.return_value = resposta({}, status=503)
    with pytest.raises(ErroIBGE, match="503"):
        consultar_decadas("MARIA")


@pytest.mark.parametrize(
    ("falha", "mensagem"),
    [
        (requests.Timeout, "demorou para responder"),
        (requests.ConnectionError, "Não foi possível conectar"),
    ],
)
def test_trata_falha_de_rede(http, falha, mensagem):
    http.side_effect = falha
    with pytest.raises(ErroIBGE, match=mensagem):
        consultar_decadas("MARIA")

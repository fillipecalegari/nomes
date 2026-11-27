import json
from unittest.mock import Mock

import pytest
import requests


@pytest.fixture
def http(monkeypatch):
    get = Mock(spec=requests.get)
    monkeypatch.setattr(requests, "get", get)
    return get


@pytest.fixture
def resposta():
    def criar(dados=None, *, conteudo=None, status=200):
        resposta = requests.Response()
        resposta.status_code = status
        resposta.encoding = "utf-8"
        resposta.url = "https://servicodados.ibge.gov.br/api/v2/censos/nomes/MARIA"
        resposta._content = (
            json.dumps(dados).encode("utf-8") if conteudo is None else conteudo
        )
        return resposta

    return criar

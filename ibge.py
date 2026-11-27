import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

import requests

URL_NOMES = "https://servicodados.ibge.gov.br/api/v2/censos/nomes"
TEMPO_LIMITE = (3, 8)
ESTADOS = {
    "11": "Rondônia",
    "12": "Acre",
    "13": "Amazonas",
    "14": "Roraima",
    "15": "Pará",
    "16": "Amapá",
    "17": "Tocantins",
    "21": "Maranhão",
    "22": "Piauí",
    "23": "Ceará",
    "24": "Rio Grande do Norte",
    "25": "Paraíba",
    "26": "Pernambuco",
    "27": "Alagoas",
    "28": "Sergipe",
    "29": "Bahia",
    "31": "Minas Gerais",
    "32": "Espírito Santo",
    "33": "Rio de Janeiro",
    "35": "São Paulo",
    "41": "Paraná",
    "42": "Santa Catarina",
    "43": "Rio Grande do Sul",
    "50": "Mato Grosso do Sul",
    "51": "Mato Grosso",
    "52": "Goiás",
    "53": "Distrito Federal",
}


class ErroIBGE(Exception):
    """Erro que pode ser apresentado diretamente na interface."""


class SemDados(ErroIBGE):
    """A API não disponibilizou dados para a consulta."""


def normalizar_nome(nome: str) -> str:
    nome = unicodedata.normalize("NFC", nome.strip())
    if not all(parte.isalpha() for parte in re.split("[-'’]", nome)):
        raise ValueError("Digite apenas um primeiro nome por campo.")
    sem_acentos = "".join(
        caractere
        for caractere in unicodedata.normalize("NFD", nome)
        if not unicodedata.combining(caractere)
    )
    return sem_acentos.upper()


def requisitar(nome: str, *, params: dict[str, str] | None = None) -> list:
    url = f"{URL_NOMES}/{quote(nome, safe='')}"
    try:
        resposta = requests.get(url, params=params, timeout=TEMPO_LIMITE)
        resposta.raise_for_status()
    except requests.Timeout as erro:
        raise ErroIBGE("O IBGE demorou para responder. Tente novamente.") from erro
    except requests.ConnectionError as erro:
        raise ErroIBGE("Não foi possível conectar à API do IBGE. Verifique sua conexão.") from erro
    except requests.HTTPError as erro:
        raise ErroIBGE(
            f"A API do IBGE retornou um erro HTTP ({resposta.status_code}). Tente novamente."
        ) from erro
    except requests.RequestException as erro:
        raise ErroIBGE("Falha ao consultar a API do IBGE. Tente novamente.") from erro

    if not resposta.content.strip():
        raise SemDados("A API do IBGE retornou uma resposta vazia.")
    try:
        dados = resposta.json()
    except ValueError as erro:
        raise ErroIBGE("A API do IBGE retornou um JSON inválido.") from erro
    if not isinstance(dados, list):
        raise ErroIBGE("A API do IBGE retornou dados em um formato inesperado.")
    return dados


def inicio_periodo(periodo: str) -> int:
    if periodo == "1930[":
        return 0  # Período aberto: todos os nascimentos anteriores a 1930.
    intervalo = re.fullmatch(r"\[(\d{4}),(\d{4})\[", periodo)
    if not intervalo or int(intervalo[2]) - int(intervalo[1]) != 10:
        raise ValueError("Período inesperado")
    return int(intervalo[1])


def validar_frequencia(valor: int) -> int:
    if type(valor) is not int or valor < 0:
        raise ValueError("Frequência inválida")
    return valor


def consultar_decadas(nome: str, *, uf: str | None = None) -> dict[int, int]:
    dados = requisitar(nome, params={"localidade": uf} if uf else None)
    if not dados:
        raise SemDados("Nome não encontrado nos dados disponíveis do IBGE.")

    try:
        consulta, = dados
        if consulta["localidade"] != (uf or "BR") or not isinstance(consulta["res"], list):
            raise ValueError("A série não corresponde à localidade solicitada")
        decadas = {
            inicio_periodo(item["periodo"]): validar_frequencia(item["frequencia"])
            for item in consulta["res"]
        }
        if len(decadas) != len(consulta["res"]):
            raise ValueError("Períodos duplicados")
    except (KeyError, TypeError, ValueError) as erro:
        raise ErroIBGE("A API do IBGE retornou uma série por década em formato inesperado.") from erro
    if not decadas:
        raise SemDados("O IBGE não disponibilizou frequências por década para este nome.")
    return decadas


def consultar_estados(nome: str) -> dict[str, int]:
    dados = requisitar(nome, params={"groupBy": "UF"})
    try:
        estados = {}
        for item in dados:
            codigo = str(item["localidade"])
            if codigo not in ESTADOS or codigo in estados:
                raise ValueError("Código de UF inesperado ou duplicado")
            detalhe, = item["res"]
            estados[codigo] = validar_frequencia(detalhe["frequencia"])
    except (KeyError, TypeError, ValueError) as erro:
        raise ErroIBGE("A API do IBGE retornou dados por estado em formato inesperado.") from erro
    if not estados:
        raise SemDados("O IBGE não disponibilizou frequências por estado para este nome.")
    return estados


def consultar_decadas_por_uf(nome: str) -> tuple[dict[str, dict[int, int]], list[str]]:
    series = {}
    falhas = []
    with ThreadPoolExecutor(max_workers=6) as executor:
        consultas = {uf: executor.submit(consultar_decadas, nome, uf=uf) for uf in ESTADOS}
        for uf, consulta in consultas.items():
            try:
                series[uf] = consulta.result()
            except SemDados:
                continue
            except ErroIBGE:
                falhas.append(uf)
    return series, falhas

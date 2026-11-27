import plotly.graph_objects as go
import streamlit as st

from ibge import (
    ESTADOS,
    ErroIBGE,
    SemDados,
    consultar_decadas,
    consultar_decadas_por_uf,
    consultar_estados,
    normalizar_nome,
)
from mapa import mapa_por_estado

PERIODOS_CENSO = (0, *range(1930, 2010, 10))
EPOCAS = {ano: f"{ano}–{ano + 9}" if ano else "Antes de 1930" for ano in PERIODOS_CENSO}
CORES = ("#007b73", "#ba4d25")
ESCALAS_MAPA = (("#c6e9e4", "#00665d"), ("#f8d7c7", CORES[1]))
FONTE = (
    "Fonte: [API de Nomes do IBGE](https://servicodados.ibge.gov.br/api/docs/nomes?versao=2) "
    "· Censo Demográfico 2010"
)
buscar_decadas = st.cache_data(ttl=3600, max_entries=256)(consultar_decadas)
buscar_estados = st.cache_data(ttl=3600, max_entries=256)(consultar_estados)
buscar_decadas_por_uf = st.cache_data(ttl=300, max_entries=128)(consultar_decadas_por_uf)


def alternar_comparacao():
    st.session_state["comparacao_ativa"] = not st.session_state.get("comparacao_ativa", False)
    if st.session_state["comparacao_ativa"]:
        st.session_state["focar_comparacao"] = True
    else:
        st.session_state.pop("segundo_nome", None)


def iniciar_nova_busca():
    st.session_state.pop("nomes_pesquisados", None)
    st.session_state.pop("comparacao_nos_resultados", None)
    st.session_state["comparacao_ativa"] = False
    st.session_state["primeiro_nome"] = ""
    st.session_state.pop("segundo_nome", None)
    st.session_state.pop("mapa_por_epoca", None)


def alternar_comparacao_nos_resultados():
    aberta = st.session_state.get("comparacao_nos_resultados", False)
    st.session_state["comparacao_nos_resultados"] = not aberta
    if not aberta:
        st.session_state["focar_comparacao"] = True


def campo_comparacao(chave: str) -> str:
    with st.container(key="campo_comparacao"):
        nome = st.text_input("Nome para comparar", placeholder="Ex.: José", key=chave)
    if st.session_state.pop("focar_comparacao", False):
        st.html(
            """
            <script>
            (() => {
                const limite = performance.now() + 500;
                function focarCampo() {
                    const campo = document.querySelector(".st-key-campo_comparacao input");
                    if (campo) {
                        campo.focus();
                    } else if (performance.now() < limite) {
                        requestAnimationFrame(focarCampo);
                    }
                }
                requestAnimationFrame(focarCampo);
            })();
            </script>
            """,
            unsafe_allow_javascript=True,
        )
    return nome.strip()


def formulario():
    comparar = st.session_state.get("comparacao_ativa", False)
    with st.form("consulta"):
        primeiro = st.text_input(
            "Primeiro nome", placeholder="Ex.: Maria", key="primeiro_nome"
        ).strip()
        segundo = ""
        if comparar:
            segundo = campo_comparacao("segundo_nome")
        with st.container(horizontal=True):
            pesquisar = st.form_submit_button("Pesquisar", type="primary")
            st.form_submit_button(
                "Remover comparação" if comparar else "Comparar nomes",
                on_click=alternar_comparacao,
            )

    if not pesquisar:
        return
    if not primeiro:
        st.warning("Informe o primeiro nome para pesquisar.")
        return

    nomes = {}
    for nome in filter(None, (primeiro, segundo)):
        try:
            chave = normalizar_nome(nome)
        except ValueError as erro:
            st.warning(f"{nome}: {erro}")
            return
        if chave in nomes:
            st.warning("Informe dois nomes diferentes para comparar.")
            return
        nomes[chave] = nome.title()
    st.session_state["nomes_pesquisados"] = nomes
    st.rerun()


def formulario_comparacao(nomes: dict[str, str]):
    with st.form("comparar_resultados"):
        segundo = campo_comparacao("segundo_nome_resultados")
        comparar = st.form_submit_button("Comparar", type="primary")

    if not comparar:
        return
    if not segundo:
        st.warning("Informe o segundo nome para comparar.")
        return
    try:
        codigo = normalizar_nome(segundo)
    except ValueError as erro:
        st.warning(str(erro))
        return
    primeiro_codigo, primeiro_nome = next(iter(nomes.items()))
    if primeiro_codigo == codigo:
        st.warning("Informe dois nomes diferentes para comparar.")
        return

    st.session_state["nomes_pesquisados"] = {
        primeiro_codigo: primeiro_nome,
        codigo: segundo.title(),
    }
    st.session_state["comparacao_nos_resultados"] = False
    st.rerun()


def grafico_por_decada(series: dict[str, dict[int, int]]) -> go.Figure:
    periodos = sorted(set(PERIODOS_CENSO).union(*(serie.keys() for serie in series.values())))
    rotulos = ["Antes de 1930" if ano == 0 else str(ano) for ano in periodos]

    grafico = go.Figure()
    for (nome, frequencias), cor in zip(series.items(), CORES):
        grafico.add_bar(
            name=nome,
            x=rotulos,
            y=[frequencias.get(ano) for ano in periodos],
            marker_color=cor,
            hovertemplate="%{fullData.name} · %{y:,.0f} pessoas<extra></extra>",
        )
    grafico.update_layout(
        barmode="group",
        separators=",.",
        height=380,
        margin=dict(t=40, b=24, l=24, r=16),
        legend=dict(orientation="h", y=1.05),
        xaxis=dict(title="Década de nascimento", type="category"),
        yaxis=dict(title="Pessoas", rangemode="tozero"),
    )
    return grafico


def exibir_frequencias(series: dict[str, dict[int, int]]):
    st.subheader("Frequência nacional")
    for coluna, (nome, frequencias) in zip(st.columns(len(series)), series.items()):
        total = f"{sum(frequencias.values()):,}".replace(",", ".")
        coluna.metric(nome, total, border=True)
    st.caption(
        "Total disponível: soma das frequências nacionais por década divulgadas pelo IBGE. "
        "Períodos omitidos podem reduzir esse total."
    )
    st.subheader("Frequência por década de nascimento")
    st.plotly_chart(grafico_por_decada(series), width="stretch", config={"displaylogo": False})
    st.caption("Barras ausentes indicam períodos sem frequência divulgada.")


def exibir_estados(nomes: dict[str, str]):
    comparar = len(nomes) > 1
    frequencias_por_nome = {}
    avisos = []
    for codigo, nome in nomes.items():
        try:
            frequencias_por_nome[nome] = buscar_estados(codigo)
        except ErroIBGE as erro:
            avisos.append(f"{nome}: {erro}" if comparar else str(erro))
            frequencias_por_nome[nome] = {}

    tem_frequencias = any(frequencias_por_nome.values())
    cabecalho, indicadores = st.columns([3, 2], vertical_alignment="center")
    cabecalho.subheader("Distribuição por estado")
    if tem_frequencias:
        with indicadores.container(horizontal=True, horizontal_alignment="right"):
            for nome, frequencias in frequencias_por_nome.items():
                rotulo = f"{nome} · UFs com dados" if comparar else "UFs com dados"
                st.metric(rotulo, f"{len(frequencias)}/{len(ESTADOS)}", border=True, width="content")
    for aviso in avisos:
        st.warning(aviso)
    if not tem_frequencias:
        return

    exibir_mapa_estados(frequencias_por_nome, nomes)
    frequencias_por_coluna = (
        frequencias_por_nome if comparar else {"Pessoas": next(iter(frequencias_por_nome.values()))}
    )

    def ordenar_uf(codigo: str):
        # Frequências ausentes ficam depois de qualquer frequência divulgada.
        return (
            *(-frequencias.get(codigo, -1) for frequencias in frequencias_por_coluna.values()),
            ESTADOS[codigo],
        )

    linhas = []
    for codigo in sorted(ESTADOS, key=ordenar_uf):
        linha = {"Unidade da Federação": ESTADOS[codigo]}
        linha.update(
            (coluna, frequencias.get(codigo))
            for coluna, frequencias in frequencias_por_coluna.items()
        )
        linhas.append(linha)

    st.caption("A tabela reúne todos os períodos. Células vazias indicam UFs sem frequência divulgada.")
    st.dataframe(
        linhas,
        hide_index=True,
        width="stretch",
        column_config={
            coluna: st.column_config.NumberColumn(format="localized")
            for coluna in frequencias_por_coluna
        },
    )


def frequencias_por_epoca(codigo: str) -> tuple[dict[str, int], int]:
    epoca = st.select_slider(
        "Década de nascimento",
        options=list(EPOCAS),
        format_func=EPOCAS.__getitem__,
        value=PERIODOS_CENSO[-1],
    )
    series, falhas = buscar_decadas_por_uf(codigo)
    if falhas:
        st.warning(f"Não foi possível consultar {len(falhas)} de {len(ESTADOS)} UFs para a linha do tempo.")

    frequencias = {uf: decadas[epoca] for uf, decadas in series.items() if epoca in decadas}
    maximo = max((valor for decadas in series.values() for valor in decadas.values()), default=0)
    return frequencias, maximo


def exibir_mapa_estados(frequencias_por_nome: dict[str, dict[str, int]], nomes_por_codigo: dict[str, str]):
    nomes = list(frequencias_por_nome)
    nome = nomes[0]
    if len(nomes) > 1:
        nome = st.radio("Nome no mapa", nomes, horizontal=True)
    por_epoca = st.session_state.get("mapa_por_epoca", False)
    if st.button("Todos os períodos" if por_epoca else "Por época"):
        st.session_state["mapa_por_epoca"] = not por_epoca
        st.rerun()

    legenda = "Em cinza, UFs sem frequência disponível para esta visualização."
    if por_epoca:
        codigo = next(codigo for codigo, exibicao in nomes_por_codigo.items() if exibicao == nome)
        frequencias, maximo = frequencias_por_epoca(codigo)
        legenda += " A escala do nome permanece fixa ao navegar pelas épocas."
    else:
        frequencias = frequencias_por_nome[nome]
        maximo = max(frequencias.values(), default=0)
        if len(nomes) > 1:
            legenda += " Cada nome tem sua própria escala de cores."
    with st.container(key="mapa_estados"):
        st.plotly_chart(
            mapa_por_estado(nome, frequencias, maximo, ESCALAS_MAPA[nomes.index(nome)]),
            width="stretch",
            config={"displaylogo": False},
        )
        st.html(
            """
            <script>
            (() => {
                const secao = document.currentScript.closest(".st-key-mapa_estados");
                if (!secao || secao.dataset.fundoMapa) return;
                secao.dataset.fundoMapa = "transparente";

                function ajustarFundo() {
                    const grafico = secao.querySelector(".js-plotly-plot");
                    const mapa = grafico?._fullLayout?.map?._subplot?.map;
                    if (mapa?.getLayer("white-bg") &&
                        mapa.getPaintProperty("white-bg", "background-opacity") !== 0) {
                        mapa.setPaintProperty("white-bg", "background-opacity", 0);
                    }
                }

                new MutationObserver(ajustarFundo).observe(secao, {
                    childList: true, subtree: true
                });
                ajustarFundo();
            })();
            </script>
            """,
            unsafe_allow_javascript=True,
        )
    st.caption(legenda)


def exibir_resultados(nomes: dict[str, str]):
    series = {}
    nomes_encontrados = {}
    with st.spinner("Consultando a API do IBGE…"):
        for codigo, nome in nomes.items():
            try:
                series[nome] = buscar_decadas(codigo)
                nomes_encontrados[codigo] = nome
            except SemDados as erro:
                st.warning(f"{nome}: {erro}")
            except ErroIBGE as erro:
                st.error(f"{nome}: {erro}")

        if not series:
            return

        exibir_frequencias(series)
        exibir_estados(nomes_encontrados)


def main():
    nomes = st.session_state.get("nomes_pesquisados")
    titulo = " vs ".join(nomes.values()) if nomes else "Nomes no Brasil"
    st.set_page_config(page_title=titulo, layout="wide")

    if nomes:
        comparar = st.session_state.get("comparacao_nos_resultados", False)
        cabecalho, acoes = st.columns([3, 2], vertical_alignment="top")
        cabecalho.title(titulo)
        with acoes.container(horizontal=True, horizontal_alignment="right"):
            st.button("Buscar outro nome", type="primary", on_click=iniciar_nova_busca)
            st.button(
                "Fechar comparação" if comparar else "Comparar nomes",
                on_click=alternar_comparacao_nos_resultados,
            )
        if comparar:
            formulario_comparacao(nomes)
        exibir_resultados(nomes)
        st.caption(FONTE)
    else:
        st.title(titulo)
        st.write(
            "Descubra quantas pessoas têm um nome no Brasil e veja sua frequência "
            "por década de nascimento e por estado."
        )
        st.caption(FONTE)
        formulario()


if __name__ == "__main__":
    main()

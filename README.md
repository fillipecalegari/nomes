# Nomes no Brasil

Aplicativo em Python e Streamlit para consultar e comparar primeiros nomes na
[API de Nomes do IBGE](https://servicodados.ibge.gov.br/api/docs/nomes?versao=2).
Os resultados incluem a frequência nacional disponível, um gráfico de barras
por década de nascimento e uma visualização por unidade da Federação em mapa
interativo e tabela.

## Executar localmente

Use Python 3.12, a versão utilizada na validação do projeto.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

No macOS ou Linux, use `python3` para criar o ambiente e `.venv/bin/python` nos
dois comandos seguintes. Abra [o aplicativo local](http://localhost:8501),
informe um primeiro nome. Para preencher o segundo campo, clique em
**Comparar nomes**.
Use, por exemplo, **Maria** e **José**. O aplicativo precisa de acesso à internet
para consultar a API.

Após a pesquisa, clique em **Buscar outro nome** para abrir um formulário em
branco ou em **Comparar nomes** para adicionar outro nome diretamente na tela
de resultados.
Na comparação, as frequências por estado aparecem na mesma tabela, com uma
coluna para cada nome. Use **Nome no mapa** para alternar a visualização.
Cada nome tem uma escala de cores ajustada à sua maior frequência por UF.

Clique em **Por época** para percorrer as décadas de nascimento no mapa. A
escala do nome permanece fixa durante a navegação. O botão **Todos os
períodos** retorna ao mapa geral. A tabela e os cartões de cobertura continuam
mostrando os totais da pesquisa.

## Executar os testes

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
```

Os testes automatizados simulam as respostas HTTP e cobrem a integração com a
API e o formulário do Streamlit. Após instalar as dependências, é possível
executá-los sem conexão à internet.

## Como interpretar os dados

- A API v2 usa a base do **Censo Demográfico 2010**. As décadas se referem ao
  nascimento das pessoas recenseadas.
- O valor nacional exibido soma as frequências por década que a API
  disponibiliza. A API pode omitir frequências baixas, o que pode reduzir
  o total disponível. Barras e células vazias representam dados não divulgados.
- A tabela usa as frequências por UF retornadas pela API e inclui o Distrito
  Federal. A soma desses valores pode diferir do total nacional disponível.
- No mapa, passe o cursor sobre uma UF para ver a frequência. As UFs em cinza
  estão sem dados divulgados. Os contornos vêm da [malha simplificada do IBGE](https://servicodados.ibge.gov.br/api/v3/malhas/paises/BR?formato=application%2Fvnd.geo%2Bjson&qualidade=minima&intrarregiao=UF),
  incluída no projeto.

[Nota técnica do IBGE](https://censo2010.ibge.gov.br/nomes/nota.tecnica.pdf)

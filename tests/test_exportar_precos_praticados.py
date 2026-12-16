"""exportar_precos_praticados: a lista completa sai em planilha, sem passar pela conversa.

Regressão de uso real (CATSER 27332, dez/2026): 270 registros encontrados e
nenhuma lista entregue — o JSON (~200 KB) não cabia na resposta do assistente
e ``exportar_resultados`` exigiria que o modelo devolvesse tudo como argumento.
"""
from __future__ import annotations

import base64
import io
from unittest.mock import AsyncMock, patch

import pytest
from openpyxl import load_workbook

from mcp_radardeprecos import server as srv
from mcp_radardeprecos.tools.buscar_precos_praticados_compras import (
    buscar_precos_praticados_compras,
    compactar_preco,
    deduplicar_descricao,
)
from mcp_radardeprecos.tools.exportar_precos_praticados import exportar_precos_praticados

_ALVO = "mcp_radardeprecos.tools.buscar_precos_praticados_compras.compras_client.consultar_precos_servico"

_DESCRICAO = "Serviço de manutenção predial preventiva e corretiva"


def _registro(i: int) -> dict:
    return {
        "precoUnitario": 100.0 + i,
        "quantidade": 2,
        "niFornecedor": "99888777000166",
        "nomeFornecedor": f"Fornecedor {i}",
        "marca": None,
        "nomeOrgao": "Órgão Teste",
        "codigoUasg": "925944",
        "nomeUasg": "UASG Teste",
        "estado": "DF",
        "municipio": "Brasília",
        "dataCompra": "2026-03-10",
        "dataResultado": "2026-04-05",
        "descricaoItem": f"{_DESCRICAO} {_DESCRICAO}",
        "siglaUnidadeMedida": "MES",
        "nomeUnidadeMedida": "MÊS",
        "idCompra": 98367705000032030 + i,
    }


def _api(total: int):
    async def consultar(_codigo, *, pagina=1, tamanho_pagina=100, **_kw):
        inicio = (pagina - 1) * tamanho_pagina
        fim = min(inicio + tamanho_pagina, total)
        return {"resultado": [_registro(i) for i in range(inicio, fim)], "totalRegistros": total}
    return consultar


def _planilha(resultado: dict):
    return load_workbook(io.BytesIO(base64.b64decode(resultado["conteudo_base64"])))


async def test_exporta_os_270_registros_sem_devolver_a_lista():
    with patch(_ALVO, new=AsyncMock(side_effect=_api(270))) as api:
        r = await exportar_precos_praticados(
            27332, "servico", data_compra_inicio="2025-12-16", data_compra_fim="2026-12-16"
        )
    assert api.await_count == 3, "100 por página: 3 chamadas para 270 registros"
    assert r["total_encontrado"] == 270
    assert r["total_exportado"] == 270
    assert "precos" not in r and "registros" not in r
    assert r["nome_arquivo"].endswith(".xlsx")
    # A resposta que volta ao modelo fica pequena, mesmo com o arquivo dentro.
    sem_arquivo = {k: v for k, v in r.items() if k != "conteudo_base64"}
    assert len(str(sem_arquivo)) < 3000

    pasta = _planilha(r)
    assert pasta.sheetnames == ["Preços", "Resumo"]
    aba = pasta["Preços"]
    assert aba.max_row == 271
    cab = [c.value for c in aba[1]]
    assert cab[0] == "Nº" and "Preço unitário (R$)" in cab
    linha = [c.value for c in aba[2]]
    assert linha[cab.index("Descrição do item")] == _DESCRICAO, "descrição repetida pela fonte sai uma vez"
    assert linha[cab.index("Valor total (R$)")] == 200.0
    assert linha[cab.index("ID da compra")] == "98367705000032030", "id longo sai como texto, sem arredondar"
    assert aba.freeze_panes == "A2"
    data = aba.cell(row=2, column=cab.index("Data da compra") + 1)
    assert data.value.strftime("%d/%m/%Y") == "10/03/2026" and data.number_format == "DD/MM/YYYY"

    resumo = {row[0].value: row[1].value for row in pasta["Resumo"].iter_rows(min_row=3) if row[0].value}
    assert resumo["Registros exportados"] == 270
    assert resumo["Data da compra (início)"] == "2025-12-16"


async def test_csv_com_separador_ponto_e_virgula_e_bom():
    with patch(_ALVO, new=AsyncMock(side_effect=_api(3))):
        r = await exportar_precos_praticados(27332, "servico", formato="csv")
    texto = base64.b64decode(r["conteudo_base64"]).decode("utf-8")
    assert texto.startswith("﻿Nº;Data da compra;")
    assert ";100,0;" in texto or ";100,0\r" in texto
    assert len(texto.strip().splitlines()) == 4
    assert ";10/03/2026;05/04/2026;" in texto


async def test_sem_registros_explica_em_vez_de_gerar_arquivo_vazio():
    with patch(_ALVO, new=AsyncMock(return_value={"resultado": [], "totalRegistros": 0})):
        with pytest.raises(ValueError, match="nada para exportar"):
            await exportar_precos_praticados(27332, "servico")


async def test_formato_invalido():
    with pytest.raises(ValueError, match="formato"):
        await exportar_precos_praticados(27332, "servico", formato="pdf")


def test_deduplicar_descricao():
    assert deduplicar_descricao("ABC DEF ABC DEF") == "ABC DEF"
    assert deduplicar_descricao("  ABC   DEF ") == "ABC DEF"
    assert deduplicar_descricao("ABC ABD") == "ABC ABD"
    assert deduplicar_descricao(None) == ""


def test_compactar_preco_tira_so_o_que_nao_tem_valor():
    preco = {
        "preco_unitario": 10.0, "marca": None, "quantidade": 0,
        "unidade_fornecimento": {"sigla": None, "nome": None, "capacidade": None},
        "unidade_medida": {"sigla": "MES", "nome": "MÊS"},
        "pdm": {"codigo": None, "nome": None},
        "descricao_item": "X Y X Y",
    }
    assert compactar_preco(preco) == {
        "preco_unitario": 10.0, "quantidade": 0,
        "unidade_medida": {"sigla": "MES", "nome": "MÊS"},
        "descricao_item": "X Y",
    }


async def test_busca_compacta_reduz_o_tamanho_sem_perder_preco():
    with patch(_ALVO, new=AsyncMock(side_effect=_api(10))):
        cheio = await buscar_precos_praticados_compras(27332, "servico", limite=10)
        compacto = await buscar_precos_praticados_compras(27332, "servico", limite=10, compacto=True)
    assert [p["preco_unitario"] for p in compacto["precos"]] == [p["preco_unitario"] for p in cheio["precos"]]
    assert len(str(compacto["precos"])) < 0.75 * len(str(cheio["precos"]))
    assert compacto["unidades"] == cheio["unidades"]


async def test_tool_registrada_com_tela_e_como_geradora_de_arquivo():
    tools = {t.name: t for t in await srv.mcp.list_tools()}
    tool = tools["exportar_precos_praticados"]
    assert tool.meta["ui"]["resourceUri"] == srv.TELA_EXPORTACAO_URI
    assert tool.meta["ui/resourceUri"] == srv.TELA_EXPORTACAO_URI
    assert tool.annotations.readOnlyHint is False


async def test_tela_e_autocontida_e_usa_download_do_host():
    recursos = {str(r.uri): r for r in await srv.mcp.list_resources()}
    assert recursos[srv.TELA_EXPORTACAO_URI].mimeType == "text/html;profile=mcp-app"
    html = list(await srv.mcp.read_resource(srv.TELA_EXPORTACAO_URI))[0].content
    assert "ui/download-file" in html and "ui/initialize" in html
    assert "<script src" not in html and "<link" not in html and "http://" not in html

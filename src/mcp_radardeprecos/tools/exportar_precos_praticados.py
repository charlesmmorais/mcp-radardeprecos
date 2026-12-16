"""Tool MCP: consulta TODOS os preços praticados de um item e entrega a planilha pronta.

Por que existe (achado de uso real, CATSER 27332, dez/2026): a busca trouxe os
270 registros, mas o assistente não conseguiu entregar a lista. Dois gargalos,
nenhum deles na coleta:

- **Tamanho.** Cada registro tem ~750 caracteres em JSON; 270 viram ~200 KB,
  algo como 60 mil tokens. Transcrever isso numa resposta passa do limite de
  saída de qualquer assistente.
- **Exportação de mão dupla.** ``exportar_resultados`` recebe os registros
  como argumento: para gerar a planilha, o modelo teria de devolver ao
  servidor os mesmos 200 KB que acabou de receber. Na prática, não devolve.

Aqui o servidor faz o caminho inteiro sozinho — consulta todas as páginas,
monta a planilha e devolve só o resumo e o arquivo. Os registros nunca
passam pelo modelo, então o tamanho deixa de importar.
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone
from typing import Any, Literal

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..logging_utils import get_logger
from ..utils.arquivo_saida import gravar_documento
from .buscar_precos_praticados_compras import (
    _rotulo_unidade,
    buscar_precos_praticados_compras,
    deduplicar_descricao,
)

logger = get_logger(__name__)

FormatoPlanilha = Literal["xlsx", "csv"]

#: (cabeçalho, largura da coluna no Excel, formato numérico ou None)
_COLUNAS: list[tuple[str, int, str | None]] = [
    ("Nº", 6, None),
    ("Data da compra", 13, "DD/MM/YYYY"),
    ("Data do resultado", 13, "DD/MM/YYYY"),
    ("Órgão", 38, None),
    ("UASG", 9, None),
    ("Unidade compradora", 38, None),
    ("UF", 5, None),
    ("Município", 20, None),
    ("Fornecedor", 38, None),
    ("CNPJ do fornecedor", 19, None),
    ("Descrição do item", 60, None),
    ("Marca", 16, None),
    ("Unidade", 22, None),
    ("Quantidade", 12, "#,##0.##"),
    ("Preço unitário (R$)", 16, "#,##0.00"),
    ("Valor total (R$)", 17, "#,##0.00"),
    ("ID da compra", 20, None),
]

_AZUL = "1F5FBF"


def _numero(valor: Any) -> float | None:
    try:
        return float(valor) if valor is not None and valor != "" else None
    except (TypeError, ValueError):
        return None


def _data(valor: Any) -> date | str:
    """Data ISO vira data do Excel (filtra e ordena); o que não for data fica como veio."""
    try:
        return date.fromisoformat(str(valor)[:10]) if valor else ""
    except ValueError:
        return str(valor)


def _linha(n: int, p: dict[str, Any]) -> list[Any]:
    preco = _numero(p.get("preco_unitario"))
    qtd = _numero(p.get("quantidade"))
    uasg = p.get("uasg") or {}
    fornecedor = p.get("fornecedor") or {}
    return [
        n,
        _data(p.get("data_compra")),
        _data(p.get("data_resultado")),
        p.get("orgao") or "",
        uasg.get("codigo") or "",
        uasg.get("nome") or "",
        p.get("uf") or "",
        p.get("municipio") or "",
        fornecedor.get("nome") or "",
        fornecedor.get("cnpj") or "",
        deduplicar_descricao(p.get("descricao_item")),
        p.get("marca") or "",
        _rotulo_unidade(p) or "não informada",
        qtd,
        preco,
        round(preco * qtd, 2) if preco is not None and qtd is not None else None,
        str(p.get("id_compra") or ""),
    ]


def _filtros(args: dict[str, Any]) -> list[tuple[str, Any]]:
    rotulos = {
        "codigo_item_catalogo": "Código do item", "tipo_item": "Tipo", "tipo_codigo": "Tipo de código",
        "data_compra_inicio": "Data da compra (início)", "data_compra_fim": "Data da compra (fim)",
        "apenas_com_resultado": "Somente compras com resultado", "uf": "UF",
        "codigo_municipio": "Município (IBGE)", "codigo_uasg": "UASG", "poder": "Poder", "esfera": "Esfera",
    }
    saida = []
    for chave, rotulo in rotulos.items():
        valor = args.get(chave)
        if valor is None or valor == "":
            continue
        if isinstance(valor, bool):
            valor = "sim" if valor else "não"
        saida.append((rotulo, valor))
    return saida


def _montar_xlsx(linhas: list[list[Any]], resumo: list[tuple[str, Any]], avisos: list[str]) -> Workbook:
    pasta = Workbook()
    aba = pasta.active
    aba.title = "Preços"
    aba.append([c[0] for c in _COLUNAS])
    for linha in linhas:
        aba.append(linha)
    cab_fonte = Font(bold=True, color="FFFFFF")
    cab_fundo = PatternFill("solid", fgColor=_AZUL)
    for i, (_, largura, formato) in enumerate(_COLUNAS, start=1):
        celula = aba.cell(row=1, column=i)
        celula.font, celula.fill = cab_fonte, cab_fundo
        celula.alignment = Alignment(vertical="center", wrap_text=True)
        aba.column_dimensions[get_column_letter(i)].width = largura
        if formato:
            for linha in range(2, len(linhas) + 2):
                aba.cell(row=linha, column=i).number_format = formato
    aba.freeze_panes = "A2"
    if linhas:
        aba.auto_filter.ref = f"A1:{get_column_letter(len(_COLUNAS))}{len(linhas) + 1}"

    res = pasta.create_sheet("Resumo")
    res.column_dimensions["A"].width = 34
    res.column_dimensions["B"].width = 90
    res.append(["Preços praticados — Compras.gov.br (módulo Pesquisa de Preços)"])
    res["A1"].font = Font(bold=True, size=13, color=_AZUL)
    res.append([])
    for rotulo, valor in resumo:
        res.append([rotulo, valor])
        res.cell(row=res.max_row, column=1).font = Font(bold=True)
    if avisos:
        res.append([])
        res.append(["Avisos"])
        res.cell(row=res.max_row, column=1).font = Font(bold=True, color="9A5B00")
        for aviso in avisos:
            res.append(["", aviso])
            res.cell(row=res.max_row, column=2).alignment = Alignment(wrap_text=True, vertical="top")
    return pasta


def _celula_csv(valor: Any) -> Any:
    if valor is None:
        return ""
    if isinstance(valor, float):
        return str(valor).replace(".", ",")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    return valor


class _Csv:
    def __init__(self, linhas: list[list[Any]]) -> None:
        self._linhas = linhas

    def save(self, destino: Any) -> None:
        texto = io.StringIO()
        escritor = csv.writer(texto, delimiter=";")
        escritor.writerow([c[0] for c in _COLUNAS])
        for linha in self._linhas:
            escritor.writerow([_celula_csv(v) for v in linha])
        dados = ("﻿" + texto.getvalue()).encode("utf-8")  # BOM: o Excel abre com acento certo
        if isinstance(destino, (str, bytes)):
            with open(destino, "wb") as f:
                f.write(dados)
        else:
            destino.write(dados)


async def exportar_precos_praticados(
    codigo_item_catalogo: int,
    tipo_item: str,
    tipo_codigo: str = "codigoItemCatalogo",
    uf: str | None = None,
    codigo_municipio: int | None = None,
    codigo_uasg: str | None = None,
    apenas_com_resultado: bool = True,
    data_compra_inicio: str | None = None,
    data_compra_fim: str | None = None,
    poder: str | None = None,
    esfera: str | None = None,
    formato: FormatoPlanilha = "xlsx",
    caminho_saida: str | None = None,
) -> dict[str, Any]:
    """Consulta TODOS os preços praticados de um item (CATMAT/CATSER) e devolve a planilha pronta.

    **Use esta tool quando o usuário pedir a lista completa, integral ou
    "todos os registros"** de preços praticados — por exemplo, "todos os
    preços do CATSER 27332 nos últimos 12 meses". O servidor varre todas as
    páginas do Compras.gov.br e monta o arquivo sozinho: os registros NÃO
    voltam para a conversa, só o resumo (total, unidades, período,
    cobertura) e o arquivo. Assim a entrega não esbarra no tamanho da
    resposta. Não tente transcrever a lista na conversa nem repassá-la a
    ``exportar_resultados``: com centenas de registros, isso não cabe.

    Em clientes com MCP Apps (como o Microsoft 365 Copilot), abre uma tela com
    o resumo e o botão para baixar o arquivo.

    A planilha .xlsx tem duas abas: **Preços** (uma linha por registro:
    datas, órgão, UASG, UF, município, fornecedor, CNPJ, descrição, unidade,
    quantidade, preço unitário, valor total e ID da compra, com filtro) e
    **Resumo** (filtros da consulta, data e hora, totais, contagem por
    unidade, cobertura e avisos). Em .csv, só a lista, separada por ``;``.

    Os registros são itens de compras públicas concluídas, não contratos: a
    vinculação a um contrato exige conferência no PNCP.

    Args:
        codigo_item_catalogo: Código CATMAT (material) ou CATSER (serviço).
            Para descobri-lo a partir de texto, use ``descobrir_codigo_catalogo``.
        tipo_item: "material" ou "servico".
        tipo_codigo: Só para material: "codigoItemCatalogo" (padrão) ou
            "codigoPdm" (família de produto).
        uf: Sigla da UF (ex.: "DF").
        codigo_municipio: Código IBGE do município.
        codigo_uasg: Código da UASG compradora.
        apenas_com_resultado: Só compras concluídas, com preço pago (padrão True).
        data_compra_inicio: Início do período (AAAA-MM-DD). Informe junto com
            ``data_compra_fim``.
        data_compra_fim: Fim do período (AAAA-MM-DD), inclusive.
        poder: "E", "L" ou "J".
        esfera: "F", "E" ou "M".
        formato: "xlsx" (padrão) ou "csv".
        caminho_saida: Só em uso local (stdio): grava o arquivo nesse caminho.
            Omitido, o arquivo volta em ``conteudo_base64``.

    Returns:
        ``nome_arquivo`` e ``conteudo_base64`` (ou ``caminho_saida``),
        ``tamanho_bytes``, ``formato``, ``total_encontrado``,
        ``total_exportado``, ``contagem_por_unidade``, ``valor_total``,
        ``periodo``, ``cobertura``, ``consultado_em`` e ``avisos``. Nunca a
        lista de registros.
    """
    if formato not in ("xlsx", "csv"):
        raise ValueError("formato deve ser 'xlsx' ou 'csv'")
    filtros = dict(
        codigo_item_catalogo=codigo_item_catalogo, tipo_item=tipo_item, tipo_codigo=tipo_codigo,
        uf=uf, codigo_municipio=codigo_municipio, codigo_uasg=codigo_uasg,
        apenas_com_resultado=apenas_com_resultado, data_compra_inicio=data_compra_inicio,
        data_compra_fim=data_compra_fim, poder=poder, esfera=esfera,
    )
    busca = await buscar_precos_praticados_compras(**filtros, limite=100, buscar_todas_paginas=True)
    precos = busca.get("precos") or []
    total = busca.get("total_encontrado") or 0
    avisos = list(busca.get("avisos") or [])
    if not precos:
        raise ValueError(
            f"Nenhum preço praticado encontrado para o código {codigo_item_catalogo} "
            f"({tipo_item}) com esses filtros — nada para exportar."
        )

    linhas = [_linha(n, p) for n, p in enumerate(precos, start=1)]
    valor_total = round(sum(linha[15] or 0 for linha in linhas), 2)
    contagem = dict((busca.get("unidades") or {}).get("contagem_por_unidade") or {})
    sem_unidade = sum(1 for linha in linhas if linha[12] == "não informada")
    if sem_unidade:
        contagem["não informada"] = sem_unidade
    consultado_em = datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M")
    cobertura = busca.get("cobertura") or {}

    if formato == "xlsx":
        resumo = [
            ("Fonte", "Compras.gov.br — Dados Abertos, módulo Pesquisa de Preços"),
            ("Consultado em", consultado_em),
            *_filtros(filtros),
            ("Registros na fonte", total),
            ("Registros exportados", len(linhas)),
            ("Cobertura", cobertura.get("status", "")),
            *[(f"Unidade: {u}", q) for u, q in contagem.items()],
            ("Soma dos valores totais (R$)", valor_total),
            ("Observação", "Os registros são itens de compras públicas concluídas, não "
                           "necessariamente contratos. A vinculação contratual exige conferência no PNCP."),
        ]
        documento: Any = _montar_xlsx(linhas, resumo, avisos)
    else:
        documento = _Csv(linhas)

    logger.info(
        "exportar_precos_praticados codigo=%s tipo=%s total=%s exportados=%s formato=%s",
        codigo_item_catalogo, tipo_item, total, len(linhas), formato,
    )
    resultado = gravar_documento(
        documento, caminho_saida=caminho_saida, extensao=formato,
        prefixo_nome=f"precos_praticados_{tipo_item}_{codigo_item_catalogo}",
    )
    if len(linhas) < total:
        avisos.insert(0, f"Exportados {len(linhas)} de {total} registros — veja a cobertura.")
    resultado.update({
        "formato": formato,
        "codigo_item_catalogo": codigo_item_catalogo,
        "tipo_item": tipo_item,
        "total_encontrado": total,
        "total_exportado": len(linhas),
        "contagem_por_unidade": contagem,
        "valor_total": valor_total,
        "periodo": busca.get("periodo"),
        "cobertura": cobertura,
        "consultado_em": consultado_em,
        "avisos": avisos,
    })
    return resultado

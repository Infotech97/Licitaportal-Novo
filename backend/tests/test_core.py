from datetime import date

import httpx
import pytest
from app.ingestion import fetch_page, normalize


def test_normalize_preserves_null_and_cnpj():
    row = normalize(
        {
            "numeroControlePNCP": "x",
            "objetoCompra": "Aquisição",
            "orgaoEntidade": {"cnpj": "00123", "razaoSocial": "Órgão"},
            "unidadeOrgao": {
                "ufSigla": "AC",
                "codigoIbge": "1200401",
                "municipioNome": "Rio Branco",
            },
            "modalidadeId": 6,
            "dataPublicacaoPncp": "2026-12-01T15:00:00",
        }
    )
    assert row["valor_total_estimado"] is None
    assert row["orgao_cnpj"] == "00123"
    assert row["data_publicacao"] == date(2026, 12, 1)


@pytest.mark.asyncio
async def test_page_retries_rate_limit():
    count = 0

    def handler(request):
        nonlocal count
        count += 1
        return (
            httpx.Response(429, headers={"Retry-After": "0"})
            if count == 1
            else httpx.Response(200, json={"data": [], "totalPaginas": 1})
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await fetch_page(client, {"pagina": 1})
    assert result["data"] == []
    assert count == 2


@pytest.mark.asyncio
async def test_no_content_and_bad_shape():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(204))
    ) as client:
        assert await fetch_page(client, {}) == {"data": [], "totalPaginas": 0}
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"oops": []}))
    ) as client:
        with pytest.raises(ValueError, match="inválida"):
            await fetch_page(client, {})


@pytest.mark.asyncio
async def test_nonretryable_error_and_excessive_retry_after():
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(400))
    ) as client:
        with pytest.raises(httpx.HTTPStatusError):
            await fetch_page(client, {})
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda r: httpx.Response(429, headers={"Retry-After": "3600"})
        )
    ) as client:
        with pytest.raises(RuntimeError, match="Retry-After"):
            await fetch_page(client, {})


@pytest.mark.asyncio
async def test_timeout_attempts_are_bounded(monkeypatch):
    calls = []

    async def no_wait(*args):
        pass

    monkeypatch.setattr("app.ingestion.asyncio.sleep", no_wait)

    def fail(request):
        calls.append(request)
        raise httpx.ReadTimeout("PNCP indisponível", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(fail)) as client:
        with pytest.raises(httpx.ReadTimeout):
            await fetch_page(client, {})
    assert len(calls) == 3

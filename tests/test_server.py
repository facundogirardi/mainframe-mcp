from pathlib import Path

import pytest

from mainframe_mcp import server

EJEMPLOS = Path(__file__).parent.parent / "examples"


@pytest.fixture(autouse=True)
def root(monkeypatch):
    monkeypatch.setenv("MAINFRAME_MCP_ROOT", str(EJEMPLOS))


def test_herramientas_registradas():
    import asyncio
    import inspect

    result = server.mcp.list_tools()
    if inspect.isawaitable(result):
        result = asyncio.run(result)
    tools = {t.name for t in result}
    assert {"analyze_jcl", "dataset_lineage", "lint_jcl", "document_jcl", "explain_utility",
            "list_jcl_files", "read_jcl_file"} <= tools


def test_listar_y_leer():
    assert "CTAS0010.jcl" in server.list_jcl_files()
    assert server.read_jcl_file("CTAS0010.jcl").startswith("//CTAS0010 JOB")


def test_no_permite_salir_del_root():
    with pytest.raises(ValueError):
        server.read_jcl_file("../README.md")


def test_explain_utility():
    assert "VSAM" in server.explain_utility("idcams")
    assert "no es una utilidad" in server.explain_utility("CTAS0010")


def test_analyze():
    data = server.analyze_jcl(server.read_jcl_file("CTAS0010.jcl"))
    assert data["name"] == "CTAS0010"
    assert len(data["steps"]) == 3

from pathlib import Path

import pytest

from mainframe_mcp import jcl

EJEMPLO = (Path(__file__).parent.parent / "examples" / "CTAS0010.jcl").read_text(encoding="utf-8")


@pytest.fixture
def job():
    return jcl.parse(EJEMPLO)


def test_job(job):
    assert job.name == "CTAS0010"
    assert job.params["CLASS"] == "A"
    assert job.params["NOTIFY"] == "&SYSUID"  # viene de una línea de continuación
    assert job.warnings == []


def test_pasos(job):
    assert [s.name for s in job.steps] == ["BORRA", "ORDENA", "LISTA"]
    assert [s.program for s in job.steps] == ["IEFBR14", "SORT", "NATBATCH"]
    assert job.steps[2].params["PARM"] == "'SYS=PROD'"
    assert job.steps[1].comments == ["ORDENA LAS CUENTAS POR SUCURSAL Y NUMERO DE CUENTA"]
    assert "DFSORT" in job.steps[1].description


def test_dds_y_continuaciones(job):
    lista = job.steps[2]
    assert [dd.name for dd in lista.dds] == ["CMWKF01", "CMPRT01", "CMSYNIN"]
    prt = lista.dds[1]
    assert prt.dsn == "CTAS.LISTADO.SALDOS"
    assert prt.disp == ("NEW", "CATLG", "DELETE")
    assert prt.params["DCB"] == "(RECFM=FBA,LRECL=133)"
    assert lista.dds[2].is_instream


def test_instream_no_se_parsea_como_jcl(job):
    # Las tarjetas de control del SORT y de Natural no deben generar pasos ni advertencias.
    assert len(job.steps) == 3
    assert all("SORT FIELDS" not in w for w in job.warnings)


def test_disp_por_defecto():
    assert jcl.DD("X", {"DISP": "SHR"}).disp == ("SHR", "KEEP", "KEEP")
    assert jcl.DD("X", {}).disp == ("NEW", "DELETE", "DELETE")
    assert jcl.DD("X", {"DISP": "(,CATLG)"}).disp == ("NEW", "CATLG", "CATLG")


def test_split_operands_respeta_parentesis_y_comillas():
    assert jcl.split_operands("A=1,B=(X,Y),C='P,Q'") == ["A=1", "B=(X,Y)", "C='P,Q'"]


def test_comentario_en_linea_de_continuacion():
    src = "//J JOB A\n//S EXEC PGM=P\n//D DD DSN=A.B,   COMENTARIO\n//  DISP=SHR\n"
    dd = jcl.parse(src).steps[0].dds[0]
    assert dd.dsn == "A.B"
    assert dd.params["DISP"] == "SHR"


def test_exec_de_procedimiento_y_dd_concatenado():
    src = (
        "//J JOB A\n"
        "//S1 EXEC MIPROC,AMB=PROD\n"
        "//S2 EXEC PGM=P\n"
        "//LIB DD DSN=A.LOAD,DISP=SHR\n"
        "//    DD DSN=B.LOAD,DISP=SHR\n"
    )
    job = jcl.parse(src)
    assert job.steps[0].proc == "MIPROC"
    assert [dd.name for dd in job.steps[1].dds] == ["LIB", "LIB"]


def test_dd_data_con_dlm():
    src = "//J JOB A\n//S EXEC PGM=P\n//IN DD DATA,DLM=@@\n//ESTO ES DATO\n@@\n//OUT DD SYSOUT=*\n"
    step = jcl.parse(src).steps[0]
    assert [dd.name for dd in step.dds] == ["IN", "OUT"]


def test_lineage(job):
    lin = jcl.dataset_lineage(job)
    assert lin["CTAS.MAESTRO.CUENTAS"]["leido_en"] == ["ORDENA.SORTIN"]
    assert lin["CTAS.LISTADO.SALDOS"]["creado_en"] == ["LISTA.CMPRT01"]
    assert lin["CTAS.LISTADO.SALDOS"]["borrado_en"] == ["BORRA.DD1"]
    assert not any(dsn.startswith("&&") for dsn in lin)


def test_lint_ejemplo_sin_problemas(job):
    assert jcl.lint(job) == []


def test_lint_detecta_problemas():
    src = "//S EXEC PGM=P\n//NUEVO DD DSN=A.B,DISP=(NEW,CATLG)\n//S EXEC PGM=Q\n//X DD DSN=C.D\n"
    issues = jcl.lint(jcl.parse(src))
    assert "falta la sentencia JOB" in issues
    assert any("sin SPACE" in i for i in issues)
    assert any("duplicado" in i for i in issues)
    assert any("sin DISP" in i for i in issues)


def test_numeros_de_secuencia_se_ignoran():
    src = "//J JOB A".ljust(72) + "00010000\n" + "//S EXEC PGM=P".ljust(72) + "00020000\n"
    job = jcl.parse(src)
    assert job.steps[0].program == "P"


def test_markdown(job):
    md = jcl.to_markdown(job)
    assert md.startswith("# Job CTAS0010")
    assert "## Paso ORDENA — SORT" in md
    assert "| CMPRT01 | CTAS.LISTADO.SALDOS | NEW,CATLG,DELETE |" in md


def test_to_dict_es_serializable(job):
    import json

    data = json.loads(json.dumps(job.to_dict()))
    assert data["steps"][1]["description"].startswith("DFSORT")
    assert data["steps"][2]["dds"][1]["disp"] == ["NEW", "CATLG", "DELETE"]

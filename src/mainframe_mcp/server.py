"""Servidor MCP que expone herramientas de análisis de JCL a agentes de IA.

Se ejecuta por stdio, que es como lo lanzan Claude Desktop, Claude Code y
otros clientes MCP.
"""

import os
from pathlib import Path

from mcp.server.mcpserver import MCPServer

from . import jcl

mcp = MCPServer("mainframe-mcp")

MAX_FILE_BYTES = 2_000_000
JCL_SUFFIXES = {".jcl", ".cntl", ".txt", ".proc", ""}


def _root() -> Path:
    """Carpeta a la que el servidor tiene acceso de lectura (MAINFRAME_MCP_ROOT)."""
    return Path(os.environ.get("MAINFRAME_MCP_ROOT", ".")).resolve()


def _safe_path(relative: str) -> Path:
    root = _root()
    path = (root / relative).resolve()
    if path != root and root not in path.parents:
        raise ValueError(f"la ruta {relative!r} está fuera de MAINFRAME_MCP_ROOT")
    return path


def analyze_jcl(source: str) -> dict:
    """Analiza un job JCL y devuelve su estructura: nombre del job, pasos (programa o
    procedimiento, parámetros, comentarios) y los DD de cada paso con DSN y DISP."""
    return jcl.parse(source).to_dict()


def dataset_lineage(source: str) -> dict:
    """Indica, para cada dataset del job, en qué pasos se crea, se lee y se borra.
    Útil para entender dependencias entre jobs antes de migrarlos."""
    return jcl.dataset_lineage(jcl.parse(source))


def lint_jcl(source: str) -> list[str]:
    """Revisa un job JCL y lista problemas frecuentes: DD sin DISP, datasets nuevos
    sin SPACE, nombres de paso inválidos o duplicados, sentencias no reconocidas."""
    return jcl.lint(jcl.parse(source))


def document_jcl(source: str) -> str:
    """Genera documentación en Markdown del job: un apartado por paso con su
    programa, la descripción de la utilidad IBM, los comentarios y una tabla de DDs."""
    return jcl.to_markdown(jcl.parse(source))


def explain_utility(program: str) -> str:
    """Explica qué hace una utilidad estándar de z/OS (IDCAMS, SORT, IEBGENER, ...)."""
    desc = jcl.UTILITIES.get(program.strip().upper())
    if desc is None:
        return f"{program} no es una utilidad estándar conocida; probablemente sea un programa de la aplicación."
    return desc


def list_jcl_files(subdir: str = ".") -> list[str]:
    """Lista los archivos JCL disponibles dentro de MAINFRAME_MCP_ROOT."""
    base = _safe_path(subdir)
    root = _root()
    return sorted(
        str(p.relative_to(root)).replace("\\", "/")
        for p in base.rglob("*")
        if p.is_file() and p.suffix.lower() in JCL_SUFFIXES
    )


def read_jcl_file(path: str) -> str:
    """Lee un archivo JCL de MAINFRAME_MCP_ROOT (solo lectura, rutas relativas)."""
    p = _safe_path(path)
    if p.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("el archivo es demasiado grande")
    return p.read_text(encoding="utf-8", errors="replace")


def utilities_catalog() -> str:
    """Catálogo de utilidades de z/OS que reconoce el servidor."""
    return "\n".join(f"{name}: {desc}" for name, desc in sorted(jcl.UTILITIES.items()))


# Registro explícito: las funciones siguen siendo llamables directamente (y testeables).
for _fn in (analyze_jcl, dataset_lineage, lint_jcl, document_jcl, explain_utility, list_jcl_files, read_jcl_file):
    mcp.tool()(_fn)
mcp.resource("mainframe://utilities")(utilities_catalog)


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()

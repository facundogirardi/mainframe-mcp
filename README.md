# mainframe-mcp

[![CI](https://github.com/facundogirardi/mainframe-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/facundogirardi/mainframe-mcp/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11%20|%203.12%20|%203.13-3776AB?logo=python&logoColor=white)
![MCP](https://img.shields.io/badge/Model_Context_Protocol-server-6B4FBB)

Servidor **MCP** ([Model Context Protocol](https://modelcontextprotocol.io)) que les da a los agentes de IA (Claude Desktop, Claude Code y cualquier otro cliente MCP) herramientas para **entender JCL de z/OS**.

En un proyecto de modernización de mainframe, el primer paso es entender qué hace cada job: qué programas corre, qué datasets lee y cuáles crea. Un LLM puede leer JCL, pero se equivoca con las continuaciones, los valores por defecto de `DISP` y los datos *instream*. Este servidor hace ese análisis de forma **determinística** y le entrega al agente datos estructurados.

## Objetivo

- Que un agente de IA pueda **entender JCL de z/OS** sin equivocarse con continuaciones, `DISP` por defecto o datos instream.
- Ser el primer paso de un proyecto de modernización: saber qué corre cada job, qué lee y qué genera.

## Herramientas

| Herramienta | Qué hace |
|---|---|
| `analyze_jcl` | Estructura del job: pasos, programa o PROC, parámetros, comentarios y DDs con DSN y DISP |
| `dataset_lineage` | Para cada dataset: en qué pasos se crea, se lee y se borra |
| `lint_jcl` | DD sin `DISP`, datasets nuevos sin `SPACE`, pasos duplicados o mal nombrados, sentencias no reconocidas |
| `document_jcl` | Documentación en Markdown del job |
| `explain_utility` | Qué hace una utilidad IBM (IDCAMS, SORT, IEBGENER, IKJEFT01, DSNUTILB...) |
| `list_jcl_files` / `read_jcl_file` | Acceso de **solo lectura** a una carpeta de JCL (`MAINFRAME_MCP_ROOT`), sin poder salir de ella |

Recurso: `mainframe://utilities`, el catálogo de utilidades reconocidas.

El parser soporta continuaciones, comentarios `//*`, columnas de secuencia (73-80), `DD *` y `DD DATA,DLM=`, DDs concatenados, `EXEC` de procedimientos y los valores por defecto de `DISP` de z/OS.

## Ejemplo

Con el servidor conectado, se le puede pedir a Claude:

> Analizá los jobs de la carpeta `batch/` y decime qué datasets crea `CTAS0010` y qué otros jobs los leen.

El agente llama a `list_jcl_files`, `read_jcl_file` y `dataset_lineage`, y responde con datos reales del JCL:

```json
{
  "CTAS.MAESTRO.CUENTAS": { "creado_en": [], "leido_en": ["ORDENA.SORTIN"], "borrado_en": [] },
  "CTAS.LISTADO.SALDOS":  { "creado_en": ["LISTA.CMPRT01"], "leido_en": ["BORRA.DD1"], "borrado_en": ["BORRA.DD1"] }
}
```

## Instalación

```bash
pip install git+https://github.com/facundogirardi/mainframe-mcp
```

### Claude Code

```bash
claude mcp add mainframe --env MAINFRAME_MCP_ROOT=/ruta/a/jcl -- mainframe-mcp
```

### Claude Desktop

En `claude_desktop_config.json`:

```json
{
  "mcpServers": {
    "mainframe": {
      "command": "mainframe-mcp",
      "env": { "MAINFRAME_MCP_ROOT": "/ruta/a/jcl" }
    }
  }
}
```

### Docker

```bash
docker build -t mainframe-mcp .
docker run -i --rm -v /ruta/a/jcl:/data:ro mainframe-mcp
```

## Uso como librería

```python
from mainframe_mcp import jcl

job = jcl.parse(open("examples/CTAS0010.jcl").read())
print([s.program for s in job.steps])   # ['IEFBR14', 'SORT', 'NATBATCH']
print(jcl.lint(job))                     # []
print(jcl.to_markdown(job))
```

## Desarrollo

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
ruff check .
pytest
```

El CI corre lint y tests en Python 3.11, 3.12 y 3.13, y construye la imagen Docker.

## Roadmap

- [ ] Expansión de PROCs y símbolos (`SET`, `&VAR`)
- [ ] Grafo de dependencias entre jobs a partir de varios JCL
- [ ] Parser de copybooks COBOL para describir registros
- [ ] Transporte HTTP (streamable) para desplegarlo como servicio compartido

## Flujo de trabajo con Git

- `main` es la rama estable: siempre compila y pasa los tests.
- Cada cambio se hace en una rama corta que sale de `main`, con un prefijo según el tipo: `feat/`, `fix/`, `docs/` o `chore/`.
- Los commits son chicos y describen qué cambia y por qué (por ejemplo, `fix: redondeo de importes negativos`).
- Se abre un Pull Request contra `main`. GitHub Actions corre `ruff`, los tests con `pytest` en Python 3.11, 3.12 y 3.13, y el build de la imagen. Se mergea solo con el CI en verde.

```bash
git switch main && git pull
git switch -c feat/mi-cambio
# cambios + tests; antes de subir, lo mismo que corre el CI:
pip install -e ".[dev]"
ruff check .
pytest -v
git add -A && git commit -m "feat: descripción del cambio"
git push -u origin feat/mi-cambio
gh pr create --fill
```

## Licencia

MIT

<!-- portfolio:start -->
---

### Más proyectos

Este repo forma parte de mi portfolio de **Go, Cloud (GCP), Python e IA aplicada a la modernización mainframe**.

| Proyecto | Qué hace | Stack |
|---|---|---|
| [legacy2go-ai](https://github.com/facundogirardi/legacy2go-ai) | Traduce Natural, COBOL y JCL a Go idiomático usando Claude | Go · IA |
| [recordlayout-web](https://github.com/facundogirardi/recordlayout-web) | Diseños de registro COBOL/Natural en la web ([demo](https://recordlayout-web-copognmqpa-uc.a.run.app/#ejemplo=MOVIM.cbl)) | Go · TypeScript · Cloud Run |
| [recordlayout](https://github.com/facundogirardi/recordlayout) | CLI de diseños de registro a JSON/CSV con totales | Go |
| [gcp-mainframe-ingest](https://github.com/facundogirardi/gcp-mainframe-ingest) | Pipeline serverless GCS → Eventarc → Cloud Run → BigQuery con Terraform | Go · GCP |
| [go-scraper](https://github.com/facundogirardi/go-scraper) | Crawler concurrente con CLI y versión web en tiempo real ([demo](https://go-scraper-web-copognmqpa-uc.a.run.app)) | Go · TypeScript · Cloud Run |
| [mfconv](https://github.com/facundogirardi/mfconv) | Conversor de archivos mainframe (EBCDIC, COMP-3) a CSV/JSONL | Rust |
| [go-para-natural](https://github.com/facundogirardi/go-para-natural) | Curso de Go para programadores Natural/ADABAS | Go |

[Perfil de GitHub](https://github.com/facundogirardi) · [CV](https://storage.googleapis.com/cv-facundo-2026/CV-Facundo-Girardi.pdf) · [LinkedIn](https://www.linkedin.com/in/facundo-girardi/)
<!-- portfolio:end -->

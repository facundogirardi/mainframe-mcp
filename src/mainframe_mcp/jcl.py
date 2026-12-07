"""Parser de JCL (Job Control Language de z/OS) sin dependencias externas.

Convierte el texto de un job en estructuras de datos: job, pasos (EXEC) y
datasets (DD), con sus comentarios. Es tolerante a errores: lo que no entiende
lo reporta como advertencia en vez de fallar.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

# Utilidades IBM más comunes y qué hacen.
UTILITIES: dict[str, str] = {
    "IEFBR14": "No hace nada; se usa para crear o borrar datasets mediante DISP.",
    "SORT": "DFSORT: ordena, filtra, une y reformatea registros.",
    "ICEMAN": "DFSORT: ordena, filtra, une y reformatea registros.",
    "SYNCSORT": "Syncsort: ordena, filtra, une y reformatea registros.",
    "ICETOOL": "Utilidad de DFSORT para varias operaciones sobre datasets en un solo paso.",
    "IDCAMS": "Access Method Services: define, borra, copia e imprime datasets VSAM y no VSAM.",
    "IEBGENER": "Copia datasets secuenciales o los imprime.",
    "IEBCOPY": "Copia, comprime y fusiona datasets particionados (PDS/PDSE).",
    "IEBCOMPR": "Compara dos datasets secuenciales o particionados.",
    "IKJEFT01": "Ejecuta TSO en batch; habitual para programas DB2 (DSN RUN) y REXX.",
    "IKJEFT1B": "Ejecuta TSO en batch; habitual para programas DB2 (DSN RUN) y REXX.",
    "DSNUTILB": "Utilidades de DB2: LOAD, UNLOAD, REORG, RUNSTATS, COPY.",
    "ADARUN": "Ejecuta utilidades o programas batch de ADABAS.",
    "NATBATCH": "Ejecuta programas Natural en batch.",
    "FTP": "Transfiere archivos por FTP.",
    "IRXJCL": "Ejecuta un exec REXX en batch.",
    "DFSRRC00": "Región batch de IMS.",
    "IEHLIST": "Lista el contenido de catálogos y VTOCs.",
    "IEHPROGM": "Mantenimiento de datasets y catálogos (utilidad histórica).",
}

_STMT = re.compile(r"^//(?P<name>[A-Z0-9$#@.]{0,17})\s+(?P<op>\S+)\s*(?P<rest>.*)$", re.IGNORECASE)
_NAME_RULE = re.compile(r"^[A-Z$#@][A-Z0-9$#@]{0,7}$")


@dataclass
class DD:
    name: str
    params: dict[str, str] = field(default_factory=dict)
    line: int = 0

    @property
    def dsn(self) -> str | None:
        return self.params.get("DSN") or self.params.get("DSNAME")

    @property
    def disp(self) -> tuple[str, str, str]:
        """DISP=(estado, normal, anormal) con los valores por defecto de z/OS."""
        raw = self.params.get("DISP", "")
        parts = [p.strip() for p in raw.strip("()").split(",")] if raw else []
        parts += [""] * (3 - len(parts))
        status = parts[0] or "NEW"
        normal = parts[1] or ("KEEP" if status in ("OLD", "SHR", "MOD") else "DELETE")
        abnormal = parts[2] or normal
        return status, normal, abnormal

    @property
    def is_instream(self) -> bool:
        return "*" in self.params or "DATA" in self.params


@dataclass
class Step:
    name: str
    program: str | None = None
    proc: str | None = None
    params: dict[str, str] = field(default_factory=dict)
    comments: list[str] = field(default_factory=list)
    dds: list[DD] = field(default_factory=list)
    line: int = 0

    @property
    def description(self) -> str | None:
        return UTILITIES.get(self.program or "")


@dataclass
class Job:
    name: str | None = None
    params: dict[str, str] = field(default_factory=dict)
    steps: list[Step] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        d = asdict(self)
        for step, raw in zip(self.steps, d["steps"], strict=True):
            raw["description"] = step.description
            for dd, raw_dd in zip(step.dds, raw["dds"], strict=True):
                raw_dd["dsn"] = dd.dsn
                raw_dd["disp"] = list(dd.disp)
        return d


def split_operands(text: str) -> list[str]:
    """Separa operandos por coma respetando paréntesis y comillas simples."""
    out: list[str] = []
    buf: list[str] = []
    depth = 0
    quoted = False
    for ch in text:
        if ch == "'":
            quoted = not quoted
        elif not quoted and ch == "(":
            depth += 1
        elif not quoted and ch == ")":
            depth -= 1
        if ch == "," and depth == 0 and not quoted:
            out.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    if buf and "".join(buf).strip():
        out.append("".join(buf).strip())
    return out


def parse_params(text: str) -> dict[str, str]:
    """Convierte 'PGM=X,DISP=(NEW,CATLG)' en {'PGM': 'X', 'DISP': '(NEW,CATLG)'}.

    Los operandos posicionales (sin '=') se guardan con su propio valor como clave.
    """
    params: dict[str, str] = {}
    for op in split_operands(text):
        if "=" in op:
            key, _, value = op.partition("=")
            params[key.strip().upper()] = value.strip()
        elif op:
            params[op.upper()] = ""
    return params


def _strip_operands(rest: str) -> str:
    """Quita el comentario que sigue a los operandos (lo que viene tras el primer blanco fuera de comillas)."""
    quoted = False
    for i, ch in enumerate(rest):
        if ch == "'":
            quoted = not quoted
        elif ch == " " and not quoted:
            return rest[:i]
    return rest


def _logical_statements(text: str):
    """Genera (nro_línea, sentencia) uniendo continuaciones y separando comentarios //*."""
    lines = text.splitlines()
    i = 0
    in_stream = False
    delimiter = "/*"
    ends_on_slashes = False  # DD * termina también con una línea //; DD DATA no
    while i < len(lines):
        raw = lines[i][:72].rstrip()  # columnas 73-80 son números de secuencia
        lineno = i + 1
        i += 1
        if in_stream:
            if raw.startswith(delimiter):
                in_stream = False
                continue
            if ends_on_slashes and raw.startswith("//"):
                in_stream = False
            else:
                continue
        if not raw.startswith("//"):
            continue  # datos sueltos o sentencias JES2 (/*JOBPARM, /*ROUTE)
        if raw.startswith("//*"):
            yield lineno, "COMMENT", raw[3:].strip()
            continue
        m = _STMT.match(raw)
        if not m:
            if raw.strip() != "//":
                yield lineno, "STMT", raw
            continue
        operands = _strip_operands(m.group("rest"))
        while operands.endswith(",") and i < len(lines):
            nxt = lines[i][:72].rstrip()
            if not nxt.startswith("//") or nxt.startswith("//*"):
                break
            i += 1
            cont = _strip_operands(nxt[2:].lstrip())
            if not cont:
                break
            operands += cont
        name, op = m.group("name"), m.group("op")
        yield lineno, "STMT", f"//{name} {op} {operands}".rstrip()
        if op.upper() == "DD":
            params = parse_params(operands)
            if "*" in params or "DATA" in params:
                in_stream = True
                ends_on_slashes = "*" in params
                delimiter = params.get("DLM", "").strip("'") or "/*"


def parse(text: str) -> Job:
    """Parsea un job JCL completo."""
    job = Job()
    pending_comments: list[str] = []
    current: Step | None = None

    for lineno, kind, content in _logical_statements(text):
        if kind == "COMMENT":
            if content:
                pending_comments.append(content)
            continue
        m = _STMT.match(content)
        if not m:
            job.warnings.append(f"línea {lineno}: sentencia no reconocida")
            continue
        name = m.group("name").upper()
        op = m.group("op").upper()
        params = parse_params(_strip_operands(m.group("rest")))

        if op == "JOB":
            job.name = name or None
            job.params = params
        elif op == "EXEC":
            program = params.get("PGM")
            proc = params.get("PROC")
            if not program and not proc:
                # EXEC NOMBRE  -> invocación de un procedimiento
                positional = next((k for k, v in params.items() if v == ""), None)
                proc = positional
            current = Step(
                name=name or f"(sin nombre, línea {lineno})",
                program=program.upper() if program else None,
                proc=proc.upper() if proc else None,
                params=params,
                comments=pending_comments,
                line=lineno,
            )
            pending_comments = []
            job.steps.append(current)
        elif op == "DD":
            dd = DD(name=name, params=params, line=lineno)
            if current is None:
                if name not in ("JOBLIB", "JOBCAT"):
                    job.warnings.append(f"línea {lineno}: DD {name} fuera de un paso")
                continue
            if not name and current.dds:
                # DD concatenado: hereda el nombre del anterior
                dd.name = current.dds[-1].name
            current.dds.append(dd)
        elif op in ("PROC", "PEND", "SET", "INCLUDE", "JCLLIB", "IF", "ELSE", "ENDIF", "OUTPUT", "CNTL", "ENDCNTL"):
            continue
        else:
            job.warnings.append(f"línea {lineno}: operación desconocida {op}")
    return job


def dataset_lineage(job: Job) -> dict[str, dict[str, list[str]]]:
    """Para cada dataset indica en qué pasos se lee, se crea o se borra."""
    lineage: dict[str, dict[str, list[str]]] = {}
    for step in job.steps:
        for dd in step.dds:
            dsn = dd.dsn
            if not dsn or dsn.startswith("&&"):
                continue
            entry = lineage.setdefault(dsn.upper(), {"creado_en": [], "leido_en": [], "borrado_en": []})
            status, normal, _ = dd.disp
            ref = f"{step.name}.{dd.name}"
            if status == "NEW":
                entry["creado_en"].append(ref)
            else:
                entry["leido_en"].append(ref)
            if normal == "DELETE" and status != "NEW":
                entry["borrado_en"].append(ref)
    return lineage


def lint(job: Job) -> list[str]:
    """Reglas de buenas prácticas y errores frecuentes."""
    issues = list(job.warnings)
    if job.name is None:
        issues.append("falta la sentencia JOB")
    seen: set[str] = set()
    for step in job.steps:
        if not _NAME_RULE.match(step.name):
            issues.append(f"{step.name}: nombre de paso inválido (1-8 caracteres, empieza con letra o $#@)")
        if step.name in seen:
            issues.append(f"{step.name}: nombre de paso duplicado")
        seen.add(step.name)
        if step.program and not step.dds and step.program != "IEFBR14":
            issues.append(f"{step.name}: el programa {step.program} no tiene DDs")
        for dd in step.dds:
            if dd.is_instream or "DUMMY" in dd.params or "SYSOUT" in dd.params:
                continue
            if dd.dsn and "DISP" not in dd.params:
                issues.append(f"{step.name}.{dd.name}: {dd.dsn} sin DISP (por defecto NEW,DELETE)")
            status, normal, _ = dd.disp
            if status == "NEW" and dd.dsn and not dd.dsn.startswith("&&"):
                if "SPACE" not in dd.params and "LIKE" not in dd.params:
                    issues.append(f"{step.name}.{dd.name}: dataset nuevo {dd.dsn} sin SPACE")
            if status == "OLD" and normal == "DELETE" and dd.dsn and not dd.dsn.startswith("&&"):
                issues.append(f"{step.name}.{dd.name}: {dd.dsn} se borra al terminar el paso; verificar")
    return issues


def to_markdown(job: Job) -> str:
    """Documentación legible del job."""
    lines = [f"# Job {job.name or '(sin nombre)'}", ""]
    for step in job.steps:
        target = step.program or (f"PROC {step.proc}" if step.proc else "?")
        lines.append(f"## Paso {step.name} — {target}")
        if step.description:
            lines.append(f"_{step.description}_")
        for c in step.comments:
            lines.append(f"> {c}")
        if step.dds:
            lines += ["", "| DD | Dataset | DISP |", "|---|---|---|"]
            for dd in step.dds:
                dsn = dd.dsn or ("(instream)" if dd.is_instream else ", ".join(dd.params) or "-")
                disp = ",".join(dd.disp) if dd.dsn else "-"
                lines.append(f"| {dd.name} | {dsn} | {disp} |")
        lines.append("")
    return "\n".join(lines)

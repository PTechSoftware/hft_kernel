#!/usr/bin/env python3
"""Arma el manual del curso a partir de las lecciones de doc/.

Genera:
  doc/MANUAL.md                    todas las lecciones en un solo Markdown
  doc/kernel_ptechos-manual.pdf    el mismo contenido en PDF, con índice y marcadores

Requisitos:
  pip install markdown-it-py mdit-py-plugins pygments
  Google Chrome o Chromium (se usa en modo headless para imprimir el PDF).
  Si no lo encuentra, indicar la ruta con la variable de entorno CHROME.

Uso:
  python3 doc/build_manual.py            # MD + PDF
  python3 doc/build_manual.py --md-only  # solo MANUAL.md
"""

from __future__ import annotations

import datetime
import html
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

DOC = Path(__file__).resolve().parent
ROOT = DOC.parent
OUT_MD = DOC / "MANUAL.md"
OUT_PDF = DOC / "kernel_ptechos-manual.pdf"
TITLE = "kernel_ptechos"
SUBTITLE = "Curso guiado para construir un sistema operativo en Rust"

# (archivo, ancla, título que reemplaza al H1 original o None para conservarlo)
INTRO = ("README.md", "intro", "Introducción y plan del curso")
APPENDICES = [
    ("glosario.md", "glosario", "Apéndice A — Glosario"),
    ("recursos.md", "recursos", "Apéndice B — Bibliografía y recursos"),
]
MODULES = [
    ("I. Fundamentos", ["00", "01"]),
    ("II. Memoria", ["02", "03", "04"]),
    ("III. Interrupciones y tiempo", ["05", "06"]),
    ("IV. Concurrencia", ["07", "08"]),
    ("V. Plataforma", ["09", "10"]),
    ("VI. Procesos", ["11"]),
    ("VII. Entrada/salida", ["12", "13", "14"]),
    ("VIII. Rendimiento", ["15"]),
]


def lessons() -> list[Path]:
    return sorted(p for p in DOC.glob("[0-9][0-9]-*.md"))


def git(*args: str) -> str:
    try:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


def repo_blob_base() -> str | None:
    url = git("remote", "get-url", "origin")
    m = re.match(r"(?:https://|git@)github\.com[:/](.+?)(?:\.git)?$", url)
    return f"https://github.com/{m.group(1)}/blob/main/" if m else None


# ---------------------------------------------------------------- Markdown

def rewrite_links(text: str, anchors: dict[str, str], blob: str | None) -> str:
    """Convierte los links entre archivos en links internos del manual."""

    def repl(m: re.Match) -> str:
        label, target = m.group(1), m.group(2)
        path, _, _frag = target.partition("#")
        if path in anchors:
            return f"[{label}](#{anchors[path]})"
        if path.startswith("../"):
            rel = path[3:]
            return f"[{label}]({blob}{rel})" if blob else f"{label} (`{rel}`)"
        return m.group(0)

    # [texto](destino) sin esquema (http, mailto) ni ancla pura
    return re.sub(r"\[([^\]]*)\]\((?![a-z]+:|#)([^)\s]+)\)", repl, text)


def section(path: Path, anchor: str, new_title: str | None,
            anchors: dict[str, str], blob: str | None) -> str:
    text = path.read_text(encoding="utf-8").strip("\n")
    if new_title:
        text = re.sub(r"\A# .*", f"# {new_title}", text, count=1)
    text = rewrite_links(text, anchors, blob)
    return f'<a id="{anchor}"></a>\n\n{text}\n'


def build_markdown() -> tuple[str, list[tuple[str, str, str]]]:
    files = lessons()
    blob = repo_blob_base()
    anchors = {p.name: "lec-" + p.name[:2] for p in files}
    anchors[INTRO[0]] = INTRO[1]
    for name, anchor, _ in APPENDICES:
        anchors[name] = anchor

    titles = {}
    for p in files:
        first = p.read_text(encoding="utf-8").splitlines()[0]
        titles[p.name[:2]] = first.lstrip("# ").strip()

    # Índice
    toc = ["## Índice", "", f"- [{INTRO[2]}](#{INTRO[1]})"]
    for module, nums in MODULES:
        toc.append(f"- **Módulo {module}**")
        for n in nums:
            if n in titles:
                toc.append(f"  - [{titles[n]}](#lec-{n})")
    for _, anchor, title in APPENDICES:
        toc.append(f"- [{title}](#{anchor})")

    commit = git("rev-parse", "--short", "HEAD") or "sin git"
    today = datetime.date.today().isoformat()
    header = [
        f"# {TITLE} — {SUBTITLE}",
        "",
        f"> Manual generado automáticamente desde `doc/` el {today} "
        f"(commit `{commit}`). No editar a mano: modificar las lecciones y "
        "volver a correr `python3 doc/build_manual.py`.",
        "",
        *toc,
        "",
    ]

    parts = ["\n".join(header),
             section(DOC / INTRO[0], INTRO[1], INTRO[2], anchors, blob)]
    for p in files:
        parts.append(section(p, anchors[p.name], None, anchors, blob))
    for name, anchor, title in APPENDICES:
        parts.append(section(DOC / name, anchor, title, anchors, blob))

    meta = [(INTRO[1], INTRO[2], "")]
    meta += [(anchors[p.name], titles[p.name[:2]], "") for p in files]
    meta += [(a, t, "") for _, a, t in APPENDICES]
    return "\n\n---\n\n".join(parts), meta


# ---------------------------------------------------------------- HTML / PDF

CSS = """
@page { size: A4; margin: 18mm 16mm 18mm 16mm; }
html { font-family: "DejaVu Serif", "Noto Serif", Georgia, serif; font-size: 10.5pt;
       line-height: 1.45; color: #1d1d1f; }
body { margin: 0; }
h1, h2, h3, h4 { font-family: "DejaVu Sans", "Noto Sans", Arial, sans-serif;
                 line-height: 1.2; color: #12233d; page-break-after: avoid; }
h1 { font-size: 21pt; border-bottom: 2px solid #12233d; padding-bottom: 4pt;
     margin-top: 0; break-before: page; }
h2 { font-size: 14.5pt; margin-top: 18pt; border-bottom: 1px solid #c9d3e0; padding-bottom: 2pt; }
h3 { font-size: 12pt; margin-top: 14pt; }
h4 { font-size: 10.5pt; }
a { color: #1a5bb5; text-decoration: none; }
p, li { orphans: 3; widows: 3; }
code { font-family: "DejaVu Sans Mono", "Noto Sans Mono", monospace; font-size: 8.8pt;
       background: #f1f3f6; padding: 0 2px; border-radius: 2px; }
pre { font-family: "DejaVu Sans Mono", "Noto Sans Mono", monospace; font-size: 8.2pt;
      line-height: 1.3; background: #f6f8fa; border: 1px solid #dde2e8; border-radius: 4px;
      padding: 7pt 9pt; white-space: pre-wrap; word-break: break-word;
      page-break-inside: avoid; }
pre code { background: none; padding: 0; font-size: inherit; }
table { border-collapse: collapse; width: 100%; margin: 8pt 0; font-size: 9pt;
        page-break-inside: auto; }
tr { page-break-inside: avoid; }
th, td { border: 1px solid #c9d3e0; padding: 3pt 5pt; vertical-align: top; text-align: left; }
th { background: #e8eef6; font-family: "DejaVu Sans", Arial, sans-serif; }
td code, th code { font-size: 8pt; word-break: break-word; }
blockquote { margin: 8pt 0; padding: 4pt 10pt; border-left: 3px solid #1a5bb5;
             background: #f3f7fc; color: #33415c; }
hr { display: none; }
.resp { display: block; margin: 3pt 0 6pt 0; padding: 4pt 8pt; background: #f4f8f1;
        border-left: 3px solid #5a9a3a; font-size: 9.5pt; }
.resp > strong:first-child { color: #3d6b26; }
input[type=checkbox] { margin-right: 4pt; }
li.task-list-item { list-style: none; margin-left: -14pt; }
.cover { height: 250mm; display: flex; flex-direction: column; justify-content: center;
         text-align: center; }
.cover h1 { border: none; font-size: 34pt; break-before: auto; margin: 0; }
.cover .sub { font-family: "DejaVu Sans", Arial, sans-serif; font-size: 15pt;
              color: #33415c; margin-top: 10pt; }
.cover .meta { margin-top: 40pt; font-size: 10pt; color: #5b6472; }
.toc { break-before: page; }
.toc h1 { break-before: auto; }
.toc ul { list-style: none; padding-left: 0; }
.toc ul ul { padding-left: 16pt; }
.toc li { margin: 3pt 0; }
.toc > ul > li { margin-top: 7pt; font-family: "DejaVu Sans", Arial, sans-serif; }
"""


def render_html(md_text: str) -> str:
    try:
        from markdown_it import MarkdownIt
        from mdit_py_plugins.anchors import anchors_plugin
        from mdit_py_plugins.tasklists import tasklists_plugin
        from pygments import highlight
        from pygments.formatters import HtmlFormatter
        from pygments.lexers import get_lexer_by_name
        from pygments.util import ClassNotFound
    except ImportError:
        sys.exit("Faltan dependencias: pip install markdown-it-py mdit-py-plugins pygments")

    def hl(code: str, lang: str, _attrs) -> str:
        if lang:
            try:
                lexer = get_lexer_by_name({"asm": "nasm"}.get(lang, lang))
                return highlight(code, lexer, HtmlFormatter(nowrap=True))
            except ClassNotFound:
                pass
        return html.escape(code)

    md = (MarkdownIt("commonmark", {"html": True, "highlight": hl, "typographer": False})
          .enable("table")
          .enable("strikethrough")
          .use(anchors_plugin, max_level=3, permalink=False)
          .use(tasklists_plugin))

    # Quitar la cabecera del MD (título + nota + índice): en el PDF va una portada propia.
    body_md = md_text.split("\n\n---\n\n", 1)[1]
    body = md.render(body_md)
    # El ancla de cada lección pasa al H1, para que el link caiga en la página correcta.
    body = re.sub(r'<a id="([^"]+)"></a>\s*<h1 id="[^"]*">', r'<h1 id="\1">', body)

    # Respuestas de autoevaluación: en papel van siempre visibles.
    body = re.sub(r"<details>\s*<summary>(.*?)</summary>",
                  r'<span class="resp"><strong>\1.</strong> ', body, flags=re.S)
    body = body.replace("</details>", "</span>")

    toc_md = md_text.split("## Índice", 1)[1].split("\n\n---\n\n", 1)[0]
    toc = md.render(toc_md)

    commit = git("rev-parse", "--short", "HEAD") or "sin git"
    today = datetime.date.today().strftime("%d/%m/%Y")
    pyg = HtmlFormatter(style="friendly").get_style_defs("pre")
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8">
<title>{TITLE} — Manual del curso</title>
<style>{CSS}\n{pyg}</style></head>
<body>
<section class="cover">
  <h1>{TITLE}</h1>
  <div class="sub">{SUBTITLE}</div>
  <div class="meta">Manual del curso · {today} · commit {commit}</div>
</section>
<section class="toc"><h1 id="indice">Índice</h1>{toc}</section>
{body}
</body></html>"""


def find_chrome() -> str | None:
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                 "chrome", "msedge"):
        if shutil.which(name):
            return shutil.which(name)
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
              "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"):
        if Path(p).exists():
            return p
    return None


def print_pdf(html_text: str) -> None:
    chrome = find_chrome()
    if not chrome:
        sys.exit("No encontré Chrome/Chromium. Indicá la ruta con CHROME=/ruta/al/navegador")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "manual.html"
        src.write_text(html_text, encoding="utf-8")
        cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
               f"--user-data-dir={Path(tmp) / 'profile'}",
               "--no-pdf-header-footer", "--generate-pdf-document-outline",
               f"--print-to-pdf={OUT_PDF}", src.as_uri()]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        if r.returncode != 0 or not OUT_PDF.exists():
            sys.exit(f"Chrome falló:\n{r.stderr}")


def main() -> None:
    md_text, _ = build_markdown()
    OUT_MD.write_text(md_text, encoding="utf-8")
    print(f"OK  {OUT_MD.relative_to(ROOT)}  ({md_text.count(chr(10)) + 1} líneas)")
    if "--md-only" in sys.argv:
        return
    print_pdf(render_html(md_text))
    print(f"OK  {OUT_PDF.relative_to(ROOT)}  ({OUT_PDF.stat().st_size // 1024} KiB)")


if __name__ == "__main__":
    main()

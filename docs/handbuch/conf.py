"""Sphinx-Konfiguration des plotSPE-Handbuchs (A035).

Quellen: MyST-Markdown in diesem Ordner. Formeln mit MathJax, das LOKAL
mitkommt (Paket ``sphinx-mathjax-offline``): das erzeugte HTML lädt nichts
aus dem Netz. Bauen: ``python docs/handbuch/bauen.py`` (immer mit ``-W``,
Warnungen sind Fehler); Ausgabe ``docs/handbuch/_build/html`` (nicht im Repo).
"""

project = "plotSPE – Handbuch"
author = "Sebastian"
copyright = "2024 Sebastian, GPL-3.0-or-later"
language = "de"

extensions = [
    "myst_parser",
    # MathJax 3 aus dem Paket statt vom CDN; setzt mathjax_path auf die
    # mitkopierte Datei _static/mathjax/tex-chtml.js
    "sphinx-mathjax-offline",
]

source_suffix = {".md": "markdown"}
root_doc = "index"
exclude_patterns = ["_build", "bauen.py"]

# MyST: $…$ und $$…$$ (mit Label) für Formeln, Definitionslisten für
# "Umsetzung"/"Beispiel", ::: für Hinweise, Anker für Überschriften
myst_enable_extensions = ["dollarmath", "amsmath", "deflist", "colon_fence"]
myst_heading_anchors = 3

# Formeln je Kapitel nummeriert, Verweis als "Gl. (n)"
math_numfig = True
numfig = True
math_eqref_format = "Gl. ({number})"

html_theme = "alabaster"
html_title = "plotSPE – Handbuch"
html_copy_source = False
html_show_sourcelink = False
# kein "Powered by Sphinx & Alabaster" im Fuß (A036)
html_show_sphinx = False
html_theme_options = {
    "description": "Formeln und ihre Umsetzung im Code",
    "fixed_sidebar": True,
    "page_width": "1100px",
}

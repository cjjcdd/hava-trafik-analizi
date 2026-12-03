#!/usr/bin/env bash
# Compile every diagram_*.tex to build/<name>.pdf and .png (preview). The .tex fragments are meant to be
# \input into the report, whose preamble already defines the same styles.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p build
for f in diagram_*.tex; do
  n=${f%.tex}
  printf '\\documentclass[border=6pt]{standalone}\n\\input{preamble.tex}\n\\begin{document}\n\\input{%s}\n\\end{document}\n' \
    "$f" > "build/$n.wrap.tex"
  pdflatex -interaction=nonstopmode -halt-on-error -jobname="$n" -output-directory=build "build/$n.wrap.tex" > /dev/null
  pdftoppm -r 150 -png -singlefile "build/$n.pdf" "build/$n"
  echo "$n ok"
done

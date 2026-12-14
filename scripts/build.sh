#!/usr/bin/env bash
# Запуск из любой папки. Публикуем комплект только после проверки всех трёх PDF.
set -euo pipefail
cd "$(dirname "$0")/.."
root="$(pwd)"
out="${OUT:-$root}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
if [[ -n "${BUILD_DIR:-}" ]]; then
  mkdir -p "$BUILD_DIR"
  build="$(cd "$BUILD_DIR" && pwd)"
else
  build="$(mktemp -d)"
  trap 'rm -rf -- "$build"' EXIT
fi
export TEXINPUTS=".:$build:${TEXINPUTS:-}:"

python3 -B experiments/local.py
python3 -B experiments/warm_start.py
python3 -B experiments/run.py --check

compile() (
  cd "$1"
  name="$2"
  engine="$3"
  for pass in 1 2 3; do
    flags=()
    if [[ "$engine" == xelatex && $pass != 3 ]]; then flags+=(-no-pdf); fi
    "$engine" -no-shell-escape -interaction=nonstopmode -file-line-error -halt-on-error \
      "${flags[@]}" -output-directory="$build" "$name.tex" > "$build/$name-console.log" \
      || { tail -n 60 "$build/$name-console.log"; exit 1; }
  done
  if grep -Ei 'undefined references|Citation .+ undefined|Reference .+ undefined|Missing character:|multiply defined|Overfull .(h|v)box|Rerun to get' "$build/$name.log"; then
    exit 1
  fi
  echo "Готово $name.pdf"
)
compile paper main xelatex
compile talk slides pdflatex
compile talk speech xelatex
python3 -B scripts/check.py "$build"
cp "$build/main.pdf" "$out/TensorSliding-paper.pdf"
cp "$build/slides.pdf" "$out/TensorSliding.pdf"
cp "$build/speech.pdf" "$out/TensorSliding-speech.pdf"

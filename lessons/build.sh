#!/usr/bin/env bash
set -euo pipefail

lesson_dir=$(cd "$(dirname "$0")" && pwd)
repo_dir=$(dirname "$lesson_dir")
build_dir=$(mktemp -d)
trap 'rm -rf -- "$build_dir"' EXIT
mkdir -p "$build_dir/figures"
for figure in "$lesson_dir"/figures/*.svg; do
    name=$(basename "$figure" .svg)
    rsvg-convert --format=pdf --output="$build_dir/figures/$name.pdf" "$figure"
done

cd "$build_dir"
for source in "$lesson_dir"/[0-9][0-9]-*.md; do
    sed -E 's@(\]\(figures/[[:alnum:]_-]+)\.svg\)@\1.pdf)@g' "$source" > "$(basename "$source")"
done
pandoc --from=markdown+tex_math_dollars --to=latex-smart --standalone \
    --template="$lesson_dir/book.tex" --wrap=none --output=course.tex [0-9][0-9]-*.md
for pass in 1 2 3; do
    xelatex -no-shell-escape -halt-on-error -file-line-error -interaction=nonstopmode course.tex > console.log \
        || { tail -60 console.log; exit 1; }
done
if grep -E 'Missing character:|undefined references|Reference .+ undefined' course.log; then exit 1; fi
grep -F 'Overfull ' course.log || true
cp course.pdf "$repo_dir/tensor-sliding-lessons.pdf"

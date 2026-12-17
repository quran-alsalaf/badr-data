#!/bin/zsh
# OCR many PDFs, three at a time, skipping ones already done.
# usage: run_ocr.sh <jobs.txt>   each line: <in.pdf> <out.json>  (paths relative to the jobs file's folder, or absolute)
# Build the tool first:  swiftc -O ocr_pdf.swift -o ocr_pdf   (in this folder)
set -e
here=${0:A:h}
jobs=${1:A}
cd ${jobs:h}
grep -v '^$' $jobs | while read pdf out; do [[ -s $out ]] || echo "$pdf $out"; done | \
  xargs -P 3 -L 1 $here/ocr_pdf
echo DONE $(grep -vc '^$' $jobs) jobs

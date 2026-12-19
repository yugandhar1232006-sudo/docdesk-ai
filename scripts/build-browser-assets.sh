#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
npm ci --prefix frontend --ignore-scripts
from=frontend/node_modules/pdfjs-dist
to=docdesk/static/pdf
mkdir -p "$to"
cp "$from/build/pdf.min.mjs" "$from/build/pdf.worker.min.mjs" "$from/LICENSE" "$to/"

#!/bin/sh
# Build the phone app (mobile_app/) into mobile_dist/, which the production
# image copies:
#
#   index.html, manifest.json, worker.js, build.txt
#                                          what Django answers /mobile/ with
#   files/<build>/                         everything else, served as
#                                          /static/financee-go/<build>/
#
# <build> is made from the content, so a new app has new addresses and no cache
# on the way can hand a phone the old one. The Flutter version is pinned:
# another one renames files and changes what a phone downloads.
set -eu
cd "$(dirname "$0")/.."

wanted="$(cat mobile_app/.flutter-version)"
found="$(flutter --version --machine | sed -n 's/.*"frameworkVersion": *"\([^"]*\)".*/\1/p')"
if [ "$found" != "$wanted" ]; then
    echo "The phone app is built with Flutter $wanted; this is ${found:-not Flutter}." >&2
    exit 1
fi

python3 -I mobile_app/tool/words.py --check
cd mobile_app
flutter --suppress-analytics pub get --enforce-lockfile
flutter --suppress-analytics build web --release --no-pub \
    --base-href /mobile/ --no-web-resources-cdn --web-content-hash --no-wasm-dry-run
cd ..

rm -rf mobile_dist
mkdir -p mobile_dist/files
cp -R mobile_app/build/web mobile_dist/files/new
new=mobile_dist/files/new
# What no phone asks for: debugging symbols, the WebAssembly renderers (the
# app is compiled to JavaScript) and the retired service worker.
find "$new" \( -name '*.symbols' -o -name '*.map' -o -name '.DS_Store' \) -exec rm {} +
rm -rf "$new"/canvaskit/skwasm* "$new"/canvaskit/wimp* "$new"/canvaskit/webparagraph \
    "$new"/flutter_service_worker.js "$new"/precache_manifest.json "$new"/.last_build_id

build="$(cd "$new" && find . -type f | LC_ALL=C sort | while read -r file; do printf '%s ' "$file"; cksum <"$file"; done \
    | openssl dgst -sha256 -r | cut -c 1-16)"
files="/static/financee-go/$build/"
mv "$new" "mobile_dist/files/$build"
sed -e "s|data-files=\"\" data-build=\"\"|data-files=\"$files\" data-build=\"$build\"|" \
    -e "s|href=\"icons/|href=\"${files}icons/|" -e "s|src=\"icons/|src=\"${files}icons/|" \
    -e "s|src=\"phone.js\"|src=\"${files}phone.js\"|" -e "s|src=\"vault.js\"|src=\"${files}vault.js\"|" -e "s|src=\"flutter_bootstrap.js\"|src=\"${files}flutter_bootstrap.js\"|" \
    "mobile_dist/files/$build/index.html" >mobile_dist/index.html
sed "s|\"icons/|\"${files}icons/|" "mobile_dist/files/$build/manifest.json" >mobile_dist/manifest.json
# What the phone keeps, so that the app opens without internet: all but the
# camera's reader and Excel's, which it keeps once they were used, and the licences.
kept="$(cd "mobile_dist/files/$build" && find . -type f ! -name index.html ! -name manifest.json ! -name worker.js \
    ! -name version.json ! -path './vendor/zxing*' ! -path './vendor/exceljs*' ! -path './assets/NOTICES*' \
    ! -path './icons/*' | LC_ALL=C sort | sed -e "s|^\./|\"$files|" -e 's|$|", |' | tr -d '\n')\"${files}icons/opening.svg\""
sed "s|const BUILD = \"\", FILES = \[\];|const BUILD = \"$build\", FILES = [$kept];|" \
    "mobile_dist/files/$build/worker.js" >mobile_dist/worker.js
rm "mobile_dist/files/$build/index.html" "mobile_dist/files/$build/manifest.json" "mobile_dist/files/$build/worker.js"
printf '%s\n' "$build" >mobile_dist/build.txt
# 7 addresses in the page: the folder, two icons, the logo and three scripts; 4 icons.
if [ "$(grep -o "$files" mobile_dist/index.html | wc -l)" -ne 7 ] || [ "$(grep -c "$files" mobile_dist/manifest.json)" -ne 4 ] \
    || ! grep -q "BUILD = \"$build\", FILES = \[\"$files" mobile_dist/worker.js || ! grep -q "main\.dart\." mobile_dist/worker.js; then
    echo "The start page does not ask for the files of this build." >&2
    exit 1
fi
echo "Built mobile_dist/ $build ($(du -sh mobile_dist | cut -f 1 | tr -d ' '))."

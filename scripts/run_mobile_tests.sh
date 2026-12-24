#!/bin/sh
# Every test of the phone app that needs no server (about a minute). The parts
# that do run against the Docker stack: tests/suite/test_mobile_app*.py.
#   scripts/run_mobile_tests.sh            also builds the app and opens it in Chrome
#   scripts/run_mobile_tests.sh --no-build uses mobile_dist/ as it is
set -eu
cd "$(dirname "$0")/.."
[ "${1:-}" = "--no-build" ] || scripts/build_mobile_app.sh | tail -1
python3 -I mobile_app/tool/words.py --check
node tests/test_phone_app.js
node tests/test_phone_vault.js
(
    cd mobile_app
    dart format -l 120 --output=none --set-exit-if-changed lib test
    flutter --suppress-analytics analyze --no-pub
    flutter --suppress-analytics test --no-pub -r failures-only
)
node tests/test_phone_app_browser.js

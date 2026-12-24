#!/usr/bin/env bash
# next.sh <part>: what one emulator job runs. Every step starts from a phone
# without the app, and the job fails with the first name in failed.txt.
part="$1"
rm -f failed.txt
one() { # one <script> <package> <out name>, "?" before the name when it may fail
  local script="$1" package="$2" name="$3"
  adb uninstall com.flectar.mail.test > /dev/null 2>&1 || true
  adb uninstall com.flectar.mail > /dev/null 2>&1 || true
  bash "probe/$script.sh" "apks/$package/app.apk" "apks/$package/tests.apk" "probe-out/${name#\?}" probe/bench.db.gz ||
    { [[ "$name" == \?* ]] || echo "$name" >> failed.txt; }
}
case "$part" in
  returns)
    one returns final "?returns-final"
    one returns next returns-next
    one connection next connection-next
    ;;
  rest)
    one away next away
    one turn next turn
    one turned-new next turned
    ;;
esac
cat failed.txt 2> /dev/null
test ! -e failed.txt

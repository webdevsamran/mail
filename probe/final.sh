#!/usr/bin/env bash
# final.sh <part>: what one emulator job runs. Every step starts from a phone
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
  film)
    one film-keyboard final film-final
    one film-keyboard before "?film-before"
    one start-keys final start-final
    one start-keys before "?start-before"
    ;;
  rest)
    one turned-new final turned-final
    one away final away
    one turn final turn
    ;;
  start)
    one start-keys final start-final
    one start-keys before "?start-before"
    one away final away
    ;;
  readonly)
    one readonly final readonly-final
    one readonly before "?readonly-before"
    ;;
  keys)
    one start-keys final start-final
    one start-keys before "?start-before"
    ;;
esac
cat failed.txt 2> /dev/null
test ! -e failed.txt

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
  given-up)
    one given-up final given-up-final
    one given-up prev "?given-up-prev"
    ;;
  film)
    one connection final connection-final
    one connection prev "?connection-prev"
    one film-keyboard final film-final
    one readonly final readonly-final
    ;;
  rest)
    one turned-new final turned-final
    one away final away
    one turn final turn
    ;;
  middle)
    one connection final connection-final
    one connection prev "?connection-prev"
    one readonly final readonly-final
    ;;
  older)
    one connection final connection-final
    one connection prev "?connection-prev"
    one away final away
    ;;
  oldest)
    one connection final connection-final
    one connection prev "?connection-prev"
    ;;
esac
cat failed.txt 2> /dev/null
test ! -e failed.txt

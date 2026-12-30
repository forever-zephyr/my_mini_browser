#!/usr/bin/env bash
# Build a disposable test-only APK with a loopback CA or a controlled test condition.
# Do not change system trust, weaken TLS verification or publish it.
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$ANDROID_SERIAL" = emulator-5554
[[ "$MMB_UI_SUITE" == wss || "$MMB_UI_SUITE" == startup || "$MMB_UI_SUITE" == slowexit || "$MMB_UI_SUITE" == transfer || "$MMB_UI_SUITE" == frameheap ]]
test "$(adb -s "$ANDROID_SERIAL" shell getprop ro.kernel.qemu | tr -d '\r')" = 1
sdk="$ANDROID_HOME/platforms/android-35/android.jar"
bt="$ANDROID_HOME/build-tools/35.0.0"
work="$1"
mkdir "$work/classes" "$work/dex"
python3 - "$work" "$MMB_UI_SUITE" <<'PY'
from base64 import b64encode
from pathlib import Path
import sys

root = Path(sys.argv[1])
browser = Path("android/Browser.java").read_text()
service = Path("android/PageService.java").read_text()
if sys.argv[2] == "startup":
    anchor = "                    Browser.start("
    assert service.count(anchor) == 1
    # Return through the service's normal finally block. Only the disposable
    # copy uses files to count attempts across process deaths. The third tab
    # fails twice, then fails once more after a new user navigation.
    service = service.replace(anchor, """                    int exits=getClass()==PageService.class?1:this instanceof Third?3:0;
                    for (int i=0;i<exits;i++) {
                        String marker="test-start-"+getClass().getName()+"-"+i;
                        try {
                            if (new java.io.File(getFilesDir(),marker).createNewFile()) {
                                android.util.Log.i("MiniBrowser","Test exit "+getClass().getSimpleName()+" before ready pid "+android.os.Process.myPid());
                                return;
                            }
                        } catch (IOException error) { throw new IllegalStateException(error); }
                    }
                    if (this instanceof Second) SystemClock.sleep(55000);
""" + anchor)
elif sys.argv[2] == "slowexit":
    # Hold the old process after native teardown. Keep its main looper
    # responsive so Android can deliver a new binding during this window.
    anchor = "android.os.Process.killProcess(android.os.Process.myPid());"
    assert service.count(anchor) == 1
    service = service.replace(anchor,
        'if (this instanceof Second) {\n'
        '            android.util.Log.i("MiniBrowser","Holding retired second page");\n'
        '            ui.postDelayed(() -> ' + anchor[:-1] + ', 9000);\n'
        '        } else ' + anchor)
elif sys.argv[2] == "frameheap":
    # Hold only the delayed compression callback so the runner can sample
    # the same live processes before and after the ordinary native operation.
    anchor = "private final Runnable compact=()->{"
    assert service.count(anchor) == 1
    service = service.replace(anchor, """private final Runnable compact=this::measure;
    private void measure() {
        if (stopping || foreground) return;
        if (!android.util.Log.isLoggable("MMBTestFrame",android.util.Log.DEBUG)) {
            ui.postDelayed(compact,250);
            return;
        }""")
elif sys.argv[2] == "transfer":
    # Inspect the actual descriptor received through Binder before forwarding
    # normal transfers to the APK's unmodified JNI implementation.
    anchor = "ok=Browser.attachment(id,fd.getFd());"
    assert service.count(anchor) == 1
    service = service.replace(anchor, """try {
                        java.io.FileDescriptor out=fd.getFileDescriptor();
                        boolean pipe=android.system.OsConstants.S_ISFIFO(android.system.Os.fstat(out).st_mode);
                        android.util.Log.i("MiniBrowser","Test attachment channel "+id+" pipe="+pipe+" t="+SystemClock.elapsedRealtime());
                        if (id==2 || id==8) {
                            ok=Browser.attachment(id,-1);
                            android.system.Os.write(out,new byte[]{1,2,3},0,3);
                            if (id==8) terminate();
                        } else {
                            ok=Browser.attachment(id,fd.getFd());
                            if (id==3) android.system.Os.write(out,new byte[]{4},0,1);
                            if (id==4) ok=false;
                            if (id==5 && ok) SystemClock.sleep(52000);
                        }
                    } catch (android.system.ErrnoException e) { throw new IOException(e); }""")
    reply = "try { receiver.send(Message.obtain(null,SAVED,ok?1:0,0)); }"
    assert service.count(reply) == 1
    service = service.replace(reply, "if (id==6 && ok) return;\n                " + reply)
    name = 'intent.putExtra(Intent.EXTRA_TITLE,"download.bin");'
    notice = "private void notice(String s) {"
    assert browser.count(name) == browser.count(notice) == 1
    browser = browser.replace(name, 'intent.putExtra(Intent.EXTRA_TITLE,"transfer-"+(pages.pickerOffer&0xffffffffL)+".bin");')
    browser = browser.replace(notice, notice + """
        if (s.startsWith("附件")) android.util.Log.i("MiniBrowser","Test save result "+s+" t="+SystemClock.elapsedRealtime());
        """)
else:
    cert = b64encode((root / "root.pem").read_bytes()).decode("ascii")
    anchor = "            for(Enumeration<String> e=roots.aliases();e.hasMoreElements();) {"
    assert browser.count(anchor) == 1
    browser = browser.replace(anchor,
        '            out.write(Base64.decode("' + cert + '",Base64.DEFAULT));\n' + anchor)
(root / "Browser.java").write_text(browser)
(root / "PageService.java").write_text(service)
manifest = Path("android/AndroidManifest.xml").read_text()
assert manifest.count("<application ") == 1
(root / "AndroidManifest.xml").write_text(manifest.replace(
    "<application ", '<application android:testOnly="true" '))
PY
javac --release 17 -encoding UTF-8 -classpath "$sdk" -d "$work/classes" "$work"/{Browser,PageService}.java android/{AttachmentTransfer,DavCertificate,Pages,UploadSelection}.java
"$bt/d8" --lib "$sdk" --min-api 26 --output "$work/dex" "$work"/classes/org/minibrowser/mmb/dev/*.class
"$bt/aapt2" link -I "$sdk" --manifest "$work/AndroidManifest.xml" -o "$work/base.apk"
so=lib/arm64-v8a/libmmb.so
unzip -q MiniBrowser-dev.apk "$so" -d "$work"
(cd "$work/dex" && zip -q ../base.apk classes.dex)
(cd "$work" && zip -q -0 base.apk "$so")
"$bt/zipalign" -P 16 -f 4 "$work/base.apk" "$work/aligned.apk"
keytool -genkeypair -keystore "$work/test.jks" -storepass android -keypass android -alias test \
  -keyalg RSA -keysize 2048 -validity 1 -dname 'CN=Disposable test emulator'
"$bt/apksigner" sign --ks "$work/test.jks" --ks-pass pass:android --out "$work/test.apk" "$work/aligned.apk"
"$bt/apksigner" verify "$work/test.apk"
unzip -p "$work/test.apk" "$so" | cmp - "$work/$so"

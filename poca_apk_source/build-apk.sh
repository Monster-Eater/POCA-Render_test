#!/usr/bin/env bash
set -euo pipefail
SRC="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DEST="${1:-$HOME/Downloads/POCA-Flutter-APK}"
if [ -e "$DEST" ]; then echo "Destination already exists: $DEST. Choose a new directory to avoid overwriting." >&2; exit 1; fi
command -v flutter >/dev/null || { echo 'Flutter not found in PATH'; exit 1; }
flutter create --platforms=android --org pk.poca --project-name poca_nova "$DEST"
cd "$DEST"
flutter pub add 'flutter_inappwebview:^6.1.5'
mkdir -p assets
cp "$SRC/export.js" assets/export.js
cp "$SRC/main.dart" lib/main.dart
cp "$SRC/MainActivity.kt" android/app/src/main/kotlin/pk/poca/poca_nova/MainActivity.kt
# Default widget test refers to the template MyApp, not this project.
rm -f test/widget_test.dart
python3 - "$SRC" <<'PY'
from pathlib import Path
import sys,re
src=Path(sys.argv[1]); p=Path('pubspec.yaml'); s=p.read_text(); s=s.replace('version: 1.0.0+1','version: 1.0.0-alpha+1'); s=s.replace('  uses-material-design: true','  uses-material-design: true\n  assets:\n    - assets/export.js'); p.write_text(s)
p=Path('android/app/src/main/AndroidManifest.xml'); s=p.read_text(); s=s.replace('    <application','    <uses-permission android:name="android.permission.INTERNET" />\n    <application android:usesCleartextTraffic="false"',1); s=re.sub(r'android:label="[^"]+"','android:label="POCA-Nova Checklist"',s,count=1); p.write_text(s)
for size,folder in [(48,'mdpi'),(72,'hdpi'),(96,'xhdpi'),(144,'xxhdpi'),(192,'xxxhdpi')]:
    (Path('android/app/src/main/res')/f'mipmap-{folder}'/'ic_launcher.png').write_bytes((src/'icons'/f'{size}.png').read_bytes())
PY
flutter pub get
flutter analyze
flutter build apk --release --build-name=1.0.0-alpha --build-number=1
cp build/app/outputs/flutter-apk/app-release.apk "$HOME/Downloads/POCA-Nova-Checklist-Alpha.apk"
printf '\nAPK ready: %s\n' "$HOME/Downloads/POCA-Nova-Checklist-Alpha.apk"

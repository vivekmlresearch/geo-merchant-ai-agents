# Geo Agents mobile (Flutter, a2ui_flutter)

Not yet compiled by the author: the CI job `flutter` is its first build. Needs Flutter 3.47 or newer.

```bash
flutter create --platforms=android,ios --org dev.geoagents .
flutter pub get
flutter run --dart-define=GEO_URL=http://10.0.2.2:8080   # Android emulator to your PC
```

On a real phone, set `GEO_URL` to your HTTPS Cloud Run URL. iOS builds need a Mac with Xcode.
With `AUTH_MODE=firebase` the app also needs sign-in, which is not implemented yet.

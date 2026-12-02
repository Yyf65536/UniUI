# UniUI Flutter Web Runner

This is the dependency-locked host project used by `../flutter-render.js`. The renderer copies a complete generated Dart entry point to the ignored `lib/generated.dart`, analyzes it, builds a release web bundle, and captures the page with Playwright.

Do not run multiple renderers against this directory concurrently. Add any package required by generated benchmark code to `pubspec.yaml`, run `flutter pub get`, commit both the manifest and lockfile, and rerun the smoke test before starting a formal batch.

The placeholder app and widget test verify that the checked-in runner itself remains valid; benchmark output is never committed here.

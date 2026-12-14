#!/usr/bin/env bash
set -e

echo "=== Building Android APK via Capacitor ==="
npm install
npx cap add android || true
npx cap sync android

echo "Capacitor Android project synced! To build debug APK:"
echo "  cd android && ./gradlew assembleDebug"
echo "Or open in Android Studio:"
echo "  npx cap open android"

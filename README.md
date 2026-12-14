# High-Advance Autonomous SEO AI Agent

Cross-platform Autonomous SEO AI Agent with **FastAPI + LangGraph + APScheduler** backend, **Dark-Mode Responsive Dashboard UI**, **Windows/macOS Desktop App (PyWebView)**, and **Android Mobile App (PWA + Capacitor)**.

## 1. Backend & Cloud Docker Server (24/7 Cron)
```bash
cp .env.example .env
# Add GEMINI_API_KEY, OPENAI_API_KEY, GROQ_API_KEY, or OLLAMA_BASE_URL
docker compose up -d --build
```
Local Python run:
```bash
cd backend
pip install -r requirements.txt
playwright install chromium
python run_server.py
```
Open `http://localhost:8000` in your browser.

## 2. Windows / macOS Desktop App (PyWebView)
```bash
pip install -r backend/requirements.txt -r desktop/requirements-desktop.txt
python desktop/desktop_main.py
```
Build standalone executable:
- **Windows `.exe`**: `cd desktop && pyinstaller build_windows.spec`
- **macOS `.app`**: `cd desktop && pyinstaller build_macos.spec`

## 3. Android Mobile App (PWA + Capacitor APK)
- **PWA Install**: Open your hosted HTTPS URL in Android Chrome and tap **Add to Home Screen** + click **Enable Push** in the top bar.
- **Native Android APK**:
  ```bash
  cd mobile
  chmod +x android_setup.sh
  ./android_setup.sh
  cd android && ./gradlew assembleDebug
  ```

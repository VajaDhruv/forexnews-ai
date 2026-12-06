# Windows Installation & Demonstration Guide

## 1. Prerequisites
- **Windows 10 / 11**
- **Python 3.10+** (tested on Python 3.12.10)

## 2. Installation Steps
Open Command Prompt or PowerShell inside `F:\ForexNews AI`:
```bat
pip install -r requirements.txt
copy .env.example .env
```
*(Optional)* Edit `.env` to add free-tier API keys (`FINNHUB_API_KEY`, `ALPHA_VANTAGE_API_KEY`, `TWELVE_DATA_API_KEY`) and set `APP_MODE=LIVE` if you want live news ingestion. By default, `APP_MODE=DEMO` works 100% offline with zero paid subscriptions.

## 3. Initialize Database & Run ML Experiments
```bat
python scripts/init_db.py
```
This seeds the historical & demonstration corpus, trains all 6 models on a chronological 60/20/20 split, and saves `artifacts/experiment_results.json`.

## 4. Launch the Application
Double-click **`start_forexnews.bat`** or run:
```bat
python run.py
```
Your browser will open `http://127.0.0.1:8000`.

## 5. Run Automated Tests
```bat
pytest -v
```

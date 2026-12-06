# 24/7 Cloud Deployment Guide (Works Even When Your Laptop Is Off)

Your project now includes `Dockerfile`, `Procfile`, `render.yaml`, and `/healthz` for zero-config 24/7 cloud hosting.

## Option 1: Deploy Free on Render (Recommended)
1. Push `F:\ForexNews AI` to a **GitHub** repository (`.env` is gitignored so your API keys stay private).
2. Go to **https://render.com** -> **New +** -> **Blueprint** (or **Web Service**) -> select your GitHub repo.
3. Render automatically reads `render.yaml`:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
4. In Render **Environment Variables**, add your keys:
   - `APP_MODE` = `LIVE`
   - `FINNHUB_API_KEY`
   - `TWELVE_DATA_API_KEY`
   - `FOREXRATE_API_KEY`
5. Click **Deploy**. Render gives you a permanent URL like `https://forexnews-ai.onrender.com`.

## Option 2: Connect Your Android APK to 24/7 Cloud
1. Open **ForexNews AI** on your Android phone.
2. Tap **URL** (bottom-right) and enter `https://forexnews-ai.onrender.com`.
3. Your phone app now runs **24/7** even when your laptop is completely shut down, and any future code you push to GitHub updates in the APK automatically!

> **Tip (Keep Free Tier Awake):** Render's free tier sleeps after 15 minutes of inactivity. You can set a free 5-minute HTTP monitor at **https://uptimerobot.com** pointing to `https://forexnews-ai.onrender.com/healthz` to keep it awake 24/7.

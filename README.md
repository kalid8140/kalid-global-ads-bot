# KALID PRIVATE SMM TEST BOT (`@KalidSMMBot`)

Private, owner-only Telegram SMM workflow testing, URL validation, project management, and order simulation bot built with **Python 3.12**, **aiogram 3.x**, **Supabase**, and **Render**.

> **Important Notice:** This bot is strictly locked to `ADMIN_ID`. All order volumes, delivery percentages, and metrics are labeled `[TEST DATA]` for local workflow, pricing, and reporting tests only.

---

## 1. Create Supabase Tables

1. Open your **Supabase Dashboard** -> **SQL Editor** -> **New Query**.
2. Copy the entire contents of `supabase_setup.sql` and click **Run**.
3. Verify that all 7 tables are created under **Table Editor**:
   - `smm_admin_settings`
   - `smm_testing_projects`
   - `smm_platform_links`
   - `smm_test_services`
   - `smm_simulated_orders`
   - `smm_test_history`
   - `smm_analytics_snapshots`

---

## 2. Create GitHub Repository & Upload Files

1. Create a new **Private** GitHub repository named `kalid-private-smm-bot`.
2. Add the following 5 files to the root of the repository:
   - `main.py`
   - `requirements.txt`
   - `supabase_setup.sql`
   - `.env.example`
   - `README.md`

---

## 3. Deploy Continuously on Render

1. Log in to **Render** -> **New +** -> **Web Service**.
2. Connect your `kalid-private-smm-bot` GitHub repository.
3. Configure the service:
   - **Runtime:** Python 3 (set `PYTHON_VERSION` = `3.12.7` in Environment Variables)
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python main.py`
4. Add the required **Environment Variables** in Render:
   - `BOT_TOKEN` — Telegram bot token for `@KalidSMMBot` from `@BotFather`
   - `ADMIN_ID` — Your numeric Telegram user ID
   - `SUPABASE_URL` — Your Supabase Project URL
   - `SUPABASE_SERVICE_ROLE_KEY` — Your Supabase `service_role` secret key
   - `BASE_URL` — Your Render service URL (e.g., `https://kalid-private-smm-bot.onrender.com`)
5. Click **Create Web Service**.

---

## 4. Connect Main Bot (`@KalidGlobalAdsBot`)

The updated `main.py` for `@KalidGlobalAdsBot` adds the **`🧪 Private SMM Test`** inline URL button (`https://t.me/KalidSMMBot`) inside `/admin` and `/menu` (shown exclusively to `ADMIN_ID` so public customers are unaffected while all existing features remain intact).
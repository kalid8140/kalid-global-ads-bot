# KALID GLOBAL ADS BOT

Multilingual (Afaan Oromoo, Amharic, English) Social Media Advertising & Marketing Service Telegram Bot built with **Python 3.12**, **aiogram 3.x**, **aiohttp**, **Supabase**, and **YouTube Data API v3**.

## Features
- **Trilingual Interface (`om`, `am`, `en`)**: Persistent per-user language preference saved in Supabase.
- **Social Media Advertising Catalog**: Legitimate promotional campaigns across Telegram, Instagram, TikTok, YouTube, Facebook, and Google Ads.
- **Custom Advertisement & YouTube Upload Engine**: Preserves Shorts & Normal YouTube video packages, duration pricing, Google OAuth2 connection (`/youtube_connect`), and one-click admin video publishing.
- **Wallet & Payment Verification**: Supports CBE Bank, Telebirr, USDT TRC20, and USDT BEP20 with receipt uploads and atomic Supabase wallet/payment approval functions.
- **Referral System**: Unique `ref_USERID` invite links with anti-self-referral and single-reward enforcement.
- **Admin Control Panel (`/admin`)**: Manage orders, verify payments, adjust wallets, add/edit/toggle services, configure referral rewards, and broadcast announcements.

## Quick Setup
1. Create a new project in [Supabase](https://supabase.com) and run `supabase_setup.sql` in the SQL Editor.
2. Add all environment variables from `.env.example` into your Render service (`https://kalid-global-ads-bot.onrender.com`).
3. Deploy from `https://github.com/kalid8140/kalid-global-ads-bot`.
4. Send `/youtube_connect` to your bot as Admin to authorize YouTube uploads and save `YOUTUBE_REFRESH_TOKEN` in Render.

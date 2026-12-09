import asyncio
import logging
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from aiohttp import web
from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
)
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow
from googleapiclient.discovery import build
from googleapiclient.http import MediaFileUpload
from supabase import Client, create_client

# ==============================================================================
# 1. CONFIGURATION & ENVIRONMENT VARIABLES
# ==============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("kalid_global_ads_bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0").strip() or "0")

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()

CBE_ACCOUNT_NAME = os.getenv("CBE_ACCOUNT_NAME", "Contact Admin").strip()
CBE_ACCOUNT_NUMBER = os.getenv("CBE_ACCOUNT_NUMBER", "Contact Admin").strip()
TELEBIRR_ACCOUNT_NAME = os.getenv("TELEBIRR_ACCOUNT_NAME", "Contact Admin").strip()
TELEBIRR_ACCOUNT_NUMBER = os.getenv("TELEBIRR_ACCOUNT_NUMBER", "Contact Admin").strip()
USDT_TRC20_ADDRESS = os.getenv("USDT_TRC20_ADDRESS", "Contact Admin").strip()
USDT_BEP20_ADDRESS = os.getenv("USDT_BEP20_ADDRESS", "Contact Admin").strip()

YOUTUBE_CLIENT_ID = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
YOUTUBE_CLIENT_SECRET = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
YOUTUBE_REFRESH_TOKEN = os.getenv("YOUTUBE_REFRESH_TOKEN", "").strip()
YOUTUBE_CHANNEL_LABEL = os.getenv("YOUTUBE_CHANNEL_LABEL", "JokeShift (@Soulturn7)").strip()

BASE_URL = os.getenv("BASE_URL", "https://kalid-global-ads-bot.onrender.com").rstrip("/")
REDIRECT_URI = f"{BASE_URL}/oauth2callback"
YOUTUBE_SCOPES = ["https://www.googleapis.com/auth/youtube.upload"]

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN is missing in Environment Variables!")
if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    raise ValueError("SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY is missing in Environment Variables!")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher(storage=MemoryStorage())

oauth_state: Optional[str] = None
BOT_USERNAME_CACHE: Optional[str] = None

# ==============================================================================
# 2. PRESERVED YOUTUBE PRICING & CONSTANTS
# ==============================================================================

YOUTUBE_PRICES: Dict[str, Dict[str, int]] = {
    "shorts": {
        "24h": 5000,
        "3d": 10000,
        "7d": 15000,
        "15d": 22000,
        "30d": 33000,
    },
    "normal": {
        "24h": 10000,
        "3d": 15000,
        "7d": 25000,
        "15d": 40000,
        "30d": 75000,
    },
}

DURATION_NAMES: Dict[str, Dict[str, str]] = {
    "en": {
        "24h": "24 Hours",
        "3d": "3 Days",
        "7d": "7 Days",
        "15d": "15 Days",
        "30d": "30 Days",
    },
    "om": {
        "24h": "Sa'aatii 24",
        "3d": "Guyyaa 3",
        "7d": "Guyyaa 7",
        "15d": "Guyyaa 15",
        "30d": "Guyyaa 30",
    },
    "am": {
        "24h": "24 ሰዓት",
        "3d": "3 ቀናት",
        "7d": "7 ቀናት",
        "15d": "15 ቀናት",
        "30d": "30 ቀናት",
    },
}

PLATFORMS = [
    ("Telegram", "📣 Telegram"),
    ("Instagram", "📸 Instagram"),
    ("TikTok", "🎵 TikTok"),
    ("YouTube", "▶️ YouTube"),
    ("Facebook", "📘 Facebook"),
    ("Google Ads", "🔍 Google Ads"),
]

ORDER_STATUSES = [
    "Pending Payment",
    "Payment Under Review",
    "Paid",
    "Pending Admin Approval",
    "Processing",
    "Completed",
    "Rejected",
    "Cancelled",
    "Refunded",
]

# ==============================================================================
# 3. TRILINGUAL TRANSLATION SYSTEM (om, am, en)
# ==============================================================================

TEXTS: Dict[str, Dict[str, str]] = {
    "en": {
        "lang_name": "English 🇬🇧",
        "welcome_title": "🌍 <b>Welcome to KALID GLOBAL ADS!</b>",
        "welcome_sub": "Professional social media advertising, legitimate audience growth, and multi-platform promotion services.",
        "choose_lang": "🌐 Please select your preferred language:",
        "lang_saved": "✅ Language updated to English.",
        "menu_prompt": "📋 <b>Main Menu</b> — Choose an option below:",
        "btn_buy_services": "🛒 Buy Services",
        "btn_new_ad": "📢 New Advertisement",
        "btn_my_orders": "📦 My Orders",
        "btn_my_wallet": "💰 My Wallet",
        "btn_add_funds": "➕ Add Funds",
        "btn_payment_methods": "💳 Payment Methods",
        "btn_order_history": "📊 Order History",
        "btn_referral": "🎁 Referral Program",
        "btn_my_account": "👤 My Account",
        "btn_support": "🎧 Customer Support",
        "btn_change_lang": "🌐 Change Language",
        "btn_cancel": "❌ Cancel",
        "btn_back": "⬅️ Back",
        "btn_confirm": "✅ Confirm Order",
        "btn_skip": "⏭ Skip Media",
        "cancelled": "❌ Action cancelled. Returned to main menu.",
        "select_platform": "🌐 <b>Select Social Media Platform:</b>",
        "select_service": "🛠 <b>Select a Service on {platform}:</b>",
        "no_services": "⚠️ No active services are currently listed under this platform.",
        "service_detail": (
            "📌 <b>{name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🌐 <b>Platform:</b> {platform}\n"
            "📝 <b>Description:</b> {desc}\n"
            "💰 <b>Price:</b> {price} ETB\n"
            "🛡 <b>Policy:</b> 100% legitimate advertising & genuine audience campaigns.\n\n"
            "🔗 Please send your <b>Target URL / Channel / Page link</b>:"
        ),
        "invalid_url": "⚠️ Please enter a valid link or @username (at least 4 characters).",
        "enter_campaign_details": "📝 Enter your <b>campaign details / instructions</b> (target audience, caption, goals):",
        "upload_optional_media": "📎 Send <b>promotional content</b> (text, photo, video, or document), or tap <b>Skip Media</b>:",
        "order_review": (
            "🧾 <b>ORDER SUMMARY — PLEASE REVIEW</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🌐 <b>Platform:</b> {platform}\n"
            "🛠 <b>Service:</b> {service}\n"
            "🔗 <b>Target:</b> {target}\n"
            "📝 <b>Details:</b> {details}\n"
            "💰 <b>Total Price:</b> {price} ETB\n"
            "💳 <b>Your Wallet Balance:</b> {balance} ETB\n\n"
            "Choose how you would like to pay:"
        ),
        "pay_with_wallet": "💰 Pay with Wallet ({price} ETB)",
        "pay_manual": "💳 Pay via Bank / Telebirr / USDT",
        "insufficient_wallet": "⚠️ Insufficient wallet balance ({balance} ETB). Please add funds or pay manually.",
        "order_created_wallet": (
            "✅ <b>ORDER CONFIRMED & PAID!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Order ID:</b> <code>{order_code}</code>\n"
            "🛠 <b>Service:</b> {service}\n"
            "💰 <b>Paid from Wallet:</b> {price} ETB\n"
            "📊 <b>Status:</b> Paid (Pending Admin Approval)\n\n"
            "Our team has been notified and will process your campaign shortly."
        ),
        "order_created_unpaid": (
            "✅ <b>ORDER CREATED!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Order ID:</b> <code>{order_code}</code>\n"
            "🛠 <b>Service:</b> {service}\n"
            "💰 <b>Amount Due:</b> {price} ETB\n"
            "📊 <b>Status:</b> Pending Payment\n\n"
            "Please select a payment method below and submit your receipt:"
        ),
        "custom_ad_choose": "📢 <b>NEW ADVERTISEMENT</b>\n\nChoose your advertising platform:",
        "yt_choose_type": "🔥 <b>YOUTUBE ADVERTISING</b>\n\nChoose your video format:",
        "yt_shorts": "▶️ YouTube Shorts",
        "yt_normal": "🎬 Normal YouTube Video",
        "yt_choose_duration": "📅 Choose advertising duration:",
        "yt_order_prompt": (
            "✅ <b>YOUTUBE ADVERTISEMENT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📺 <b>Type:</b> {format_name}\n"
            "📅 <b>Duration:</b> {duration}\n"
            "💰 <b>Price:</b> {price} ETB\n\n"
            "📤 Now send your <b>video file</b> (with title/caption). Admin will verify payment before publishing."
        ),
        "custom_ad_send_content": (
            "✅ <b>Selected Platform:</b> {platform}\n\n"
            "📤 Now send your advertisement as <b>text, photo, video, or document</b>:"
        ),
        "custom_ad_received": (
            "✅ <b>Your advertisement request has been received!</b>\n"
            "🆔 <b>Order ID:</b> <code>{order_code}</code>\n\n"
            "Admin will review your submission and confirm payment details."
        ),
        "wallet_overview": (
            "💰 <b>MY WALLET</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💵 <b>Available Balance:</b> <b>{balance} ETB</b>\n"
            "📥 <b>Total Deposited:</b> {deposited} ETB\n"
            "📤 <b>Total Spent:</b> {spent} ETB\n\n"
            "📜 <b>Recent Transactions:</b>\n{tx_list}"
        ),
        "no_transactions": "<i>No transactions yet.</i>",
        "payment_methods_title": (
            "💳 <b>OFFICIAL PAYMENT METHODS</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Select a payment method to view account details and submit your payment proof:"
        ),
        "add_funds_prompt": "➕ <b>ADD FUNDS TO WALLET</b>\n\nSelect your preferred payment method:",
        "enter_deposit_amount": "💵 Enter the <b>amount</b> you are depositing (in ETB, e.g. <code>1000</code>):",
        "invalid_amount": "⚠️ Please enter a valid positive number (e.g. <code>500</code>).",
        "payment_details_box": (
            "💳 <b>{method} PAYMENT DETAILS</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "{account_info}\n"
            "💰 <b>Amount:</b> {amount} ETB\n\n"
            "1️⃣ Complete the transfer to the account above.\n"
            "2️⃣ Enter your <b>Transaction Reference / ID</b> below:"
        ),
        "enter_tx_ref": "🔢 Please enter your <b>Transaction Reference / ID</b>:",
        "upload_receipt": "📸 Now upload your <b>payment screenshot or PDF receipt</b>:",
        "payment_submitted": (
            "✅ <b>PAYMENT RECEIPT SUBMITTED!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>Payment ID:</b> <code>{payment_code}</code>\n"
            "💳 <b>Method:</b> {method}\n"
            "💰 <b>Amount:</b> {amount} ETB\n"
            "🔖 <b>Reference:</b> <code>{tx_ref}</code>\n"
            "📊 <b>Status:</b> Payment Under Review\n\n"
            "⚠️ Our admin will manually verify your transaction before approval."
        ),
        "no_orders": "📦 You have no orders yet. Tap <b>🛒 Buy Services</b> or <b>📢 New Advertisement</b> to get started!",
        "orders_header": "📦 <b>YOUR ORDERS</b>\n━━━━━━━━━━━━━━━━━━\n",
        "referral_page": (
            "🎁 <b>REFERRAL PROGRAM</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Invite friends to <b>KALID GLOBAL ADS</b> and earn <b>{reward} ETB</b> for every friend who completes a qualifying deposit/order of at least <b>{min_qualify} ETB</b>!\n\n"
            "🔗 <b>Your Referral Link:</b>\n<code>{ref_link}</code>\n\n"
            "👥 <b>Total Invited Users:</b> {total_invited}\n"
            "✅ <b>Qualified Referrals:</b> {qualified_count}\n"
            "💰 <b>Total Referral Earnings:</b> {total_earned} ETB"
        ),
        "account_page": (
            "👤 <b>MY ACCOUNT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            "👤 <b>Name:</b> {first_name}\n"
            "🔗 <b>Username:</b> {username}\n"
            "🌐 <b>Language:</b> {lang_name}\n"
            "💰 <b>Wallet Balance:</b> {balance} ETB\n"
            "📦 <b>Total Orders:</b> {total_orders}\n"
            "✅ <b>Completed Orders:</b> {completed_orders}\n"
            "⏳ <b>Pending Orders:</b> {pending_orders}\n"
            "🎁 <b>Referrals:</b> {referrals}\n"
            "📅 <b>Registered:</b> {joined}"
        ),
        "support_prompt": (
            "🎧 <b>CUSTOMER SUPPORT</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Write your message, question, or order ID below and our support team will reply directly:"
        ),
        "support_sent": "✅ Your message has been sent to Customer Support. We will respond soon!",
        "status_updated_notice": (
            "🔔 <b>ORDER STATUS UPDATED</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Order ID:</b> <code>{order_code}</code>\n"
            "🛠 <b>Service:</b> {service}\n"
            "📊 <b>New Status:</b> <b>{status}</b>"
        ),
        "payment_approved_notice": (
            "✅ <b>PAYMENT APPROVED!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>Payment ID:</b> <code>{payment_code}</code>\n"
            "💰 <b>Amount:</b> {amount} ETB\n"
            "Your balance / order has been updated."
        ),
        "payment_rejected_notice": (
            "❌ <b>PAYMENT REJECTED</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>Payment ID:</b> <code>{payment_code}</code>\n"
            "Please verify your transaction details or contact Customer Support."
        ),
        "error_generic": "⚠️ Something went wrong. Please try again or contact support.",
    },
    "om": {
        "lang_name": "Afaan Oromoo 🇪🇹",
        "welcome_title": "🌍 <b>Baga gara KALID GLOBAL ADS nagayaan dhuftan!</b>",
        "welcome_sub": "Tajaajila beeksisa miidiyaa hawaasaa seera-qabeessa fi guddina maamiltoota dhugaa.",
        "choose_lang": "🌐 Maaloo afaan ittiin fayyadamtan filadhaa:",
        "lang_saved": "✅ Afaan gara Afaan Oromootti jijjiirameera.",
        "menu_prompt": "📋 <b>Baafata Guddaa</b> — Filannoo armaan gadii tuqaa:",
        "btn_buy_services": "🛒 Tajaajila Biti",
        "btn_new_ad": "📢 Beeksisa Haaraa",
        "btn_my_orders": "📦 Ajajawwan Koo",
        "btn_my_wallet": "💰 Waletii Koo",
        "btn_add_funds": "➕ Maallaqa Dabali",
        "btn_payment_methods": "💳 Karaa Kaffaltii",
        "btn_order_history": "📊 Seenaa Ajajaa",
        "btn_referral": "🎁 Sagantaa Affeerraa",
        "btn_my_account": "👤 Herrega Koo",
        "btn_support": "🎧 Deeggarsa Maamilaa",
        "btn_change_lang": "🌐 Afaan Jijjiiri",
        "btn_cancel": "❌ Haqi",
        "btn_back": "⬅️ Duubatti",
        "btn_confirm": "✅ Ajaja Mirkaneessi",
        "btn_skip": "⏭ Irra Darbi",
        "cancelled": "❌ Haqameera. Gara baafata guddaatti deebitaniittu.",
        "select_platform": "🌐 <b>Platformii Miidiyaa Hawaasaa Filadhaa:</b>",
        "select_service": "🛠 <b>Tajaajila {platform} irraa filadhaa:</b>",
        "no_services": "⚠️ Yeroo ammaa platformii kana jalatti tajaajilli baname hin jiru.",
        "service_detail": (
            "📌 <b>{name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🌐 <b>Platformii:</b> {platform}\n"
            "📝 <b>Ibsa:</b> {desc}\n"
            "💰 <b>Gatii:</b> {price} ETB\n"
            "🛡 <b>Imaammata:</b> Beeksisa seera-qabeessaa fi hordoftoota dhugaa qofa.\n\n"
            "🔗 Maaloo <b>Liinkii Chaanaalii / Fuula keessanii</b> ergaa:"
        ),
        "invalid_url": "⚠️ Maaloo liinkii sirrii ykn @username galchaa.",
        "enter_campaign_details": "📝 <b>Ibsa duula beeksisaa</b> keessanii (kaayyoo, barreeffama) galchaa:",
        "upload_optional_media": "📎 <b>Qabiyyee beeksisaa</b> (barreeffama, suuraa, viidiyoo ykn dookumentii) ergaa ykn <b>Irra Darbi</b> tuqaa:",
        "order_review": (
            "🧾 <b>CUUNFAA AJAJAA — MIRKANEESSAA</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🌐 <b>Platformii:</b> {platform}\n"
            "🛠 <b>Tajaajila:</b> {service}\n"
            "🔗 <b>Liinkii:</b> {target}\n"
            "📝 <b>Ibsa:</b> {details}\n"
            "💰 <b>Gatii Waliigalaa:</b> {price} ETB\n"
            "💳 <b>Haftee Waletii Keessanii:</b> {balance} ETB\n\n"
            "Karaa kaffaltii filadhaa:"
        ),
        "pay_with_wallet": "💰 Waletiin Kaffali ({price} ETB)",
        "pay_manual": "💳 Baankii / Telebirr / USDT tiin Kaffali",
        "insufficient_wallet": "⚠️ Hafteen waletii keessanii gahaa miti ({balance} ETB). Maallaqa dabalaa ykn baankiin kaffalaa.",
        "order_created_wallet": (
            "✅ <b>AJAJNI MIRKANAA'EE KAFFALAMEERA!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Koodii Ajajaa:</b> <code>{order_code}</code>\n"
            "🛠 <b>Tajaajila:</b> {service}\n"
            "💰 <b>Waletii irraa kan kaffalame:</b> {price} ETB\n"
            "📊 <b>Haala:</b> Paid (Mirkaneessa Admin eegaa jira)\n\n"
            "Gareen keenya beeksifameera; yeroo gabaabaa keessatti ni hojjetama."
        ),
        "order_created_unpaid": (
            "✅ <b>AJAJNI UUMAMEERA!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Koodii Ajajaa:</b> <code>{order_code}</code>\n"
            "🛠 <b>Tajaajila:</b> {service}\n"
            "💰 <b>Kaffaltii Eegamu:</b> {price} ETB\n"
            "📊 <b>Haala:</b> Pending Payment\n\n"
            "Karaa kaffaltii armaan gadii filachuun nagahee ergaa:"
        ),
        "custom_ad_choose": "📢 <b>BEEKSISA HAARAA</b>\n\nPlatformii beeksisaaf filadhaa:",
        "yt_choose_type": "🔥 <b>BEEKSISA YOUTUBE</b>\n\nGosa viidiyoo filadhaa:",
        "yt_shorts": "▶️ YouTube Shorts",
        "yt_normal": "🎬 Viidiyoo YouTube Idilee",
        "yt_choose_duration": "📅 Turtii beeksisaa filadhaa:",
        "yt_order_prompt": (
            "✅ <b>BEEKSISA YOUTUBE</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📺 <b>Gosa:</b> {format_name}\n"
            "📅 <b>Turtii:</b> {duration}\n"
            "💰 <b>Gatii:</b> {price} ETB\n\n"
            "📤 Amma <b>viidiyoo</b> keessan ergaa. Admin kaffaltii erga mirkaneessee booda ni maxxansa."
        ),
        "custom_ad_send_content": (
            "✅ <b>Platformii Filatame:</b> {platform}\n\n"
            "📤 Amma beeksisa keessan <b>barreeffama, suuraa, viidiyoo ykn dookumentiin</b> ergaa:"
        ),
        "custom_ad_received": (
            "✅ <b>Gaaffiin beeksisa keessanii nu gaheera!</b>\n"
            "🆔 <b>Koodii Ajajaa:</b> <code>{order_code}</code>\n\n"
            "Admin ilaalee kaffaltii siif mirkaneessa."
        ),
        "wallet_overview": (
            "💰 <b>WALETII KOO</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💵 <b>Haftee Amma Jiru:</b> <b>{balance} ETB</b>\n"
            "📥 <b>Waliigala Galche:</b> {deposited} ETB\n"
            "📤 <b>Waliigala Baase:</b> {spent} ETB\n\n"
            "📜 <b>Sochii Dhihoo:</b>\n{tx_list}"
        ),
        "no_transactions": "<i>Hanga ammaatti sochiin hin jiru.</i>",
        "payment_methods_title": (
            "💳 <b>KARAA KAFFALTII SEERAA</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Odeeffannoo herregaa arguu fi nagahee erguuf karaa kaffaltii filadhaa:"
        ),
        "add_funds_prompt": "➕ <b>WALETIITTI MAALLAQA DABALI</b>\n\nKaraa kaffaltii filadhaa:",
        "enter_deposit_amount": "💵 <b>Hanga maallaqaa</b> galchitan (ETB dhaan, fkn <code>1000</code>) barreessaa:",
        "invalid_amount": "⚠️ Maaloo lakkoofsa sirrii galchaa (fkn <code>500</code>).",
        "payment_details_box": (
            "💳 <b>ODEEFFANNOO KAFFALTII {method}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "{account_info}\n"
            "💰 <b>Hanga Maallaqaa:</b> {amount} ETB\n\n"
            "1️⃣ Herrega armaan oliitti maallaqa dabarsaa.\n"
            "2️⃣ <b>Lakkoofsa Eenyummeessaa Kaffaltii (Transaction Reference)</b> barreessaa:"
        ),
        "enter_tx_ref": "🔢 Maaloo <b>Transaction Reference / ID</b> galchaa:",
        "upload_receipt": "📸 Amma <b>suuraa nagahee (screenshot/PDF)</b> ergaa:",
        "payment_submitted": (
            "✅ <b>NAGAHEEN KAFFALTII ERGAMEERA!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>Koodii Kaffaltii:</b> <code>{payment_code}</code>\n"
            "💳 <b>Karaa:</b> {method}\n"
            "💰 <b>Hanga:</b> {amount} ETB\n"
            "🔖 <b>Reference:</b> <code>{tx_ref}</code>\n"
            "📊 <b>Haala:</b> Payment Under Review\n\n"
            "⚠️ Admin kaffaltii keessan of-eeggannoon erga mirkaneessee booda ni raggaasisa."
        ),
        "no_orders": "📦 Hanga ammaatti ajaja hin qabdan. Jalqabuuf <b>🛒 Tajaajila Biti</b> tuqaa!",
        "orders_header": "📦 <b>AJAJAWWAN KEESSAN</b>\n━━━━━━━━━━━━━━━━━━\n",
        "referral_page": (
            "🎁 <b>SAGANTAA AFFEERRAA (REFERRAL)</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Hiriyoota keessan gara <b>KALID GLOBAL ADS</b> affeeruun nama kaffaltii ykn ajaja yoo xiqqaate <b>{min_qualify} ETB</b> raawwatu tokkoon tokkoon isaaniitiif <b>{reward} ETB</b> argadhaa!\n\n"
            "🔗 <b>Liinkii Affeerraa Keessanii:</b>\n<code>{ref_link}</code>\n\n"
            "👥 <b>Waliigala Affeeraman:</b> {total_invited}\n"
            "✅ <b>Kan Mirkanaa'an:</b> {qualified_count}\n"
            "💰 <b>Waliigala Badhaasa Argattan:</b> {total_earned} ETB"
        ),
        "account_page": (
            "👤 <b>HERREGA KOO</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            "👤 <b>Maqaa:</b> {first_name}\n"
            "🔗 <b>Username:</b> {username}\n"
            "🌐 <b>Afaan:</b> {lang_name}\n"
            "💰 <b>Haftee Waletii:</b> {balance} ETB\n"
            "📦 <b>Waliigala Ajajaa:</b> {total_orders}\n"
            "✅ <b>Kan Xumuraman:</b> {completed_orders}\n"
            "⏳ <b>Kan Eegaa Jiran:</b> {pending_orders}\n"
            "🎁 <b>Affeerraa:</b> {referrals}\n"
            "📅 <b>Guyyaa Galmee:</b> {joined}"
        ),
        "support_prompt": (
            "🎧 <b>DEEGGARSA MAAMILAA</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "Gaaffii ykn ergaa keessan armaan gaditti barreessaa; gareen keenya deebii isiniif kenna:"
        ),
        "support_sent": "✅ Ergaan keessan gara Deeggarsa Maamilaatti ergameera. Yeroo dhiyootti deebii argattu!",
        "status_updated_notice": (
            "🔔 <b>HAALLI AJAJAA JIJJIIRAMEERA</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Koodii Ajajaa:</b> <code>{order_code}</code>\n"
            "🛠 <b>Tajaajila:</b> {service}\n"
            "📊 <b>Haala Haaraa:</b> <b>{status}</b>"
        ),
        "payment_approved_notice": (
            "✅ <b>KAFFALTIIN MIRKANAA'EERA!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>Koodii Kaffaltii:</b> <code>{payment_code}</code>\n"
            "💰 <b>Hanga:</b> {amount} ETB\n"
            "Waletiin / ajajni keessan haaromfameera."
        ),
        "payment_rejected_notice": (
            "❌ <b>KAFFALTIIN KUFFISEERA</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>Koodii Kaffaltii:</b> <code>{payment_code}</code>\n"
            "Maaloo odeeffannoo kaffaltii mirkaneessaa ykn Deeggarsa Maamilaa qunnamaa."
        ),
        "error_generic": "⚠️ Dogoggorri uumameera. Maaloo irra deebi'aa yaalaa.",
    },
    "am": {
        "lang_name": "አማርኛ 🇪🇹",
        "welcome_title": "🌍 <b>ወደ KALID GLOBAL ADS እንኳን በደህና መጡ!</b>",
        "welcome_sub": "ህጋዊ የማህበራዊ ሚዲያ ማስታወቂያ እና የእውነተኛ ተከታዮች ማሳደጊያ አገልግሎት።",
        "choose_lang": "🌐 እባክዎ የሚጠቀሙበትን ቋንቋ ይምረጡ:",
        "lang_saved": "✅ ቋንቋዎ ወደ አማርኛ ተቀይሯል።",
        "menu_prompt": "📋 <b>ዋና ማውጫ</b> — ከታች ካሉት አማራጮች ይምረጡ:",
        "btn_buy_services": "🛒 አገልግሎቶችን ይግዙ",
        "btn_new_ad": "📢 አዲስ ማስታወቂያ",
        "btn_my_orders": "📦 ትዕዛዞቼ",
        "btn_my_wallet": "💰 ዋሌቴ",
        "btn_add_funds": "➕ ገንዘብ ይጨምሩ",
        "btn_payment_methods": "💳 የክፍያ ዘዴዎች",
        "btn_order_history": "📊 የትዕዛዝ ታሪክ",
        "btn_referral": "🎁 የሪፈራል ፕሮግራም",
        "btn_my_account": "👤 መለያዬ",
        "btn_support": "🎧 የደንበኞች ድጋፍ",
        "btn_change_lang": "🌐 ቋንቋ ይቀይሩ",
        "btn_cancel": "❌ ሰርዝ",
        "btn_back": "⬅️ ተመለስ",
        "btn_confirm": "✅ ትዕዛዙን አረጋግጥ",
        "btn_skip": "⏭ ዝለል",
        "cancelled": "❌ ተሰርዟል። ወደ ዋናው ማውጫ ተመልሰዋል።",
        "select_platform": "🌐 <b>የማህበራዊ ሚዲያ መድረክ ይምረጡ:</b>",
        "select_service": "🛠 <b>በ {platform} ላይ አገልግሎት ይምረጡ:</b>",
        "no_services": "⚠️ በአሁኑ ጊዜ በዚህ መድረክ ስር ንቁ አገልግሎት የለም።",
        "service_detail": (
            "📌 <b>{name}</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🌐 <b>መድረክ:</b> {platform}\n"
            "📝 <b>መግለጫ:</b> {desc}\n"
            "💰 <b>ዋጋ:</b> {price} ETB\n"
            "🛡 <b>ፖሊሲ:</b> 100% ህጋዊ ማስታወቂያ እና እውነተኛ ታዳሚ።\n\n"
            "🔗 እባክዎ የ<b>ቻናል / ገጽ ሊንክ (Target URL)</b> ይላኩ:"
        ),
        "invalid_url": "⚠️ እባክዎ ትክክለኛ ሊንክ ወይም @username ያስገቡ።",
        "enter_campaign_details": "📝 የ<b>ማስታወቂያ ዘመቻ ዝርዝር መረጃ</b> ያስገቡ:",
        "upload_optional_media": "📎 የ<b>ማስታወቂያ ይዘት</b> (ጽሑፍ፣ ፎቶ፣ ቪዲዮ ወይም ሰነድ) ይላኩ ወይም <b>ዝለል</b> ይጫኑ:",
        "order_review": (
            "🧾 <b>የትዕዛዝ ማጠቃለያ — እባክዎ ያረጋግጡ</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🌐 <b>መድረክ:</b> {platform}\n"
            "🛠 <b>አገልግሎት:</b> {service}\n"
            "🔗 <b>ሊንክ:</b> {target}\n"
            "📝 <b>ዝርዝር:</b> {details}\n"
            "💰 <b>ጠቅላላ ዋጋ:</b> {price} ETB\n"
            "💳 <b>የዋሌት ቀሪ ሂሳብ:</b> {balance} ETB\n\n"
            "የክፍያ ዘዴ ይምረጡ:"
        ),
        "pay_with_wallet": "💰 በዋሌት ይክፈሉ ({price} ETB)",
        "pay_manual": "💳 በባንክ / ቴሌብር / USDT ይክፈሉ",
        "insufficient_wallet": "⚠️ የዋሌት ቀሪ ሂሳብዎ በቂ አይደለም ({balance} ETB)። ገንዘብ ይጨምሩ ወይም በባንክ ይክፈሉ።",
        "order_created_wallet": (
            "✅ <b>ትዕዛዝዎ ተረጋግጦ ተከፍሏል!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>የትዕዛዝ መለያ:</b> <code>{order_code}</code>\n"
            "🛠 <b>አገልግሎት:</b> {service}\n"
            "💰 <b>ከዋሌት የተከፈለ:</b> {price} ETB\n"
            "📊 <b>ሁኔታ:</b> Paid (የአድሚን ማረጋገጫ በመጠባበቅ ላይ)\n\n"
            "ቡድናችን መረጃው ደርሶታል፤ በቅርቡ ይከናወናል።"
        ),
        "order_created_unpaid": (
            "✅ <b>ትዕዛዝዎ ተመዝግቧል!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>የትዕዛዝ መለያ:</b> <code>{order_code}</code>\n"
            "🛠 <b>አገልግሎት:</b> {service}\n"
            "💰 <b>የሚከፈል መጠን:</b> {price} ETB\n"
            "📊 <b>ሁኔታ:</b> Pending Payment\n\n"
            "ከታች የክፍያ ዘዴ በመምረጥ ደረሰኝ ይላኩ:"
        ),
        "custom_ad_choose": "📢 <b>አዲስ ማስታወቂያ</b>\n\nየማስታወቂያ መድረክ ይምረጡ:",
        "yt_choose_type": "🔥 <b>የዩቲዩብ ማስታወቂያ</b>\n\nየቪዲዮ አይነት ይምረጡ:",
        "yt_shorts": "▶️ YouTube Shorts",
        "yt_normal": "🎬 መደበኛ የዩቲዩብ ቪዲዮ",
        "yt_choose_duration": "📅 የማስታወቂያ ቆይታ ጊዜ ይምረጡ:",
        "yt_order_prompt": (
            "✅ <b>የዩቲዩብ ማስታወቂያ</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "📺 <b>አይነት:</b> {format_name}\n"
            "📅 <b>ቆይታ:</b> {duration}\n"
            "💰 <b>ዋጋ:</b> {price} ETB\n\n"
            "📤 አሁን <b>ቪዲዮዎን</b> ይላኩ። አድሚን ክፍያውን ካረጋገጠ በኋላ ይለቀቃል።"
        ),
        "custom_ad_send_content": (
            "✅ <b>የተመረጠ መድረክ:</b> {platform}\n\n"
            "📤 አሁን ማስታወቂያዎን በ<b>ጽሑፍ፣ ፎቶ፣ ቪዲዮ ወይም ሰነድ</b> ይላኩ:"
        ),
        "custom_ad_received": (
            "✅ <b>የማስታወቂያ ጥያቄዎ ደርሶናል!</b>\n"
            "🆔 <b>የትዕዛዝ መለያ:</b> <code>{order_code}</code>\n\n"
            "አድሚን አይቶ ክፍያውን ያረጋግጥልዎታል።"
        ),
        "wallet_overview": (
            "💰 <b>ዋሌቴ</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "💵 <b>ያለዎት ቀሪ ሂሳብ:</b> <b>{balance} ETB</b>\n"
            "📥 <b>ጠቅላላ የገባ:</b> {deposited} ETB\n"
            "📤 <b>ጠቅላላ የወጣ:</b> {spent} ETB\n\n"
            "📜 <b>የቅርብ ጊዜ ግብይቶች:</b>\n{tx_list}"
        ),
        "no_transactions": "<i>እስካሁን ምንም ግብይት የለም።</i>",
        "payment_methods_title": (
            "💳 <b>ይፋዊ የክፍያ ዘዴዎች</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "የሂሳብ ዝርዝር ለማየት እና ደረሰኝ ለመላክ የክፍያ ዘዴ ይምረጡ:"
        ),
        "add_funds_prompt": "➕ <b>ወደ ዋሌት ገንዘብ ይጨምሩ</b>\n\nየክፍያ ዘዴ ይምረጡ:",
        "enter_deposit_amount": "💵 የሚያስገቡትን <b>የገንዘብ መጠን</b> (በ ETB፣ ለምሳሌ <code>1000</code>) ያስገቡ:",
        "invalid_amount": "⚠️ እባክዎ ትክክለኛ ቁጥር ያስገቡ (ለምሳሌ <code>500</code>)።",
        "payment_details_box": (
            "💳 <b>የ{method} የክፍያ ዝርዝር</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "{account_info}\n"
            "💰 <b>መጠን:</b> {amount} ETB\n\n"
            "1️⃣ ከላይ ባለው ሂሳብ ገንዘቡን ያስተላልፉ።\n"
            "2️⃣ የ<b>Transaction Reference / ID</b> ከታች ያስገቡ:"
        ),
        "enter_tx_ref": "🔢 እባክዎ የ<b>Transaction Reference / ID</b> ያስገቡ:",
        "upload_receipt": "📸 አሁን የ<b>ክፍያ ደረሰኝ ፎቶ (Screenshot / PDF)</b> ይላኩ:",
        "payment_submitted": (
            "✅ <b>የክፍያ ደረሰኝ ተልኳል!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>የክፍያ መለያ:</b> <code>{payment_code}</code>\n"
            "💳 <b>ዘዴ:</b> {method}\n"
            "💰 <b>መጠን:</b> {amount} ETB\n"
            "🔖 <b>Reference:</b> <code>{tx_ref}</code>\n"
            "📊 <b>ሁኔታ:</b> Payment Under Review\n\n"
            "⚠️ አድሚን ክፍያዎን በጥንቃቄ ካረጋገጠ በኋላ ያጸድቀዋል።"
        ),
        "no_orders": "📦 እስካሁን ምንም ትዕዛዝ የለዎትም። ለመጀመር <b>🛒 አገልግሎቶችን ይግዙ</b> ይጫኑ!",
        "orders_header": "📦 <b>የእርስዎ ትዕዛዞች</b>\n━━━━━━━━━━━━━━━━━━\n",
        "referral_page": (
            "🎁 <b>የሪፈራል ፕሮግራም</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "ጓደኞችዎን ወደ <b>KALID GLOBAL ADS</b> ይጋብዙ እና ቢያንስ <b>{min_qualify} ETB</b> ክፍያ ወይም ትዕዛዝ ለሚፈጽም እያንዳንዱ ሰው <b>{reward} ETB</b> ሽልማት ያግኙ!\n\n"
            "🔗 <b>የእርስዎ የግብዣ ሊንክ:</b>\n<code>{ref_link}</code>\n\n"
            "👥 <b>ጠቅላላ የተጋበዙ:</b> {total_invited}\n"
            "✅ <b>ብቁ የሆኑ:</b> {qualified_count}\n"
            "💰 <b>ጠቅላላ ያገኙት ሽልማት:</b> {total_earned} ETB"
        ),
        "account_page": (
            "👤 <b>መለያዬ</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>User ID:</b> <code>{user_id}</code>\n"
            "👤 <b>ስም:</b> {first_name}\n"
            "🔗 <b>Username:</b> {username}\n"
            "🌐 <b>ቋንቋ:</b> {lang_name}\n"
            "💰 <b>የዋሌት ቀሪ ሂሳብ:</b> {balance} ETB\n"
            "📦 <b>ጠቅላላ ትዕዛዞች:</b> {total_orders}\n"
            "✅ <b>የተጠናቀቁ:</b> {completed_orders}\n"
            "⏳ <b>በሂደት ላይ ያሉ:</b> {pending_orders}\n"
            "🎁 <b>ሪፈራሎች:</b> {referrals}\n"
            "📅 <b>የተመዘገቡበት ቀን:</b> {joined}"
        ),
        "support_prompt": (
            "🎧 <b>የደንበኞች ድጋፍ</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "ጥያቄዎን ወይም መልዕክትዎን ከታች ይጻፉ፤ ቡድናችን ምላሽ ይሰጥዎታል:"
        ),
        "support_sent": "✅ መልዕክትዎ ለደንበኞች ድጋፍ ክፍል ተልኳል። በቅርቡ ምላሽ ያገኛሉ!",
        "status_updated_notice": (
            "🔔 <b>የትዕዛዝ ሁኔታ ተቀይሯል</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>የትዕዛዝ መለያ:</b> <code>{order_code}</code>\n"
            "🛠 <b>አገልግሎት:</b> {service}\n"
            "📊 <b>አዲስ ሁኔታ:</b> <b>{status}</b>"
        ),
        "payment_approved_notice": (
            "✅ <b>ክፍያዎ ጸድቋል!</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>የክፍያ መለያ:</b> <code>{payment_code}</code>\n"
            "💰 <b>መጠን:</b> {amount} ETB\n"
            "ዋሌትዎ / ትዕዛዝዎ ተዘምኗል።"
        ),
        "payment_rejected_notice": (
            "❌ <b>ክፍያዎ ውድቅ ተደርጓል</b>\n"
            "━━━━━━━━━━━━━━━━━━\n"
            "🧾 <b>የክፍያ መለያ:</b> <code>{payment_code}</code>\n"
            "እባክዎ የክፍያ መረጃዎን ያረጋግጡ ወይም የደንበኞች ድጋፍን ያግኙ።"
        ),
        "error_generic": "⚠️ ስህተት ተከስቷል። እባክዎ እንደገና ይሞክሩ።",
    },
}


def tr(lang: str, key: str, **kwargs: Any) -> str:
    safe_lang = lang if lang in TEXTS else "en"
    template = TEXTS[safe_lang].get(key) or TEXTS["en"].get(key, key)
    if kwargs:
        return template.format(**kwargs)
    return template


# ==============================================================================
# 4. FSM STATES
# ==============================================================================

class ServiceOrderFSM(StatesGroup):
    platform = State()
    service = State()
    target_url = State()
    details = State()
    media = State()
    confirm = State()


class CustomAdFSM(StatesGroup):
    platform = State()
    youtube_format = State()
    youtube_duration = State()
    content = State()


class PaymentFSM(StatesGroup):
    method = State()
    amount = State()
    tx_reference = State()
    receipt = State()


class SupportFSM(StatesGroup):
    message = State()


class AdminFSM(StatesGroup):
    search_order = State()
    search_user = State()
    wallet_user_id = State()
    wallet_amount = State()
    wallet_reason = State()
    add_svc_platform = State()
    add_svc_name_en = State()
    add_svc_name_om = State()
    add_svc_name_am = State()
    add_svc_desc_en = State()
    add_svc_desc_om = State()
    add_svc_desc_am = State()
    add_svc_price = State()
    edit_svc_price = State()
    set_ref_reward = State()
    set_ref_min = State()
    broadcast_msg = State()


# ==============================================================================
# 5. SUPABASE DATABASE LAYER
# ==============================================================================

async def db_exec(fn):
    return await asyncio.to_thread(fn)


async def get_bot_username() -> str:
    global BOT_USERNAME_CACHE
    if not BOT_USERNAME_CACHE:
        me = await bot.get_me()
        BOT_USERNAME_CACHE = me.username or "kalid_global_ads_bot"
    return BOT_USERNAME_CACHE


async def get_user(user_id: int) -> Optional[Dict[str, Any]]:
    def _q():
        res = supabase.table("users").select("*").eq("user_id", user_id).limit(1).execute()
        return res.data[0] if res.data else None

    return await db_exec(_q)


async def get_user_lang(user_id: int) -> str:
    user = await get_user(user_id)
    if user and user.get("language") in TEXTS:
        return user["language"]
    return "en"


async def upsert_user(
    user_id: int,
    username: Optional[str],
    first_name: Optional[str],
    referrer_id: Optional[int] = None,
) -> tuple[Dict[str, Any], bool]:
    existing = await get_user(user_id)
    if existing:
        def _upd():
            res = (
                supabase.table("users")
                .update({
                    "username": username,
                    "first_name": first_name or existing.get("first_name") or "User",
                })
                .eq("user_id", user_id)
                .execute()
            )
            return res.data[0] if res.data else existing

        updated = await db_exec(_upd)
        return updated, False

    valid_referrer = None
    if referrer_id and referrer_id != user_id:
        ref_user = await get_user(referrer_id)
        if ref_user:
            valid_referrer = referrer_id

    def _ins():
        payload = {
            "user_id": user_id,
            "username": username,
            "first_name": first_name or "User",
            "language": "en",
            "referred_by": valid_referrer,
        }
        res = supabase.table("users").insert(payload).execute()
        supabase.table("wallets").upsert({"user_id": user_id, "balance": 0}).execute()
        if valid_referrer:
            supabase.table("referrals").insert({
                "referrer_id": valid_referrer,
                "referred_id": user_id,
                "status": "pending",
            }).execute()
        return res.data[0]

    created = await db_exec(_ins)
    return created, True


async def set_user_language(user_id: int, lang: str) -> None:
    def _q():
        supabase.table("users").update({"language": lang}).eq("user_id", user_id).execute()

    await db_exec(_q)


async def get_wallet(user_id: int) -> Dict[str, Any]:
    def _q():
        res = supabase.table("wallets").select("*").eq("user_id", user_id).limit(1).execute()
        if res.data:
            return res.data[0]
        ins = supabase.table("wallets").insert({"user_id": user_id, "balance": 0}).execute()
        return ins.data[0]

    return await db_exec(_q)


async def get_user_transactions(user_id: int, limit: int = 8) -> List[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("transactions")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return res.data or []

    return await db_exec(_q)


async def adjust_wallet_atomic(
    user_id: int,
    delta: float,
    tx_type: str,
    description: str,
    reference_id: Optional[str] = None,
) -> Dict[str, Any]:
    def _q():
        res = supabase.rpc(
            "adjust_wallet_balance",
            {
                "p_user_id": user_id,
                "p_delta": float(delta),
                "p_type": tx_type,
                "p_description": description,
                "p_reference_id": reference_id,
            },
        ).execute()
        return res.data

    return await db_exec(_q)


async def get_setting(key: str, default: str) -> str:
    def _q():
        res = supabase.table("settings").select("value").eq("key", key).limit(1).execute()
        return res.data[0]["value"] if res.data else default

    return await db_exec(_q)


async def set_setting(key: str, value: str) -> None:
    def _q():
        supabase.table("settings").upsert({"key": key, "value": str(value)}).execute()

    await db_exec(_q)


async def get_services_by_platform(platform: str, active_only: bool = True) -> List[Dict[str, Any]]:
    def _q():
        query = supabase.table("services").select("*").eq("platform", platform)
        if active_only:
            query = query.eq("is_active", True)
        res = query.order("id", desc=False).execute()
        return res.data or []

    return await db_exec(_q)


async def get_all_services() -> List[Dict[str, Any]]:
    def _q():
        res = supabase.table("services").select("*").order("platform").order("id").execute()
        return res.data or []

    return await db_exec(_q)


async def get_service_by_id(service_id: int) -> Optional[Dict[str, Any]]:
    def _q():
        res = supabase.table("services").select("*").eq("id", service_id).limit(1).execute()
        return res.data[0] if res.data else None

    return await db_exec(_q)


async def create_order(payload: Dict[str, Any]) -> Dict[str, Any]:
    def _q():
        res = supabase.table("orders").insert(payload).execute()
        return res.data[0]

    return await db_exec(_q)


async def get_order_by_code(order_code: str) -> Optional[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("orders")
            .select("*")
            .eq("order_code", order_code.upper())
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    return await db_exec(_q)


async def get_user_orders(user_id: int, limit: int = 15) -> List[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("orders")
            .select("*")
            .eq("user_id", user_id)
            .order("created_at", desc=True)
            .limit(limit)
            .execute()
        )
        return res.data or []

    return await db_exec(_q)


async def update_order(order_code: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("orders")
            .update(fields)
            .eq("order_code", order_code.upper())
            .execute()
        )
        return res.data[0] if res.data else None

    return await db_exec(_q)


async def create_payment(payload: Dict[str, Any]) -> Dict[str, Any]:
    def _q():
        res = supabase.table("payments").insert(payload).execute()
        return res.data[0]

    return await db_exec(_q)


async def get_payment_by_code(payment_code: str) -> Optional[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("payments")
            .select("*")
            .eq("payment_code", payment_code.upper())
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    return await db_exec(_q)


async def approve_payment_rpc(payment_code: str, admin_id: int) -> Dict[str, Any]:
    def _q():
        res = supabase.rpc(
            "approve_payment_atomic",
            {"p_payment_code": payment_code.upper(), "p_admin_id": admin_id},
        ).execute()
        return res.data

    return await db_exec(_q)


async def reject_payment_db(payment_code: str, admin_id: int) -> Optional[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("payments")
            .update({"status": "rejected", "reviewed_by": admin_id})
            .eq("payment_code", payment_code.upper())
            .eq("status", "pending")
            .execute()
        )
        return res.data[0] if res.data else None

    return await db_exec(_q)


async def get_referral_stats(user_id: int) -> Dict[str, Any]:
    def _q():
        res = supabase.table("referrals").select("*").eq("referrer_id", user_id).execute()
        rows = res.data or []
        total = len(rows)
        rewarded = [r for r in rows if r.get("status") == "rewarded"]
        earned = sum(float(r.get("reward_amount") or 0) for r in rewarded)
        return {
            "total": total,
            "qualified": len(rewarded),
            "earned": earned,
        }

    return await db_exec(_q)


# ==============================================================================
# 6. KEYBOARD BUILDERS
# ==============================================================================

def build_main_reply_keyboard(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "btn_buy_services")),
                KeyboardButton(text=tr(lang, "btn_new_ad")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_my_orders")),
                KeyboardButton(text=tr(lang, "btn_my_wallet")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_add_funds")),
                KeyboardButton(text=tr(lang, "btn_payment_methods")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_order_history")),
                KeyboardButton(text=tr(lang, "btn_referral")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_my_account")),
                KeyboardButton(text=tr(lang, "btn_support")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_change_lang")),
            ],
        ],
        resize_keyboard=True,
    )


def build_language_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🇪🇹 Afaan Oromoo", callback_data="setlang:om")],
            [InlineKeyboardButton(text="🇪🇹 አማርኛ", callback_data="setlang:am")],
            [InlineKeyboardButton(text="🇬🇧 English", callback_data="setlang:en")],
        ]
    )


def build_cancel_inline(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="flow:cancel")]
        ]
    )


def build_payment_methods_inline(purpose: str = "deposit", order_code: str = "") -> InlineKeyboardMarkup:
    suffix = f":{purpose}:{order_code}"
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🏦 CBE Bank", callback_data=f"paymethod:CBE Bank{suffix}")],
            [InlineKeyboardButton(text="📱 Telebirr", callback_data=f"paymethod:Telebirr{suffix}")],
            [InlineKeyboardButton(text="💎 USDT (TRC20)", callback_data=f"paymethod:USDT TRC20{suffix}")],
            [InlineKeyboardButton(text="🔶 USDT (BEP20)", callback_data=f"paymethod:USDT BEP20{suffix}")],
        ]
    )


def build_admin_panel_inline() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Dashboard", callback_data="adm:dashboard"),
                InlineKeyboardButton(text="📈 Statistics", callback_data="adm:stats"),
            ],
            [
                InlineKeyboardButton(text="📦 Manage Orders", callback_data="adm:orders"),
                InlineKeyboardButton(text="💳 Manage Payments", callback_data="adm:payments"),
            ],
            [
                InlineKeyboardButton(text="💰 Manage Wallets", callback_data="adm:wallets"),
                InlineKeyboardButton(text="👥 Manage Users", callback_data="adm:users"),
            ],
            [
                InlineKeyboardButton(text="🛠 Manage Services", callback_data="adm:services"),
                InlineKeyboardButton(text="➕ Add Service", callback_data="adm:add_service"),
            ],
            [
                InlineKeyboardButton(text="🎁 Referral Settings", callback_data="adm:ref_settings"),
                InlineKeyboardButton(text="⚙️ Bot Settings", callback_data="adm:bot_settings"),
            ],
            [
                InlineKeyboardButton(text="📢 Broadcast", callback_data="adm:broadcast"),
            ],
            [
                InlineKeyboardButton(text="🧪 Private SMM Test", url="https://t.me/KalidSMMBot"),
            ],
        ]
    )


def get_payment_account_text(method: str) -> str:
    if method == "CBE Bank":
        return (
            f"🏦 <b>Bank:</b> Commercial Bank of Ethiopia (CBE)\n"
            f"👤 <b>Account Name:</b> <code>{CBE_ACCOUNT_NAME}</code>\n"
            f"🔢 <b>Account Number:</b> <code>{CBE_ACCOUNT_NUMBER}</code>"
        )
    if method == "Telebirr":
        return (
            f"📱 <b>Service:</b> Telebirr\n"
            f"👤 <b>Account Name:</b> <code>{TELEBIRR_ACCOUNT_NAME}</code>\n"
            f"🔢 <b>Telebirr Number:</b> <code>{TELEBIRR_ACCOUNT_NUMBER}</code>"
        )
    if method == "USDT TRC20":
        return (
            f"💎 <b>Network:</b> USDT (TRC20 / Tron)\n"
            f"📋 <b>Wallet Address:</b> <code>{USDT_TRC20_ADDRESS}</code>"
        )
    if method == "USDT BEP20":
        return (
            f"🔶 <b>Network:</b> USDT (BEP20 / BSC)\n"
            f"📋 <b>Wallet Address:</b> <code>{USDT_BEP20_ADDRESS}</code>"
        )
    return "Contact Admin for account details."


def localized_service_name(svc: Dict[str, Any], lang: str) -> str:
    return svc.get(f"name_{lang}") or svc.get("name_en") or "Service"


def localized_service_desc(svc: Dict[str, Any], lang: str) -> str:
    return svc.get(f"desc_{lang}") or svc.get("desc_en") or ""


async def notify_admin(text: str, reply_markup: Optional[InlineKeyboardMarkup] = None) -> None:
    if ADMIN_ID == 0:
        return
    try:
        await bot.send_message(ADMIN_ID, text, reply_markup=reply_markup)
    except Exception:
        logger.exception("Failed to notify admin")


# ==============================================================================
# 7. YOUTUBE OAUTH & UPLOAD ENGINE (PRESERVED & DB-BACKED)
# ==============================================================================

def make_oauth_flow(state: Optional[str] = None) -> Flow:
    if not YOUTUBE_CLIENT_ID or not YOUTUBE_CLIENT_SECRET:
        raise RuntimeError("YouTube OAuth Client ID/Secret missing.")

    client_config = {
        "web": {
            "client_id": YOUTUBE_CLIENT_ID,
            "client_secret": YOUTUBE_CLIENT_SECRET,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": [REDIRECT_URI],
        }
    }

    flow = Flow.from_client_config(
        client_config,
        scopes=YOUTUBE_SCOPES,
        state=state,
    )
    flow.redirect_uri = REDIRECT_URI
    return flow


def get_youtube_service():
    if not YOUTUBE_REFRESH_TOKEN:
        raise RuntimeError("YouTube is not connected. Add YOUTUBE_REFRESH_TOKEN in Render.")

    credentials = Credentials(
        token=None,
        refresh_token=YOUTUBE_REFRESH_TOKEN,
        token_uri="https://oauth2.googleapis.com/token",
        client_id=YOUTUBE_CLIENT_ID,
        client_secret=YOUTUBE_CLIENT_SECRET,
        scopes=YOUTUBE_SCOPES,
    )

    return build(
        "youtube",
        "v3",
        credentials=credentials,
        cache_discovery=False,
    )


def upload_video_sync(file_path: str, title: str, description: str) -> str:
    youtube = get_youtube_service()

    request_body = {
        "snippet": {
            "title": title[:100],
            "description": description[:5000],
            "categoryId": "22",
            "tags": ["Kalid Global Ads", "JokeShift"],
        },
        "status": {
            "privacyStatus": "public",
            "selfDeclaredMadeForKids": False,
        },
    }

    media = MediaFileUpload(
        file_path,
        mimetype="video/*",
        resumable=True,
    )

    request = youtube.videos().insert(
        part="snippet,status",
        body=request_body,
        media_body=media,
    )

    response = request.execute()
    return response.get("id", "")


# ==============================================================================
# 8. START, LANGUAGE & NAVIGATION HANDLERS
# ==============================================================================

@dp.message(CommandStart())
async def cmd_start(message: Message, command: CommandObject, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id

    referrer_id = None
    if command.args and command.args.startswith("ref_"):
        raw_ref = command.args[4:].strip()
        if raw_ref.isdigit():
            referrer_id = int(raw_ref)

    user_row, is_new = await upsert_user(
        user_id=user_id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        referrer_id=referrer_id,
    )

    if is_new:
        uname = f"@{message.from_user.username}" if message.from_user.username else "None"
        ref_note = f"\n🎁 Referred By: <code>{user_row.get('referred_by')}</code>" if user_row.get("referred_by") else ""
        await notify_admin(
            "🆕 <b>NEW USER REGISTERED</b>\n"
            f"👤 Name: {message.from_user.full_name}\n"
            f"🔗 Username: {uname}\n"
            f"🆔 User ID: <code>{user_id}</code>{ref_note}"
        )

    await message.answer(
        "🌍 <b>KALID GLOBAL ADS</b>\n\n"
        "Welcome! Baga nagaan dhuftan! እንኳን በደህና መጡ!\n"
        "Please select your language / Afaan filadhaa / ቋንቋ ይምረጡ:",
        reply_markup=build_language_inline(),
    )


@dp.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext):
    await state.clear()
    await upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    lang = await get_user_lang(message.from_user.id)
    await message.answer(
        f"{tr(lang, 'welcome_title')}\n{tr(lang, 'menu_prompt')}",
        reply_markup=build_main_reply_keyboard(lang),
    )
    if is_admin(message.from_user.id):
        await message.answer(
            "🔐 <b>Admin Quick Shortcut:</b>",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="🧪 Private SMM Test", url="https://t.me/KalidSMMBot")]
                ]
            ),
        )


@dp.message(Command("language"))
@dp.message(F.text.in_({"🌐 Change Language", "🌐 Afaan Jijjiiri", "🌐 ቋንቋ ይቀይሩ"}))
async def cmd_language(message: Message, state: FSMContext):
    await state.clear()
    lang = await get_user_lang(message.from_user.id)
    await message.answer(
        tr(lang, "choose_lang"),
        reply_markup=build_language_inline(),
    )


@dp.message(Command("help"))
async def cmd_help(message: Message):
    lang = await get_user_lang(message.from_user.id)
    await message.answer(
        f"{tr(lang, 'welcome_title')}\n\n"
        f"{tr(lang, 'welcome_sub')}\n\n"
        "Commands:\n"
        "• /start — Start & select language\n"
        "• /menu — Open main menu\n"
        "• /language — Switch language (OM / AM / EN)",
        reply_markup=build_main_reply_keyboard(lang),
    )


@dp.callback_query(F.data.startswith("setlang:"))
async def cb_set_language(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = callback.data.split(":", 1)[1]
    if lang not in TEXTS:
        lang = "en"

    await upsert_user(
        callback.from_user.id,
        callback.from_user.username,
        callback.from_user.first_name,
    )
    await set_user_language(callback.from_user.id, lang)

    await callback.message.answer(
        f"{tr(lang, 'lang_saved')}\n\n{tr(lang, 'welcome_title')}\n{tr(lang, 'welcome_sub')}",
        reply_markup=build_main_reply_keyboard(lang),
    )
    await callback.answer()


@dp.callback_query(F.data == "flow:cancel")
async def cb_flow_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await get_user_lang(callback.from_user.id)
    await callback.message.answer(
        tr(lang, "cancelled"),
        reply_markup=build_main_reply_keyboard(lang),
    )
    await callback.answer()


# ==============================================================================
# 9. BUY SERVICES (CATALOG ORDER FLOW)
# ==============================================================================

@dp.message(F.text.in_({"🛒 Buy Services", "🛒 Tajaajila Biti", "🛒 አገልግሎቶችን ይግዙ"}))
async def menu_buy_services(message: Message, state: FSMContext):
    await state.clear()
    await upsert_user(message.from_user.id, message.from_user.username, message.from_user.first_name)
    lang = await get_user_lang(message.from_user.id)
    await state.set_state(ServiceOrderFSM.platform)

    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"svcplat:{plat}")]
        for plat, label in PLATFORMS
    ]
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="flow:cancel")])

    await message.answer(
        tr(lang, "select_platform"),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(ServiceOrderFSM.platform, F.data.startswith("svcplat:"))
async def cb_service_platform(callback: CallbackQuery, state: FSMContext):
    lang = await get_user_lang(callback.from_user.id)
    platform = callback.data.split(":", 1)[1]
    services = await get_services_by_platform(platform, active_only=True)

    if not services:
        await callback.message.answer(tr(lang, "no_services"))
        await callback.answer()
        return

    await state.update_data(platform=platform)
    await state.set_state(ServiceOrderFSM.service)

    rows = []
    for svc in services:
        s_name = localized_service_name(svc, lang)
        price = f"{float(svc['price']):,.0f}"
        rows.append([
            InlineKeyboardButton(
                text=f"{s_name} — {price} ETB",
                callback_data=f"svcsel:{svc['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="flow:cancel")])

    await callback.message.answer(
        tr(lang, "select_service", platform=platform),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await callback.answer()


@dp.callback_query(ServiceOrderFSM.service, F.data.startswith("svcsel:"))
async def cb_service_selected(callback: CallbackQuery, state: FSMContext):
    lang = await get_user_lang(callback.from_user.id)
    svc_id = int(callback.data.split(":", 1)[1])
    svc = await get_service_by_id(svc_id)

    if not svc or not svc.get("is_active"):
        await callback.answer("Service unavailable.", show_alert=True)
        return

    await state.update_data(
        service_id=svc["id"],
        platform=svc["platform"],
        service_name=localized_service_name(svc, lang),
        price=float(svc["price"]),
    )
    await state.set_state(ServiceOrderFSM.target_url)

    await callback.message.answer(
        tr(
            lang,
            "service_detail",
            name=localized_service_name(svc, lang),
            platform=svc["platform"],
            desc=localized_service_desc(svc, lang),
            price=f"{float(svc['price']):,.2f}",
        ),
        reply_markup=build_cancel_inline(lang),
    )
    await callback.answer()


@dp.message(ServiceOrderFSM.target_url, F.text)
async def fsm_service_target_url(message: Message, state: FSMContext):
    lang = await get_user_lang(message.from_user.id)
    target = message.text.strip()
    if len(target) < 4:
        await message.answer(tr(lang, "invalid_url"))
        return

    await state.update_data(target_url=target)
    await state.set_state(ServiceOrderFSM.details)
    await message.answer(
        tr(lang, "enter_campaign_details"),
        reply_markup=build_cancel_inline(lang),
    )


@dp.message(ServiceOrderFSM.details, F.text)
async def fsm_service_details(message: Message, state: FSMContext):
    lang = await get_user_lang(message.from_user.id)
    await state.update_data(details=message.text.strip())
    await state.set_state(ServiceOrderFSM.media)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_skip"), callback_data="svcmedia:skip")],
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="flow:cancel")],
        ]
    )
    await message.answer(tr(lang, "upload_optional_media"), reply_markup=kb)


async def send_service_order_review(target_msg: Message, user_id: int, state: FSMContext):
    lang = await get_user_lang(user_id)
    data = await state.get_data()
    wallet = await get_wallet(user_id)
    balance = float(wallet.get("balance") or 0)
    price = float(data["price"])

    await state.set_state(ServiceOrderFSM.confirm)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=tr(lang, "pay_with_wallet", price=f"{price:,.2f}"),
                    callback_data="svcconfirm:wallet",
                )
            ],
            [
                InlineKeyboardButton(
                    text=tr(lang, "pay_manual"),
                    callback_data="svcconfirm:manual",
                )
            ],
            [
                InlineKeyboardButton(
                    text=tr(lang, "btn_cancel"),
                    callback_data="flow:cancel",
                )
            ],
        ]
    )

    await target_msg.answer(
        tr(
            lang,
            "order_review",
            platform=data["platform"],
            service=data["service_name"],
            target=data["target_url"],
            details=data["details"],
            price=f"{price:,.2f}",
            balance=f"{balance:,.2f}",
        ),
        reply_markup=kb,
    )


@dp.callback_query(ServiceOrderFSM.media, F.data == "svcmedia:skip")
async def cb_service_skip_media(callback: CallbackQuery, state: FSMContext):
    await state.update_data(media_file_id=None, media_type=None)
    await send_service_order_review(callback.message, callback.from_user.id, state)
    await callback.answer()


@dp.message(ServiceOrderFSM.media, F.text | F.photo | F.video | F.document)
async def fsm_service_media(message: Message, state: FSMContext):
    media_file_id = None
    media_type = "text"

    if message.photo:
        media_file_id = message.photo[-1].file_id
        media_type = "photo"
    elif message.video:
        media_file_id = message.video.file_id
        media_type = "video"
    elif message.document:
        media_file_id = message.document.file_id
        media_type = "document"
    elif message.text:
        data = await state.get_data()
        combined = f"{data.get('details', '')}\nAd Copy: {message.text.strip()}"
        await state.update_data(details=combined)

    await state.update_data(media_file_id=media_file_id, media_type=media_type)
    await send_service_order_review(message, message.from_user.id, state)


@dp.callback_query(ServiceOrderFSM.confirm, F.data.startswith("svcconfirm:"))
async def cb_service_confirm(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    lang = await get_user_lang(user_id)
    pay_mode = callback.data.split(":", 1)[1]
    data = await state.get_data()

    if not data.get("service_name"):
        await callback.answer("Session expired.", show_alert=True)
        await state.clear()
        return

    price = float(data["price"])
    order_code = f"ORD-{uuid.uuid4().hex[:8].upper()}"

    if pay_mode == "wallet":
        wallet = await get_wallet(user_id)
        balance = float(wallet.get("balance") or 0)
        if balance < price:
            await callback.message.answer(
                tr(lang, "insufficient_wallet", balance=f"{balance:,.2f}"),
                reply_markup=build_payment_methods_inline(purpose="deposit"),
            )
            await callback.answer()
            return

        try:
            await adjust_wallet_atomic(
                user_id=user_id,
                delta=-price,
                tx_type="order_payment",
                description=f"Order {order_code}: {data['service_name']}",
                reference_id=order_code,
            )
        except Exception as exc:
            logger.exception("Wallet debit failed")
            await callback.message.answer(f"⚠️ Wallet payment error: {str(exc)[:150]}")
            await callback.answer()
            return

        order_row = await create_order({
            "order_code": order_code,
            "user_id": user_id,
            "service_id": data.get("service_id"),
            "platform": data["platform"],
            "service_name": data["service_name"],
            "target_url": data["target_url"],
            "details": data["details"],
            "media_file_id": data.get("media_file_id"),
            "media_type": data.get("media_type"),
            "amount": price,
            "payment_method": "Wallet",
            "status": "Paid",
        })

        # Check qualifying referral reward if paid via wallet
        await check_and_trigger_referral_after_spend(user_id, price)

        await state.clear()
        await callback.message.answer(
            tr(
                lang,
                "order_created_wallet",
                order_code=order_row["order_code"],
                service=order_row["service_name"],
                price=f"{price:,.2f}",
            ),
            reply_markup=build_main_reply_keyboard(lang),
        )

        uname = f"@{callback.from_user.username}" if callback.from_user.username else "None"
        await notify_admin(
            "🛒 <b>NEW PAID SERVICE ORDER (WALLET)</b>\n"
            f"🆔 Order ID: <code>{order_code}</code>\n"
            f"👤 Customer: {callback.from_user.full_name} ({uname} | <code>{user_id}</code>)\n"
            f"🌐 Platform: {data['platform']}\n"
            f"🛠 Service: {data['service_name']}\n"
            f"🔗 Target: {data['target_url']}\n"
            f"📝 Details: {data['details']}\n"
            f"💰 Paid: {price:,.2f} ETB",
            reply_markup=InlineKeyboardMarkup(
                inline_keyboard=[
                    [
                        InlineKeyboardButton(
                            text="⚙️ Manage Order",
                            callback_data=f"admord:view:{order_code}",
                        )
                    ]
                ]
            ),
        )
        await callback.answer()
        return

    # Manual payment path
    order_row = await create_order({
        "order_code": order_code,
        "user_id": user_id,
        "service_id": data.get("service_id"),
        "platform": data["platform"],
        "service_name": data["service_name"],
        "target_url": data["target_url"],
        "details": data["details"],
        "media_file_id": data.get("media_file_id"),
        "media_type": data.get("media_type"),
        "amount": price,
        "payment_method": "Manual",
        "status": "Pending Payment",
    })

    await state.clear()
    await callback.message.answer(
        tr(
            lang,
            "order_created_unpaid",
            order_code=order_row["order_code"],
            service=order_row["service_name"],
            price=f"{price:,.2f}",
        ),
        reply_markup=build_payment_methods_inline(purpose="order", order_code=order_code),
    )

    uname = f"@{callback.from_user.username}" if callback.from_user.username else "None"
    await notify_admin(
        "🆕 <b>NEW SERVICE ORDER (PENDING PAYMENT)</b>\n"
        f"🆔 Order ID: <code>{order_code}</code>\n"
        f"👤 Customer: {callback.from_user.full_name} ({uname} | <code>{user_id}</code>)\n"
        f"🌐 Platform: {data['platform']}\n"
        f"🛠 Service: {data['service_name']}\n"
        f"🔗 Target: {data['target_url']}\n"
        f"💰 Amount: {price:,.2f} ETB"
    )
    await callback.answer()


async def check_and_trigger_referral_after_spend(user_id: int, amount: float) -> None:
    try:
        min_q = float(await get_setting("referral_min_qualify", "500"))
        reward = float(await get_setting("referral_reward", "100"))
        if amount < min_q or reward <= 0:
            return

        def _check_ref():
            res = (
                supabase.table("referrals")
                .select("*")
                .eq("referred_id", user_id)
                .eq("status", "pending")
                .limit(1)
                .execute()
            )
            return res.data[0] if res.data else None

        ref = await db_exec(_check_ref)
        if not ref:
            return

        def _mark_rewarded():
            upd = (
                supabase.table("referrals")
                .update({"status": "rewarded", "reward_amount": reward})
                .eq("id", ref["id"])
                .eq("status", "pending")
                .execute()
            )
            return upd.data[0] if upd.data else None

        updated_ref = await db_exec(_mark_rewarded)
        if updated_ref:
            await adjust_wallet_atomic(
                user_id=ref["referrer_id"],
                delta=reward,
                tx_type="referral_bonus",
                description=f"Referral reward for inviting user {user_id}",
                reference_id=f"REF-{user_id}",
            )
            try:
                await bot.send_message(
                    ref["referrer_id"],
                    f"🎁 <b>REFERRAL REWARD CREDITED!</b>\n\n"
                    f"Your invited friend completed a qualifying transaction.\n"
                    f"💰 <b>+{reward:,.2f} ETB</b> has been added to your wallet!",
                )
            except Exception:
                pass
    except Exception:
        logger.exception("Referral check failed")


# ==============================================================================
# 10. PRESERVED NEW ADVERTISEMENT + YOUTUBE FLOW
# ==============================================================================

@dp.message(F.text.in_({"📢 New Advertisement", "📢 Beeksisa Haaraa", "📢 አዲስ ማስታወቂያ"}))
@dp.callback_query(F.data == "new_order")
async def entry_new_advertisement(event: Message | CallbackQuery, state: FSMContext):
    user_id = event.from_user.id
    await upsert_user(user_id, event.from_user.username, event.from_user.first_name)
    lang = await get_user_lang(user_id)
    await state.clear()
    await state.set_state(CustomAdFSM.platform)

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="📘 Facebook", callback_data="platform:Facebook")],
            [InlineKeyboardButton(text="📸 Instagram", callback_data="platform:Instagram")],
            [InlineKeyboardButton(text="🎵 TikTok", callback_data="platform:TikTok")],
            [InlineKeyboardButton(text="▶️ YouTube", callback_data="platform:YouTube")],
            [InlineKeyboardButton(text="📣 Telegram", callback_data="platform:Telegram")],
            [InlineKeyboardButton(text="🔍 Google Ads", callback_data="platform:Google Ads")],
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="flow:cancel")],
        ]
    )

    target = event.message if isinstance(event, CallbackQuery) else event
    await target.answer(tr(lang, "custom_ad_choose"), reply_markup=keyboard)
    if isinstance(event, CallbackQuery):
        await event.answer()


@dp.callback_query(CustomAdFSM.platform, F.data.startswith("platform:"))
async def cb_custom_platform(callback: CallbackQuery, state: FSMContext):
    lang = await get_user_lang(callback.from_user.id)
    platform = callback.data.split(":", 1)[1]
    await state.update_data(platform=platform)

    if platform == "YouTube":
        await state.set_state(CustomAdFSM.youtube_format)
        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [InlineKeyboardButton(text=tr(lang, "yt_shorts"), callback_data="ytformat:shorts")],
                [InlineKeyboardButton(text=tr(lang, "yt_normal"), callback_data="ytformat:normal")],
                [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="flow:cancel")],
            ]
        )
        await callback.message.answer(tr(lang, "yt_choose_type"), reply_markup=keyboard)
    else:
        await state.set_state(CustomAdFSM.content)
        await callback.message.answer(
            tr(lang, "custom_ad_send_content", platform=platform),
            reply_markup=build_cancel_inline(lang),
        )
    await callback.answer()


@dp.callback_query(CustomAdFSM.youtube_format, F.data.startswith("ytformat:"))
async def cb_youtube_format(callback: CallbackQuery, state: FSMContext):
    lang = await get_user_lang(callback.from_user.id)
    video_format = callback.data.split(":", 1)[1]
    await state.update_data(youtube_format=video_format)
    await state.set_state(CustomAdFSM.youtube_duration)

    d_names = DURATION_NAMES[lang]
    prices = YOUTUBE_PRICES[video_format]
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"{d_names['24h']} — {prices['24h']:,} ETB",
                    callback_data="ytduration:24h",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{d_names['3d']} — {prices['3d']:,} ETB",
                    callback_data="ytduration:3d",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{d_names['7d']} — {prices['7d']:,} ETB",
                    callback_data="ytduration:7d",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{d_names['15d']} — {prices['15d']:,} ETB",
                    callback_data="ytduration:15d",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"{d_names['30d']} — {prices['30d']:,} ETB",
                    callback_data="ytduration:30d",
                )
            ],
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="flow:cancel")],
        ]
    )

    await callback.message.answer(tr(lang, "yt_choose_duration"), reply_markup=keyboard)
    await callback.answer()


@dp.callback_query(CustomAdFSM.youtube_duration, F.data.startswith("ytduration:"))
async def cb_youtube_duration(callback: CallbackQuery, state: FSMContext):
    lang = await get_user_lang(callback.from_user.id)
    duration = callback.data.split(":", 1)[1]
    data = await state.get_data()
    video_format = data.get("youtube_format", "shorts")
    price = YOUTUBE_PRICES[video_format][duration]

    await state.update_data(duration=duration, price=price)
    await state.set_state(CustomAdFSM.content)

    format_name = tr(lang, "yt_shorts") if video_format == "shorts" else tr(lang, "yt_normal")
    duration_label = DURATION_NAMES[lang][duration]

    await callback.message.answer(
        tr(
            lang,
            "yt_order_prompt",
            format_name=format_name,
            duration=duration_label,
            price=f"{price:,}",
        ),
        reply_markup=build_cancel_inline(lang),
    )
    await callback.answer()


@dp.message(CustomAdFSM.content, F.text | F.photo | F.video | F.document)
async def fsm_receive_custom_ad(message: Message, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_lang(user_id)
    data = await state.get_data()

    platform = data.get("platform", "General")
    order_code = f"ORD-{uuid.uuid4().hex[:8].upper()}"
    username = message.from_user.username or "No username"

    media_file_id = None
    media_type = "text"
    ad_text = message.text or message.caption or ""

    if message.video:
        media_file_id = message.video.file_id
        media_type = "video"
    elif message.photo:
        media_file_id = message.photo[-1].file_id
        media_type = "photo"
    elif message.document:
        media_file_id = message.document.file_id
        media_type = (
            "video"
            if (message.document.mime_type or "").startswith("video/")
            else "document"
        )

    video_format = data.get("youtube_format")
    duration = data.get("duration")
    price = float(data.get("price") or 0)

    service_label = f"{platform} Custom Advertisement"
    if platform == "YouTube" and video_format and duration:
        f_en = "YouTube Shorts" if video_format == "shorts" else "Normal YouTube Video"
        service_label = f"{f_en} ({DURATION_NAMES['en'].get(duration, duration)})"

    await create_order({
        "order_code": order_code,
        "user_id": user_id,
        "platform": platform,
        "service_name": service_label,
        "target_url": "Custom Ad Submission",
        "details": ad_text or f"Media submission ({media_type})",
        "media_file_id": media_file_id,
        "media_type": media_type,
        "youtube_format": video_format,
        "youtube_duration": duration,
        "amount": price,
        "payment_method": "Manual",
        "status": "Pending Payment" if price > 0 else "Pending Admin Approval",
    })

    details = (
        "📢 <b>NEW ADVERTISEMENT REQUEST</b>\n"
        f"🆔 Order ID: <code>{order_code}</code>\n"
        f"👤 Customer: {message.from_user.full_name}\n"
        f"🔗 Username: @{username}\n"
        f"🆔 User ID: <code>{user_id}</code>\n"
        f"🌐 Platform: {platform}\n"
    )

    if platform == "YouTube" and video_format and duration:
        format_name = "YouTube Shorts" if video_format == "shorts" else "Normal YouTube Video"
        details += (
            f"📺 Video Type: {format_name}\n"
            f"📅 Duration: {DURATION_NAMES['en'].get(duration, duration)}\n"
            f"💰 Price: {price:,.0f} ETB\n"
            f"🎬 Channel: {YOUTUBE_CHANNEL_LABEL}\n"
        )

    try:
        if ADMIN_ID != 0:
            admin_buttons = []
            if platform == "YouTube" and media_type == "video" and media_file_id:
                admin_buttons.append([
                    InlineKeyboardButton(
                        text="▶️ Upload to YouTube",
                        callback_data=f"ytupload:{order_code}",
                    )
                ])
            admin_buttons.append([
                InlineKeyboardButton(
                    text="⚙️ Manage Order",
                    callback_data=f"admord:view:{order_code}",
                )
            ])

            await bot.send_message(
                ADMIN_ID,
                details + "\n⚠️ Verify payment before uploading/publishing.",
                reply_markup=InlineKeyboardMarkup(inline_keyboard=admin_buttons),
            )
            await bot.forward_message(
                chat_id=ADMIN_ID,
                from_chat_id=message.chat.id,
                message_id=message.message_id,
            )

        await state.clear()
        reply_kb = (
            build_payment_methods_inline(purpose="order", order_code=order_code)
            if price > 0
            else build_main_reply_keyboard(lang)
        )
        await message.answer(
            tr(lang, "custom_ad_received", order_code=order_code),
            reply_markup=reply_kb,
        )
    except Exception:
        logger.exception("Advertisement forwarding failed")
        await message.answer(tr(lang, "error_generic"))


@dp.callback_query(F.data.startswith("ytupload:"))
async def cb_admin_youtube_upload(callback: CallbackQuery):
    if callback.from_user.id != ADMIN_ID:
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    order_code = callback.data.split(":", 1)[1]
    order = await get_order_by_code(order_code)

    if not order or not order.get("media_file_id"):
        await callback.answer("Order or video file not found in database.", show_alert=True)
        return

    if order.get("youtube_video_id"):
        existing_url = f"https://www.youtube.com/watch?v={order['youtube_video_id']}"
        await callback.answer("Already uploaded!", show_alert=True)
        await callback.message.answer(f"ℹ️ Already uploaded: {existing_url}")
        return

    if not YOUTUBE_REFRESH_TOKEN:
        await callback.answer("YouTube is not connected yet. Run /youtube_connect first.", show_alert=True)
        return

    await callback.answer("Uploading video to YouTube. Please wait...")

    temp_path = None
    try:
        telegram_file = await bot.get_file(order["media_file_id"])
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as temp_file:
            temp_path = temp_file.name

        await bot.download_file(telegram_file.file_path, destination=temp_path)

        raw_title = (order.get("details") or "").strip()
        if not raw_title or raw_title.startswith("Media submission"):
            raw_title = f"JokeShift - {order_code}"

        yt_format = order.get("youtube_format") or "shorts"
        if yt_format == "shorts" and "#Shorts" not in raw_title:
            raw_title = f"{raw_title} #Shorts"

        dur_key = order.get("youtube_duration") or "24h"
        description = (
            "Promoted through Kalid Global Ads.\n"
            f"YouTube channel: {YOUTUBE_CHANNEL_LABEL}\n"
            f"Advertising duration: {DURATION_NAMES['en'].get(dur_key, dur_key)}"
        )

        video_id = await asyncio.to_thread(
            upload_video_sync,
            temp_path,
            raw_title,
            description,
        )

        video_url = f"https://www.youtube.com/watch?v={video_id}"
        await update_order(
            order_code,
            {"youtube_video_id": video_id, "status": "Completed"},
        )

        await bot.send_message(
            ADMIN_ID,
            "✅ <b>VIDEO UPLOADED SUCCESSFULLY!</b>\n\n"
            f"🆔 Order ID: <code>{order_code}</code>\n"
            f"🔗 YouTube Link: {video_url}",
        )

        await bot.send_message(
            order["user_id"],
            "✅ <b>Your video has been uploaded to YouTube!</b>\n\n"
            f"🆔 Order ID: <code>{order_code}</code>\n"
            f"🔗 {video_url}",
        )

    except Exception as error:
        logger.exception("YouTube upload failed")
        await bot.send_message(
            ADMIN_ID,
            f"❌ <b>YouTube upload failed</b> for <code>{order_code}</code>.\n\n"
            f"Error: <code>{str(error)[:900]}</code>",
        )
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


# ==============================================================================
# 11. WALLET, ADD FUNDS & PAYMENT METHODS
# ==============================================================================

@dp.message(F.text.in_({"💰 My Wallet", "💰 Waletii Koo", "💰 ዋሌቴ"}))
async def menu_my_wallet(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    await upsert_user(user_id, message.from_user.username, message.from_user.first_name)
    lang = await get_user_lang(user_id)

    wallet = await get_wallet(user_id)
    txs = await get_user_transactions(user_id, limit=6)

    if txs:
        lines = []
        for t in txs:
            amt = float(t["amount"])
            sign = "+" if amt >= 0 else ""
            lines.append(f"• <code>{sign}{amt:,.2f} ETB</code> — {t.get('description') or t.get('type')}")
        tx_text = "\n".join(lines)
    else:
        tx_text = tr(lang, "no_transactions")

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_add_funds"), callback_data="wallet:add_funds")]
        ]
    )

    await message.answer(
        tr(
            lang,
            "wallet_overview",
            balance=f"{float(wallet.get('balance') or 0):,.2f}",
            deposited=f"{float(wallet.get('total_deposited') or 0):,.2f}",
            spent=f"{float(wallet.get('total_spent') or 0):,.2f}",
            tx_list=tx_text,
        ),
        reply_markup=kb,
    )


@dp.message(F.text.in_({"➕ Add Funds", "➕ Maallaqa Dabali", "➕ ገንዘብ ይጨምሩ"}))
@dp.callback_query(F.data == "wallet:add_funds")
async def entry_add_funds(event: Message | CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await get_user_lang(event.from_user.id)
    target = event.message if isinstance(event, CallbackQuery) else event
    await target.answer(
        tr(lang, "add_funds_prompt"),
        reply_markup=build_payment_methods_inline(purpose="deposit"),
    )
    if isinstance(event, CallbackQuery):
        await event.answer()


@dp.message(F.text.in_({"💳 Payment Methods", "💳 Karaa Kaffaltii", "💳 የክፍያ ዘዴዎች"}))
@dp.callback_query(F.data == "payment")
async def entry_payment_methods(event: Message | CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await get_user_lang(event.from_user.id)
    target = event.message if isinstance(event, CallbackQuery) else event
    await target.answer(
        tr(lang, "payment_methods_title"),
        reply_markup=build_payment_methods_inline(purpose="deposit"),
    )
    if isinstance(event, CallbackQuery):
        await event.answer()


@dp.callback_query(F.data.startswith("paymethod:"))
async def cb_select_payment_method(callback: CallbackQuery, state: FSMContext):
    lang = await get_user_lang(callback.from_user.id)
    parts = callback.data.split(":")
    method = parts[1]
    purpose = parts[2] if len(parts) > 2 else "deposit"
    order_code = parts[3] if len(parts) > 3 and parts[3] else None

    await state.update_data(
        payment_method=method,
        purpose=purpose,
        order_code=order_code,
    )

    if order_code:
        order = await get_order_by_code(order_code)
        if order and float(order.get("amount") or 0) > 0:
            amount = float(order["amount"])
            await state.update_data(amount=amount)
            await state.set_state(PaymentFSM.tx_reference)
            await callback.message.answer(
                tr(
                    lang,
                    "payment_details_box",
                    method=method,
                    account_info=get_payment_account_text(method),
                    amount=f"{amount:,.2f}",
                ),
                reply_markup=build_cancel_inline(lang),
            )
            await callback.answer()
            return

    await state.set_state(PaymentFSM.amount)
    await callback.message.answer(
        f"{get_payment_account_text(method)}\n\n{tr(lang, 'enter_deposit_amount')}",
        reply_markup=build_cancel_inline(lang),
    )
    await callback.answer()


@dp.message(PaymentFSM.amount, F.text)
async def fsm_payment_amount(message: Message, state: FSMContext):
    lang = await get_user_lang(message.from_user.id)
    raw = re.sub(r"[^\d.]", "", message.text.strip())
    try:
        amount = float(raw)
        if amount <= 0:
            raise ValueError
    except ValueError:
        await message.answer(tr(lang, "invalid_amount"))
        return

    data = await state.get_data()
    method = data["payment_method"]
    await state.update_data(amount=amount)
    await state.set_state(PaymentFSM.tx_reference)

    await message.answer(
        tr(
            lang,
            "payment_details_box",
            method=method,
            account_info=get_payment_account_text(method),
            amount=f"{amount:,.2f}",
        ),
        reply_markup=build_cancel_inline(lang),
    )


@dp.message(PaymentFSM.tx_reference, F.text)
async def fsm_payment_tx_ref(message: Message, state: FSMContext):
    lang = await get_user_lang(message.from_user.id)
    tx_ref = message.text.strip()
    if len(tx_ref) < 3:
        await message.answer(tr(lang, "enter_tx_ref"))
        return

    await state.update_data(tx_reference=tx_ref)
    await state.set_state(PaymentFSM.receipt)
    await message.answer(
        tr(lang, "upload_receipt"),
        reply_markup=build_cancel_inline(lang),
    )


@dp.message(PaymentFSM.receipt, F.photo | F.document)
async def fsm_payment_receipt(message: Message, state: FSMContext):
    user_id = message.from_user.id
    lang = await get_user_lang(user_id)
    data = await state.get_data()

    file_id = message.photo[-1].file_id if message.photo else message.document.file_id
    payment_code = f"PAY-{uuid.uuid4().hex[:8].upper()}"
    method = data["payment_method"]
    amount = float(data["amount"])
    tx_ref = data["tx_reference"]
    purpose = data.get("purpose", "deposit")
    order_code = data.get("order_code")

    await create_payment({
        "payment_code": payment_code,
        "user_id": user_id,
        "order_code": order_code,
        "purpose": purpose,
        "method": method,
        "amount": amount,
        "tx_reference": tx_ref,
        "receipt_file_id": file_id,
        "status": "pending",
    })

    if order_code:
        await update_order(order_code, {"status": "Payment Under Review", "payment_method": method})

    await state.clear()
    await message.answer(
        tr(
            lang,
            "payment_submitted",
            payment_code=payment_code,
            method=method,
            amount=f"{amount:,.2f}",
            tx_ref=tx_ref,
        ),
        reply_markup=build_main_reply_keyboard(lang),
    )

    if ADMIN_ID != 0:
        uname = f"@{message.from_user.username}" if message.from_user.username else "No username"
        order_line = f"📦 Order ID: <code>{order_code}</code>\n" if order_code else "💰 Purpose: Wallet Top-Up\n"
        admin_kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Approve Payment",
                        callback_data=f"admpay:approve:{payment_code}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Reject Payment",
                        callback_data=f"admpay:reject:{payment_code}",
                    ),
                ]
            ]
        )
        await bot.send_message(
            ADMIN_ID,
            "💳 <b>NEW PAYMENT RECEIPT SUBMITTED</b>\n"
            f"🧾 Payment ID: <code>{payment_code}</code>\n"
            f"{order_line}"
            f"👤 Customer: {message.from_user.full_name} ({uname} | <code>{user_id}</code>)\n"
            f"🏦 Method: {method}\n"
            f"💰 Amount: <b>{amount:,.2f} ETB</b>\n"
            f"🔖 Reference: <code>{tx_ref}</code>\n\n"
            "⚠️ Verify transaction in your bank/wallet before approving.",
            reply_markup=admin_kb,
        )
        await bot.forward_message(
            chat_id=ADMIN_ID,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )


# ==============================================================================
# 12. MY ORDERS, ORDER HISTORY, REFERRALS, MY ACCOUNT & SUPPORT
# ==============================================================================

@dp.message(F.text.in_({
    "📦 My Orders", "📦 Ajajawwan Koo", "📦 ትዕዛዞቼ",
    "📊 Order History", "📊 Seenaa Ajajaa", "📊 የትዕዛዝ ታሪክ",
}))
async def menu_my_orders(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    lang = await get_user_lang(user_id)
    orders = await get_user_orders(user_id, limit=15)

    if not orders:
        await message.answer(tr(lang, "no_orders"), reply_markup=build_main_reply_keyboard(lang))
        return

    lines = [tr(lang, "orders_header")]
    for o in orders:
        amt = float(o.get("amount") or 0)
        price_str = f"{amt:,.0f} ETB" if amt > 0 else "Quote Pending"
        yt_line = ""
        if o.get("youtube_video_id"):
            yt_line = f"\n   🔗 https://www.youtube.com/watch?v={o['youtube_video_id']}"
        lines.append(
            f"🆔 <code>{o['order_code']}</code> — <b>{o['platform']}</b>\n"
            f"   🛠 {o['service_name']}\n"
            f"   💰 {price_str} | 📊 <b>{o['status']}</b>{yt_line}\n"
        )

    await message.answer("\n".join(lines), reply_markup=build_main_reply_keyboard(lang))


@dp.message(F.text.in_({"🎁 Referral Program", "🎁 Sagantaa Affeerraa", "🎁 የሪፈራል ፕሮግራም"}))
async def menu_referral(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    lang = await get_user_lang(user_id)

    bot_uname = await get_bot_username()
    ref_link = f"https://t.me/{bot_uname}?start=ref_{user_id}"
    stats = await get_referral_stats(user_id)
    reward = float(await get_setting("referral_reward", "100"))
    min_qualify = float(await get_setting("referral_min_qualify", "500"))

    await message.answer(
        tr(
            lang,
            "referral_page",
            reward=f"{reward:,.0f}",
            min_qualify=f"{min_qualify:,.0f}",
            ref_link=ref_link,
            total_invited=stats["total"],
            qualified_count=stats["qualified"],
            total_earned=f"{stats['earned']:,.2f}",
        ),
        reply_markup=build_main_reply_keyboard(lang),
    )


@dp.message(F.text.in_({"👤 My Account", "👤 Herrega Koo", "👤 መለያዬ"}))
async def menu_my_account(message: Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id
    user_row, _ = await upsert_user(user_id, message.from_user.username, message.from_user.first_name)
    lang = user_row.get("language") or "en"
    wallet = await get_wallet(user_id)
    orders = await get_user_orders(user_id, limit=200)
    ref_stats = await get_referral_stats(user_id)

    total_orders = len(orders)
    completed_orders = sum(1 for o in orders if o.get("status") == "Completed")
    pending_orders = sum(
        1 for o in orders
        if o.get("status") in {"Pending Payment", "Payment Under Review", "Paid", "Pending Admin Approval", "Processing"}
    )

    joined_raw = str(user_row.get("created_at") or "")[:10]
    uname = f"@{user_row['username']}" if user_row.get("username") else "—"

    await message.answer(
        tr(
            lang,
            "account_page",
            user_id=user_id,
            first_name=user_row.get("first_name") or message.from_user.first_name,
            username=uname,
            lang_name=tr(lang, "lang_name"),
            balance=f"{float(wallet.get('balance') or 0):,.2f}",
            total_orders=total_orders,
            completed_orders=completed_orders,
            pending_orders=pending_orders,
            referrals=ref_stats["total"],
            joined=joined_raw,
        ),
        reply_markup=build_main_reply_keyboard(lang),
    )


@dp.message(F.text.in_({"🎧 Customer Support", "🎧 Deeggarsa Maamilaa", "🎧 የደንበኞች ድጋፍ"}))
@dp.callback_query(F.data == "contact")
async def entry_support(event: Message | CallbackQuery, state: FSMContext):
    await state.clear()
    lang = await get_user_lang(event.from_user.id)
    await state.set_state(SupportFSM.message)
    target = event.message if isinstance(event, CallbackQuery) else event
    await target.answer(tr(lang, "support_prompt"), reply_markup=build_cancel_inline(lang))
    if isinstance(event, CallbackQuery):
        await event.answer()


@dp.message(SupportFSM.message)
async def fsm_receive_support(message: Message, state: FSMContext):
    lang = await get_user_lang(message.from_user.id)
    if ADMIN_ID != 0:
        uname = f"@{message.from_user.username}" if message.from_user.username else "None"
        await bot.send_message(
            ADMIN_ID,
            "📩 <b>NEW CUSTOMER SUPPORT MESSAGE</b>\n"
            f"👤 Name: {message.from_user.full_name}\n"
            f"🔗 Username: {uname}\n"
            f"🆔 User ID: <code>{message.from_user.id}</code>",
        )
        await bot.forward_message(
            chat_id=ADMIN_ID,
            from_chat_id=message.chat.id,
            message_id=message.message_id,
        )

    await state.clear()
    await message.answer(tr(lang, "support_sent"), reply_markup=build_main_reply_keyboard(lang))


# ==============================================================================
# 13. ADMIN PANEL & OPERATIONS (STRICTLY ADMIN_ID PROTECTED)
# ==============================================================================

def is_admin(user_id: int) -> bool:
    return ADMIN_ID != 0 and user_id == ADMIN_ID


@dp.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        await message.answer("⛔ Access denied.")
        return

    await state.clear()
    yt_status = "✅ Connected" if YOUTUBE_REFRESH_TOKEN else "❌ Not connected (/youtube_connect)"
    await message.answer(
        "👨‍💼 <b>KALID GLOBAL ADS — ADMIN PANEL</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"▶️ <b>YouTube OAuth:</b> {yt_status}\n"
        "Select an administrative action below:",
        reply_markup=build_admin_panel_inline(),
    )


@dp.callback_query(F.data == "adm:home")
async def cb_admin_home(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return
    await state.clear()
    await callback.message.answer(
        "👨‍💼 <b>ADMIN CONTROL PANEL</b>",
        reply_markup=build_admin_panel_inline(),
    )
    await callback.answer()


@dp.callback_query(F.data.in_({"adm:dashboard", "adm:stats"}))
async def cb_admin_stats(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    def _fetch():
        users_cnt = supabase.table("users").select("user_id", count="exact").execute().count or 0
        orders_res = supabase.table("orders").select("status, amount").execute().data or []
        payments_res = supabase.table("payments").select("status, amount").execute().data or []
        return users_cnt, orders_res, payments_res

    users_cnt, orders_data, payments_data = await db_exec(_fetch)
    total_orders = len(orders_data)
    completed_orders = sum(1 for o in orders_data if o.get("status") == "Completed")
    active_orders = sum(1 for o in orders_data if o.get("status") in {"Paid", "Pending Admin Approval", "Processing"})
    pending_payments = sum(1 for p in payments_data if p.get("status") == "pending")
    approved_revenue = sum(float(p.get("amount") or 0) for p in payments_data if p.get("status") == "approved")
    yt_status = "✅ Connected" if YOUTUBE_REFRESH_TOKEN else "❌ Not connected"

    await callback.message.answer(
        "📊 <b>PLATFORM STATISTICS & DASHBOARD</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"👥 <b>Total Users:</b> {users_cnt}\n"
        f"📦 <b>Total Orders:</b> {total_orders}\n"
        f"⚙️ <b>Active / Paid Orders:</b> {active_orders}\n"
        f"✅ <b>Completed Orders:</b> {completed_orders}\n"
        f"💳 <b>Pending Payment Proofs:</b> {pending_payments}\n"
        f"💰 <b>Approved Payment Volume:</b> {approved_revenue:,.2f} ETB\n"
        f"▶️ <b>YouTube Integration:</b> {yt_status}",
        reply_markup=build_admin_panel_inline(),
    )
    await callback.answer()


# --- Admin: Manage Orders ---

@dp.callback_query(F.data == "adm:orders")
async def cb_admin_orders(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    def _q():
        return (
            supabase.table("orders")
            .select("*")
            .order("created_at", desc=True)
            .limit(10)
            .execute()
            .data or []
        )

    orders = await db_exec(_q)
    rows = [
        [InlineKeyboardButton(text="🔍 Search Order by ID", callback_data="admord:search")]
    ]
    for o in orders:
        rows.append([
            InlineKeyboardButton(
                text=f"{o['order_code']} | {o['platform']} | {o['status']}",
                callback_data=f"admord:view:{o['order_code']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⬅️ Admin Menu", callback_data="adm:home")])

    await callback.message.answer(
        "📦 <b>RECENT ORDERS (Click to Manage)</b>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await callback.answer()


@dp.callback_query(F.data == "admord:search")
async def cb_admin_order_search(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return
    await state.set_state(AdminFSM.search_order)
    await callback.message.answer("🔍 Enter the <b>Order ID</b> (e.g. <code>ORD-A1B2C3D4</code>):")
    await callback.answer()


@dp.message(AdminFSM.search_order, F.text)
async def fsm_admin_search_order(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    order_code = message.text.strip().upper()
    await state.clear()
    await send_admin_order_detail(message, order_code)


async def send_admin_order_detail(target: Message, order_code: str):
    order = await get_order_by_code(order_code)
    if not order:
        await target.answer(f"❌ Order <code>{order_code}</code> not found.")
        return

    status_buttons = []
    row: List[InlineKeyboardButton] = []
    for st in ORDER_STATUSES:
        row.append(
            InlineKeyboardButton(
                text=st,
                callback_data=f"admord:setst:{order_code}:{st}",
            )
        )
        if len(row) == 2:
            status_buttons.append(row)
            row = []
    if row:
        status_buttons.append(row)

    if order.get("platform") == "YouTube" and order.get("media_file_id"):
        status_buttons.append([
            InlineKeyboardButton(
                text="▶️ Upload to YouTube",
                callback_data=f"ytupload:{order_code}",
            )
        ])
    status_buttons.append([InlineKeyboardButton(text="⬅️ Back to Orders", callback_data="adm:orders")])

    await target.answer(
        "📦 <b>ORDER DETAILS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Order ID:</b> <code>{order['order_code']}</code>\n"
        f"👤 <b>User ID:</b> <code>{order['user_id']}</code>\n"
        f"🌐 <b>Platform:</b> {order['platform']}\n"
        f"🛠 <b>Service:</b> {order['service_name']}\n"
        f"🔗 <b>Target:</b> {order.get('target_url')}\n"
        f"📝 <b>Details:</b> {order.get('details')}\n"
        f"💰 <b>Amount:</b> {float(order.get('amount') or 0):,.2f} ETB\n"
        f"💳 <b>Payment:</b> {order.get('payment_method')}\n"
        f"📊 <b>Current Status:</b> <b>{order['status']}</b>\n\n"
        "Select a new status below:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=status_buttons),
    )


@dp.callback_query(F.data.startswith("admord:view:"))
async def cb_admin_order_view(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return
    order_code = callback.data.split(":", 2)[2]
    await send_admin_order_detail(callback.message, order_code)
    await callback.answer()


@dp.callback_query(F.data.startswith("admord:setst:"))
async def cb_admin_order_set_status(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    parts = callback.data.split(":", 3)
    order_code = parts[2]
    new_status = parts[3]

    order = await get_order_by_code(order_code)
    if not order:
        await callback.answer("Order not found.", show_alert=True)
        return

    old_status = order.get("status")
    await update_order(order_code, {"status": new_status})

    # If refunded and not previously refunded, credit customer's wallet safely
    amt = float(order.get("amount") or 0)
    if new_status == "Refunded" and old_status != "Refunded" and amt > 0:
        try:
            await adjust_wallet_atomic(
                user_id=order["user_id"],
                delta=amt,
                tx_type="refund",
                description=f"Refund for Order {order_code}",
                reference_id=f"REFUND-{order_code}",
            )
        except Exception:
            logger.exception("Refund wallet credit failed")

    cust_lang = await get_user_lang(order["user_id"])
    try:
        await bot.send_message(
            order["user_id"],
            tr(
                cust_lang,
                "status_updated_notice",
                order_code=order_code,
                service=order["service_name"],
                status=new_status,
            ),
        )
    except Exception:
        pass

    await callback.answer(f"Status updated to {new_status}")
    await send_admin_order_detail(callback.message, order_code)


# --- Admin: Manage Payments ---

@dp.callback_query(F.data == "adm:payments")
async def cb_admin_payments(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    def _q():
        return (
            supabase.table("payments")
            .select("*")
            .eq("status", "pending")
            .order("created_at", desc=False)
            .limit(10)
            .execute()
            .data or []
        )

    pending = await db_exec(_q)
    if not pending:
        await callback.message.answer(
            "✅ No pending payment receipts to review.",
            reply_markup=build_admin_panel_inline(),
        )
        await callback.answer()
        return

    for p in pending:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✅ Approve",
                        callback_data=f"admpay:approve:{p['payment_code']}",
                    ),
                    InlineKeyboardButton(
                        text="❌ Reject",
                        callback_data=f"admpay:reject:{p['payment_code']}",
                    ),
                ]
            ]
        )
        caption = (
            f"🧾 <b>Payment ID:</b> <code>{p['payment_code']}</code>\n"
            f"👤 <b>User ID:</b> <code>{p['user_id']}</code>\n"
            f"🎯 <b>Purpose:</b> {p['purpose']} ({p.get('order_code') or 'Wallet'})\n"
            f"🏦 <b>Method:</b> {p['method']}\n"
            f"💰 <b>Amount:</b> {float(p['amount']):,.2f} ETB\n"
            f"🔖 <b>Ref:</b> <code>{p['tx_reference']}</code>"
        )
        try:
            await bot.send_photo(ADMIN_ID, photo=p["receipt_file_id"], caption=caption, reply_markup=kb)
        except Exception:
            await callback.message.answer(caption, reply_markup=kb)

    await callback.answer()


@dp.callback_query(F.data.startswith("admpay:"))
async def cb_admin_payment_decision(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    _, action, payment_code = callback.data.split(":", 2)
    payment = await get_payment_by_code(payment_code)

    if not payment:
        await callback.answer("Payment not found.", show_alert=True)
        return

    if payment.get("status") != "pending":
        await callback.answer(
            f"⚠️ Already processed ({payment.get('status')}). Duplicate approval prevented.",
            show_alert=True,
        )
        return

    if action == "approve":
        try:
            result = await approve_payment_rpc(payment_code, callback.from_user.id)
        except Exception as exc:
            logger.exception("Payment approval RPC failed")
            await callback.answer(f"Approval error: {str(exc)[:100]}", show_alert=True)
            return

        if not result or not result.get("ok"):
            await callback.answer("Payment already processed or invalid.", show_alert=True)
            return

        cust_lang = await get_user_lang(payment["user_id"])
        try:
            await bot.send_message(
                payment["user_id"],
                tr(
                    cust_lang,
                    "payment_approved_notice",
                    payment_code=payment_code,
                    amount=f"{float(payment['amount']):,.2f}",
                ),
            )
            if result.get("referral_rewarded") and result.get("referrer_id"):
                ref_amt = float(result.get("referral_amount") or 0)
                await bot.send_message(
                    int(result["referrer_id"]),
                    f"🎁 <b>REFERRAL REWARD CREDITED!</b>\n\n"
                    f"Your referred user completed a qualifying payment.\n"
                    f"💰 <b>+{ref_amt:,.2f} ETB</b> added to your wallet!",
                )
        except Exception:
            pass

        await callback.message.answer(f"✅ Payment <code>{payment_code}</code> APPROVED.")
        await callback.answer("Approved!")
        return

    if action == "reject":
        rejected = await reject_payment_db(payment_code, callback.from_user.id)
        if not rejected:
            await callback.answer("Already processed.", show_alert=True)
            return

        if payment.get("order_code"):
            await update_order(payment["order_code"], {"status": "Pending Payment"})

        cust_lang = await get_user_lang(payment["user_id"])
        try:
            await bot.send_message(
                payment["user_id"],
                tr(cust_lang, "payment_rejected_notice", payment_code=payment_code),
            )
        except Exception:
            pass

        await callback.message.answer(f"❌ Payment <code>{payment_code}</code> REJECTED.")
        await callback.answer("Rejected.")


# --- Admin: Manage Wallets ---

@dp.callback_query(F.data == "adm:wallets")
async def cb_admin_wallets(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return
    await state.set_state(AdminFSM.wallet_user_id)
    await callback.message.answer("💰 Enter the customer's <b>Telegram User ID</b>:")
    await callback.answer()


@dp.message(AdminFSM.wallet_user_id, F.text)
async def fsm_admin_wallet_uid(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not message.text.strip().isdigit():
        await message.answer("⚠️ Enter a valid numeric Telegram User ID.")
        return
    target_uid = int(message.text.strip())
    user = await get_user(target_uid)
    if not user:
        await message.answer("❌ User ID not found in database.")
        return

    wallet = await get_wallet(target_uid)
    await state.update_data(target_uid=target_uid)
    await state.set_state(AdminFSM.wallet_amount)
    await message.answer(
        f"👤 User: {user.get('first_name')} (<code>{target_uid}</code>)\n"
        f"💰 Current Balance: <b>{float(wallet.get('balance') or 0):,.2f} ETB</b>\n\n"
        "Enter amount to add (e.g. <code>500</code>) or deduct (e.g. <code>-200</code>):"
    )


@dp.message(AdminFSM.wallet_amount, F.text)
async def fsm_admin_wallet_amount(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        delta = float(message.text.strip())
        if delta == 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Enter a non-zero number (e.g. <code>500</code> or <code>-150</code>).")
        return

    await state.update_data(delta=delta)
    await state.set_state(AdminFSM.wallet_reason)
    await message.answer("📝 Enter the <b>reason</b> for this wallet adjustment:")


@dp.message(AdminFSM.wallet_reason, F.text)
async def fsm_admin_wallet_reason(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    data = await state.get_data()
    target_uid = data["target_uid"]
    delta = float(data["delta"])
    reason = message.text.strip()
    await state.clear()

    try:
        res = await adjust_wallet_atomic(
            user_id=target_uid,
            delta=delta,
            tx_type="admin_adjustment",
            description=f"Admin adjustment: {reason}",
            reference_id=f"ADM-{uuid.uuid4().hex[:6].upper()}",
        )
        new_bal = float(res.get("new_balance") or 0)
        await message.answer(
            f"✅ Wallet updated for <code>{target_uid}</code>.\n"
            f"Change: <code>{delta:+,.2f} ETB</code>\n"
            f"New Balance: <b>{new_bal:,.2f} ETB</b>",
            reply_markup=build_admin_panel_inline(),
        )
        try:
            await bot.send_message(
                target_uid,
                f"💰 <b>WALLET BALANCE UPDATED</b>\n\n"
                f"Adjustment: <code>{delta:+,.2f} ETB</code>\n"
                f"Reason: {reason}\n"
                f"New Balance: <b>{new_bal:,.2f} ETB</b>",
            )
        except Exception:
            pass
    except Exception as exc:
        await message.answer(f"❌ Wallet update failed: {str(exc)[:200]}")


# --- Admin: Manage Users ---

@dp.callback_query(F.data == "adm:users")
async def cb_admin_users(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    def _q():
        return (
            supabase.table("users")
            .select("*")
            .order("created_at", desc=True)
            .limit(15)
            .execute()
            .data or []
        )

    users = await db_exec(_q)
    lines = ["👥 <b>RECENT USERS</b>\n━━━━━━━━━━━━━━━━━━"]
    for u in users:
        uname = f"@{u['username']}" if u.get("username") else "—"
        lines.append(f"• <code>{u['user_id']}</code> | {u.get('first_name')} ({uname}) [{u.get('language')}]")

    await state.set_state(AdminFSM.search_user)
    lines.append("\n🔍 Send a <b>User ID</b> to inspect full customer details:")
    await callback.message.answer("\n".join(lines))
    await callback.answer()


@dp.message(AdminFSM.search_user, F.text)
async def fsm_admin_search_user(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    if not message.text.strip().isdigit():
        await message.answer("⚠️ Enter a numeric Telegram User ID.")
        return

    uid = int(message.text.strip())
    await state.clear()
    user = await get_user(uid)
    if not user:
        await message.answer("❌ User not found.")
        return

    wallet = await get_wallet(uid)
    orders = await get_user_orders(uid, limit=100)
    refs = await get_referral_stats(uid)

    await message.answer(
        "👤 <b>CUSTOMER PROFILE</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"🆔 User ID: <code>{uid}</code>\n"
        f"👤 Name: {user.get('first_name')}\n"
        f"🔗 Username: @{user.get('username') or 'None'}\n"
        f"🌐 Language: {user.get('language')}\n"
        f"💰 Wallet Balance: <b>{float(wallet.get('balance') or 0):,.2f} ETB</b>\n"
        f"📦 Total Orders: {len(orders)}\n"
        f"🎁 Referrals: {refs['total']} (Earned: {refs['earned']:,.2f} ETB)",
        reply_markup=build_admin_panel_inline(),
    )


# --- Admin: Manage Services (Add / Edit Price / Enable-Disable) ---

@dp.callback_query(F.data == "adm:services")
async def cb_admin_services(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    services = await get_all_services()
    if not services:
        await callback.message.answer("No services found. Tap ➕ Add Service.")
        await callback.answer()
        return

    for svc in services:
        status_badge = "🟢 Active" if svc.get("is_active") else "🔴 Disabled"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✏️ Edit Price",
                        callback_data=f"admsvc:price:{svc['id']}",
                    ),
                    InlineKeyboardButton(
                        text="🔴 Disable" if svc.get("is_active") else "🟢 Enable",
                        callback_data=f"admsvc:toggle:{svc['id']}",
                    ),
                ]
            ]
        )
        await callback.message.answer(
            f"<b>#{svc['id']} — {svc['platform']}</b> | {status_badge}\n"
            f"📌 {svc['name_en']}\n"
            f"💰 Price: <b>{float(svc['price']):,.2f} ETB</b>",
            reply_markup=kb,
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("admsvc:toggle:"))
async def cb_admin_toggle_service(callback: CallbackQuery):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    svc_id = int(callback.data.split(":", 2)[2])
    svc = await get_service_by_id(svc_id)
    if not svc:
        await callback.answer("Service not found.", show_alert=True)
        return

    new_state = not bool(svc.get("is_active"))

    def _upd():
        supabase.table("services").update({"is_active": new_state}).eq("id", svc_id).execute()

    await db_exec(_upd)
    await callback.answer(f"Service #{svc_id} {'enabled' if new_state else 'disabled'}.")
    await callback.message.answer(
        f"✅ Service <b>#{svc_id} ({svc['name_en']})</b> is now {'🟢 Enabled' if new_state else '🔴 Disabled'}."
    )


@dp.callback_query(F.data.startswith("admsvc:price:"))
async def cb_admin_edit_service_price(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    svc_id = int(callback.data.split(":", 2)[2])
    await state.update_data(edit_svc_id=svc_id)
    await state.set_state(AdminFSM.edit_svc_price)
    await callback.message.answer(f"✏️ Enter the new price (in ETB) for Service #{svc_id}:")
    await callback.answer()


@dp.message(AdminFSM.edit_svc_price, F.text)
async def fsm_admin_edit_svc_price(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        new_price = float(message.text.strip())
        if new_price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Enter a valid positive price.")
        return

    data = await state.get_data()
    svc_id = data["edit_svc_id"]
    await state.clear()

    def _upd():
        supabase.table("services").update({"price": new_price}).eq("id", svc_id).execute()

    await db_exec(_upd)
    await message.answer(
        f"✅ Service #{svc_id} price updated to <b>{new_price:,.2f} ETB</b>.",
        reply_markup=build_admin_panel_inline(),
    )


@dp.callback_query(F.data == "adm:add_service")
async def cb_admin_add_service(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    await state.set_state(AdminFSM.add_svc_platform)
    rows = [
        [InlineKeyboardButton(text=label, callback_data=f"newsvcplat:{plat}")]
        for plat, label in PLATFORMS
    ]
    await callback.message.answer(
        "➕ <b>ADD NEW SERVICE</b>\nSelect platform:",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )
    await callback.answer()


@dp.callback_query(AdminFSM.add_svc_platform, F.data.startswith("newsvcplat:"))
async def cb_new_svc_platform(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        return
    plat = callback.data.split(":", 1)[1]
    await state.update_data(platform=plat)
    await state.set_state(AdminFSM.add_svc_name_en)
    await callback.message.answer(f"Platform: <b>{plat}</b>\nEnter Service Name in <b>English</b>:")
    await callback.answer()


@dp.message(AdminFSM.add_svc_name_en, F.text)
async def fsm_new_svc_name_en(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(name_en=message.text.strip())
    await state.set_state(AdminFSM.add_svc_name_om)
    await message.answer("Enter Service Name in <b>Afaan Oromoo</b>:")


@dp.message(AdminFSM.add_svc_name_om, F.text)
async def fsm_new_svc_name_om(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(name_om=message.text.strip())
    await state.set_state(AdminFSM.add_svc_name_am)
    await message.answer("Enter Service Name in <b>Amharic</b>:")


@dp.message(AdminFSM.add_svc_name_am, F.text)
async def fsm_new_svc_name_am(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(name_am=message.text.strip())
    await state.set_state(AdminFSM.add_svc_desc_en)
    await message.answer("Enter Service Description in <b>English</b>:")


@dp.message(AdminFSM.add_svc_desc_en, F.text)
async def fsm_new_svc_desc_en(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(desc_en=message.text.strip())
    await state.set_state(AdminFSM.add_svc_desc_om)
    await message.answer("Enter Service Description in <b>Afaan Oromoo</b>:")


@dp.message(AdminFSM.add_svc_desc_om, F.text)
async def fsm_new_svc_desc_om(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(desc_om=message.text.strip())
    await state.set_state(AdminFSM.add_svc_desc_am)
    await message.answer("Enter Service Description in <b>Amharic</b>:")


@dp.message(AdminFSM.add_svc_desc_am, F.text)
async def fsm_new_svc_desc_am(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    await state.update_data(desc_am=message.text.strip())
    await state.set_state(AdminFSM.add_svc_price)
    await message.answer("Enter Service Price in <b>ETB</b> (e.g. <code>2500</code>):")


@dp.message(AdminFSM.add_svc_price, F.text)
async def fsm_new_svc_price(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        price = float(message.text.strip())
        if price <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Enter a valid positive price.")
        return

    data = await state.get_data()
    await state.clear()

    def _ins():
        return supabase.table("services").insert({
            "platform": data["platform"],
            "name_en": data["name_en"],
            "name_om": data["name_om"],
            "name_am": data["name_am"],
            "desc_en": data["desc_en"],
            "desc_om": data["desc_om"],
            "desc_am": data["desc_am"],
            "price": price,
            "is_active": True,
        }).execute().data[0]

    created = await db_exec(_ins)
    await message.answer(
        f"✅ <b>New Service Created!</b>\n"
        f"ID: #{created['id']} | {created['platform']} — {created['name_en']} ({price:,.2f} ETB)",
        reply_markup=build_admin_panel_inline(),
    )


# --- Admin: Referral Settings, Bot Settings & Broadcast ---

@dp.callback_query(F.data.in_({"adm:ref_settings", "adm:bot_settings"}))
async def cb_admin_ref_settings(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return

    reward = await get_setting("referral_reward", "100")
    min_q = await get_setting("referral_min_qualify", "500")
    await state.set_state(AdminFSM.set_ref_reward)
    await callback.message.answer(
        "🎁 <b>REFERRAL & BOT SETTINGS</b>\n"
        "━━━━━━━━━━━━━━━━━━\n"
        f"• Current Referral Reward: <b>{reward} ETB</b>\n"
        f"• Current Minimum Qualifying Spend/Deposit: <b>{min_q} ETB</b>\n\n"
        "Enter the new <b>Referral Reward Amount (ETB)</b>:"
    )
    await callback.answer()


@dp.message(AdminFSM.set_ref_reward, F.text)
async def fsm_admin_ref_reward(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        val = float(message.text.strip())
        if val < 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Enter a valid non-negative number.")
        return

    await set_setting("referral_reward", str(val))
    await state.set_state(AdminFSM.set_ref_min)
    await message.answer("Now enter the <b>Minimum Qualifying Deposit/Order Amount (ETB)</b>:")


@dp.message(AdminFSM.set_ref_min, F.text)
async def fsm_admin_ref_min(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    try:
        val = float(message.text.strip())
        if val < 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Enter a valid non-negative number.")
        return

    await set_setting("referral_min_qualify", str(val))
    await state.clear()
    await message.answer(
        f"✅ Settings saved! Minimum qualifying threshold: <b>{val:,.2f} ETB</b>.",
        reply_markup=build_admin_panel_inline(),
    )


@dp.callback_query(F.data == "adm:broadcast")
async def cb_admin_broadcast(callback: CallbackQuery, state: FSMContext):
    if not is_admin(callback.from_user.id):
        await callback.answer("⛔ Admin only.", show_alert=True)
        return
    await state.set_state(AdminFSM.broadcast_msg)
    await callback.message.answer("📢 Send the announcement message you want to broadcast to all users:")
    await callback.answer()


@dp.message(AdminFSM.broadcast_msg, F.text)
async def fsm_admin_broadcast(message: Message, state: FSMContext):
    if not is_admin(message.from_user.id):
        return
    text = message.text.strip()
    await state.clear()

    def _users():
        return supabase.table("users").select("user_id").execute().data or []

    users = await db_exec(_users)
    sent = 0
    failed = 0
    for u in users:
        try:
            await bot.send_message(u["user_id"], f"📢 <b>ANNOUNCEMENT</b>\n\n{text}")
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1

    await message.answer(
        f"✅ Broadcast complete.\n📤 Sent: {sent}\n⚠️ Failed: {failed}",
        reply_markup=build_admin_panel_inline(),
    )


# ==============================================================================
# 14. YOUTUBE OAUTH COMMAND & WEB CALLBACK (PRESERVED)
# ==============================================================================

@dp.message(Command("youtube_connect"))
async def cmd_youtube_connect(message: Message):
    global oauth_state

    if not is_admin(message.from_user.id):
        await message.answer("⛔ Admin only.")
        return

    try:
        flow = make_oauth_flow()
        auth_url, oauth_state = flow.authorization_url(
            access_type="offline",
            include_granted_scopes="true",
            prompt="consent",
        )

        await message.answer(
            "🔐 <b>CONNECT YOUTUBE TO KALID GLOBAL ADS</b>\n\n"
            "1. Open the Google authorization link below.\n"
            "2. Sign in with the Google account that owns your YouTube channel.\n"
            "3. Allow YouTube upload permission.\n"
            "4. Google will return you to the connection page.\n\n"
            f"👉 {auth_url}\n\n"
            "⚠️ Do not share this link with anyone.",
            disable_web_page_preview=True,
        )
    except Exception as error:
        logger.exception("OAuth start failed")
        await message.answer(f"Could not start YouTube connection: {str(error)[:500]}")


async def oauth_callback(request: web.Request) -> web.Response:
    global oauth_state

    returned_state = request.query.get("state")
    code = request.query.get("code")
    error = request.query.get("error")

    if error:
        return web.Response(
            text="Google authorization was cancelled or denied.",
            content_type="text/plain",
        )

    if not code or not oauth_state or returned_state != oauth_state:
        return web.Response(
            text="Invalid or expired authorization request.",
            status=400,
        )

    try:
        flow = make_oauth_flow(state=oauth_state)
        flow.fetch_token(code=code)
        refresh_token = flow.credentials.refresh_token
        oauth_state = None

        if not refresh_token:
            await notify_admin(
                "⚠️ Google did not return a refresh token.\n"
                "Revoke this app's access in your Google Account and run /youtube_connect again."
            )
            return web.Response(
                text="Authorization received, but no refresh token was returned. Contact the bot admin.",
                content_type="text/plain",
            )

        await notify_admin(
            "✅ <b>GOOGLE AUTHORIZATION SUCCESSFUL!</b>\n\n"
            "Add this privately to Render Environment Variables as <code>YOUTUBE_REFRESH_TOKEN</code>:"
        )
        await notify_admin(f"<code>{refresh_token}</code>")

        return web.Response(
            text="Google authorization successful. Return to Telegram and follow the admin instructions.",
            content_type="text/plain",
        )
    except Exception:
        logger.exception("OAuth callback failed")
        return web.Response(
            text="YouTube authorization failed. Please contact the bot admin.",
            status=500,
        )


async def health_check(request: web.Request) -> web.Response:
    return web.Response(text="Kalid Global Ads is running.")


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/oauth2callback", oauth_callback)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    logger.info("Web server running on port %s", port)
    return runner


# ==============================================================================
# 15. MAIN ENTRYPOINT
# ==============================================================================

async def main():
    logger.info("Starting KALID GLOBAL ADS BOT...")
    runner = await start_web_server()

    try:
        await dp.start_polling(bot, drop_pending_updates=True)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
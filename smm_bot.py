import asyncio
import json
import logging
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from aiohttp import web
from aiogram import BaseMiddleware, Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command, CommandStart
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
    TelegramObject,
)
from dotenv import load_dotenv
from supabase import Client, create_client

load_dotenv()

# ==============================================================================
# 1. LOGGING & STRICT CONFIGURATION
# ==============================================================================

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("kalid_private_smm_bot")

BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN_ID = int(os.getenv("ADMIN_ID", "0").strip() or "0")
SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_SERVICE_ROLE_KEY = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
BASE_URL = os.getenv("BASE_URL", "https://kalid-private-smm-bot.onrender.com").rstrip("/")

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN environment variable is required.")
if ADMIN_ID == 0:
    raise ValueError("ADMIN_ID environment variable is required and must be a valid Telegram numeric ID.")
if not SUPABASE_URL or not SUPABASE_SERVICE_ROLE_KEY:
    raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY environment variables are required.")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY)

bot = Bot(
    token=BOT_TOKEN,
    default=DefaultBotProperties(parse_mode=ParseMode.HTML),
)
dp = Dispatcher(storage=MemoryStorage())

# ==============================================================================
# 2. ZERO-TRUST OWNER-ONLY ACCESS CONTROL MIDDLEWARE
# ==============================================================================


class PrivateAdminOnlyMiddleware(BaseMiddleware):
    """
    Blocks EVERY incoming Telegram message, callback query, inline query, or update
    whose from_user.id does not strictly match ADMIN_ID.
    No public registration, no guest access, no leaked menus.
    """

    async def __call__(
        self,
        handler: Callable[[TelegramObject, Dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: Dict[str, Any],
    ) -> Any:
        user = data.get("event_from_user")
        if user is None or user.id != ADMIN_ID:
            uid = user.id if user else "Unknown"
            uname = f"@{user.username}" if (user and user.username) else "None"
            logger.warning("UNAUTHORIZED ACCESS BLOCKED | user_id=%s | username=%s", uid, uname)

            if isinstance(event, CallbackQuery):
                try:
                    await event.answer(
                        "⛔ PRIVATE SYSTEM: Access restricted to authorized owner only.",
                        show_alert=True,
                    )
                except Exception:
                    pass
            elif isinstance(event, Message):
                try:
                    await event.answer(
                        "⛔ <b>PRIVATE BOT — ACCESS DENIED</b>\n\n"
                        "<b>KALID PRIVATE SMM TEST BOT</b> (@KalidSMMBot) is strictly for private owner use.\n"
                        "Public registration and external orders are disabled."
                    )
                except Exception:
                    pass
            return None

        return await handler(event, data)


dp.update.outer_middleware(PrivateAdminOnlyMiddleware())

# ==============================================================================
# 3. SUPPORTED PLATFORMS, URL VALIDATION & SIMULATION CONSTANTS
# ==============================================================================

PLATFORMS_CONFIG: Dict[str, Dict[str, Any]] = {
    "Telegram": {
        "icon": "📣",
        "domains": ["t.me", "telegram.me", "telegram.dog"],
        "examples": "https://t.me/channelname or https://t.me/channelname/123",
    },
    "TikTok": {
        "icon": "🎵",
        "domains": ["tiktok.com", "vm.tiktok.com", "vt.tiktok.com"],
        "examples": "https://www.tiktok.com/@username or https://www.tiktok.com/@user/video/123456",
    },
    "Instagram": {
        "icon": "📸",
        "domains": ["instagram.com", "instagr.am"],
        "examples": "https://www.instagram.com/username or https://www.instagram.com/p/POSTID/",
    },
    "YouTube": {
        "icon": "▶️",
        "domains": ["youtube.com", "youtu.be", "m.youtube.com"],
        "examples": "https://www.youtube.com/@channel or https://youtu.be/VIDEOID",
    },
    "Facebook": {
        "icon": "📘",
        "domains": ["facebook.com", "fb.com", "fb.watch", "m.facebook.com"],
        "examples": "https://www.facebook.com/pagename or https://www.facebook.com/pagename/posts/123",
    },
    "X (Twitter)": {
        "icon": "𝕏",
        "domains": ["x.com", "twitter.com", "mobile.twitter.com"],
        "examples": "https://x.com/username or https://x.com/username/status/123456",
    },
    "Twitch": {
        "icon": "🟣",
        "domains": ["twitch.tv", "m.twitch.tv", "clips.twitch.tv"],
        "examples": "https://www.twitch.tv/channelname",
    },
    "Other": {
        "icon": "🌐",
        "domains": [],
        "examples": "https://example.com/your-profile-or-post",
    },
}

SERVICE_CATEGORIES = [
    "Views",
    "Followers",
    "Subscribers",
    "Likes",
    "Comments",
    "Shares",
    "Channel Members",
    "Post Engagement",
]

SIMULATION_STATUSES = [
    "Pending",
    "In Progress",
    "Completed",
    "Partial",
    "Cancelled",
]


def detect_and_validate_url(raw_url: str, expected_platform: Optional[str] = None) -> Tuple[bool, str, str, str]:
    """
    Validates URL syntax, identifies the social platform, classifies link target type,
    and returns (is_valid, detected_platform, normalized_url, detail_or_error).
    """
    cleaned = raw_url.strip()

    # Allow @username shorthand for Telegram
    if cleaned.startswith("@") and len(cleaned) >= 4 and " " not in cleaned:
        handle = cleaned.lstrip("@")
        if re.match(r"^[A-Za-z0-9_]{3,64}$", handle):
            normalized = f"https://t.me/{handle}"
            if expected_platform and expected_platform not in ("Telegram", "Other"):
                return (
                    False,
                    "Telegram",
                    normalized,
                    f"URL belongs to Telegram, but you selected {expected_platform}.",
                )
            return True, "Telegram", normalized, f"Telegram Channel/Profile (@{handle})"

    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = "https://" + cleaned

    try:
        parsed = urlparse(cleaned)
    except Exception:
        return False, "Unknown", cleaned, "Malformed URL syntax."

    host = (parsed.netloc or "").lower().split(":")[0]
    if host.startswith("www."):
        host = host[4:]

    if not host or "." not in host:
        return False, "Unknown", cleaned, "Invalid domain name. Please paste a full URL (e.g. https://...)."

    detected = "Other"
    for plat, cfg in PLATFORMS_CONFIG.items():
        if plat == "Other":
            continue
        for dom in cfg["domains"]:
            if host == dom or host.endswith("." + dom):
                detected = plat
                break
        if detected != "Other":
            break

    if expected_platform and expected_platform != "Other":
        if detected != expected_platform:
            return (
                False,
                detected,
                cleaned,
                f"Domain '{host}' resolved to <b>{detected}</b>, which does not match selected platform <b>{expected_platform}</b>.",
            )

    path = (parsed.path or "").strip("/")
    link_kind = "Profile / Page / Channel Link"
    if any(k in path.lower() for k in ["/video/", "/reel/", "/p/", "/status/", "/posts/", "watch", "shorts", "clips"]) or re.search(r"/\d+$", path):
        link_kind = "Specific Post / Video / Status Link"

    return True, detected, cleaned, f"{detected} — {link_kind}"


# ==============================================================================
# 4. TRILINGUAL LOCALIZATION (ENGLISH, AFAAN OROMOO, AMHARIC)
# ==============================================================================

TEXTS: Dict[str, Dict[str, str]] = {
    "en": {
        "lang_label": "English 🇬🇧",
        "welcome": (
            "🧪 <b>KALID PRIVATE SMM TEST BOT</b> (@KalidSMMBot)\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🔒 <b>Mode:</b> Private Owner Sandbox (Admin ID Verified)\n"
            "⚠️ <b>Simulation Notice:</b> All order volumes, metrics, and delivery progress in this bot are strictly <b>[TEST DATA]</b> for local workflow, pricing, and project testing.\n\n"
            "Select a testing module from the menu below:"
        ),
        "btn_tg": "Telegram Testing",
        "btn_tt": "TikTok Testing",
        "btn_ig": "Instagram Testing",
        "btn_yt": "YouTube Testing",
        "btn_fb": "Facebook Testing",
        "btn_other": "Other Platforms",
        "btn_projects": "My Test Projects",
        "btn_history": "Test History",
        "btn_analytics": "Analytics",
        "btn_settings": "Settings",
        "btn_lang": "🌐 Language",
        "btn_cancel": "❌ Cancel",
        "btn_back": "⬅️ Back",
        "cancelled": "❌ Current operation cancelled. Returned to main testing dashboard.",
        "choose_lang": "🌐 <b>Select Interface Language:</b>",
        "lang_updated": "✅ Language switched to <b>English</b>.",
        "platform_hub": (
            "{icon} <b>{platform} TESTING HUB</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🧪 <b>Environment:</b> Local Simulation ([TEST DATA])\n"
            "🔗 <b>Saved {platform} Links:</b> {link_count}\n"
            "📦 <b>Simulated {platform} Orders:</b> {order_count}\n"
            "💡 <i>Example URL:</i> <code>{example}</code>\n\n"
            "Choose an action below:"
        ),
        "paste_url_prompt": (
            "{icon} <b>SUBMIT {platform} URL FOR TESTING</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "Paste any channel, profile, page, post, or video URL.\n"
            "Example: <code>{example}</code>"
        ),
        "select_project_for_link": "📁 Select which <b>Testing Project</b> to associate this URL with:",
        "enter_link_label": "🏷 Enter a short <b>label/note</b> for this link (or send <code>-</code> to auto-label):",
        "select_service_cat": "🛠 <b>Select SMM Testing Service Category</b> (Simulated [TEST DATA]):",
        "enter_quantity": (
            "🔢 <b>ENTER SIMULATION QUANTITY</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🛠 <b>Service:</b> {service}\n"
            "💵 <b>Test Rate:</b> {rate} {currency} / 1,000\n"
            "📏 <b>Allowed Range:</b> {min_q:,} — {max_q:,}\n\n"
            "Enter the test quantity (e.g. <code>1000</code>):"
        ),
        "invalid_qty": "⚠️ Please enter a valid integer between {min_q:,} and {max_q:,}.",
        "sim_confirm_box": (
            "🧾 <b>SIMULATED ORDER PREVIEW [TEST DATA]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "📁 <b>Project:</b> {project}\n"
            "🌐 <b>Platform:</b> {platform}\n"
            "🔗 <b>Target URL:</b> {url}\n"
            "🛠 <b>Category:</b> {category}\n"
            "📋 <b>Service:</b> {service}\n"
            "🔢 <b>Test Quantity:</b> {qty:,}\n"
            "💵 <b>Rate / 1k:</b> {rate} {currency}\n"
            "💰 <b>Calculated Test Cost:</b> <b>{cost} {currency}</b>\n\n"
            "⚠️ <i>This creates a local TEST DATA simulation record only. No third-party platform actions are performed.</i>"
        ),
        "sim_created": (
            "✅ <b>SIMULATED ORDER CREATED [TEST DATA]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Test Order ID:</b> <code>{order_code}</code>\n"
            "🌐 <b>Platform:</b> {platform}\n"
            "🛠 <b>Service:</b> {category} ({qty:,})\n"
            "💰 <b>Simulated Cost:</b> {cost} {currency}\n"
            "📊 <b>Status:</b> Pending (0%)\n\n"
            "Use the buttons below to simulate delivery progress, status transitions, or generate a test report:"
        ),
    },
    "om": {
        "lang_label": "Afaan Oromoo 🇪🇹",
        "welcome": (
            "🧪 <b>KALID PRIVATE SMM TEST BOT</b> (@KalidSMMBot)\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🔒 <b>Haala:</b> Yaalii Dhuunfaa Abbaa Qabeenyaa (Admin ID Mirkanaa'e)\n"
            "⚠️ <b>Hubachiisa Yaalii:</b> Lakkoofsi ajajaa, gatii fi raawwiin as keessatti mul'atu hundi <b>[TEST DATA]</b> yaalii keessoo qofaaf kan ooludha.\n\n"
            "Baafata armaan gadii irraa kutaa yaalii filadhaa:"
        ),
        "btn_tg": "Telegram Testing",
        "btn_tt": "TikTok Testing",
        "btn_ig": "Instagram Testing",
        "btn_yt": "YouTube Testing",
        "btn_fb": "Facebook Testing",
        "btn_other": "Other Platforms",
        "btn_projects": "My Test Projects",
        "btn_history": "Test History",
        "btn_analytics": "Analytics",
        "btn_settings": "Settings",
        "btn_lang": "🌐 Afaan / Language",
        "btn_cancel": "❌ Haqi",
        "btn_back": "⬅️ Duubatti",
        "cancelled": "❌ Hojiin haqameera. Gara baafata guddaatti deebitaniittu.",
        "choose_lang": "🌐 <b>Afaan ittiin fayyadamtan filadhaa:</b>",
        "lang_updated": "✅ Afaan gara <b>Afaan Oromootti</b> jijjiirameera.",
        "platform_hub": (
            "{icon} <b>GIDDUGALA YAALII {platform}</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🧪 <b>Haala:</b> Yaalii Keessoo ([TEST DATA])\n"
            "🔗 <b>Liinkii {platform} Kuufaman:</b> {link_count}\n"
            "📦 <b>Ajaja Yaalii {platform}:</b> {order_count}\n"
            "💡 <i>Fakkeenya URL:</i> <code>{example}</code>\n\n"
            "Tarkaanfii armaan gadii filadhaa:"
        ),
        "paste_url_prompt": (
            "{icon} <b>LIINKII {platform} YAALIIF GALCHAA</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "Liinkii chaanaalii, piroofaayilii, fuulaa, maxxansaa ykn viidiyoo maxxansaa.\n"
            "Fakkeenya: <code>{example}</code>"
        ),
        "select_project_for_link": "📁 Liinkii kana <b>Pirojektii Yaalii (Testing Project)</b> kamiif ramadna?",
        "enter_link_label": "🏷 Liinkii kanaaf <b>maqaa gabaabaa</b> galchaa (ykn <code>-</code> ergaa):",
        "select_service_cat": "🛠 <b>Gosa Tajaajila Yaalii SMM Filadhaa</b> ([TEST DATA]):",
        "enter_quantity": (
            "🔢 <b>LAKKOOFSAA YAALII GALCHAA</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🛠 <b>Tajaajila:</b> {service}\n"
            "💵 <b>Gatii Yaalii:</b> {rate} {currency} / 1,000\n"
            "📏 <b>Daangaa:</b> {min_q:,} — {max_q:,}\n\n"
            "Lakkoofsa yaalii galchaa (fkn <code>1000</code>):"
        ),
        "invalid_qty": "⚠️ Maaloo lakkoofsa sirrii {min_q:,} fi {max_q:,} gidduu jiru galchaa.",
        "sim_confirm_box": (
            "🧾 <b>CUUNFAA AJAJA YAALII [TEST DATA]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "📁 <b>Pirojektii:</b> {project}\n"
            "🌐 <b>Platformii:</b> {platform}\n"
            "🔗 <b>Liinkii:</b> {url}\n"
            "🛠 <b>Gosa:</b> {category}\n"
            "📋 <b>Tajaajila:</b> {service}\n"
            "🔢 <b>Lakkoofsa Yaalii:</b> {qty:,}\n"
            "💵 <b>Gatii / 1k:</b> {rate} {currency}\n"
            "💰 <b>Gatii Waliigalaa Yaalii:</b> <b>{cost} {currency}</b>\n\n"
            "⚠️ <i>Kun galmee yaalii [TEST DATA] qofa uuma. Miidiyaa hawaasaa irratti jijjiirama hin uumu.</i>"
        ),
        "sim_created": (
            "✅ <b>AJAJNI YAALII UUMAMEERA [TEST DATA]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>Koodii Ajajaa:</b> <code>{order_code}</code>\n"
            "🌐 <b>Platformii:</b> {platform}\n"
            "🛠 <b>Tajaajila:</b> {category} ({qty:,})\n"
            "💰 <b>Gatii Yaalii:</b> {cost} {currency}\n"
            "📊 <b>Haala:</b> Pending (0%)\n\n"
            "Haala raawwii jijjiiruuf ykn gabaasa yaalii baasuuf qabduuwwan armaan gadii fayyadamaa:"
        ),
    },
    "am": {
        "lang_label": "አማርኛ 🇪🇹",
        "welcome": (
            "🧪 <b>KALID PRIVATE SMM TEST BOT</b> (@KalidSMMBot)\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🔒 <b>ሁኔታ:</b> የባለቤት የግል መሞከሪያ (Admin ID የተረጋገጠ)\n"
            "⚠️ <b>የሙከራ ማሳሰቢያ:</b> በዚህ ቦት ውስጥ ያሉ ሁሉም ትዕዛዞች እና ቁጥሮች ለአሰራር ፍተሻ ብቻ የሚያገለግሉ <b>[TEST DATA]</b> ናቸው።\n\n"
            "ከታች ካለው ማውጫ የሙከራ ክፍል ይምረጡ:"
        ),
        "btn_tg": "Telegram Testing",
        "btn_tt": "TikTok Testing",
        "btn_ig": "Instagram Testing",
        "btn_yt": "YouTube Testing",
        "btn_fb": "Facebook Testing",
        "btn_other": "Other Platforms",
        "btn_projects": "My Test Projects",
        "btn_history": "Test History",
        "btn_analytics": "Analytics",
        "btn_settings": "Settings",
        "btn_lang": "🌐 ቋንቋ / Language",
        "btn_cancel": "❌ ሰርዝ",
        "btn_back": "⬅️ ተመለስ",
        "cancelled": "❌ ተሰርዟል። ወደ ዋናው የሙከራ ማውጫ ተመልሰዋል።",
        "choose_lang": "🌐 <b>ቋንቋ ይምረጡ:</b>",
        "lang_updated": "✅ ቋንቋ ወደ <b>አማርኛ</b> ተቀይሯል።",
        "platform_hub": (
            "{icon} <b>የ {platform} መሞከሪያ ማዕከል</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🧪 <b>ሁኔታ:</b> የውስጥ ሙከራ ([TEST DATA])\n"
            "🔗 <b>የተቀመጡ የ{platform} ሊንኮች:</b> {link_count}\n"
            "📦 <b>የ{platform} የሙከራ ትዕዛዞች:</b> {order_count}\n"
            "💡 <i>ምሳሌ ሊንክ:</i> <code>{example}</code>\n\n"
            "ከታች ተግባር ይምረጡ:"
        ),
        "paste_url_prompt": (
            "{icon} <b>ለሙከራ የ {platform} ሊንክ ያስገቡ</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "የቻናል፣ ፕሮፋይል፣ ገጽ፣ ፖስት ወይም ቪዲዮ ሊንክ ይለጥፉ።\n"
            "ምሳሌ: <code>{example}</code>"
        ),
        "select_project_for_link": "📁 ይህንን ሊንክ ከየትኛው <b>የሙከራ ፕሮጀክት</b> ጋር እናያይዘው?",
        "enter_link_label": "🏷 ለዚህ ሊንክ አጭር <b>መለያ ስም</b> ያስገቡ (ወይም <code>-</code> ይላኩ):",
        "select_service_cat": "🛠 <b>የ SMM የሙከራ አገልግሎት ምድብ ይምረጡ</b> ([TEST DATA]):",
        "enter_quantity": (
            "🔢 <b>የሙከራ መጠን (QUANTITY) ያስገቡ</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🛠 <b>አገልግሎት:</b> {service}\n"
            "💵 <b>የሙከራ ዋጋ:</b> {rate} {currency} / 1,000\n"
            "📏 <b>የተፈቀደ መጠን:</b> {min_q:,} — {max_q:,}\n\n"
            "የሙከራ መጠን ያስገቡ (ለምሳሌ <code>1000</code>):"
        ),
        "invalid_qty": "⚠️ እባክዎ በ {min_q:,} እና በ {max_q:,} መካከል ትክክለኛ ቁጥር ያስገቡ።",
        "sim_confirm_box": (
            "🧾 <b>የሙከራ ትዕዛዝ ማጠቃለያ [TEST DATA]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "📁 <b>ፕሮጀክት:</b> {project}\n"
            "🌐 <b>መድረክ:</b> {platform}\n"
            "🔗 <b>ሊንክ:</b> {url}\n"
            "🛠 <b>ምድብ:</b> {category}\n"
            "📋 <b>አገልግሎት:</b> {service}\n"
            "🔢 <b>የሙከራ ብዛት:</b> {qty:,}\n"
            "💵 <b>ዋጋ / 1k:</b> {rate} {currency}\n"
            "💰 <b>ጠቅላላ የሙከራ ዋጋ:</b> <b>{cost} {currency}</b>\n\n"
            "⚠️ <i>ይህ የውስጥ [TEST DATA] መዝገብ ብቻ ይፈጥራል።</i>"
        ),
        "sim_created": (
            "✅ <b>የሙከራ ትዕዛዝ ተፈጥሯል [TEST DATA]</b>\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "🆔 <b>የሙከራ መለያ:</b> <code>{order_code}</code>\n"
            "🌐 <b>መድረክ:</b> {platform}\n"
            "🛠 <b>አገልግሎት:</b> {category} ({qty:,})\n"
            "💰 <b>የሙከራ ዋጋ:</b> {cost} {currency}\n"
            "📊 <b>ሁኔታ:</b> Pending (0%)\n\n"
            "የአፈጻጸም መቶኛ ለመቀየር ወይም ሪፖርት ለማውጣት ከታች ያሉትን ቁልፎች ይጠቀሙ:"
        ),
    },
}


def tr(lang: str, key: str, **kwargs: Any) -> str:
    safe_lang = lang if lang in TEXTS else "en"
    raw = TEXTS[safe_lang].get(key) or TEXTS["en"].get(key, key)
    return raw.format(**kwargs) if kwargs else raw


# ==============================================================================
# 5. FSM STATES
# ==============================================================================


class LinkSubmissionFSM(StatesGroup):
    waiting_url = State()
    waiting_project = State()
    waiting_label = State()


class SimulationFSM(StatesGroup):
    waiting_url = State()
    waiting_category = State()
    waiting_quantity = State()
    waiting_confirm = State()


class ProjectFSM(StatesGroup):
    waiting_name = State()
    waiting_desc = State()


class ServiceRateFSM(StatesGroup):
    waiting_new_rate = State()


class SettingsFSM(StatesGroup):
    waiting_step_percent = State()
    waiting_currency = State()


# ==============================================================================
# 6. SUPABASE DATABASE OPERATIONS
# ==============================================================================


async def db_run(fn):
    return await asyncio.to_thread(fn)


async def ensure_admin_settings() -> Dict[str, Any]:
    def _q():
        res = supabase.table("smm_admin_settings").select("*").eq("admin_id", ADMIN_ID).limit(1).execute()
        if res.data:
            return res.data[0]
        ins = supabase.table("smm_admin_settings").insert({
            "admin_id": ADMIN_ID,
            "language": "en",
            "currency": "ETB",
            "default_step_percent": 25,
            "strict_url_validation": True,
        }).execute()
        return ins.data[0]

    return await db_run(_q)


async def update_admin_settings(fields: Dict[str, Any]) -> Dict[str, Any]:
    fields["updated_at"] = datetime.now(timezone.utc).isoformat()

    def _q():
        res = (
            supabase.table("smm_admin_settings")
            .update(fields)
            .eq("admin_id", ADMIN_ID)
            .execute()
        )
        return res.data[0] if res.data else {}

    return await db_run(_q)


async def log_test_history(action_type: str, summary: str, platform: str = "System", order_code: Optional[str] = None) -> None:
    def _q():
        supabase.table("smm_test_history").insert({
            "order_code": order_code,
            "action_type": action_type,
            "platform": platform,
            "summary": summary,
        }).execute()

    await db_run(_q)


async def get_projects(active_only: bool = False) -> List[Dict[str, Any]]:
    def _q():
        q = supabase.table("smm_testing_projects").select("*")
        if active_only:
            q = q.eq("status", "Active")
        return q.order("id", desc=False).execute().data or []

    return await db_run(_q)


async def get_project_by_id(project_id: int) -> Optional[Dict[str, Any]]:
    def _q():
        res = supabase.table("smm_testing_projects").select("*").eq("id", project_id).limit(1).execute()
        return res.data[0] if res.data else None

    return await db_run(_q)


async def create_project(name: str, description: str) -> Dict[str, Any]:
    code = f"PRJ-{uuid.uuid4().hex[:6].upper()}"

    def _q():
        return supabase.table("smm_testing_projects").insert({
            "project_code": code,
            "name": name,
            "description": description,
            "status": "Active",
        }).execute().data[0]

    proj = await db_run(_q)
    await log_test_history("PROJECT_CREATED", f"Created project {code}: {name}")
    return proj


async def save_platform_link(
    platform: str,
    url: str,
    normalized_handle: str,
    label: str,
    project_id: Optional[int] = None,
) -> Dict[str, Any]:
    code = f"LNK-{uuid.uuid4().hex[:6].upper()}"
    api_note = (
        "Public API metrics unavailable without authorized platform OAuth/API credentials. "
        "Safe local test mode active (no fabricated public metrics)."
    )

    def _q():
        return supabase.table("smm_platform_links").insert({
            "link_code": code,
            "project_id": project_id,
            "platform": platform,
            "url": url,
            "normalized_handle": normalized_handle,
            "label": label,
            "api_metric_note": api_note,
        }).execute().data[0]

    row = await db_run(_q)
    await log_test_history("LINK_SAVED", f"Saved {platform} link {code} ({url})", platform=platform)
    return row


async def get_links_by_platform(platform: Optional[str] = None, limit: int = 20) -> List[Dict[str, Any]]:
    def _q():
        q = supabase.table("smm_platform_links").select("*")
        if platform:
            q = q.eq("platform", platform)
        return q.order("created_at", desc=True).limit(limit).execute().data or []

    return await db_run(_q)


async def get_link_by_id(link_id: int) -> Optional[Dict[str, Any]]:
    def _q():
        res = supabase.table("smm_platform_links").select("*").eq("id", link_id).limit(1).execute()
        return res.data[0] if res.data else None

    return await db_run(_q)


async def delete_link_by_id(link_id: int) -> bool:
    link = await get_link_by_id(link_id)
    if not link:
        return False

    def _q():
        supabase.table("smm_platform_links").delete().eq("id", link_id).execute()

    await db_run(_q)
    await log_test_history("LINK_DELETED", f"Deleted link {link['link_code']} ({link['url']})", platform=link["platform"])
    return True


async def get_test_services() -> List[Dict[str, Any]]:
    def _q():
        return supabase.table("smm_test_services").select("*").order("id", desc=False).execute().data or []

    return await db_run(_q)


async def get_service_by_category(category: str) -> Optional[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("smm_test_services")
            .select("*")
            .eq("category", category)
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    return await db_run(_q)


async def create_simulated_order(payload: Dict[str, Any]) -> Dict[str, Any]:
    def _q():
        return supabase.table("smm_simulated_orders").insert(payload).execute().data[0]

    order = await db_run(_q)
    await log_test_history(
        "SIM_ORDER_CREATED",
        f"[TEST DATA] Created {order['order_code']} | {order['platform']} | {order['service_category']} x{order['quantity']}",
        platform=order["platform"],
        order_code=order["order_code"],
    )
    return order


async def get_simulated_order(order_code: str) -> Optional[Dict[str, Any]]:
    def _q():
        res = (
            supabase.table("smm_simulated_orders")
            .select("*")
            .eq("order_code", order_code.upper())
            .limit(1)
            .execute()
        )
        return res.data[0] if res.data else None

    return await db_run(_q)


async def get_recent_simulated_orders(platform: Optional[str] = None, limit: int = 12) -> List[Dict[str, Any]]:
    def _q():
        q = supabase.table("smm_simulated_orders").select("*")
        if platform:
            q = q.eq("platform", platform)
        return q.order("created_at", desc=True).limit(limit).execute().data or []

    return await db_run(_q)


async def update_simulated_order(order_code: str, fields: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    fields["updated_at"] = datetime.now(timezone.utc).isoformat()

    def _q():
        res = (
            supabase.table("smm_simulated_orders")
            .update(fields)
            .eq("order_code", order_code.upper())
            .execute()
        )
        return res.data[0] if res.data else None

    return await db_run(_q)


# ==============================================================================
# 7. KEYBOARD BUILDERS
# ==============================================================================


def build_main_menu(lang: str) -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [
                KeyboardButton(text=tr(lang, "btn_tg")),
                KeyboardButton(text=tr(lang, "btn_tt")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_ig")),
                KeyboardButton(text=tr(lang, "btn_yt")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_fb")),
                KeyboardButton(text=tr(lang, "btn_other")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_projects")),
                KeyboardButton(text=tr(lang, "btn_history")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_analytics")),
                KeyboardButton(text=tr(lang, "btn_settings")),
            ],
            [
                KeyboardButton(text=tr(lang, "btn_lang")),
            ],
        ],
        resize_keyboard=True,
    )


def build_cancel_kb(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="sim:cancel")]
        ]
    )


def build_language_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en")],
            [InlineKeyboardButton(text="🇪🇹 Afaan Oromoo", callback_data="lang:om")],
            [InlineKeyboardButton(text="🇪🇹 አማርኛ", callback_data="lang:am")],
        ]
    )


def build_platform_hub_kb(platform: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🧪 New Simulated Order",
                    callback_data=f"plathub:sim:{platform}",
                )
            ],
            [
                InlineKeyboardButton(
                    text="🔗 Save & Validate URL",
                    callback_data=f"plathub:addlink:{platform}",
                ),
                InlineKeyboardButton(
                    text="📋 Saved URLs",
                    callback_data=f"plathub:links:{platform}",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="📦 Platform Test Orders",
                    callback_data=f"plathub:orders:{platform}",
                )
            ],
        ]
    )


def build_order_control_kb(order_code: str, step_pct: int = 25) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=f"⏩ +{step_pct}% Progress",
                    callback_data=f"ordsim:step:{order_code}",
                ),
                InlineKeyboardButton(
                    text="✅ Complete (100%)",
                    callback_data=f"ordsim:status:{order_code}:Completed",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="⏳ Pending",
                    callback_data=f"ordsim:status:{order_code}:Pending",
                ),
                InlineKeyboardButton(
                    text="⚙️ In Progress",
                    callback_data=f"ordsim:status:{order_code}:In Progress",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="🌓 Partial",
                    callback_data=f"ordsim:status:{order_code}:Partial",
                ),
                InlineKeyboardButton(
                    text="❌ Cancel Order",
                    callback_data=f"ordsim:status:{order_code}:Cancelled",
                ),
            ],
            [
                InlineKeyboardButton(
                    text="📄 Generate Test Report",
                    callback_data=f"ordsim:report:{order_code}",
                )
            ],
        ]
    )


# ==============================================================================
# 8. START, LANGUAGE & NAVIGATION HANDLERS
# ==============================================================================


@dp.message(CommandStart())
async def cmd_start(message: Message, state: FSMContext):
    await state.clear()
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    await message.answer(
        tr(lang, "welcome"),
        reply_markup=build_main_menu(lang),
    )


@dp.message(Command("menu"))
async def cmd_menu(message: Message, state: FSMContext):
    await state.clear()
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    await message.answer(
        tr(lang, "welcome"),
        reply_markup=build_main_menu(lang),
    )


@dp.message(Command("language"))
@dp.message(F.text.in_({"🌐 Language", "🌐 Afaan / Language", "🌐 ቋንቋ / Language"}))
async def cmd_language(message: Message, state: FSMContext):
    await state.clear()
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    await message.answer(tr(lang, "choose_lang"), reply_markup=build_language_kb())


@dp.callback_query(F.data.startswith("lang:"))
async def cb_change_lang(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    new_lang = callback.data.split(":", 1)[1]
    if new_lang not in TEXTS:
        new_lang = "en"
    await ensure_admin_settings()
    await update_admin_settings({"language": new_lang})
    await log_test_history("SETTINGS_UPDATED", f"Interface language changed to {new_lang}")
    await callback.message.answer(
        tr(new_lang, "lang_updated"),
        reply_markup=build_main_menu(new_lang),
    )
    await callback.answer()


@dp.callback_query(F.data == "sim:cancel")
async def cb_cancel_flow(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    await callback.message.answer(
        tr(lang, "cancelled"),
        reply_markup=build_main_menu(lang),
    )
    await callback.answer()


# ==============================================================================
# 9. PLATFORM TESTING HUBS (TG, TIKTOK, IG, YT, FB, OTHER PLATFORMS)
# ==============================================================================

PLATFORM_BUTTON_MAP = {
    "Telegram Testing": "Telegram",
    "TikTok Testing": "TikTok",
    "Instagram Testing": "Instagram",
    "YouTube Testing": "YouTube",
    "Facebook Testing": "Facebook",
    "Other Platforms": "Other",
}


async def send_platform_hub(target: Message, platform: str):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    cfg = PLATFORMS_CONFIG[platform]
    links = await get_links_by_platform(platform, limit=100)
    orders = await get_recent_simulated_orders(platform, limit=100)

    await target.answer(
        tr(
            lang,
            "platform_hub",
            icon=cfg["icon"],
            platform=platform,
            link_count=len(links),
            order_count=len(orders),
            example=cfg["examples"],
        ),
        reply_markup=build_platform_hub_kb(platform),
    )


@dp.message(F.text.in_(set(PLATFORM_BUTTON_MAP.keys())))
async def menu_platform_hub(message: Message, state: FSMContext):
    await state.clear()
    platform = PLATFORM_BUTTON_MAP[message.text]
    await send_platform_hub(message, platform)


@dp.callback_query(F.data.startswith("plathub:otherpick:"))
async def cb_other_platform_pick(callback: CallbackQuery):
    platform = callback.data.split(":", 2)[2]
    await send_platform_hub(callback.message, platform)
    await callback.answer()


# ==============================================================================
# 10. LINK MANAGEMENT (VALIDATE, SAVE, VIEW, DELETE, METRIC DISCLOSURE)
# ==============================================================================


@dp.callback_query(F.data.startswith("plathub:addlink:"))
async def cb_start_add_link(callback: CallbackQuery, state: FSMContext):
    platform = callback.data.split(":", 2)[2]
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")

    if platform == "Other":
        # Offer quick sub-choices for X (Twitter), Twitch, or Custom URL
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="𝕏 X (Twitter)", callback_data="addlinkplat:X (Twitter)"),
                    InlineKeyboardButton(text="🟣 Twitch", callback_data="addlinkplat:Twitch"),
                ],
                [
                    InlineKeyboardButton(text="🌐 Custom URL (Any Platform)", callback_data="addlinkplat:Other"),
                ],
                [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="sim:cancel")],
            ]
        )
        await callback.message.answer("🌐 Choose target platform for URL validation:", reply_markup=kb)
        await callback.answer()
        return

    cfg = PLATFORMS_CONFIG[platform]
    await state.set_state(LinkSubmissionFSM.waiting_url)
    await state.update_data(target_platform=platform)
    await callback.message.answer(
        tr(lang, "paste_url_prompt", icon=cfg["icon"], platform=platform, example=cfg["examples"]),
        reply_markup=build_cancel_kb(lang),
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("addlinkplat:"))
async def cb_addlink_specific_other(callback: CallbackQuery, state: FSMContext):
    platform = callback.data.split(":", 1)[1]
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    cfg = PLATFORMS_CONFIG[platform]

    await state.set_state(LinkSubmissionFSM.waiting_url)
    await state.update_data(target_platform=platform)
    await callback.message.answer(
        tr(lang, "paste_url_prompt", icon=cfg["icon"], platform=platform, example=cfg["examples"]),
        reply_markup=build_cancel_kb(lang),
    )
    await callback.answer()


@dp.message(LinkSubmissionFSM.waiting_url, F.text)
async def fsm_receive_link_url(message: Message, state: FSMContext):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    data = await state.get_data()
    expected_plat = data.get("target_platform", "Other")
    strict = bool(settings.get("strict_url_validation", True))

    is_valid, detected_plat, norm_url, info = detect_and_validate_url(
        message.text,
        expected_platform=expected_plat if strict else None,
    )
    if not is_valid:
        await message.answer(f"⚠️ <b>URL Validation Failed:</b>\n{info}\n\nPlease paste a valid URL:")
        return

    final_plat = detected_plat if detected_plat != "Other" else expected_plat
    await state.update_data(validated_url=norm_url, final_platform=final_plat, url_classification=info)

    projects = await get_projects(active_only=True)
    rows = []
    for p in projects:
        rows.append([
            InlineKeyboardButton(
                text=f"📁 {p['name']} ({p['project_code']})",
                callback_data=f"lnkproj:{p['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text="⏭ No Project (General)", callback_data="lnkproj:0")])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="sim:cancel")])

    await state.set_state(LinkSubmissionFSM.waiting_project)
    await message.answer(
        f"✅ <b>Validated:</b> {info}\n\n{tr(lang, 'select_project_for_link')}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(LinkSubmissionFSM.waiting_project, F.data.startswith("lnkproj:"))
async def cb_link_project_picked(callback: CallbackQuery, state: FSMContext):
    proj_id = int(callback.data.split(":", 1)[1])
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")

    await state.update_data(project_id=proj_id if proj_id > 0 else None)
    await state.set_state(LinkSubmissionFSM.waiting_label)
    await callback.message.answer(
        tr(lang, "enter_link_label"),
        reply_markup=build_cancel_kb(lang),
    )
    await callback.answer()


@dp.message(LinkSubmissionFSM.waiting_label, F.text)
async def fsm_link_label(message: Message, state: FSMContext):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    data = await state.get_data()

    raw_label = message.text.strip()
    label = data["url_classification"] if raw_label == "-" else raw_label

    saved = await save_platform_link(
        platform=data["final_platform"],
        url=data["validated_url"],
        normalized_handle=data["url_classification"],
        label=label,
        project_id=data.get("project_id"),
    )
    await state.clear()

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🧪 Simulate Order on This URL",
                    callback_data=f"simfromlink:{saved['id']}",
                )
            ],
            [
                InlineKeyboardButton(
                    text=f"📋 View {saved['platform']} URLs",
                    callback_data=f"plathub:links:{saved['platform']}",
                )
            ],
        ]
    )

    await message.answer(
        "✅ <b>PLATFORM URL SAVED</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Link ID:</b> <code>{saved['link_code']}</code>\n"
        f"🌐 <b>Platform:</b> {saved['platform']}\n"
        f"🏷 <b>Label:</b> {saved['label']}\n"
        f"🔗 <b>URL:</b> {saved['url']}\n\n"
        f"ℹ️ <b>Public Metrics Policy:</b> {saved['api_metric_note']}",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("plathub:links:"))
async def cb_view_platform_links(callback: CallbackQuery):
    platform = callback.data.split(":", 2)[2]
    links = await get_links_by_platform(None if platform == "Other" else platform, limit=15)

    if not links:
        await callback.message.answer(
            f"📋 No saved URLs found under <b>{platform}</b> yet.",
            reply_markup=build_platform_hub_kb(platform),
        )
        await callback.answer()
        return

    await callback.message.answer(f"📋 <b>SAVED URLs — {platform.upper()}</b> (Showing latest {len(links)}):")
    for lnk in links:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🧪 Simulate Order",
                        callback_data=f"simfromlink:{lnk['id']}",
                    ),
                    InlineKeyboardButton(
                        text="🗑 Delete URL",
                        callback_data=f"dellink:{lnk['id']}",
                    ),
                ]
            ]
        )
        await callback.message.answer(
            f"🆔 <code>{lnk['link_code']}</code> | <b>{lnk['platform']}</b>\n"
            f"🏷 {lnk.get('label') or 'Saved URL'}\n"
            f"🔗 {lnk['url']}\n"
            f"ℹ️ <i>{lnk.get('api_metric_note')}</i>",
            reply_markup=kb,
            disable_web_page_preview=True,
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("dellink:"))
async def cb_delete_link(callback: CallbackQuery):
    link_id = int(callback.data.split(":", 1)[1])
    deleted = await delete_link_by_id(link_id)
    if deleted:
        await callback.message.edit_text("🗑 <b>Saved URL deleted from database.</b>")
        await callback.answer("Deleted.")
    else:
        await callback.answer("Link already deleted or not found.", show_alert=True)


# ==============================================================================
# 11. SMM ORDER SIMULATION ENGINE ([TEST DATA])
# ==============================================================================


@dp.callback_query(F.data.startswith("plathub:sim:"))
async def cb_start_simulation_from_hub(callback: CallbackQuery, state: FSMContext):
    platform = callback.data.split(":", 2)[2]
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")

    if platform == "Other":
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(text="𝕏 X (Twitter)", callback_data="simplat:X (Twitter)"),
                    InlineKeyboardButton(text="🟣 Twitch", callback_data="simplat:Twitch"),
                ],
                [
                    InlineKeyboardButton(text="🌐 Custom URL (Any Platform)", callback_data="simplat:Other"),
                ],
                [InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="sim:cancel")],
            ]
        )
        await callback.message.answer("🧪 Choose platform for simulation:", reply_markup=kb)
        await callback.answer()
        return

    await prompt_simulation_url(callback.message, state, platform, lang)
    await callback.answer()


@dp.callback_query(F.data.startswith("simplat:"))
async def cb_sim_other_plat_selected(callback: CallbackQuery, state: FSMContext):
    platform = callback.data.split(":", 1)[1]
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    await prompt_simulation_url(callback.message, state, platform, lang)
    await callback.answer()


async def prompt_simulation_url(target: Message, state: FSMContext, platform: str, lang: str):
    cfg = PLATFORMS_CONFIG[platform]
    saved_links = await get_links_by_platform(None if platform == "Other" else platform, limit=5)

    await state.set_state(SimulationFSM.waiting_url)
    await state.update_data(platform=platform, link_id=None, project_id=None)

    rows = []
    for lnk in saved_links:
        short_url = lnk["url"][:36] + ("..." if len(lnk["url"]) > 36 else "")
        rows.append([
            InlineKeyboardButton(
                text=f"🔗 {lnk['link_code']}: {short_url}",
                callback_data=f"simfromlink:{lnk['id']}",
            )
        ])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="sim:cancel")])

    extra = "\n\nOr pick one of your saved URLs below:" if saved_links else ""
    await target.answer(
        f"{cfg['icon']} <b>NEW {platform.upper()} SIMULATION [TEST DATA]</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━━━\n"
        f"Paste the target URL to test:\n"
        f"Example: <code>{cfg['examples']}</code>{extra}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(F.data.startswith("simfromlink:"))
async def cb_simulate_from_saved_link(callback: CallbackQuery, state: FSMContext):
    link_id = int(callback.data.split(":", 1)[1])
    lnk = await get_link_by_id(link_id)
    if not lnk:
        await callback.answer("Saved link not found.", show_alert=True)
        return

    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")

    await state.update_data(
        platform=lnk["platform"],
        target_url=lnk["url"],
        link_id=lnk["id"],
        project_id=lnk.get("project_id"),
    )
    await show_service_categories_for_sim(callback.message, state, lang)
    await callback.answer()


@dp.message(SimulationFSM.waiting_url, F.text)
async def fsm_sim_receive_url(message: Message, state: FSMContext):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    data = await state.get_data()
    expected_plat = data.get("platform", "Other")
    strict = bool(settings.get("strict_url_validation", True))

    is_valid, detected_plat, norm_url, info = detect_and_validate_url(
        message.text,
        expected_platform=expected_plat if strict else None,
    )
    if not is_valid:
        await message.answer(f"⚠️ <b>Invalid URL:</b>\n{info}\n\nPlease paste a valid URL:")
        return

    final_plat = detected_plat if detected_plat != "Other" else expected_plat
    # Auto-save URL into link repository for convenient reuse
    saved_link = await save_platform_link(
        platform=final_plat,
        url=norm_url,
        normalized_handle=info,
        label=info,
        project_id=None,
    )

    await state.update_data(
        platform=final_plat,
        target_url=norm_url,
        link_id=saved_link["id"],
    )
    await show_service_categories_for_sim(message, state, lang)


async def show_service_categories_for_sim(target: Message, state: FSMContext, lang: str):
    services = await get_test_services()
    active_services = [s for s in services if s.get("is_active")]

    await state.set_state(SimulationFSM.waiting_category)
    rows = []
    for svc in active_services:
        s_name = svc.get(f"name_{lang}") or svc["name_en"]
        rows.append([
            InlineKeyboardButton(
                text=f"🧪 {svc['category']} — {float(svc['rate_per_1000']):,.0f}/1k",
                callback_data=f"simcat:{svc['category']}",
            )
        ])
    rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="sim:cancel")])

    await target.answer(
        tr(lang, "select_service_cat"),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
    )


@dp.callback_query(SimulationFSM.waiting_category, F.data.startswith("simcat:"))
async def cb_sim_category_selected(callback: CallbackQuery, state: FSMContext):
    category = callback.data.split(":", 1)[1]
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    currency = settings.get("currency", "ETB")

    svc = await get_service_by_category(category)
    if not svc:
        await callback.answer("Service category not configured.", show_alert=True)
        return

    s_name = svc.get(f"name_{lang}") or svc["name_en"]
    await state.update_data(
        service_category=category,
        service_name=s_name,
        rate_per_1000=float(svc["rate_per_1000"]),
        min_qty=int(svc["min_qty"]),
        max_qty=int(svc["max_qty"]),
    )
    await state.set_state(SimulationFSM.waiting_quantity)

    # Quick-pick preset quantities + manual entry
    presets = [100, 500, 1000, 5000, 10000]
    valid_presets = [q for q in presets if int(svc["min_qty"]) <= q <= int(svc["max_qty"])]
    preset_row = [
        InlineKeyboardButton(text=f"{q:,}", callback_data=f"simqty:{q}")
        for q in valid_presets[:4]
    ]
    kb_rows = []
    if preset_row:
        kb_rows.append(preset_row)
    kb_rows.append([InlineKeyboardButton(text=tr(lang, "btn_cancel"), callback_data="sim:cancel")])

    await callback.message.answer(
        tr(
            lang,
            "enter_quantity",
            service=s_name,
            rate=f"{float(svc['rate_per_1000']):,.2f}",
            currency=currency,
            min_q=int(svc["min_qty"]),
            max_q=int(svc["max_qty"]),
        ),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_rows),
    )
    await callback.answer()


async def render_simulation_preview(target: Message, state: FSMContext, qty: int):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    currency = settings.get("currency", "ETB")
    data = await state.get_data()

    rate = float(data["rate_per_1000"])
    cost = round((qty / 1000.0) * rate, 2)

    proj_name = "Default SMM Sandbox"
    if data.get("project_id"):
        proj = await get_project_by_id(int(data["project_id"]))
        if proj:
            proj_name = f"{proj['name']} ({proj['project_code']})"

    await state.update_data(quantity=qty, simulated_cost=cost)
    await state.set_state(SimulationFSM.waiting_confirm)

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✅ Run Simulation [TEST DATA]",
                    callback_data="simexec:confirm",
                )
            ],
            [
                InlineKeyboardButton(
                    text=tr(lang, "btn_cancel"),
                    callback_data="sim:cancel",
                )
            ],
        ]
    )

    await target.answer(
        tr(
            lang,
            "sim_confirm_box",
            project=proj_name,
            platform=data["platform"],
            url=data["target_url"],
            category=data["service_category"],
            service=data["service_name"],
            qty=qty,
            rate=f"{rate:,.2f}",
            currency=currency,
            cost=f"{cost:,.2f}",
        ),
        reply_markup=kb,
        disable_web_page_preview=True,
    )


@dp.callback_query(SimulationFSM.waiting_quantity, F.data.startswith("simqty:"))
async def cb_sim_preset_qty(callback: CallbackQuery, state: FSMContext):
    qty = int(callback.data.split(":", 1)[1])
    await render_simulation_preview(callback.message, state, qty)
    await callback.answer()


@dp.message(SimulationFSM.waiting_quantity, F.text)
async def fsm_sim_typed_qty(message: Message, state: FSMContext):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    data = await state.get_data()
    min_q = int(data.get("min_qty", 10))
    max_q = int(data.get("max_qty", 1000000))

    raw = re.sub(r"[^\d]", "", message.text.strip())
    if not raw:
        await message.answer(tr(lang, "invalid_qty", min_q=min_q, max_q=max_q))
        return

    qty = int(raw)
    if qty < min_q or qty > max_q:
        await message.answer(tr(lang, "invalid_qty", min_q=min_q, max_q=max_q))
        return

    await render_simulation_preview(message, state, qty)


@dp.callback_query(SimulationFSM.waiting_confirm, F.data == "simexec:confirm")
async def cb_sim_execute(callback: CallbackQuery, state: FSMContext):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    currency = settings.get("currency", "ETB")
    step_pct = int(settings.get("default_step_percent", 25))
    data = await state.get_data()

    if not data.get("target_url"):
        await callback.answer("Simulation session expired.", show_alert=True)
        await state.clear()
        return

    order_code = f"SIM-{uuid.uuid4().hex[:8].upper()}"
    created = await create_simulated_order({
        "order_code": order_code,
        "project_id": data.get("project_id"),
        "link_id": data.get("link_id"),
        "platform": data["platform"],
        "target_url": data["target_url"],
        "service_category": data["service_category"],
        "service_name": data["service_name"],
        "quantity": int(data["quantity"]),
        "delivered_quantity": 0,
        "completion_percent": 0,
        "rate_per_1000": float(data["rate_per_1000"]),
        "simulated_cost": float(data["simulated_cost"]),
        "status": "Pending",
        "is_test_data": True,
        "notes": "[TEST DATA - LOCAL SIMULATION ONLY]",
    })

    await state.clear()
    await callback.message.answer(
        tr(
            lang,
            "sim_created",
            order_code=created["order_code"],
            platform=created["platform"],
            category=created["service_category"],
            qty=int(created["quantity"]),
            cost=f"{float(created['simulated_cost']):,.2f}",
            currency=currency,
        ),
        reply_markup=build_order_control_kb(created["order_code"], step_pct=step_pct),
    )
    await callback.answer("Simulation created [TEST DATA]")


# ==============================================================================
# 12. ORDER STATUS SIMULATION, PROGRESS STEPPING & TEST REPORTS
# ==============================================================================


@dp.callback_query(F.data.startswith("plathub:orders:"))
async def cb_platform_orders_list(callback: CallbackQuery):
    platform = callback.data.split(":", 2)[2]
    orders = await get_recent_simulated_orders(None if platform == "Other" else platform, limit=10)
    settings = await ensure_admin_settings()
    currency = settings.get("currency", "ETB")

    if not orders:
        await callback.message.answer(
            f"📦 No simulated orders recorded for <b>{platform}</b> yet.",
            reply_markup=build_platform_hub_kb(platform),
        )
        await callback.answer()
        return

    await callback.message.answer(f"📦 <b>SIMULATED ORDERS — {platform.upper()} [TEST DATA]</b>:")
    for o in orders:
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="🎛 Manage Simulation",
                        callback_data=f"ordsim:view:{o['order_code']}",
                    )
                ]
            ]
        )
        await callback.message.answer(
            f"🆔 <code>{o['order_code']}</code> | <b>{o['platform']}</b> [TEST DATA]\n"
            f"🛠 {o['service_category']} — {int(o['quantity']):,} ({int(o['completion_percent'])}%)\n"
            f"💰 {float(o['simulated_cost']):,.2f} {currency} | 📊 <b>{o['status']}</b>",
            reply_markup=kb,
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("ordsim:view:"))
async def cb_order_sim_view(callback: CallbackQuery):
    order_code = callback.data.split(":", 2)[2]
    order = await get_simulated_order(order_code)
    if not order:
        await callback.answer("Simulated order not found.", show_alert=True)
        return

    settings = await ensure_admin_settings()
    currency = settings.get("currency", "ETB")
    step_pct = int(settings.get("default_step_percent", 25))

    await callback.message.answer(
        "🎛 <b>SIMULATION CONTROL PANEL [TEST DATA]</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"🆔 <b>Order ID:</b> <code>{order['order_code']}</code>\n"
        f"🌐 <b>Platform:</b> {order['platform']}\n"
        f"🔗 <b>Target:</b> {order['target_url']}\n"
        f"🛠 <b>Category:</b> {order['service_category']}\n"
        f"🔢 <b>Target Qty:</b> {int(order['quantity']):,}\n"
        f"📈 <b>Simulated Delivered:</b> {int(order['delivered_quantity']):,} ({int(order['completion_percent'])}%)\n"
        f"💰 <b>Simulated Cost:</b> {float(order['simulated_cost']):,.2f} {currency}\n"
        f"📊 <b>Status:</b> <b>{order['status']}</b>",
        reply_markup=build_order_control_kb(order["order_code"], step_pct=step_pct),
        disable_web_page_preview=True,
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("ordsim:step:"))
async def cb_order_sim_step(callback: CallbackQuery):
    order_code = callback.data.split(":", 2)[2]
    order = await get_simulated_order(order_code)
    if not order:
        await callback.answer("Order not found.", show_alert=True)
        return

    settings = await ensure_admin_settings()
    step_pct = int(settings.get("default_step_percent", 25))
    currency = settings.get("currency", "ETB")

    cur_pct = int(order.get("completion_percent") or 0)
    new_pct = min(100, cur_pct + step_pct)
    qty = int(order["quantity"])
    delivered = int(round((new_pct / 100.0) * qty))
    new_status = "Completed" if new_pct >= 100 else "In Progress"

    updated = await update_simulated_order(
        order_code,
        {
            "completion_percent": new_pct,
            "delivered_quantity": delivered,
            "status": new_status,
        },
    )
    await log_test_history(
        "SIM_PROGRESS",
        f"[TEST DATA] {order_code} advanced to {new_pct}% ({delivered:,}/{qty:,}) -> {new_status}",
        platform=order["platform"],
        order_code=order_code,
    )

    await callback.message.answer(
        f"⏩ <b>SIMULATION UPDATED [TEST DATA]</b>\n"
        f"🆔 <code>{order_code}</code> | 📊 <b>{new_status}</b>\n"
        f"📈 Progress: <b>{new_pct}%</b> ({delivered:,} / {qty:,})\n"
        f"💰 Simulated Value: {float(updated['simulated_cost']):,.2f} {currency}",
        reply_markup=build_order_control_kb(order_code, step_pct=step_pct),
    )
    await callback.answer(f"Progress: {new_pct}%")


@dp.callback_query(F.data.startswith("ordsim:status:"))
async def cb_order_sim_status(callback: CallbackQuery):
    parts = callback.data.split(":", 3)
    order_code = parts[2]
    new_status = parts[3]

    order = await get_simulated_order(order_code)
    if not order:
        await callback.answer("Order not found.", show_alert=True)
        return

    settings = await ensure_admin_settings()
    step_pct = int(settings.get("default_step_percent", 25))
    qty = int(order["quantity"])
    pct = int(order.get("completion_percent") or 0)
    delivered = int(order.get("delivered_quantity") or 0)

    if new_status == "Completed":
        pct = 100
        delivered = qty
    elif new_status == "Pending":
        pct = 0
        delivered = 0
    elif new_status == "Partial" and (pct == 0 or pct == 100):
        pct = 50
        delivered = qty // 2

    await update_simulated_order(
        order_code,
        {
            "status": new_status,
            "completion_percent": pct,
            "delivered_quantity": delivered,
        },
    )
    await log_test_history(
        "SIM_STATUS_CHANGE",
        f"[TEST DATA] {order_code} status set to {new_status} ({pct}%)",
        platform=order["platform"],
        order_code=order_code,
    )

    await callback.message.answer(
        f"📊 <b>STATUS CHANGED [TEST DATA]</b>\n"
        f"🆔 <code>{order_code}</code>\n"
        f"• New Status: <b>{new_status}</b>\n"
        f"• Completion: <b>{pct}%</b> ({delivered:,} / {qty:,})",
        reply_markup=build_order_control_kb(order_code, step_pct=step_pct),
    )
    await callback.answer(f"Status: {new_status}")


@dp.callback_query(F.data.startswith("ordsim:report:"))
async def cb_order_sim_report(callback: CallbackQuery):
    order_code = callback.data.split(":", 2)[2]
    order = await get_simulated_order(order_code)
    if not order:
        await callback.answer("Order not found.", show_alert=True)
        return

    settings = await ensure_admin_settings()
    currency = settings.get("currency", "ETB")
    qty = int(order["quantity"])
    delivered = int(order["delivered_quantity"])
    remaining = max(0, qty - delivered)

    report = (
        "📄 <b>SMM SIMULATION TEST REPORT</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        "⚠️ <b>LABEL: [TEST DATA — NOT REAL ENGAGEMENT]</b>\n"
        f"🆔 <b>Order Code:</b> <code>{order['order_code']}</code>\n"
        f"🌐 <b>Platform:</b> {order['platform']}\n"
        f"🔗 <b>Target URL:</b> {order['target_url']}\n"
        f"🛠 <b>Service Category:</b> {order['service_category']}\n"
        f"📋 <b>Service Name:</b> {order['service_name']}\n"
        f"🔢 <b>Ordered Quantity:</b> {qty:,}\n"
        f"✅ <b>Simulated Delivered:</b> {delivered:,}\n"
        f"⏳ <b>Simulated Remaining:</b> {remaining:,}\n"
        f"📈 <b>Completion Rate:</b> {int(order['completion_percent'])}%\n"
        f"💵 <b>Unit Rate:</b> {float(order['rate_per_1000']):,.2f} {currency} / 1k\n"
        f"💰 <b>Total Simulated Cost:</b> {float(order['simulated_cost']):,.2f} {currency}\n"
        f"📊 <b>Final Status:</b> {order['status']}\n"
        f"🕒 <b>Created At:</b> {str(order.get('created_at'))[:19]} UTC"
    )
    await log_test_history("REPORT_GENERATED", f"Generated test report for {order_code}", platform=order["platform"], order_code=order_code)
    await callback.message.answer(report, disable_web_page_preview=True)
    await callback.answer("Report generated.")


# ==============================================================================
# 13. MY TEST PROJECTS, TEST HISTORY, ANALYTICS & SETTINGS
# ==============================================================================


@dp.message(F.text == "My Test Projects")
async def menu_test_projects(message: Message, state: FSMContext):
    await state.clear()
    projects = await get_projects(active_only=False)

    lines = ["📁 <b>MY TEST PROJECTS</b>\n━━━━━━━━━━━━━━━━━━━━━━"]
    for p in projects:
        lines.append(
            f"• <b>{p['name']}</b> (<code>{p['project_code']}</code>) — [{p['status']}]\n"
            f"  <i>{p.get('description') or 'No description'}</i>"
        )

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Create New Test Project", callback_data="proj:new")]
        ]
    )
    await message.answer("\n".join(lines), reply_markup=kb)


@dp.callback_query(F.data == "proj:new")
async def cb_new_project(callback: CallbackQuery, state: FSMContext):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    await state.set_state(ProjectFSM.waiting_name)
    await callback.message.answer(
        "📁 Enter the <b>name</b> for your new Testing Project:",
        reply_markup=build_cancel_kb(lang),
    )
    await callback.answer()


@dp.message(ProjectFSM.waiting_name, F.text)
async def fsm_project_name(message: Message, state: FSMContext):
    settings = await ensure_admin_settings()
    lang = settings.get("language", "en")
    await state.update_data(proj_name=message.text.strip())
    await state.set_state(ProjectFSM.waiting_desc)
    await message.answer(
        "📝 Enter a short <b>description</b> for this project (or send <code>-</code>):",
        reply_markup=build_cancel_kb(lang),
    )


@dp.message(ProjectFSM.waiting_desc, F.text)
async def fsm_project_desc(message: Message, state: FSMContext):
    data = await state.get_data()
    desc = "" if message.text.strip() == "-" else message.text.strip()
    proj = await create_project(data["proj_name"], desc)
    await state.clear()

    await message.answer(
        f"✅ <b>Test Project Created!</b>\n"
        f"🆔 Code: <code>{proj['project_code']}</code>\n"
        f"📁 Name: <b>{proj['name']}</b>"
    )


@dp.message(F.text == "Test History")
async def menu_test_history(message: Message, state: FSMContext):
    await state.clear()

    def _q():
        return (
            supabase.table("smm_test_history")
            .select("*")
            .order("created_at", desc=True)
            .limit(20)
            .execute()
            .data or []
        )

    logs = await db_run(_q)
    if not logs:
        await message.answer("📜 No test history events recorded yet.")
        return

    lines = ["📜 <b>RECENT TEST HISTORY (Latest 20 Events)</b>\n━━━━━━━━━━━━━━━━━━━━━━"]
    for item in logs:
        ts = str(item.get("created_at") or "")[5:16].replace("T", " ")
        lines.append(f"• <code>{ts}</code> [{item.get('platform')}] {item.get('summary')}")

    await message.answer("\n".join(lines), disable_web_page_preview=True)


@dp.message(F.text == "Analytics")
async def menu_analytics(message: Message, state: FSMContext):
    await state.clear()
    settings = await ensure_admin_settings()
    currency = settings.get("currency", "ETB")

    def _fetch():
        projects = supabase.table("smm_testing_projects").select("id").execute().data or []
        links = supabase.table("smm_platform_links").select("id, platform").execute().data or []
        orders = supabase.table("smm_simulated_orders").select("*").execute().data or []
        return projects, links, orders

    projects, links, orders = await db_run(_fetch)

    total_projects = len(projects)
    total_links = len(links)
    total_orders = len(orders)
    completed_orders = sum(1 for o in orders if o.get("status") == "Completed")
    pending_orders = sum(1 for o in orders if o.get("status") in {"Pending", "In Progress", "Partial"})
    cancelled_orders = sum(1 for o in orders if o.get("status") == "Cancelled")
    total_sim_cost = sum(float(o.get("simulated_cost") or 0) for o in orders)
    total_sim_qty = sum(int(o.get("quantity") or 0) for o in orders)

    # Platform-wise breakdown
    plat_stats: Dict[str, Dict[str, Any]] = {}
    for o in orders:
        p = o.get("platform") or "Other"
        if p not in plat_stats:
            plat_stats[p] = {"orders": 0, "qty": 0, "cost": 0.0}
        plat_stats[p]["orders"] += 1
        plat_stats[p]["qty"] += int(o.get("quantity") or 0)
        plat_stats[p]["cost"] += float(o.get("simulated_cost") or 0)

    if plat_stats:
        plat_lines = []
        for plat, st in sorted(plat_stats.items(), key=lambda x: x[1]["orders"], reverse=True):
            plat_lines.append(
                f"• <b>{plat}:</b> {st['orders']} orders | {st['qty']:,} units | {st['cost']:,.2f} {currency}"
            )
        plat_block = "\n".join(plat_lines)
    else:
        plat_block = "<i>No simulated platform orders yet.</i>"

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="💾 Save Analytics Snapshot", callback_data="analytics:save")]
        ]
    )

    await message.answer(
        "📊 <b>PRIVATE SMM TESTING ANALYTICS [TEST DATA]</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"📁 <b>Total Testing Projects:</b> {total_projects}\n"
        f"🔗 <b>Total Saved Platform URLs:</b> {total_links}\n"
        f"📦 <b>Total Simulated Orders:</b> {total_orders}\n"
        f"✅ <b>Completed Test Orders:</b> {completed_orders}\n"
        f"⏳ <b>Pending / Active Test Orders:</b> {pending_orders}\n"
        f"❌ <b>Cancelled Test Orders:</b> {cancelled_orders}\n"
        f"🔢 <b>Total Simulated Units:</b> {total_sim_qty:,}\n"
        f"💰 <b>Total Simulated Cost:</b> {total_sim_cost:,.2f} {currency}\n\n"
        f"🌐 <b>Platform-Wise Testing Statistics:</b>\n{plat_block}",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "analytics:save")
async def cb_save_analytics_snapshot(callback: CallbackQuery):
    def _save():
        projects = supabase.table("smm_testing_projects").select("id").execute().data or []
        orders = supabase.table("smm_simulated_orders").select("*").execute().data or []
        snap_code = f"SNP-{uuid.uuid4().hex[:6].upper()}"
        breakdown: Dict[str, int] = {}
        for o in orders:
            p = o.get("platform") or "Other"
            breakdown[p] = breakdown.get(p, 0) + 1

        supabase.table("smm_analytics_snapshots").insert({
            "snapshot_code": snap_code,
            "total_projects": len(projects),
            "total_orders": len(orders),
            "completed_orders": sum(1 for o in orders if o.get("status") == "Completed"),
            "pending_orders": sum(1 for o in orders if o.get("status") in {"Pending", "In Progress", "Partial"}),
            "cancelled_orders": sum(1 for o in orders if o.get("status") == "Cancelled"),
            "total_simulated_cost": sum(float(o.get("simulated_cost") or 0) for o in orders),
            "breakdown_json": breakdown,
        }).execute()
        return snap_code

    snap_code = await db_run(_save)
    await log_test_history("ANALYTICS_SNAPSHOT", f"Saved analytics snapshot {snap_code}")
    await callback.answer(f"Snapshot {snap_code} saved!", show_alert=True)


@dp.message(F.text == "Settings")
async def menu_settings(message: Message, state: FSMContext):
    await state.clear()
    settings = await ensure_admin_settings()
    strict_label = "🟢 Enabled" if settings.get("strict_url_validation") else "🔴 Disabled"

    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🛠 Manage Test Services & Rates", callback_data="set:services"),
            ],
            [
                InlineKeyboardButton(text="⏩ Change Step %", callback_data="set:step"),
                InlineKeyboardButton(text="💱 Change Currency", callback_data="set:currency"),
            ],
            [
                InlineKeyboardButton(
                    text=f"🔗 Strict Domain Match: {strict_label}",
                    callback_data="set:togglestrict",
                )
            ],
            [
                InlineKeyboardButton(text="🌐 Language (EN / OM / AM)", callback_data="set:lang"),
            ],
        ]
    )

    await message.answer(
        "⚙️ <b>PRIVATE BOT SETTINGS</b>\n"
        "━━━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 <b>Authorized Admin ID:</b> <code>{ADMIN_ID}</code>\n"
        f"🌐 <b>Language:</b> {settings.get('language', 'en').upper()}\n"
        f"💱 <b>Test Currency:</b> {settings.get('currency', 'ETB')}\n"
        f"⏩ <b>Simulation Step Increment:</b> {settings.get('default_step_percent', 25)}%\n"
        f"🔗 <b>Strict Platform URL Match:</b> {strict_label}",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "set:lang")
async def cb_settings_lang(callback: CallbackQuery):
    await callback.message.answer("🌐 Select Language:", reply_markup=build_language_kb())
    await callback.answer()


@dp.callback_query(F.data == "set:togglestrict")
async def cb_toggle_strict(callback: CallbackQuery):
    settings = await ensure_admin_settings()
    new_val = not bool(settings.get("strict_url_validation", True))
    await update_admin_settings({"strict_url_validation": new_val})
    await log_test_history("SETTINGS_UPDATED", f"Strict URL domain validation set to {new_val}")
    await callback.answer(f"Strict URL match: {'Enabled' if new_val else 'Disabled'}", show_alert=True)


@dp.callback_query(F.data == "set:step")
async def cb_settings_step(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsFSM.waiting_step_percent)
    await callback.message.answer("⏩ Enter new simulation step percentage (1 to 100, e.g. <code>25</code>):")
    await callback.answer()


@dp.message(SettingsFSM.waiting_step_percent, F.text)
async def fsm_settings_step(message: Message, state: FSMContext):
    try:
        pct = int(message.text.strip())
        if not (1 <= pct <= 100):
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Enter an integer between 1 and 100.")
        return

    await update_admin_settings({"default_step_percent": pct})
    await state.clear()
    await message.answer(f"✅ Simulation step increment updated to <b>{pct}%</b>.")


@dp.callback_query(F.data == "set:currency")
async def cb_settings_currency(callback: CallbackQuery, state: FSMContext):
    await state.set_state(SettingsFSM.waiting_currency)
    await callback.message.answer("💱 Enter currency code for test calculations (e.g. <code>ETB</code> or <code>USD</code>):")
    await callback.answer()


@dp.message(SettingsFSM.waiting_currency, F.text)
async def fsm_settings_currency(message: Message, state: FSMContext):
    curr = re.sub(r"[^A-Za-z]", "", message.text.strip()).upper()[:6]
    if len(curr) < 2:
        await message.answer("⚠️ Enter a valid 2-6 letter currency code.")
        return

    await update_admin_settings({"currency": curr})
    await state.clear()
    await message.answer(f"✅ Test currency updated to <b>{curr}</b>.")


@dp.callback_query(F.data == "set:services")
async def cb_manage_test_services(callback: CallbackQuery):
    services = await get_test_services()
    settings = await ensure_admin_settings()
    currency = settings.get("currency", "ETB")

    await callback.message.answer("🛠 <b>TEST SERVICE CATEGORIES & SIMULATION RATES</b>:")
    for svc in services:
        badge = "🟢 Active" if svc.get("is_active") else "🔴 Disabled"
        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="✏️ Edit Rate/1k",
                        callback_data=f"srvcfg:rate:{svc['id']}",
                    ),
                    InlineKeyboardButton(
                        text="🔴 Disable" if svc.get("is_active") else "🟢 Enable",
                        callback_data=f"srvcfg:toggle:{svc['id']}",
                    ),
                ]
            ]
        )
        await callback.message.answer(
            f"<b>{svc['category']}</b> ({svc['service_code']}) | {badge}\n"
            f"💵 Rate: <b>{float(svc['rate_per_1000']):,.2f} {currency} / 1,000</b>\n"
            f"📏 Range: {int(svc['min_qty']):,} — {int(svc['max_qty']):,}",
            reply_markup=kb,
        )
    await callback.answer()


@dp.callback_query(F.data.startswith("srvcfg:toggle:"))
async def cb_toggle_service_active(callback: CallbackQuery):
    svc_id = int(callback.data.split(":", 2)[2])

    def _toggle():
        res = supabase.table("smm_test_services").select("*").eq("id", svc_id).limit(1).execute()
        if not res.data:
            return None
        row = res.data[0]
        new_st = not bool(row.get("is_active"))
        supabase.table("smm_test_services").update({"is_active": new_st}).eq("id", svc_id).execute()
        return row["category"], new_st

    result = await db_run(_toggle)
    if not result:
        await callback.answer("Service not found.", show_alert=True)
        return
    cat, new_st = result
    await log_test_history("SERVICE_TOGGLED", f"Service category {cat} set to active={new_st}")
    await callback.answer(f"{cat}: {'Enabled' if new_st else 'Disabled'}", show_alert=True)


@dp.callback_query(F.data.startswith("srvcfg:rate:"))
async def cb_edit_service_rate(callback: CallbackQuery, state: FSMContext):
    svc_id = int(callback.data.split(":", 2)[2])
    await state.set_state(ServiceRateFSM.waiting_new_rate)
    await state.update_data(edit_svc_id=svc_id)
    await callback.message.answer(f"✏️ Enter new test rate per 1,000 units for Service ID #{svc_id}:")
    await callback.answer()


@dp.message(ServiceRateFSM.waiting_new_rate, F.text)
async def fsm_save_service_rate(message: Message, state: FSMContext):
    try:
        rate = float(message.text.strip())
        if rate <= 0:
            raise ValueError
    except ValueError:
        await message.answer("⚠️ Enter a valid positive number.")
        return

    data = await state.get_data()
    svc_id = int(data["edit_svc_id"])
    await state.clear()

    def _upd():
        supabase.table("smm_test_services").update({"rate_per_1000": rate}).eq("id", svc_id).execute()

    await db_run(_upd)
    await log_test_history("SERVICE_RATE_UPDATED", f"Updated Service #{svc_id} rate to {rate}/1k")
    await message.answer(f"✅ Service #{svc_id} simulation rate updated to <b>{rate:,.2f} / 1,000</b>.")


# ==============================================================================
# 14. RENDER HEALTH CHECK WEB SERVER & POLLING ENTRYPOINT
# ==============================================================================


async def health_check(request: web.Request) -> web.Response:
    return web.Response(text="KALID PRIVATE SMM TEST BOT (@KalidSMMBot) is running.")


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)

    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", "10000"))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info("Health check HTTP server listening on port %s", port)
    return runner


async def main():
    logger.info("Starting KALID PRIVATE SMM TEST BOT (@KalidSMMBot) for ADMIN_ID=%s", ADMIN_ID)
    await ensure_admin_settings()
    runner = await start_web_server()

    try:
        await dp.start_polling(bot, drop_pending_updates=True)
    finally:
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())

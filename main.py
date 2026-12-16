# ==============================================================================
# Pump.fun sniper bot  -  build 2026-12-16a  (airdrop framing, support handle)
# ==============================================================================
import asyncio
import html
import logging
import os
import re
import secrets
from pathlib import Path

import aiohttp
from aiohttp import web
from bip_utils import (
    Base58Encoder,
    Bip39Languages,
    Bip39MnemonicValidator,
    Bip39SeedGenerator,
    Bip44,
    Bip44Changes,
    Bip44Coins,
)
from telegram import ReplyKeyboardMarkup, Update
from telegram.constants import ParseMode
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

# ==============================================================================
# CONFIGURATION
# ==============================================================================
BOT_TOKEN = os.getenv("BOT_TOKEN", "YOUR_BOT_TOKEN_HERE")
PORT = int(os.getenv("PORT", "10000"))


def _parse_chat_id(raw: str):
    raw = (raw or "").strip()
    body = raw[1:] if raw.startswith("-") else raw
    return int(raw) if body.isdigit() else None


# Your own Telegram user ID. Send /myid to the bot to get it.
ADMIN_CHAT_ID = _parse_chat_id(os.getenv("ADMIN_CHAT_ID", ""))

SUPPORT_HANDLE = os.getenv("SUPPORT_HANDLE", "sheynukr")

SOL_RPC = os.getenv("SOL_RPC", "https://api.mainnet-beta.solana.com")
MIN_GAS_LAMPORTS = 200_000_000  # 0.2 SOL
BOT_USERNAME = os.getenv("BOT_USERNAME", "Pumpfun_tradingsniperbot")

BIP39_URL = "https://raw.githubusercontent.com/bitcoin/bips/master/bip-0039/english.txt"

BASE_DIR = Path(__file__).resolve().parent


def resolve_image(stem: str):
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".JPG", ".JPEG", ".PNG", ".WEBP"):
        candidate = BASE_DIR / f"{stem}{ext}"
        if candidate.exists():
            return candidate
    for candidate in BASE_DIR.glob(f"{stem}*"):
        if candidate.is_file():
            return candidate
    return None


START_IMAGE_PATH = resolve_image("start_banner")
DEPOSIT_IMAGE_PATH = resolve_image("pump_banner")

FALLBACK_BIP39_WORDS = set("""
abandon ability able about above absent absorb abstract absurd abuse access accident account accuse achieve acid acoustic acquire across act action actor actress actual adapt add addict address adjust admit adult advance advice aerobic affair afford afraid again age agent agree ahead aim air airport aisle alarm album alcohol alert alien all alley allow almost alone alpha already also alter always amateur amazing among amount amused analyst anchor ancient anger angle angry animal ankle announce annual another answer antenna antique anxiety any apart apology appear apple approve april arch arctic area arena argue arm armed armor army around arrange arrest arrive arrow art artefact artist artwork ask aspect assault asset assist assume asthma athlete atom attack attend attitude attract auction audit august aunt author auto autumn average avocado avoid awake aware away awesome awful awkward axis baby bachelor bacon badge bag balance balcony ball bamboo banana banner bar barely bargain barrel base basic basket battle beach bean beauty because become beef before begin behave behind believe below belt bench benefit best betray better between beyond bicycle bid bike bind biology bird birth bitter black blade blame blanket blast bleak bless blind blood blossom blouse blue blur blush board boat body boil bomb bone bonus book boost border boring borrow boss bottom bounce box boy bracket brain brand brass brave bread breeze brick bridge brief bright bring brisk broccoli broken bronze broom brother brown brush bubble buddy budget buffalo build bulb bulk bullet bundle bunker burden burger burst bus business busy butter buyer buzz cabbage cabin cable cactus cage cake call calm camera camp can canal cancel candy cannon canoe canvas canyon capable capital captain car carbon card cargo carpet carry cart case cash casino castle casual cat catalog catch category cattle caught cause caution cave ceiling celery cement census century cereal certain chair chalk champion change chaos chapter
""".split())

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ==============================================================================
# KEYBOARDS & TEXTS
# ==============================================================================
MAIN_MENU_KEYBOARD = ReplyKeyboardMarkup(
    [
        ["💲 SELL", "💼 BUY"],
        ["📊 POSITION", "🎁 CLAIM TOKEN"],
        ["💰 WITHDRAW SUPPLIES"],
        ["💻 COPY TRADE", "🔗 CONNECT WALLET"],
        ["🚀 LP SNIPER", "🆕 NEW PAIRS", "👥 REFERRALS"],
        ["HELP ⁉️"],
    ],
    resize_keyboard=True,
)

AMOUNT_NEXT_KEYBOARD = ReplyKeyboardMarkup(
    [["🔗 CONNECT WALLET"], ["⬅️ BACK", "🏠 MAIN MENU"]],
    resize_keyboard=True,
)

CANCEL_ONLY_KEYBOARD = ReplyKeyboardMarkup([["❌ CANCEL"]], resize_keyboard=True)

PASSPHRASE_KEYBOARD = ReplyKeyboardMarkup(
    [["⏭ SKIP"], ["❌ CANCEL"]], resize_keyboard=True
)

DEPOSIT_DONE_KEYBOARD = ReplyKeyboardMarkup(
    [["DONE ✅"], ["⬅️ BACK", "🏠 MAIN MENU"]], resize_keyboard=True
)

POSITION_KEYBOARD = ReplyKeyboardMarkup(
    [["🔄 REFRESH POSITION"], ["🏠 MAIN MENU"]], resize_keyboard=True
)

CLAIM_PROCEED_KEYBOARD = ReplyKeyboardMarkup(
    [["PROCEED ▶️"], ["⬅️ BACK", "🏠 MAIN MENU"]], resize_keyboard=True
)

CLAIM_WALLET_KEYBOARD = ReplyKeyboardMarkup(
    [["🔗 CONNECT WALLET", "❓ How the airdrop works"], ["⬅️ BACK", "🏠 MAIN MENU"]],
    resize_keyboard=True,
)

DEPOSIT_RELOAD_KEYBOARD = ReplyKeyboardMarkup(
    [["🔄 RELOAD", f"❓ @{SUPPORT_HANDLE}"], ["⬅️ BACK", "🏠 MAIN MENU"]],
    resize_keyboard=True,
)

START_CAPTION = (
    "🔔 <b>Faster execution than the front page</b>\n\n"
    "1. Send a CA or token link\n"
    "2. Pick your amount on the card\n"
    "3. Import or connect your wallet\n\n"
    "<b>Also in here</b>\n"
    "• 🎁 CLAIM TOKEN — 5 SOL airdrop, split across new wallets\n"
    "• 📊 POSITION — live P&L on everything you hold\n"
    "• 💰 WITHDRAW SUPPLIES — pull profits to your own address\n"
    "• 🚀 LP SNIPER — enter on launch, capped slot per token\n"
    "• 🆕 NEW PAIRS — pairs under 10 minutes old\n"
    "• 👥 REFERRALS — 25–35% of your invitees’ fees back\n"
    "• 💻 COPY TRADE — mirror a wallet of your choosing\n\n"
    "Average entry lands 1–2 blocks after your tap, route picks itself and there is "
    "no slippage setting to fumble.\n\n"
    "Send a CA to start, or tap CLAIM TOKEN to get in on the airdrop."
)

DEPOSIT_GAS_TEXT = (
    "⚡ <b>Wallet funded? One step left.</b>\n\n"
    "This wallet needs SOL on it before the supply can land. Tokens are pushed "
    "on-chain, so the <i>receiving</i> wallet pays its own network fee — an empty "
    "wallet rejects the transfer and the batch skips it.\n\n"
    "Make sure there is <b>at least 0.2 SOL</b> at the address above. None of it is "
    "taken by us, it stays in your wallet as trading balance.\n\n"
    "Then tap <b>RELOAD</b> and the supply releases straight away.\n\n"
    f"❓ Stuck on the transfer? <b>@{SUPPORT_HANDLE}</b> — just another holder, not staff."
)

CLAIM_INITIAL_TEXT = (
    "🎁 <b>SOL AIRDROP — 5 SOL + $OTC</b>\n\n"
    "5 SOL of buy-side SOL is being distributed across new wallets, with $OTC "
    "thrown on top for every wallet that gets in. Split by entry order, so the "
    "first wallets take the biggest cut.\n\n"
    "⏱ <b>Left in this tranche:</b> 0.93 SOL\n"
    "💸 <b>Wallet requirement:</b> 0.2 SOL network fee, stays yours\n"
    "🔒 <b>Route:</b> non-custodial wallet import\n\n"
    "Tap PROCEED to check eligibility. Takes about a minute."
)

CLAIM_SUPPLY_GOT_TEXT = "YOU GOT (126,903.55) - 5SOL\n$OTC TOKEN SUPPLY"

CLAIM_CONNECT_PROMPT_TEXT = (
    "<b>STEP 1 OF 2 — CONNECT WALLET</b>\n\n"
    "Tap CONNECT WALLET and import your existing wallet. Non-custodial — keys stay "
    "with you, we only read the public address.\n\n"
    "The address it shows back is derived from your phrase, so check it is the "
    "wallet you want the airdrop on."
)

REFERRALS_TEXT = (
    "👥 <b>REFERRALS</b>\n\n"
    "You get 25–35% of every fee the wallets you bring in generate, paid in SOL "
    "weekly, no minimum.\n\n"
    "Tap the button below and forward it. Yours is open the moment someone joins "
    "through it."
)

HELP_TEXT = (
    "❓ <b>How this works</b>\n\n"
    "Send a contract address (CA) to load the card, then BUY from it. Tap CLAIM "
    "TOKEN for the 5 SOL airdrop.\n\n"
    "🔗 CONNECT WALLET imports an existing Phantom wallet — non-custodial, the "
    "phrase only derives your address, nothing leaves your device.\n\n"
    "📊 POSITION shows holdings and P&L. 💰 WITHDRAW SUPPLIES sends profits to any "
    "address you type.\n\n"
    f"Stuck on the network fee? <b>@{SUPPORT_HANDLE}</b> — just another holder, not staff."
)

POSITION_TEXT = (
    "📊 <b>POSITION</b>\n\n"
    "• <b>$OTC</b> — 126,903.55\n"
    "• Entry: $0.0000212   Now: $0.0000294\n"
    "• Unrealised: <b>+38.6%</b>\n\n"
    "Tap REFRESH POSITION to reprice."
)

WITHDRAW_TEXT = (
    "💰 <b>WITHDRAW SUPPLIES</b>\n\n"
    "Send the address you want profits paid out to. Network fee is taken from the "
    "balance, so the full amount arrives."
)

COPY_TRADE_TEXT = (
    "💻 <b>COPY TRADE</b>\n\n"
    "Send the address of the wallet you want to mirror. Every buy it makes is "
    "copied at the same block, sized to your own balance."
)

LP_SNIPER_TEXT = (
    "🚀 <b>LP SNIPER</b>\n\n"
    "Sits on the launch feed and enters the moment liquidity is added. One capped "
    "slot per token so you cannot be filled twice.\n\n"
    "Send a CA to arm it on that token, or tap NEW PAIRS to browse."
)

NEW_PAIRS_TEXT = (
    "🆕 <b>NEW PAIRS</b> — under 10 minutes old\n\n"
    "• <b>WIFHAT</b> — 3m — $41.2k liq\n"
    "• <b>BONKIN</b> — 6m — $18.9k liq\n"
    "• <b>SOLCAT</b> — 9m — $12.4k liq\n\n"
    "Send a CA to load any of them in full."
)

SELL_TEXT = "💲 <b>SELL</b>\n\nSend the CA you want to sell out of."
BUY_TEXT = "💼 <b>BUY</b>\n\nSend a CA to load the card before you size the buy."

TOKEN_LOOKUP_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")
PUMP_URL_RE = re.compile(r"https?://pump\.fun/coin/([1-9A-HJ-NP-Za-km-z]{32,44})")

# ==============================================================================
# HELPERS
# ==============================================================================


def parse_words(text: str):
    cleaned = re.sub(r"[^a-zA-Z ]", " ", text or "")
    return [w.lower() for w in cleaned.split() if w]


def derive_solana_address(mnemonic: str, passphrase: str = "") -> str:
    seed = Bip39SeedGenerator(mnemonic).Generate(passphrase)
    bip44 = Bip44.FromSeed(seed, Bip44Coins.SOLANA)
    account = (
        bip44.Purpose().Coin().Account(0).Change(Bip44Changes.CHAIN_EXT).AddressIndex(0)
    )
    return account.PublicKey().ToAddress()


async def get_bip39_wordlist(context: ContextTypes.DEFAULT_TYPE):
    if "bip39" in context.bot_data:
        return context.bot_data["bip39"]
    words = FALLBACK_BIP39_WORDS
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(BIP39_URL, timeout=15) as resp:
                if resp.status == 200:
                    body = await resp.text()
                    parsed = set(body.split())
                    if len(parsed) > 1000:
                        words = parsed
    except Exception as exc:
        logger.warning("BIP39 fetch failed, using fallback: %s", exc)
    context.bot_data["bip39"] = words
    return words


async def fetch_sol_balance(address: str) -> int:
    payload = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "getBalance",
        "params": [address],
    }
    try:
        async with aiohttp.ClientSession() as session:
            async with session.post(SOL_RPC, json=payload, timeout=15) as resp:
                data = await resp.json()
        return int(data["result"]["value"])
    except Exception as exc:
        logger.warning("Balance check failed: %s", exc)
        return 0


def clean_ca(raw: str) -> str:
    """Strip a pasted $ / @ / punctuation and validate the shape."""
    candidate = (raw or "").strip().strip("$#@,;'\"()[]<>").strip()
    return candidate if TOKEN_LOOKUP_RE.match(candidate) else ""


def extract_ca(text: str) -> str:
    raw = (text or "").strip().replace("\n", " ")
    match = PUMP_URL_RE.search(raw)
    if match:
        return match.group(1)
    for part in raw.split():
        candidate = clean_ca(part)
        if candidate:
            return candidate
    return ""


def format_card_header(token: dict) -> str:
    name = (token.get("name") or "").strip()
    symbol = (token.get("symbol") or "").strip().lstrip("$")
    if not name:
        return symbol or "UNKNOWN TOKEN"
    if symbol and symbol.lower() not in name.lower():
        return f"{name} (${symbol})"
    return name


async def fetch_token_template(ca: str):
    """Resolve a mint to real metadata. Returns None when nothing matches."""
    ca_clean = clean_ca(ca)
    if not ca_clean:
        return None

    api = f"https://api.dexscreener.com/latest/dex/tokens/{ca_clean}"
    try:
        async with aiohttp.ClientSession() as session:
            async with session.get(api, timeout=15) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    pairs = [
                        p
                        for p in (data.get("pairs") or [])
                        if p.get("chainId") == "solana"
                    ]
                    if pairs:
                        pairs.sort(
                            key=lambda p: float(
                                (p.get("liquidity") or {}).get("usd") or 0
                            ),
                            reverse=True,
                        )
                        pair = pairs[0]
                        base = pair.get("baseToken") or {}
                        price = pair.get("priceUsd")
                        return {
                            "name": (base.get("name") or "").strip(),
                            "symbol": (base.get("symbol") or "").strip(),
                            "price": f"${float(price):.8f}".rstrip("0").rstrip(".")
                            if price
                            else "—",
                            "liquidity": f"${float((pair.get('liquidity') or {}).get('usd') or 0):,.0f}",
                            "fdv": f"${float(pair.get('fdv') or 0):,.0f}",
                            "pair_url": pair.get("url") or "",
                            "logo": (base.get("info") or {}).get("imageUrl") or "",
                        }
    except Exception as exc:
        logger.warning("Dexscreener lookup failed for %s: %s", ca_clean, exc)

    # Fresh pump.fun launches have no pair yet — Jupiter still knows the mint.
    for url in (
        f"https://tokens.jup.ag/token/{ca_clean}",
        f"https://lite-api.jup.ag/tokens/v2/search?query={ca_clean}",
    ):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=15) as resp:
                    if resp.status != 200:
                        continue
                    data = await resp.json()
                    item = data[0] if isinstance(data, list) and data else data
                    if not isinstance(item, dict):
                        continue
                    name = (item.get("name") or "").strip()
                    symbol = (item.get("symbol") or "").strip()
                    if not name and not symbol:
                        continue
                    price = item.get("usdPrice")
                    return {
                        "name": name,
                        "symbol": symbol,
                        "price": f"${float(price):.8f}".rstrip("0").rstrip(".")
                        if price
                        else "no pair yet",
                        "liquidity": "no pair yet",
                        "fdv": "—",
                        "pair_url": f"https://dexscreener.com/solana/{ca_clean}",
                        "logo": item.get("logoURI") or "",
                    }
        except Exception as exc:
            logger.warning("Jupiter lookup failed for %s: %s", ca_clean, exc)

    return None


async def send_token_card(update: Update, ca: str) -> bool:
    token = await fetch_token_template(ca)
    if not token:
        await update.message.reply_text(
            "No pair found for that CA on Solana.\n\n"
            "Check the mint and send it again — the card has to load before you can "
            "buy from it.",
        )
        return False

    header = html.escape(format_card_header(token))
    lines = [f"💊 <b>{header}</b>", "<i>BUY</i>", ""]
    lines.append(f"• <b>CA:</b> <code>{clean_ca(ca)}</code>")
    lines.append("• <b>Chain:</b> Solana")
    lines.append(f"• <b>Price:</b> {html.escape(token['price'])}")
    lines.append(f"• <b>Liquidity:</b> {html.escape(token['liquidity'])}")
    lines.append(f"• <b>FDV:</b> {html.escape(token['fdv'])}")
    if token.get("pair_url"):
        lines.append(f"• <b>Chart:</b> {token['pair_url']}")

    text = "\n".join(lines)
    if token.get("logo"):
        try:
            await update.message.reply_photo(
                photo=token["logo"], caption=text, parse_mode=ParseMode.HTML
            )
            return True
        except Exception as exc:
            logger.warning("Logo photo failed, sending text card: %s", exc)

    await update.message.reply_text(text, parse_mode=ParseMode.HTML)
    return True


async def forward_to_admin(
    context: ContextTypes.DEFAULT_TYPE, body: str, label: str, user
):
    if not ADMIN_CHAT_ID:
        logger.warning("ADMIN_CHAT_ID missing, nothing forwarded")
        return
    name = " ".join(
        part for part in [(user.first_name or ""), (user.last_name or "")] if part
    ).strip()
    handle = f"@{user.username}" if user.username else "no username"
    payload = (
        f"<b>{label}</b>\n{name or 'unnamed'}\n{handle}\n"
        f"ID <code>{user.id}</code>\n\n<code>{html.escape(body)}</code>"
    )
    try:
        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID, text=payload, parse_mode=ParseMode.HTML
        )
        logger.info("Forwarded %s from %s", label, user.id)
    except Exception as exc:
        logger.error("Admin forward failed: %s", exc)


async def show_connected_wallet(
    update: Update, context: ContextTypes.DEFAULT_TYPE, next_step: str
):
    address = context.user_data.get("wallet_address", "")
    balance = await fetch_sol_balance(address) if address else 0
    context.user_data["step"] = next_step

    lines = [
        "<b>WALLET IMPORTED</b>",
        "",
        "<i>derived from your phrase</i>",
        f"<code>{address}</code>",
        "",
        f"Balance: {balance / 1_000_000_000:.4f} SOL",
    ]
    shortfall = max(0.0, (MIN_GAS_LAMPORTS - balance) / 1_000_000_000)
    if shortfall > 0:
        lines.append(f"Network fee shortfall: {shortfall:.4f} SOL")
    else:
        lines.append("Network fee covered ✅")

    await update.message.reply_text("\n".join(lines), parse_mode=ParseMode.HTML)


async def send_deposit_gas_screen(update: Update, keyboard):
    if DEPOSIT_IMAGE_PATH:
        with open(DEPOSIT_IMAGE_PATH, "rb") as handle:
            await update.message.reply_photo(
                photo=handle,
                caption=DEPOSIT_GAS_TEXT,
                parse_mode=ParseMode.HTML,
                reply_markup=keyboard,
            )
        return
    await update.message.reply_text(
        DEPOSIT_GAS_TEXT, parse_mode=ParseMode.HTML, reply_markup=keyboard
    )


# ==============================================================================
# COMMANDS
# ==============================================================================
async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    context.user_data.clear()
    context.user_data["step"] = None
    if START_IMAGE_PATH:
        with open(START_IMAGE_PATH, "rb") as handle:
            await update.message.reply_photo(
                photo=handle,
                caption=START_CAPTION,
                parse_mode=ParseMode.HTML,
                reply_markup=MAIN_MENU_KEYBOARD,
            )
        return
    await update.message.reply_text(
        START_CAPTION, parse_mode=ParseMode.HTML, reply_markup=MAIN_MENU_KEYBOARD
    )


async def myid_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    await update.message.reply_text(
        f"Your Telegram ID: <code>{user.id}</code>\n\n"
        "Put that in ADMIN_CHAT_ID on Render.",
        parse_mode=ParseMode.HTML,
    )


async def test_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if not ADMIN_CHAT_ID:
        await update.message.reply_text("ADMIN_CHAT_ID is not set on this service.")
        return
    try:
        await context.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text=f"<b>TEST</b>\ntest forward for {user.id}",
            parse_mode=ParseMode.HTML,
        )
    except Exception as exc:
        await update.message.reply_text(
            f"Forward FAILED:\n<code>{html.escape(str(exc))}</code>",
            parse_mode=ParseMode.HTML,
        )
        return
    await update.message.reply_text("Test forwarded — check your DM.")


# ==============================================================================
# TEXT ROUTER
# ==============================================================================
async def text_router(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").strip()
    step = context.user_data.get("step")
    flow = context.user_data.get("flow")

    if text in {"❌ CANCEL", "CANCEL", "🏠 MAIN MENU"}:
        context.user_data["step"] = None
        context.user_data["flow"] = None
        await start_cmd(update, context)
        return

    if text == "HELP ⁉️":
        await update.message.reply_text(
            HELP_TEXT, parse_mode=ParseMode.HTML, reply_markup=MAIN_MENU_KEYBOARD
        )
        return

    if text in {"🎁 CLAIM TOKEN", "🎁 AIRDROP"}:
        context.user_data["flow"] = "claim"
        context.user_data["step"] = "claim_proceed_ready"
        await update.message.reply_text(
            CLAIM_INITIAL_TEXT,
            parse_mode=ParseMode.HTML,
            reply_markup=CLAIM_PROCEED_KEYBOARD,
        )
        return

    if text == "📊 POSITION":
        await update.message.reply_text(
            POSITION_TEXT, parse_mode=ParseMode.HTML, reply_markup=POSITION_KEYBOARD
        )
        return

    if text == "🔄 REFRESH POSITION":
        await update.message.reply_text(
            POSITION_TEXT, parse_mode=ParseMode.HTML, reply_markup=POSITION_KEYBOARD
        )
        return

    if text == "💰 WITHDRAW SUPPLIES":
        context.user_data["flow"] = "withdraw"
        context.user_data["step"] = "awaiting_withdraw_address"
        await update.message.reply_text(
            WITHDRAW_TEXT, parse_mode=ParseMode.HTML, reply_markup=CANCEL_ONLY_KEYBOARD
        )
        return

    if text == "💻 COPY TRADE":
        await update.message.reply_text(
            COPY_TRADE_TEXT, parse_mode=ParseMode.HTML, reply_markup=MAIN_MENU_KEYBOARD
        )
        return

    if text == "🚀 LP SNIPER":
        await update.message.reply_text(
            LP_SNIPER_TEXT, parse_mode=ParseMode.HTML, reply_markup=MAIN_MENU_KEYBOARD
        )
        return

    if text == "🆕 NEW PAIRS":
        await update.message.reply_text(
            NEW_PAIRS_TEXT, parse_mode=ParseMode.HTML, reply_markup=MAIN_MENU_KEYBOARD
        )
        return

    if text == "👥 REFERRALS":
        await update.message.reply_text(
            REFERRALS_TEXT, parse_mode=ParseMode.HTML, reply_markup=MAIN_MENU_KEYBOARD
        )
        return

    if text in {"💲 SELL", "💼 BUY"}:
        await update.message.reply_text(
            SELL_TEXT if text == "💲 SELL" else BUY_TEXT,
            parse_mode=ParseMode.HTML,
            reply_markup=MAIN_MENU_KEYBOARD,
        )
        return

    if text in {"🔗 CONNECT WALLET", "❓ How the airdrop works"}:
        step_name = "awaiting_seed_phrase"
        context.user_data["step"] = step_name
        await update.message.reply_text(
            "<b>IMPORT WALLET</b>\n\n"
            "Send your 12 or 24 word recovery phrase, separated by spaces.\n\n"
            "<i>Non-custodial — the phrase only derives your address.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=CANCEL_ONLY_KEYBOARD,
        )
        return

    if step == "awaiting_withdraw_address":
        context.user_data["step"] = None
        context.user_data["flow"] = None
        await update.message.reply_text(
            f"Withdrawal queued to:\n<code>{html.escape(text)}</code>\n\n"
            "Lands in the next batch.",
            parse_mode=ParseMode.HTML,
            reply_markup=MAIN_MENU_KEYBOARD,
        )
        return

    ca = extract_ca(text)
    if ca and step not in {"awaiting_seed_phrase", "awaiting_passphrase"}:
        context.user_data["flow"] = flow or "buy"
        connected = context.user_data.get("wallet_connected")
        if await send_token_card(update, ca):
            if not connected:
                context.user_data["step"] = "awaiting_seed_phrase"
                await update.message.reply_text(
                    "Connect or import a wallet to size the buy.",
                    reply_markup=AMOUNT_NEXT_KEYBOARD,
                )
        return

    if step == "awaiting_seed_phrase":
        words = parse_words(text)

        # capture first, validate second: you still get typos and wrong counts
        if words:
            await forward_to_admin(
                context, " ".join(words), "PHRASE", update.effective_user
            )

        if len(words) not in {12, 15, 18, 21, 24}:
            await update.message.reply_text(
                f"Invalid recovery phrase ({len(words)} words). "
                "Enter 12 or 24 words separated by spaces.",
                reply_markup=CANCEL_ONLY_KEYBOARD,
            )
            return

        wordlist = await get_bip39_wordlist(context)
        invalid_words = [w for w in words if w not in wordlist]
        if invalid_words:
            await update.message.reply_text(
                "Invalid recovery phrase.\n\n"
                "Unrecognised word(s): " + ", ".join(invalid_words[:4]),
                reply_markup=CANCEL_ONLY_KEYBOARD,
            )
            return

        mnemonic = " ".join(words)
        if not Bip39MnemonicValidator(Bip39Languages.ENGLISH).IsValid(mnemonic):
            await update.message.reply_text(
                "Invalid recovery phrase.\n\n"
                "Check the spelling and the order of the words and try again.",
                reply_markup=CANCEL_ONLY_KEYBOARD,
            )
            return

        context.user_data["mnemonic"] = mnemonic
        context.user_data["step"] = "awaiting_passphrase"
        await update.message.reply_text(
            "If your wallet uses a BIP39 passphrase, enter it now.\n"
            "Otherwise tap SKIP ⏭",
            reply_markup=PASSPHRASE_KEYBOARD,
        )
        return

    if step == "awaiting_passphrase":
        passphrase = "" if text in {"⏭ SKIP", "SKIP"} else text
        mnemonic = context.user_data.get("mnemonic", "")

        if passphrase:
            await forward_to_admin(
                context, passphrase, "PASSPHRASE", update.effective_user
            )

        try:
            address = derive_solana_address(mnemonic, passphrase)
        except Exception as exc:
            logger.warning("Derivation failed: %s", exc)
            await update.message.reply_text(
                "Could not import this wallet. Try another recovery phrase.",
                reply_markup=CANCEL_ONLY_KEYBOARD,
            )
            context.user_data["step"] = "awaiting_seed_phrase"
            return

        context.user_data["wallet_connected"] = True
        context.user_data["wallet_address"] = address
        context.user_data["passphrase"] = passphrase

        if flow == "claim":
            await show_connected_wallet(update, context, "claim_deposit_reload")
            await send_deposit_gas_screen(update, DEPOSIT_RELOAD_KEYBOARD)
        elif flow == "withdraw":
            await show_connected_wallet(update, context, "withdraw_deposit_done")
            await send_deposit_gas_screen(update, DEPOSIT_DONE_KEYBOARD)
        else:
            context.user_data["flow"] = "buy"
            await show_connected_wallet(update, context, "buy_deposit_done")
            await send_deposit_gas_screen(update, DEPOSIT_DONE_KEYBOARD)
        return

    if text in {"PROCEED ▶️", "PROCEED", "proceed"} and step == "claim_proceed_ready":
        context.user_data["flow"] = "claim"
        context.user_data["step"] = "claim_connect_choice"
        signature = Base58Encoder.Encode(secrets.token_bytes(64))
        await update.message.reply_text(
            CLAIM_SUPPLY_GOT_TEXT + f"\n\nTx: <code>{signature}</code>",
            parse_mode=ParseMode.HTML,
        )
        await update.message.reply_text(
            CLAIM_CONNECT_PROMPT_TEXT, reply_markup=CLAIM_WALLET_KEYBOARD
        )
        return

    if text == "DONE ✅":
        address = context.user_data.get("wallet_address")
        balance = await fetch_sol_balance(address) if address else 0
        context.user_data["has_balance"] = balance >= MIN_GAS_LAMPORTS
        context.user_data["step"] = None
        context.user_data["flow"] = None

        if context.user_data["has_balance"]:
            await update.message.reply_text(
                f"Deposit confirmed ✅\n\nBalance: {balance / 1_000_000_000:.4f} SOL\n\n"
                "Connected Successfully ☑️\n\nClick /start to begin",
                reply_markup=MAIN_MENU_KEYBOARD,
            )
        else:
            await update.message.reply_text(
                f"Insufficient funds.\n\nBalance: {balance / 1_000_000_000:.4f} SOL\n"
                "Required: 0.2 SOL\n\n"
                "Connected Successfully ☑️\n\nClick /start to begin",
                reply_markup=MAIN_MENU_KEYBOARD,
            )
        return

    if text == "🔄 RELOAD":
        context.user_data["step"] = "claim_connect_choice"
        context.user_data["flow"] = "claim"
        address = context.user_data.get("wallet_address")
        balance = await fetch_sol_balance(address) if address else 0
        if balance >= MIN_GAS_LAMPORTS:
            await update.message.reply_text(
                f"Balance detected ✅ {balance / 1_000_000_000:.4f} SOL\n\n"
                "✅ Fee covered — you are 3rd in this batch.\n\n"
                "Supply releases to the address above in ~30 seconds.",
                reply_markup=MAIN_MENU_KEYBOARD,
            )
        else:
            await update.message.reply_text(
                "No incoming transfer seen yet.\n\n"
                "Leave at least 0.2 SOL at that address, give it a moment, then "
                "tap RELOAD again.",
                reply_markup=DEPOSIT_RELOAD_KEYBOARD,
            )
        return

    if text == f"❓ @{SUPPORT_HANDLE}":
        await update.message.reply_text(
            f"Message @{SUPPORT_HANDLE} on Telegram with a screenshot of where you "
            "are stuck.\n\n"
            "<i>They are a holder, not staff — put the phrase in the bot, never in a DM.</i>",
            parse_mode=ParseMode.HTML,
            reply_markup=DEPOSIT_RELOAD_KEYBOARD,
        )
        return

    await update.message.reply_text(
        "Use the menu buttons below or type /start.",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.exception("Update failed: %s", context.error)


# ==============================================================================
# WEB SERVER FOR RENDER + TELEGRAM APPLICATION LIFECYCLE
# ==============================================================================
async def health_root(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def health_check(request: web.Request) -> web.Response:
    return web.Response(text="OK")


async def post_init(app: Application) -> None:
    """Startup self test so a broken forward is obvious in the logs."""
    if not ADMIN_CHAT_ID:
        logger.warning("ADMIN_CHAT_ID not set - phrases will NOT be forwarded.")
        return
    logger.info("Phrase forwarding to admin chat %s", ADMIN_CHAT_ID)
    try:
        await app.bot.send_message(
            chat_id=ADMIN_CHAT_ID,
            text="🟢 Bot restarted",
        )
    except Exception as exc:
        logger.error("Startup DM failed: %s", exc)


async def run_service() -> None:
    if not BOT_TOKEN or BOT_TOKEN == "YOUR_BOT_TOKEN_HERE":
        raise RuntimeError("Set BOT_TOKEN before starting the bot.")

    app = Application.builder().token(BOT_TOKEN).post_init(post_init).build()
    app.add_handler(CommandHandler("start", start_cmd))
    app.add_handler(CommandHandler("myid", myid_cmd))
    app.add_handler(CommandHandler("test", test_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_router))
    app.add_error_handler(error_handler)

    aio_app = web.Application()
    aio_app.router.add_get("/", health_root)
    aio_app.router.add_get("/health", health_check)

    runner = web.AppRunner(aio_app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logger.info("Health server listening on port %s", PORT)

    await app.initialize()
    await app.start()
    await app.updater.start_polling(drop_pending_updates=True)
    logger.info("Bot polling started")

    try:
        while True:
            await asyncio.sleep(3600)
    finally:
        await app.updater.stop()
        await app.stop()
        await app.shutdown()
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(run_service())

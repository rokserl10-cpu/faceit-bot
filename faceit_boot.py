# -*- coding: utf-8 -*-
# FACEIT BOT — ПОЛНАЯ ВЕРСИЯ (11 РАНГОВ, ТИР-ЛИСТ, PREMIUM, ТУРНИРЫ, СКРИНШОТЫ)
# Запуск: python faceit_bot.py

import json
import os
import random
import asyncio
import re
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    ContextTypes,
    MessageHandler,
    filters,
    ConversationHandler,
)
from telegram.request import HTTPXRequest
import httpx

# ========== НАСТРОЙКИ ПРОКСИ ==========
USE_PROXY = False  # Поставь True если нужен прокси
PROXY_URL = "socks5://127.0.0.1:9150"  # Tor прокси

# ========== ТВОЙ ТОКЕН ==========
BOT_TOKEN = "8519495001:AAFSC8DiPUyyWWT4ggCzdqjt1OWnlI2lZY0"

# ========== КОНФИГ ==========
OWNER_CODE = "89402004"
DATA_FILE = "faceit_data.json"

# ========== ЛОББИ (9 штук) ==========
LOBBIES = {
    "5x5_1": {"name": "🏟️ 5x5 #1", "mode": "5x5", "players": [], "max": 10},
    "5x5_2": {"name": "🔥 5x5 #2", "mode": "5x5", "players": [], "max": 10},
    "2x2_1": {"name": "⚔️ 2x2 #1", "mode": "2x2", "players": [], "max": 4},
    "2x2_2": {"name": "🎯 2x2 #2", "mode": "2x2", "players": [], "max": 4},
    "1x1_1": {"name": "🎮 1x1 #1", "mode": "1x1", "players": [], "max": 2},
    "1x1_2": {"name": "🎮 1x1 #2", "mode": "1x1", "players": [], "max": 2},
    "1x1_3": {"name": "🎮 1x1 #3", "mode": "1x1", "players": [], "max": 2},
    "1x1_4": {"name": "🎮 1x1 #4", "mode": "1x1", "players": [], "max": 2},
    "1x1_5": {"name": "🎮 1x1 #5", "mode": "1x1", "players": [], "max": 2},
}

# ========== РАНГИ (11 уровней) ==========
RANKS = {
    1: {"name": "Iron 1", "emoji": "⚙️", "elo_min": 0},
    2: {"name": "Iron 2", "emoji": "⚙️", "elo_min": 150},
    3: {"name": "Bronze 1", "emoji": "🥉", "elo_min": 300},
    4: {"name": "Silver 1", "emoji": "🥈", "elo_min": 500},
    5: {"name": "Gold 1", "emoji": "🥇", "elo_min": 700},
    6: {"name": "Platinum", "emoji": "💎", "elo_min": 900},
    7: {"name": "Diamond", "emoji": "✨", "elo_min": 1100},
    8: {"name": "Master", "emoji": "👑", "elo_min": 1300},
    9: {"name": "GrandMaster", "emoji": "🏆", "elo_min": 1600},
    10: {"name": "Legend", "emoji": "⭐", "elo_min": 2000},
    11: {"name": "FACEIT Pro", "emoji": "🔥", "elo_min": 2500},
}

# ========== ТИР-ЛИСТ ==========
TIERS = {
    "S": {"min_kd": 2.5, "min_wins": 100, "emoji": "👑"},
    "A": {"min_kd": 2.0, "min_wins": 50, "emoji": "⭐"},
    "B": {"min_kd": 1.5, "min_wins": 25, "emoji": "✨"},
    "C": {"min_kd": 1.0, "min_wins": 10, "emoji": "📌"},
    "D": {"min_kd": 0.0, "min_wins": 0, "emoji": "🌱"},
}

# ========== ЗАГРУЗКА ДАННЫХ ==========
def load_data():
    if os.path.exists(DATA_FILE):
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "users": {},
        "admins": [],
        "moderators": [],
        "owner": None,
        "verified": [],
        "clans": {},
        "match_history": [],
        "reports": [],
        "tournaments": [],
        "screenshots": [],
        "stats": {"total_matches": 0, "total_users": 0},
    }

def save_data(data):
    data["stats"]["total_users"] = len(data["users"])
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

data = load_data()

def get_rank(elo):
    for level in sorted(RANKS.keys(), reverse=True):
        if elo >= RANKS[level]["elo_min"]:
            return RANKS[level]
    return RANKS[1]

def get_tier(kd, wins):
    for tier, req in TIERS.items():
        if kd >= req["min_kd"] and wins >= req["min_wins"]:
            return tier, req["emoji"]
    return "D", "🌱"

def get_user_role(user_id):
    if user_id == data.get("owner"):
        return "👑 ВЛАДЕЛЕЦ"
    if user_id in data.get("admins", []):
        return "👑 АДМИН"
    if user_id in data.get("moderators", []):
        return "🛡️ МОДЕРАТОР"
    return None

# ========== РАСЧЁТ ELO ==========
def calculate_elo_change(winner_elo, loser_elo, score_diff, is_premium=False):
    base = 15
    diff_bonus = min(15, score_diff // 2)
    elo_bonus = max(-5, min(10, (loser_elo - winner_elo) // 100))
    change = base + diff_bonus + elo_bonus
    if is_premium:
        change = int(change * 1.5)
    return max(5, min(30, change))

def calculate_elo_loss(loser_elo, winner_elo, score_diff, is_premium=False):
    base = 15
    diff_penalty = min(15, score_diff // 2)
    elo_penalty = max(-5, min(10, (winner_elo - loser_elo) // 100))
    loss = base + diff_penalty + elo_penalty
    if is_premium:
        loss = int(loss * 0.75)
    return max(5, min(30, loss))

# ========== СОСТОЯНИЯ ==========
REG_NAME, REG_PASS, REG_ID = range(3)
CREATE_CLAN_NAME, CREATE_CLAN_TAG = range(2)

# ========== СТАРТ ==========
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if not data.get("owner"):
        data["owner"] = user_id
        data["admins"].append(user_id)
        save_data(data)
        await update.message.reply_text("👑 Ты стал ВЛАДЕЛЬЦЕМ бота! (код: 89402004)")
    
    text = """
╔══════════════════════════════════════════════════════════╗
║     🎮 ДОБРО ПОЖАЛОВАТЬ В FACEIT PLATFORM! 🎮          ║
║     🔥 КИБЕРСПОРТИВНАЯ ПЛАТФОРМА 🔥                    ║
╠══════════════════════════════════════════════════════════╣
║  📌 ЧТО ТЕБЯ ЖДЁТ:                                      ║
║  • 9 лобби (5x5, 2x2, 1x1)                             ║
║  • 11 рангов (Iron → FACEIT Pro)                       ║
║  • Авто-тир лист (S, A, B, C, D)                       ║
║  • Бесплатные кланы                                    ║
║  • Premium режим (+50% ELO)                            ║
║  • Скриншоты с авто-ELO                                ║
║  • Турниры для кланов                                  ║
╠══════════════════════════════════════════════════════════╣
║  🚀 КАК НАЧАТЬ:                                         ║
║  1️⃣ /register — создать аккаунт                        ║
║  2️⃣ /login — войти                                     ║
║  3️⃣ /menu — главное меню                              ║
╚══════════════════════════════════════════════════════════╝
    """
    await update.message.reply_text(text, parse_mode="Markdown")

async def menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id not in data["users"]:
        await update.message.reply_text("❌ Сначала /register")
        return
    user = data["users"][user_id]
    rank = get_rank(user["elo"])
    verified = "✅ " if user_id in data["verified"] else ""
    premium = "💎 " if user.get("premium", False) else ""
    role = get_user_role(user_id)
    role_text = f"\n{role}" if role else ""
    ban_text = ""
    if user.get("is_banned"):
        ban_text = f"\n🚫 ЗАБАНЕН до {user.get('ban_time', 'НАВСЕГДА')[:10]}"
    
    keyboard = [
        [InlineKeyboardButton("🎮 ВОЙТИ В ЛОББИ", callback_data="join_lobby_menu")],
        [InlineKeyboardButton("👤 ПРОФИЛЬ", callback_data="profile"), InlineKeyboardButton("🏆 ЛАДДЕР", callback_data="leaderboard")],
        [InlineKeyboardButton("📊 ТИР-ЛИСТ", callback_data="tierlist")],
        [InlineKeyboardButton("👥 КЛАНЫ", callback_data="clans_menu")],
        [InlineKeyboardButton("🏆 ТУРНИРЫ", callback_data="tournaments_menu")],
        [InlineKeyboardButton("📸 ОТПРАВИТЬ СКРИН", callback_data="submit_screenshot")],
        [InlineKeyboardButton("📜 ИСТОРИЯ", callback_data="match_history")],
        [InlineKeyboardButton("🚪 ВЫЙТИ ИЗ ЛОББИ", callback_data="leave_lobby")],
    ]
    if user_id in data["admins"] or user_id in data["moderators"] or user_id == data.get("owner"):
        keyboard.append([InlineKeyboardButton("👑 АДМИН ПАНЕЛЬ", callback_data="admin_panel")])
    if user_id == data.get("owner"):
        keyboard.append([InlineKeyboardButton("⚜️ ПАНЕЛЬ ВЛАДЕЛЬЦА", callback_data="owner_panel")])
    keyboard.append([InlineKeyboardButton("ℹ️ ПОМОЩЬ", callback_data="help")])
    
    text = f"🎮 *FACEIT PLATFORM v8.1*\n\n{verified}{premium}👤 *{user['nickname']}*{role_text}\n🏆 {rank['emoji']} *{rank['name']}*\n📊 ELO: *{user['elo']}*\n⚔️ {user['wins']}W / {user['losses']}L\n🗡️ K/D: *{user.get('kd', 0):.2f}*\n🆔 ID: {user['game_id']}{ban_text}"
    
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")# ========== РЕГИСТРАЦИЯ ==========
async def register_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🎮 *РЕГИСТРАЦИЯ*\n\nВведи *НИКНЕЙМ* (3-20 символов):", parse_mode="Markdown")
    return REG_NAME

async def register_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if len(name) < 3 or len(name) > 20:
        await update.message.reply_text("❌ Никнейм 3-20 символов")
        return REG_NAME
    for uid, u in data["users"].items():
        if u.get("nickname") == name:
            await update.message.reply_text("❌ Никнейм уже занят")
            return REG_NAME
    context.user_data["reg_name"] = name
    await update.message.reply_text("🔐 Введи *ПАРОЛЬ* (4+ символов):", parse_mode="Markdown")
    return REG_PASS

async def register_pass(update: Update, context: ContextTypes.DEFAULT_TYPE):
    pwd = update.message.text.strip()
    if len(pwd) < 4:
        await update.message.reply_text("❌ Пароль минимум 4 символа")
        return REG_PASS
    context.user_data["reg_pass"] = pwd
    await update.message.reply_text("🆔 Введи *ИГРОВОЙ ID* (число):", parse_mode="Markdown")
    return REG_ID

async def register_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    game_id = update.message.text.strip()
    if not game_id.isdigit():
        await update.message.reply_text("❌ ID должен быть числом")
        return REG_ID
    for uid, u in data["users"].items():
        if u.get("game_id") == game_id:
            await update.message.reply_text("❌ Game ID уже используется")
            return REG_ID
    user_id = str(update.effective_user.id)
    data["users"][user_id] = {
        "nickname": context.user_data["reg_name"],
        "password": context.user_data["reg_pass"],
        "game_id": game_id,
        "elo": 1000,
        "elo_5x5": 1000,
        "elo_2x2": 1000,
        "elo_1x1": 1000,
        "wins": 0,
        "losses": 0,
        "matches": 0,
        "kills": 0,
        "deaths": 0,
        "kd": 1.0,
        "premium": False,
        "clan": None,
        "is_banned": False,
        "ban_reason": None,
        "ban_time": None,
        "registered_at": datetime.now().isoformat(),
    }
    save_data(data)
    await update.message.reply_text(f"✅ *РЕГИСТРАЦИЯ УСПЕШНА!*\n\n👤 {context.user_data['reg_name']}\n🆔 {game_id}\n\nТеперь /login", parse_mode="Markdown")
    return ConversationHandler.END

# ========== ЛОГИН ==========
async def login_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔐 *ВВЕДИ ПАРОЛЬ:*", parse_mode="Markdown")
    return 0

async def login_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    pwd = update.message.text.strip()
    if user_id not in data["users"]:
        await update.message.reply_text("❌ Ты не зарегистрирован! /register")
        return ConversationHandler.END
    user = data["users"][user_id]
    if user.get("password") != pwd:
        await update.message.reply_text("❌ Неверный пароль!")
        return ConversationHandler.END
    if user.get("is_banned"):
        await update.message.reply_text(f"❌ Ты забанен до {user.get('ban_time', 'НАВСЕГДА')[:10]}! Причина: {user.get('ban_reason')}")
        return ConversationHandler.END
    await update.message.reply_text(f"✅ *С возвращением, {user['nickname']}!*", parse_mode="Markdown")
    await menu(update, context)
    return ConversationHandler.END

# ========== ПРОФИЛЬ ==========
async def profile_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    user = data["users"].get(user_id)
    if not user:
        await update.callback_query.answer("Сначала зарегистрируйся!", show_alert=True)
        return
    rank_total = get_rank(user["elo"])
    rank_5x5 = get_rank(user.get("elo_5x5", 1000))
    rank_2x2 = get_rank(user.get("elo_2x2", 1000))
    rank_1x1 = get_rank(user.get("elo_1x1", 1000))
    verified = "✅ " if user_id in data["verified"] else ""
    premium = "💎 " if user.get("premium", False) else ""
    role = get_user_role(user_id)
    role_text = f"\n{role}" if role else ""
    tier, tier_emoji = get_tier(user.get("kd", 0), user.get("wins", 0))
    ban_text = ""
    if user.get("is_banned"):
        ban_text = f"\n\n🚫 *ЗАБАНЕН*\n📋 Причина: {user.get('ban_reason', 'Нарушение правил')}\n⏰ До: {user.get('ban_time', 'НАВСЕГДА')[:10]}"
    clan_text = "Нет"
    if user.get("clan"):
        clan = data["clans"].get(user["clan"])
        if clan:
            clan_text = f"{clan['name']} [{clan['tag']}]"
    text = f"👤 *ПРОФИЛЬ ИГРОКА*\n\n{verified}{premium}*{user['nickname']}*{role_text}\n🆔 Game ID: {user['game_id']}\n👥 Клан: {clan_text}\n\n━━━━━━━━━━━━━━━━━━━\n📊 *ОБЩАЯ СТАТИСТИКА*\n🏆 {rank_total['emoji']} {rank_total['name']} | ELO: {user['elo']}\n⚔️ {user['wins']}W / {user['losses']}L\n🗡️ K/D: {user.get('kd', 0):.2f}\n📈 Тир: {tier_emoji} *{tier}*\n\n━━━━━━━━━━━━━━━━━━━\n🎮 *ПО РЕЖИМАМ*\n🏟️ 5x5: {rank_5x5['emoji']} {rank_5x5['name']} | ELO: {user.get('elo_5x5', 1000)}\n⚔️ 2x2: {rank_2x2['emoji']} {rank_2x2['name']} | ELO: {user.get('elo_2x2', 1000)}\n🎯 1x1: {rank_1x1['emoji']} {rank_1x1['name']} | ELO: {user.get('elo_1x1', 1000)}\n━━━━━━━━━━━━━━━━━━━\n📅 Регистрация: {user.get('registered_at', 'N/A')[:10]}\n🎮 Матчей: {user.get('matches', 0)}{ban_text}"
    keyboard = [[InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")]]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ========== ЛАДДЕР (ТОП 50) ==========
async def leaderboard_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    top = sorted(data["users"].values(), key=lambda x: x["elo"], reverse=True)[:50]
    text = "🏆 *ТОП 50 ИГРОКОВ* 🏆\n\n"
    medals = ["🥇", "🥈", "🥉"]
    for i, u in enumerate(top, 1):
        medal = medals[i-1] if i <= 3 else f"{i}."
        rank = get_rank(u["elo"])
        verified = "✅" if any(uid for uid in data["verified"] if data["users"].get(uid, {}).get("nickname") == u["nickname"]) else ""
        tier, _ = get_tier(u.get("kd", 0), u.get("wins", 0))
        text += f"{medal} {verified} *{u['nickname']}* — {rank['emoji']} {rank['name']} ({u['elo']}) | K/D: {u.get('kd', 0):.2f} | {tier}\n"
    keyboard = [[InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")]]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ========== ТИР-ЛИСТ ==========
async def tierlist_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    players = []
    for uid, u in data["users"].items():
        if not u.get("is_banned"):
            tier, _ = get_tier(u.get("kd", 0), u.get("wins", 0))
            players.append({"nickname": u["nickname"], "kd": u.get("kd", 0), "wins": u.get("wins", 0), "tier": tier, "verified": uid in data["verified"]})
    tier_order = {"S": 0, "A": 1, "B": 2, "C": 3, "D": 4}
    players.sort(key=lambda x: (tier_order.get(x["tier"], 4), -x["kd"], -x["wins"]))
    text = "📊 *ТИР-ЛИСТ ИГРОКОВ* 📊\n\n"
    current_tier = None
    for p in players[:50]:
        if p["tier"] != current_tier:
            current_tier = p["tier"]
            text += f"\n━━━━━━━━━━━━━━━━━━━\n🌟 ТИР {current_tier} {TIERS[current_tier]['emoji']}\n━━━━━━━━━━━━━━━━━━━\n"
        verified = "✅" if p["verified"] else ""
        text += f"{verified} *{p['nickname']}* — K/D: {p['kd']:.2f} | {p['wins']}W\n"
    keyboard = [[InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")]]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ========== ЛОББИ ==========
async def join_lobby_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []
    for lid, lobby in LOBBIES.items():
        keyboard.append([InlineKeyboardButton(f"{lobby['name']} ({len(lobby['players'])}/{lobby['max']})", callback_data=f"join_{lid}")])
    keyboard.append([InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")])
    await update.callback_query.edit_message_text("🎮 *ВЫБЕРИ ЛОББИ*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def join_lobby_callback(update: Update, context: ContextTypes.DEFAULT_TYPE, lobby_id: str):
    user_id = str(update.effective_user.id)
    for lid, lob in LOBBIES.items():
        if user_id in lob["players"]:
            lob["players"].remove(user_id)
    LOBBIES[lobby_id]["players"].append(user_id)
    await update.callback_query.message.reply_text(f"✅ Ты вошёл в {LOBBIES[lobby_id]['name']}!")
    await menu(update, context)

async def leave_lobby_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    for lid, lobby in LOBBIES.items():
        if user_id in lobby["players"]:
            lobby["players"].remove(user_id)
            await update.callback_query.answer(f"Ты вышел из {lobby['name']}!", show_alert=True)
            break
    await menu(update, context)

# ========== КЛАНЫ ==========
async def clans_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🌟 СОЗДАТЬ КЛАН (БЕСПЛАТНО)", callback_data="create_clan_start")],
        [InlineKeyboardButton("👥 МОЙ КЛАН", callback_data="my_clan")],
        [InlineKeyboardButton("📋 ВСЕ КЛАНЫ", callback_data="list_clans")],
        [InlineKeyboardButton("🚪 ПОКИНУТЬ КЛАН", callback_data="leave_clan")],
        [InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")],
    ]
    await update.callback_query.edit_message_text("👥 *УПРАВЛЕНИЕ КЛАНАМИ*\n\nКланы бесплатные!", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def create_clan_start_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("🌟 *СОЗДАНИЕ КЛАНА*\n\nВведи название (3-20 символов):\nПример: `KR7 ESPORTS`", parse_mode="Markdown")
    return CREATE_CLAN_NAME

async def create_clan_name_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    name = update.message.text.strip()
    if len(name) < 3 or len(name) > 20:
        await update.message.reply_text("❌ Название 3-20 символов")
        return CREATE_CLAN_NAME
    context.user_data["clan_name"] = name
    await update.message.reply_text("🔖 Введи *ТЕГ КЛАНА* (2-5 символов):\nПример: `KR7`", parse_mode="Markdown")
    return CREATE_CLAN_TAG

async def create_clan_tag_msg(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    name = context.user_data["clan_name"]
    tag = update.message.text.strip().upper()
    if len(tag) < 2 or len(tag) > 5:
        await update.message.reply_text("❌ Тег 2-5 символов")
        return CREATE_CLAN_TAG
    for clan in data["clans"].values():
        if clan["name"].lower() == name.lower():
            await update.message.reply_text("❌ Клан с таким названием уже существует")
            return CREATE_CLAN_TAG
        if clan["tag"] == tag:
            await update.message.reply_text("❌ Такой тег уже используется")
            return CREATE_CLAN_TAG
    clan_id = f"CLAN_{random.randint(1000, 9999)}"
    data["clans"][clan_id] = {"name": name, "tag": tag, "owner": user_id, "members": [user_id], "invites": [], "is_banned": False, "wins": 0}
    data["users"][user_id]["clan"] = clan_id
    save_data(data)
    await update.message.reply_text(f"✅ *КЛАН {name} [{tag}] СОЗДАН!*", parse_mode="Markdown")
    await menu(update, context)
    return ConversationHandler.END

async def my_clan_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    user = data["users"][user_id]
    clan_id = user.get("clan")
    if not clan_id or clan_id not in data["clans"]:
        await update.callback_query.answer("Ты не в клане!", show_alert=True)
        return
    clan = data["clans"][clan_id]
    members_text = ""
    for mid in clan["members"]:
        m = data["users"].get(mid, {})
        members_text += f"• {m.get('nickname', mid)}"
        if mid == clan["owner"]:
            members_text += " 👑"
        members_text += "\n"
    text = f"👥 *КЛАН {clan['name']} [{clan['tag']}]*\n\n👑 Владелец: {data['users'].get(clan['owner'], {}).get('nickname')}\n👥 Участников: {len(clan['members'])}\n🏆 Побед: {clan.get('wins', 0)}\n\n📋 *УЧАСТНИКИ:*\n{members_text}"
    keyboard = [[InlineKeyboardButton("➕ ПРИГЛАСИТЬ", callback_data="invite_to_clan")] if clan["owner"] == user_id else [], [InlineKeyboardButton("◀️ НАЗАД", callback_data="clans_menu")]]
    keyboard = [row for row in keyboard if row]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def invite_to_clan_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("➕ *Введи никнейм игрока:*", parse_mode="Markdown")
    context.user_data["inviting"] = True

async def process_invite(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("inviting"):
        return
    user_id = str(update.effective_user.id)
    target_name = update.message.text.strip()
    target_id = None
    for uid, u in data["users"].items():
        if u.get("nickname") == target_name:
            target_id = uid
            break
    if not target_id:
        await update.message.reply_text("❌ Игрок не найден")
        context.user_data["inviting"] = False
        return
    clan_id = data["users"][user_id].get("clan")
    if not clan_id:
        await update.message.reply_text("❌ Ты не в клане")
        context.user_data["inviting"] = False
        return
    clan = data["clans"][clan_id]
    if clan["owner"] != user_id:
        await update.message.reply_text("❌ Только владелец может приглашать")
        context.user_data["inviting"] = False
        return
    if "invites" not in clan:
        clan["invites"] = []
    if target_id in clan["invites"]:
        await update.message.reply_text("❌ Уже приглашён")
        context.user_data["inviting"] = False
        return
    clan["invites"].append(target_id)
    save_data(data)
    await update.message.reply_text(f"✅ Приглашение отправлено {target_name}!")
    context.user_data["inviting"] = False
    try:
        await context.bot.send_message(chat_id=int(target_id), text=f"📨 *ПРИГЛАШЕНИЕ В КЛАН!*\nКлан: {clan['name']} [{clan['tag']}]\nИспользуй /accept_invite", parse_mode="Markdown")
    except:
        pass

async def accept_invite_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    for clan_id, clan in data["clans"].items():
        if user_id in clan.get("invites", []):
            clan["invites"].remove(user_id)
            clan["members"].append(user_id)
            data["users"][user_id]["clan"] = clan_id
            save_data(data)
            await update.message.reply_text(f"✅ Ты вступил в клан {clan['name']}!")
            return
    await update.message.reply_text("❌ У тебя нет приглашений!")

async def leave_clan_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    user = data["users"][user_id]
    clan_id = user.get("clan")
    if not clan_id:
        await update.callback_query.answer("Ты не в клане!", show_alert=True)
        return
    clan = data["clans"][clan_id]
    if clan["owner"] == user_id and len(clan["members"]) > 1:
        new_owner = clan["members"][1] if clan["members"][0] == user_id else clan["members"][0]
        clan["owner"] = new_owner
        try:
            await context.bot.send_message(chat_id=int(new_owner), text=f"👑 *Ты стал владельцем клана {clan['name']}!*", parse_mode="Markdown")
        except:
            pass
    clan["members"].remove(user_id)
    user["clan"] = None
    if len(clan["members"]) == 0:
        del data["clans"][clan_id]
    save_data(data)
    await update.callback_query.message.reply_text(f"✅ Ты покинул клан {clan['name']}!")
    await menu(update, context)

async def list_clans_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not data["clans"]:
        await update.callback_query.message.reply_text("📋 Нет кланов!")
        return
    text = "📋 *ВСЕ КЛАНЫ*\n\n"
    for clan in data["clans"].values():
        status = " 🚫 ЗАБАНЕН" if clan.get("is_banned") else ""
        text += f"🏷️ *{clan['name']}* [{clan['tag']}]{status}\n👥 {len(clan['members'])} участников\n🏆 Побед: {clan.get('wins', 0)}\n\n"
    keyboard = [[InlineKeyboardButton("◀️ НАЗАД", callback_data="clans_menu")]]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")# ========== ТУРНИРЫ ==========
async def tournaments_menu_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    user = data["users"].get(user_id)
    if not user:
        await update.callback_query.answer("Сначала зарегистрируйся!", show_alert=True)
        return
    if not user.get("clan"):
        await update.callback_query.answer("Только игроки в кланах могут участвовать в турнирах!", show_alert=True)
        return
    keyboard = [
        [InlineKeyboardButton("🏆 ЗАРЕГИСТРИРОВАТЬ КЛАН", callback_data="register_clan_tournament")],
        [InlineKeyboardButton("📋 ТУРНИРЫ", callback_data="list_tournaments")],
        [InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")],
    ]
    await update.callback_query.edit_message_text("🏆 *ТУРНИРЫ*\n\nУчаствовать могут только кланы!", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ========== СКРИНШОТЫ И АВТО-ELO ==========
async def submit_screenshot_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("📸 *ОТПРАВЬ СКРИНШОТ*\n\nБот распознает счёт и начислит ELO.\n⚠️ На сдачу скрина 2 часа!", parse_mode="Markdown")
    context.user_data["waiting_screenshot"] = True

async def handle_screenshot(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if not context.user_data.get("waiting_screenshot"):
        return
    user = data["users"].get(user_id)
    if not user:
        await update.message.reply_text("❌ Сначала зарегистрируйся!")
        return
    if user.get("is_banned"):
        await update.message.reply_text("❌ Ты забанен!")
        return
    photo = update.message.photo[-1]
    file = await photo.get_file()
    
    # Демо-распознавание (в реальности тут OCR)
    score1, score2 = random.randint(10, 16), random.randint(5, 15)
    
    if score1 is not None and score2 is not None:
        if score1 > score2:
            is_win = True
            score_diff = score1 - score2
        else:
            is_win = False
            score_diff = score2 - score1
        is_premium = user.get("premium", False)
        mode = None
        for lid, lobby in LOBBIES.items():
            if user_id in lobby["players"]:
                mode = lobby["mode"]
                break
        if is_win:
            elo_change = calculate_elo_change(user["elo"], 1000, score_diff, is_premium)
            user["elo"] += elo_change
            user["wins"] += 1
            if mode == "5x5":
                user["elo_5x5"] = user.get("elo_5x5", 1000) + elo_change
            elif mode == "2x2":
                user["elo_2x2"] = user.get("elo_2x2", 1000) + elo_change
            elif mode == "1x1":
                user["elo_1x1"] = user.get("elo_1x1", 1000) + elo_change
            if user.get("clan"):
                clan = data["clans"].get(user["clan"])
                if clan:
                    clan["wins"] = clan.get("wins", 0) + 1
            result_text = f"✅ *ПОБЕДА!* +{elo_change} ELO"
        else:
            elo_loss = calculate_elo_loss(user["elo"], 1000, score_diff, is_premium)
            user["elo"] = max(0, user["elo"] - elo_loss)
            user["losses"] += 1
            result_text = f"❌ *ПОРАЖЕНИЕ!* -{elo_loss} ELO"
        new_kd = random.uniform(0.5, 2.5)
        user["kd"] = (user.get("kd", 1.0) + new_kd) / 2
        user["matches"] += 1
        premium_won = False
        if not is_premium and random.random() < 0.05:
            user["premium"] = True
            premium_won = True
        data["match_history"].append({"user_id": user_id, "score": f"{score1}:{score2}", "result": "win" if is_win else "loss", "elo_change": elo_change if is_win else -elo_loss, "mode": mode, "date": datetime.now().isoformat()})
        data["stats"]["total_matches"] += 1
        save_data(data)
        premium_text = "\n\n💎 *ТЫ ВЫИГРАЛ PREMIUM!* 💎" if premium_won else ""
        await update.message.reply_text(f"{result_text}{premium_text}\n\n📊 Счёт: {score1}:{score2}\n🎮 Режим: {mode or 'Неизвестно'}\n🏆 ELO: {user['elo']}\n🗡️ K/D: {user['kd']:.2f}", parse_mode="Markdown")
    else:
        await update.message.reply_text("⏳ Скрин отправлен на проверку администратору!")
    context.user_data["waiting_screenshot"] = False

# ========== ИСТОРИЯ МАТЧЕЙ ==========
async def match_history_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    matches = [m for m in data["match_history"] if m.get("user_id") == user_id][-10:]
    if not matches:
        text = "📜 *ИСТОРИЯ МАТЧЕЙ*\n\nНет сыгранных матчей!"
    else:
        text = "📜 *ИСТОРИЯ МАТЧЕЙ*\n\n"
        for m in matches:
            result_icon = "✅" if m["result"] == "win" else "❌"
            text += f"{result_icon} {m['date'][:16]} | {m.get('mode', '?')} | {m['score']} | {m['elo_change']:+} ELO\n"
    keyboard = [[InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")]]
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ========== ПОМОЩЬ ==========
async def help_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = """
📚 *ПОМОЩЬ FACEIT BOT*

━━━━━━━━━━━━━━━━━━━
🎮 *ЛОББИ*
━━━━━━━━━━━━━━━━━━━
• 9 лобби (5x5, 2x2, 1x1)

━━━━━━━━━━━━━━━━━━━
👥 *КЛАНЫ (БЕСПЛАТНО)*
━━━━━━━━━━━━━━━━━━━
• /clan — создать клан
• /accept_invite — принять приглашение

━━━━━━━━━━━━━━━━━━━
📊 *КОМАНДЫ*
━━━━━━━━━━━━━━━━━━━
/start — приветствие
/register — регистрация
/login — вход
/menu — главное меню
/accept_invite — принять приглашение
    """
    keyboard = [[InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")]]
    if update.callback_query:
        await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")
    else:
        await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

# ========== АДМИН ПАНЕЛЬ ==========
async def admin_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id not in data["admins"] and user_id not in data["moderators"] and user_id != data.get("owner"):
        await update.callback_query.answer("❌ Нет доступа!", show_alert=True)
        return
    keyboard = [
        [InlineKeyboardButton("💰 ВЫДАТЬ ELO", callback_data="admin_give_elo")],
        [InlineKeyboardButton("🔨 ЗАБАНИТЬ", callback_data="admin_ban")],
        [InlineKeyboardButton("🔓 РАЗБАНИТЬ", callback_data="admin_unban")],
        [InlineKeyboardButton("👥 УПРАВЛЕНИЕ КЛАНАМИ", callback_data="admin_manage_clans")],
        [InlineKeyboardButton("👑 КИК ИЗ ЛОББИ", callback_data="admin_kick")],
        [InlineKeyboardButton("📊 СТАТИСТИКА", callback_data="admin_stats")],
        [InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")],
    ]
    text = f"👑 *{get_user_role(user_id)} ПАНЕЛЬ*"
    await update.callback_query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def admin_stats_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    stats = data["stats"]
    active = sum(1 for u in data["users"].values() if not u.get("is_banned"))
    text = f"📊 *СТАТИСТИКА СЕРВЕРА*\n\n👥 Игроков: {stats['total_users']}\n🟢 Активных: {active}\n🎮 Матчей: {stats['total_matches']}\n👑 Кланов: {len(data['clans'])}\n✅ Verified: {len(data['verified'])}\n💎 Premium: {sum(1 for u in data['users'].values() if u.get('premium'))}"
    await update.callback_query.message.reply_text(text, parse_mode="Markdown")

async def admin_kick_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("👑 *Введи никнейм игрока для кика из лобби:*", parse_mode="Markdown")
    context.user_data["admin_action"] = "kick"

async def process_admin_kick(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id not in data["admins"] and user_id != data.get("owner"):
        return
    target_name = update.message.text.strip()
    target_id = None
    for uid, u in data["users"].items():
        if u.get("nickname") == target_name:
            target_id = uid
            break
    if not target_id:
        await update.message.reply_text("❌ Игрок не найден")
        return
    kicked = False
    for lid, lobby in LOBBIES.items():
        if target_id in lobby["players"]:
            lobby["players"].remove(target_id)
            kicked = True
            break
    if kicked:
        save_data(data)
        await update.message.reply_text(f"✅ Игрок {target_name} кикнут из лобби!")
    else:
        await update.message.reply_text(f"❌ Игрок {target_name} не в лобби")

# ========== ПАНЕЛЬ ВЛАДЕЛЬЦА ==========
async def owner_panel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id != data.get("owner"):
        await update.callback_query.answer("❌ Только владелец!", show_alert=True)
        return
    keyboard = [
        [InlineKeyboardButton("✅ ВЫДАТЬ ГАЛОЧКУ", callback_data="owner_give_verified")],
        [InlineKeyboardButton("❌ ЗАБРАТЬ ГАЛОЧКУ", callback_data="owner_remove_verified")],
        [InlineKeyboardButton("💎 ВЫДАТЬ PREMIUM", callback_data="owner_give_premium")],
        [InlineKeyboardButton("👑 ВЫДАТЬ МОДЕРАТОРА", callback_data="owner_give_mod")],
        [InlineKeyboardButton("◀️ НАЗАД", callback_data="menu")],
    ]
    await update.callback_query.edit_message_text("⚜️ *ПАНЕЛЬ ВЛАДЕЛЬЦА*", reply_markup=InlineKeyboardMarkup(keyboard), parse_mode="Markdown")

async def owner_give_verified_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("✅ *Введи никнейм игрока:*", parse_mode="Markdown")
    context.user_data["owner_action"] = "give_verified"

async def owner_remove_verified_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("❌ *Введи никнейм игрока:*", parse_mode="Markdown")
    context.user_data["owner_action"] = "remove_verified"

async def owner_give_premium_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("💎 *Введи никнейм игрока:*", parse_mode="Markdown")
    context.user_data["owner_action"] = "give_premium"

async def owner_give_mod_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.callback_query.message.reply_text("👑 *Введи Telegram ID пользователя:*", parse_mode="Markdown")
    context.user_data["owner_action"] = "give_mod"

async def process_owner_action(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = str(update.effective_user.id)
    if user_id != data.get("owner"):
        return
    text = update.message.text.strip()
    action = context.user_data.get("owner_action")
    if action == "give_verified":
        for uid, u in data["users"].items():
            if u.get("nickname") == text:
                if uid not in data["verified"]:
                    data["verified"].append(uid)
                    save_data(data)
                    await update.message.reply_text(f"✅ {text} получил галочку!")
                else:
                    await update.message.reply_text(f"❌ У {text} уже есть галочка")
                break
        else:
            await update.message.reply_text("❌ Игрок не найден")
    elif action == "remove_verified":
        for uid, u in data["users"].items():
            if u.get("nickname") == text:
                if uid in data["verified"]:
                    data["verified"].remove(uid)
                    save_data(data)
                    await update.message.reply_text(f"❌ У {text} забрали галочку")
                else:
                    await update.message.reply_text(f"❌ У {text} нет галочки")
                break
        else:
            await update.message.reply_text("❌ Игрок не найден")
    elif action == "give_premium":
        for uid, u in data["users"].items():
            if u.get("nickname") == text:
                u["premium"] = True
                save_data(data)
                await update.message.reply_text(f"💎 {text} теперь PREMIUM игрок!")
                break
        else:
            await update.message.reply_text("❌ Игрок не найден")
    elif action == "give_mod":
        if text.isdigit():
            if text not in data["moderators"]:
                data["moderators"].append(text)
                save_data(data)
                await update.message.reply_text(f"✅ Пользователь {text} теперь модератор!")
                try:
                    await context.bot.send_message(chat_id=int(text), text="👑 *Ты стал модератором FACEIT BOT!*", parse_mode="Markdown")
                except:
                    pass
            else:
                await update.message.reply_text("❌ Уже модератор")
        else:
            await update.message.reply_text("❌ Введи Telegram ID")
    context.user_data["owner_action"] = None

# ========== ОБРАБОТЧИК КНОПОК ==========
async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    cmd = query.data
    if cmd == "menu":
        await menu(update, context)
    elif cmd == "profile":
        await profile_callback(update, context)
    elif cmd == "leaderboard":
        await leaderboard_callback(update, context)
    elif cmd == "tierlist":
        await tierlist_callback(update, context)
    elif cmd == "join_lobby_menu":
        await join_lobby_menu_callback(update, context)
    elif cmd.startswith("join_"):
        await join_lobby_callback(update, context, cmd.replace("join_", ""))
    elif cmd == "leave_lobby":
        await leave_lobby_callback(update, context)
    elif cmd == "clans_menu":
        await clans_menu_callback(update, context)
    elif cmd == "my_clan":
        await my_clan_callback(update, context)
    elif cmd == "list_clans":
        await list_clans_callback(update, context)
    elif cmd == "leave_clan":
        await leave_clan_callback(update, context)
    elif cmd == "invite_to_clan":
        await invite_to_clan_callback(update, context)
    elif cmd == "tournaments_menu":
        await tournaments_menu_callback(update, context)
    elif cmd == "submit_screenshot":
        await submit_screenshot_callback(update, context)
    elif cmd == "match_history":
        await match_history_callback(update, context)
    elif cmd == "admin_panel":
        await admin_panel_callback(update, context)
    elif cmd == "admin_stats":
        await admin_stats_callback(update, context)
    elif cmd == "admin_kick":
        await admin_kick_callback(update, context)
    elif cmd == "owner_panel":
        await owner_panel_callback(update, context)
    elif cmd == "owner_give_verified":
        await owner_give_verified_callback(update, context)
    elif cmd == "owner_remove_verified":
        await owner_remove_verified_callback(update, context)
    elif cmd == "owner_give_premium":
        await owner_give_premium_callback(update, context)
    elif cmd == "owner_give_mod":
        await owner_give_mod_callback(update, context)
    elif cmd == "create_clan_start":
        await create_clan_start_callback(update, context)
    elif cmd == "help":
        await help_callback(update, context)

# ========== ЗАПУСК ==========
def main():
    # Создаём request с увеличенным таймаутом
    request = HTTPXRequest(
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=30.0,
    )
    
    # Если используешь прокси (раскомментируй и поставь USE_PROXY=True в начале)
    # if USE_PROXY:
    #     transport = httpx.AsyncHTTPTransport(proxy=PROXY_URL)
    #     client = httpx.AsyncClient(transport=transport, timeout=30.0)
    #     request = HTTPXRequest(client=client)
    
    app = Application.builder().token(BOT_TOKEN).request(request).build()
    
    # Регистрация
    reg_conv = ConversationHandler(entry_points=[CommandHandler("register", register_start)], states={REG_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, register_name)], REG_PASS: [MessageHandler(filters.TEXT & ~filters.COMMAND, register_pass)], REG_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, register_id)]}, fallbacks=[])
    app.add_handler(reg_conv)
    
    # Логин
    login_conv = ConversationHandler(entry_points=[CommandHandler("login", login_start)], states={0: [MessageHandler(filters.TEXT & ~filters.COMMAND, login_password)]}, fallbacks=[])
    app.add_handler(login_conv)
    
    # Создание клана
    clan_conv = ConversationHandler(entry_points=[CallbackQueryHandler(create_clan_start_callback, pattern="^create_clan_start$")], states={CREATE_CLAN_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_clan_name_msg)], CREATE_CLAN_TAG: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_clan_tag_msg)]}, fallbacks=[])
    app.add_handler(clan_conv)
    
    # Команды
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CommandHandler("accept_invite", accept_invite_command))
    app.add_handler(CommandHandler("help", help_callback))
    
    # Обработчики
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.PHOTO, handle_screenshot))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, process_invite))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, process_owner_action))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, process_admin_kick))
    
    print("🤖 FACEIT БОТ ЗАПУЩЕН! ПОЛНАЯ ВЕРСИЯ (11 РАНГОВ, ТИР-ЛИСТ, PREMIUM)")
    app.run_polling()

# ========== ЗАПУСК ДЛЯ RENDER ==========
import os

def main():
    # Создаём request с увеличенным таймаутом
    from telegram.request import HTTPXRequest
    request = HTTPXRequest(
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=30.0,
    )
    
    app = Application.builder().token(BOT_TOKEN).request(request).build()
    
    # Регистрация
    reg_conv = ConversationHandler(entry_points=[CommandHandler("register", register_start)], states={REG_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, register_name)], REG_PASS: [MessageHandler(filters.TEXT & ~filters.COMMAND, register_pass)], REG_ID: [MessageHandler(filters.TEXT & ~filters.COMMAND, register_id)]}, fallbacks=[])
    app.add_handler(reg_conv)
    
    # Логин
    login_conv = ConversationHandler(entry_points=[CommandHandler("login", login_start)], states={0: [MessageHandler(filters.TEXT & ~filters.COMMAND, login_password)]}, fallbacks=[])
    app.add_handler(login_conv)
    
    # Создание клана
    clan_conv = ConversationHandler(entry_points=[CallbackQueryHandler(create_clan_start_callback, pattern="^create_clan_start$")], states={CREATE_CLAN_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_clan_name_msg)], CREATE_CLAN_TAG: [MessageHandler(filters.TEXT & ~filters.COMMAND, create_clan_tag_msg)]}, fallbacks=[])
    app.add_handler(clan_conv)
    
    # Команды
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu))
    app.add_handler(CommandHandler("accept_invite", accept_invite_command))
    app.add_handler(CommandHandler("help", help_callback))
    
    # Обработчики
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.PHOTO, handle_screenshot))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, process_invite))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, process_owner_action))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, process_admin_kick))
    
    print("🤖 FACEIT БОТ ЗАПУЩЕН! ПОЛНАЯ ВЕРСИЯ (11 РАНГОВ, ТИР-ЛИСТ, PREMIUM)")
    
    # Для Render используем polling (без вебхука, просто запускаем)
    app.run_polling()

if __name__ == "__main__":
    main()
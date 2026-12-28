import asyncio
import logging
import os
import sqlite3
from datetime import datetime, timedelta

from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
)

logging.basicConfig(level=logging.INFO)

# ================= SOZLAMALAR =================
BOT_TOKEN = "9129024443:AAGwVM29oEcP8Tp7vFpodcxQjYiKJdJrkm8"
ADMIN_ID = 8482836756
PORT = int(os.getenv("PORT", 10000))

# Qoidalar
DAILY_BONUS_NORMAL = 10
DAILY_BONUS_VIP = 25

ORDER_PRICE_NORMAL = 7
ORDER_PRICE_VIP = 5

PENALTY_NORMAL = 10
PENALTY_VIP = 7

VIP_JOIN_BONUS = 120
MENU_BUTTONS = [
    "📢 Ball yig'ish (Obuna)",
    "👍 Reaksiya vazifalari",
    "➕ Buyurtma berish",
    "🎁 Kunlik bonus",
    "👥 Do'stlarni taklif qilish",
    "⚡ VIP / Ball olish",
    "📖 Qoidalar",
    "👤 Kabinet",
    "🛡 Obunani tekshirish",
]
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# ================= BAZA (SQLITE) =================
conn = sqlite3.connect("bot_database.db", check_same_thread=False)
cur = conn.cursor()


def init_db():
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            full_name TEXT,
            balance INTEGER DEFAULT 0,
            is_vip INTEGER DEFAULT 0,
            referrals INTEGER DEFAULT 0,
            orders_count INTEGER DEFAULT 0,
            last_bonus TEXT DEFAULT ''
        )
        """
    )
    try:
        cur.execute("ALTER TABLE users ADD COLUMN vip_until INTEGER DEFAULT 0")
        conn.commit()
    except sqlite3.OperationalError:
        pass
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            channel TEXT,
            needed INTEGER,
            done INTEGER DEFAULT 0,
            price_per_sub INTEGER DEFAULT 7,
            status TEXT DEFAULT 'active'
        )
        """
    )
    # Eski jadvalda is_vip ustuni bo'lmasa qo'shish
    cur.execute("PRAGMA table_info(users)")
    columns = [col[1] for col in cur.fetchall()]
    if "is_vip" not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN is_vip INTEGER DEFAULT 0")
    if "last_bonus" not in columns:
        cur.execute("ALTER TABLE users ADD COLUMN last_bonus TEXT DEFAULT ''")
    conn.commit()


init_db()


def get_user(user_id: int, full_name: str = "Foydalanuvchi"):
    cur.execute(
        "SELECT user_id, full_name, balance, is_vip, referrals, orders_count, last_bonus FROM users WHERE user_id = ?",
        (user_id,),
    )
    row = cur.fetchone()
    if not row:
        cur.execute(
            "INSERT INTO users (user_id, full_name, balance, is_vip) VALUES (?, ?, 0, 0)",
            (user_id, full_name),
        )
        conn.commit()
        return (user_id, full_name, 0, 0, 0, 0, "")
    return row


def is_user_vip(user_id: int) -> bool:
    cur.execute("SELECT is_vip FROM users WHERE user_id = ?", (user_id,))
    row = cur.fetchone()
    return bool(row and row[0] == 1)


# ================= HOLATLAR (FSM) =================
class OrderState(StatesGroup):
    waiting_channel = State()
    waiting_count = State()

class OrderState(StatesGroup):
    waiting_channel = State()
    waiting_count = State()
    waiting_reaction_link = State()
    waiting_reaction_count = State()

class AdminState(StatesGroup):
    waiting_user_id_add = State()
    waiting_amount_add = State()
    waiting_vip_user_id = State()


# ================= KLAVIATURALAR =================
def main_menu(user_id: int) -> ReplyKeyboardMarkup:
    rows = [
        [
            KeyboardButton(text="📢 Ball yig'ish (Obuna)"),
            KeyboardButton(text="👍 Reaksiya vazifalari"),
        ],
        [
            KeyboardButton(text="➕ Buyurtma berish"),
            KeyboardButton(text="🎁 Kunlik bonus"),
        ],
        [
            KeyboardButton(text="👥 Do'stlarni taklif qilish"),
            KeyboardButton(text="⚡ VIP / Ball olish"),
        ],
        [
            KeyboardButton(text="📖 Qoidalar"),
            KeyboardButton(text="👤 Kabinet"),
        ],
        [
            KeyboardButton(text="🛡 Obunani tekshirish"),
        ],
    ]
    if user_id == ADMIN_ID:
        rows.append([KeyboardButton(text="🛠 Admin panel")])
    return ReplyKeyboardMarkup(keyboard=rows, resize_keyboard=True)
 # ================= ASOSIY MENYU & KABINET =================
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user = get_user(message.from_user.id, message.from_user.full_name)
    await message.answer(
        f"👋 Assalomu alaykum, <b>{message.from_user.full_name}</b>!\n\n"
        f"Botga xush kelibsiz. Kerakli bo‘limni pastdagi menyudan tanlang:",
        parse_mode="HTML",
        reply_markup=main_menu(message.from_user.id),
    )


@dp.message(F.text == "👤 Kabinet")
async def cabinet(message: types.Message):
    user = get_user(message.from_user.id, message.from_user.full_name)
    _, _, balance, is_vip, referrals, orders_count, _ = user
    status_text = "⚡ VIP" if is_vip == 1 else "Oddiy"

    await message.answer(
        f"👤 <b>Shaxsiy kabinet</b>\n\n"
        f"🆔 ID: <code>{message.from_user.id}</code>\n"
        f"💰 Balans: <b>{balance} ball</b>\n"
        f"👥 Taklif qilgan do'stlar: <b>{referrals} ta</b>\n"
        f"📦 Buyurtmalar soni: <b>{orders_count} ta</b>\n"
        f"⭐ Status: <b>{status_text}</b>",
        parse_mode="HTML",
    )


# ================= KUNLIK BONUS =================
@dp.message(F.text == "🎁 Kunlik bonus")
async def daily_bonus(message: types.Message):
    uid = message.from_user.id
    user = get_user(uid, message.from_user.full_name)
    _, _, balance, is_vip, _, _, last_bonus = user

    now = datetime.now()
    if last_bonus:
        try:
            last_dt = datetime.fromisoformat(last_bonus)
            diff = now - last_dt
            if diff < timedelta(hours=24):
                rem = timedelta(hours=24) - diff
                hours = rem.seconds // 3600
                minutes = (rem.seconds % 3600) // 60
                await message.answer(
                    f"⏳ <b>Kunlik bonusni olgansiz.</b>\n"
                    f"Keyingi bonusgacha: <b>{hours} soat {minutes} daqiqa</b> qoldi.",
                    parse_mode="HTML",
                )
                return
        except ValueError:
            pass

    bonus = DAILY_BONUS_VIP if is_vip == 1 else DAILY_BONUS_NORMAL
    cur.execute(
        "UPDATE users SET balance = balance + ?, last_bonus = ? WHERE user_id = ?",
        (bonus, now.isoformat(), uid),
    )
    conn.commit()
    await message.answer(
        f"🎁 <b>Kunlik bonus qabul qilindi!</b>\n"
        f"Hisobingizga <b>+{bonus} ball</b> qo‘shildi.",
        parse_mode="HTML",
    )


# ================= VIP / BALL OLISH =================
@dp.message(F.text == "⚡ VIP / Ball olish")
async def vip_info(message: types.Message):
    await message.answer(
        "⚡ <b>VIP Status va Ball sotib olish</b>\n\n"
        "💎 <b>VIP imkoniyatlari:</b>\n"
        "• 🎁 VIP ulanganda darhol <b>+120 ball</b> beriladi\n"
        "• 📉 Buyurtmalarda ball tejaladi (<b>1 ta obunachi = 5 ball</b>)\n"
        "• 🔥 Kunlik bonus <b>25 ball</b> gacha oshiriladi\n"
        "• ⚖️ Kanaldan chiqqanda jarima faqat <b>5 ball</b> yechiladi\n"
        "• 🚀 Buyurtmalaringiz ro'yxatda ustuvor bajariladi\n\n"
        "💰 <b>VIP tariflar:</b>\n"
        "• 1 oylik VIP — <b>15 000 so'm</b>\n"
        "• 3 oylik VIP — <b>40 000 so'm</b>\n"
        f"📩 VIP yoki ball olish uchun adminga murojaat qiling (ID raqamingiz: <code>{message.from_user.id}</code>).",
        parse_mode="HTML",
    )
import time
def grant_vip(user_id: int, days: int = 90) -> int:
  now = int(time.time())
  row = cur.execute(
      "SELECT vip_until FROM users WHERE user_id = ?", (user_id,)
  ).fetchone()
  current_until = row[0] if row and row[0] else 0
  base = current_until if current_until > now else now
  new_until = base + days * 86400
  cur.execute(
      "UPDATE users SET is_vip = 1, vip_until = ? WHERE user_id = ?",
      (new_until, user_id),
  )
  conn.commit()
  return new_until


def is_user_vip(user_id: int) -> bool:
  now = int(time.time())
  row = cur.execute(
      "SELECT is_vip, vip_until FROM users WHERE user_id = ?", (user_id,)
  ).fetchone()
  if not row:
    return False
  is_vip, vip_until = row[0], row[1] or 0
  if is_vip and vip_until > 0 and vip_until <= now:
    cur.execute(
        "UPDATE users SET is_vip = 0, vip_until = 0 WHERE user_id = ?",
        (user_id,),
    )
    conn.commit()
    return False
  return bool(is_vip)
@dp.message(F.text.startswith("/addvip"))
async def cmd_add_vip(message: types.Message):
  if message.from_user.id != ADMIN_ID:
    return
  parts = (message.text or "").split()
  if len(parts) < 2 or not parts[1].isdigit():
    await message.answer(
        "Foydalanish: <code>/addvip USER_ID [kun]</code> (masalan:"
        " <code>/addvip 8862362498 90</code>)",
        parse_mode="HTML",
    )
    return
  target_id = int(parts[1])
  days = int(parts[2]) if len(parts) >= 3 and parts[2].isdigit() else 90
  until_ts = grant_vip(target_id, days=days)
  until_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(until_ts))
  await message.answer(
      f"✅ <code>{target_id}</code> ga <b>{days} kunlik</b> VIP berildi.\nTugash"
      f" vaqti: <b>{until_str}</b>",
      parse_mode="HTML",
  )
async def vip_expiration_watcher():
  while True:
    now = int(time.time())
    cur.execute(
        "UPDATE users SET is_vip = 0, vip_until = 0 WHERE is_vip = 1 AND"
        " vip_until > 0 AND vip_until <= ?",
        (now,),
    )
    conn.commit()
    await asyncio.sleep(3600)
    asyncio.create_task(vip_expiration_watcher())

# ================= BUYURTMA BERISH =================
@dp.message(F.text == "➕ Buyurtma berish")
async def order_start(message: types.Message, state: FSMContext):
    get_user(message.from_user.id, message.from_user.full_name)
    await state.set_state(OrderState.waiting_channel)
    await message.answer(
        "📢 Kanal usernameni yuboring (masalan: <code>@kanalim</code>).\n\n"
        "⚠️ <b>Muhim:</b> Oldin botni o'sha kanalga Admin qilib qo'ying!",
        parse_mode="HTML",
    )
@dp.message(OrderState.waiting_channel, ~F.text.in_(MENU_BUTTONS))
async def order_get_channel(message: types.Message, state: FSMContext):
    channel = message.text.strip()
    if not channel.startswith("@"):
        await message.answer("❌ Kanal username <code>@</code> bilan boshlanishi kerak (masalan: <code>@kanalim</code>):", parse_mode="HTML")
        return

    vip = is_user_vip(message.from_user.id)
    price = ORDER_PRICE_VIP if vip else ORDER_PRICE_NORMAL
    await state.update_data(channel=channel, price=price)
    await state.set_state(OrderState.waiting_count)
    await message.answer(
        f"🔢 Nechta obunachi kerak? (Minimum 5 ta, 1 ta = <b>{price} ball</b>):",
        parse_mode="HTML",
    )


@dp.message(OrderState.waiting_count)
async def order_get_count(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("❌ Iltimos, faqat raqam kiriting (masalan: 10):")
        return

    count = int(message.text)
    if count < 5:
        await message.answer("❌ Kamida <b>5 ta</b> obunachi buyurtma berish mumkin (masalan: 10):", parse_mode="HTML")
        return

    data = await state.get_data()
    channel = data["channel"]
    price = data["price"]
    total_cost = count * price

    user = get_user(message.from_user.id, message.from_user.full_name)
    balance = user[2]

    if balance < total_cost:
        await message.answer(
            f"❌ Balans yetarli emas! Kerak: <b>{total_cost} ball</b>, sizda: <b>{balance} ball</b>.",
            parse_mode="HTML",
        )
        await state.clear()
        return

    cur.execute(
        "UPDATE users SET balance = balance - ?, orders_count = orders_count + 1 WHERE user_id = ?",
        (total_cost, message.from_user.id),
    )
    cur.execute(
        "INSERT INTO orders (user_id, channel, needed, price_per_sub, status) VALUES (?, ?, ?, ?, 'active')",
        (message.from_user.id, channel, count, price),
    )
    conn.commit()
    await state.clear()

    await message.answer(
        f"✅ <b>Buyurtma qabul qilindi!</b>\n\n"
        f"📢 Kanal: <b>{channel}</b>\n"
        f"👥 Obunachilar: <b>{count} ta</b>\n"
        f"💰 Sarflangan ball: <b>{total_cost} ball</b> ({price} ball/ta)",
        parse_mode="HTML",
    )
@dp.message(F.text == "👍 Reaksiya buyurtma")
async def reaction_order_start(message: types.Message, state: FSMContext):
    get_user(message.from_user.id, message.from_user.full_name)
    await state.set_state(OrderState.waiting_reaction_link)
    await message.answer(
        "👍 Reaksiya qo‘yiladigan post havolasini yuboring (masalan: <code>https://t.me/kanalim/12</code>):",
        parse_mode="HTML",
    )


@dp.message(OrderState.waiting_reaction_link)
async def reaction_order_get_link(message: types.Message, state: FSMContext):
    link = message.text.strip()
    if not (link.startswith("https://t.me/") or link.startswith("http://t.me/")):
        await message.answer(
            "❌ To‘g‘ri Telegram post havolasini yuboring (<code>https://t.me/...</code>):",
            parse_mode="HTML",
        )
        return

    vip = is_user_vip(message.from_user.id)
    price = REACTION_PRICE_VIP if vip else REACTION_PRICE_NORMAL
    await state.update_data(post_link=link, price=price)
    await state.set_state(OrderState.waiting_reaction_count)
    await message.answer(
        f"🔢 Nechta reaksiya kerak? (Minimum 5 ta, 1 ta = <b>{price} ball</b>):",
        parse_mode="HTML",
    )


@dp.message(OrderState.waiting_reaction_count)
async def reaction_order_get_count(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("❌ Iltimos, faqat raqam kiriting (masalan: 10):")
        return

    count = int(message.text)
    if count < 5:
        await message.answer("❌ Kamida <b>5 ta</b> reaksiya buyurtma berish mumkin:", parse_mode="HTML")
        return

    data = await state.get_data()
    post_link = data["post_link"]
    price = data["price"]
    total_cost = count * price

    user = get_user(message.from_user.id, message.from_user.full_name)
    balance = user[2]

    if balance < total_cost:
        await message.answer(
            f"❌ Balans yetarli emas! Kerak: <b>{total_cost} ball</b>, sizda: <b>{balance} ball</b>.",
            parse_mode="HTML",
        )
        await state.clear()
        return

    cur.execute(
        "UPDATE users SET balance = balance - ?, orders_count = orders_count + 1 WHERE user_id = ?",
        (total_cost, message.from_user.id),
    )
    cur.execute(
        """
        INSERT INTO orders (user_id, channel, post_link, needed, price_per_sub, task_type, status)
        VALUES (?, ?, ?, ?, ?, 'reaction', 'active')
        """,
        (message.from_user.id, post_link, post_link, count, price),
    )
    conn.commit()
    await state.clear()

    await message.answer(
        f"✅ <b>Reaksiya buyurtmasi qabul qilindi!</b>\n\n"
        f"🔗 Post: {post_link}\n"
        f"👍 Reaksiyalar: <b>{count} ta</b>\n"
        f"💰 Sarflangan ball: <b>{total_cost} ball</b> ({price} ball/ta)",
        parse_mode="HTML",
    )

# ================= BOSHQA BO'LIMLAR =================
@dp.message(F.text == "📢 Ball yig'ish (Obuna)")
async def earn_subs(message: types.Message):
    cur.execute("SELECT id, channel, needed, done FROM orders WHERE status = 'active' AND done < needed LIMIT 1")
    order = cur.fetchone()
    if not order:
        await message.answer("📭 Hozircha faol obuna vazifalari yo'q. Keyinroq urinib ko'ring!")
        return
    _, channel, needed, done = order
    await message.answer(
        f"📢 <b>{channel}</b> kanaliga obuna bo'ling!\n"
        f"Bajarildi: <b>{done}/{needed}</b>",
        parse_mode="HTML",
    )

REACTION_PRICE_NORMAL = 4
REACTION_PRICE_VIP = 2
@dp.message(F.text == "📖 Qoidalar")
async def show_rules(message: types.Message):
  rules_text = (
      "<b>OBUNACHI BOT - Qoidalar va ishlash tartibi</b>\n\n"
      f"🎁 <b>Kunlik bonus:</b> Oddiy - {DAILY_BONUS_NORMAL} ball, VIP -"
      f" {DAILY_BONUS_VIP} ball\n"
      f"📌 <b>Buyurtma narxi:</b> Oddiy - {ORDER_PRICE_NORMAL} ball, VIP -"
      f" {ORDER_PRICE_VIP} ball\n"
      f"⚠️ <b>Kanaldan chiqish jarimasi:</b> Oddiy - -{PENALTY_NORMAL} ball,"
      f" VIP - -{PENALTY_VIP} ball\n"
      f"💎 <b>VIP qo'shilish bonusi:</b> {VIP_JOIN_BONUS} ball\n"
      "🚫 Soxta akkaunt va botni aldash taqiqlanadi."
  )
  await message.answer(rules_text, parse_mode="HTML")



@dp.message(F.text == "👍 Reaksiya vazifalari")
async def reaction_tasks(message: types.Message):
    await message.answer("👍 Hozircha reaksiya vazifalari yo'q. Keyinroq tekshirib ko'ring!")


@dp.message(F.text == "👥 Do'stlarni taklif qilish")
async def invite_friends(message: types.Message):
    bot_info = await bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start={message.from_user.id}"
    await message.answer(
        f"👥 <b>Do'stlarni taklif qilish</b>\n\n"
        f"Sizning shaxsiy havolangiz:\n<code>{ref_link}</code>",
        parse_mode="HTML",
    )


@dp.message(F.text == "🛡 Obunani tekshirish")
async def check_sub(message: types.Message):
    await message.answer("🛡 Sizda tekshiriladigan faol obunalar yo'q — hammasi joyida!")


# ================= ADMIN PANEL =================
@dp.message(F.text == "🛠 Admin panel")
async def admin_panel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    cur.execute("SELECT COUNT(*) FROM users")
    u_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders WHERE status = 'active'")
    o_count = cur.fetchone()[0]

   kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Foydalanuvchiga ball berish", callback_data="adm_add_ball")],
        [InlineKeyboardButton(text="⚡ VIP berish (30 kun)", callback_data="adm_vip_30")],
        [InlineKeyboardButton(text="⚡ VIP berish (90 kun)", callback_data="adm_vip_90")],
    ])
    await message.answer(
        f"🛠 <b>Admin Panel</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{u_count} ta</b>\n"
        f"📦 Faol buyurtmalar: <b>{o_count} ta</b>",
        parse_mode="HTML",
        reply_markup=kb,
    )


# --- BALL BERISH ---
@dp.callback_query(F.data == "adm_add_ball")
async def adm_ask_id(call: types.CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        return
    await call.message.answer("🆔 Ball bermoqchi bo‘lgan foydalanuvchi ID raqamini kiriting:")
    await state.set_state(AdminState.waiting_user_id_add)
    await call.answer()


@dp.message(AdminState.waiting_user_id_add)
async def adm_get_id(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.text.isdigit():
        await message.answer("❌ Raqam kiriting.")
        return
    await state.update_data(target_uid=int(message.text))
    await state.set_state(AdminState.waiting_amount_add)
    await message.answer("💰 Necha ball qo‘shmoqchisiz? (Masalan: 100):")


@dp.message(AdminState.waiting_amount_add)
async def adm_get_amount(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.text.lstrip("-").isdigit():
        await message.answer("❌ Raqam kiriting.")
        return
    amount = int(message.text)
    data = await state.get_data()
    uid = data["target_uid"]

    cur.execute("SELECT user_id FROM users WHERE user_id = ?", (uid,))
    if not cur.fetchone():
        await message.answer("❌ Bunday ID bazada topilmadi!")
        await state.clear()
        return

    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, uid))
    conn.commit()
    await state.clear()
    await message.answer(
        f"✅ Foydalanuvchi (<code>{uid}</code>) balansiga <b>{amount} ball</b> o'zgartirish kiritildi!",
        parse_mode="HTML",
    )
    try:
        await bot.send_message(
            uid,
            f"🎉 Admin tomonidan hisobingizga <b>+{amount} ball</b> qo‘shildi!",
            parse_mode="HTML",
        )
@dp.callback_query(F.data.in_({"adm_vip_30", "adm_vip_90"}))
async def adm_vip_choose(callback: types.CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return
    days = 30 if callback.data == "adm_vip_30" else 90
    await state.update_data(vip_days=days)
    await state.set_state(AdminState.waiting_vip_user)
    await callback.message.answer(f"Foydalanuvchi ID sini yuboring ({days} kunlik VIP):")
    await callback.answer()

@dp.message(AdminState.waiting_vip_user)
async def adm_vip_set_user(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.text or not message.text.isdigit():
        await message.answer("❌ Raqam kiriting (foydalanuvchi ID).")
        return
    target_id = int(message.text.strip())
    data = await state.get_data()
    days = data.get("vip_days", 90)
    until_ts = grant_vip(target_id, days=days)
    until_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(until_ts))
    await state.clear()
    await message.answer(
        f"✅ <code>{target_id}</code> ga <b>{days} kunlik</b> VIP berildi.\nTugash vaqti: <b>{until_str}</b>",
        parse_mode="HTML",
    )
    except Exception:
        pass


# --- VIP BERISH (+120 BALL) ---
@dp.callback_query(F.data == "adm_give_vip")
async def adm_vip_ask_id(call: types.CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        return
    await call.message.answer("⚡ VIP bermoqchi bo‘lgan foydalanuvchi ID raqamini kiriting:")
    await state.set_state(AdminState.waiting_vip_user_id)
    await call.answer()


@dp.message(AdminState.waiting_vip_user_id)
async def adm_vip_activate(message: types.Message, state: FSMContext):
    if message.from_user.id != ADMIN_ID:
        return
    if not message.text.isdigit():
        await message.answer("❌ Raqam kiriting.")
        return
    uid = int(message.text)

    cur.execute("SELECT user_id FROM users WHERE user_id = ?", (uid,))
    if not cur.fetchone():
        await message.answer("❌ Bunday ID bazada topilmadi!")
        await state.clear()
        return
    cur.execute(
        "UPDATE users SET is_vip = 1, balance = balance + ? WHERE user_id = ?",
        (VIP_JOIN_BONUS, uid),
    )
    conn.commit()
    await state.clear()
    await message.answer(
        f"⚡ Foydalanuvchi (<code>{uid}</code>) ga <b>VIP status</b> yoqildi va <b>+{VIP_JOIN_BONUS} ball</b> berildi!",
        parse_mode="HTML",
    )
    try:
        await bot.send_message(
            uid,
            f"⚡ <b>Tabriklaymiz! Sizga VIP status faollashtirildi!</b>\n"
            f"🎁 Hisobingizga <b>+{VIP_JOIN_BONUS} ball</b> bonus qo‘shildi!",
            parse_mode="HTML",
        )
    except Exception:
        pass


# ================= RENDER WEB SERVER + BOT START =================
async def health_check(request):
    return web.Response(text="Bot ishlayapti!")


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()


async def main():
    await start_web_server()
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

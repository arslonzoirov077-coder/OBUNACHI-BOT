import asyncio
import logging
import os
import sqlite3
import time
from aiohttp import web
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
)

# ================= SOZLAMALAR =================
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_ID =8862362498

SUB_REWARD = 5          # Obuna bo'lgani uchun ball
SUB_PRICE = 7           # 1 ta obunachi buyurtma narxi
REACT_REWARD = 2        # Reaksiya uchun ball
REACT_PRICE = 3         # 1 ta reaksiya buyurtma narxi
REF_REWARD = 10         # Referal uchun ball
DAILY_BONUS = 15        # Kunlik bonus
ANTI_LEAVE_PENALTY = 7  # Kanaldan chiqib ketsa jarima

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# ================= MA'LUMOTLAR BAZASI =================
conn = sqlite3.connect("bot_data.db", check_same_thread=False)
cur = conn.cursor()

cur.execute("""
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY,
    full_name TEXT,
    balance INTEGER DEFAULT 10,
    referrals INTEGER DEFAULT 0,
    invited_by INTEGER DEFAULT 0,
    last_bonus INTEGER DEFAULT 0,
    is_vip INTEGER DEFAULT 0
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER,
    order_type TEXT,
    target TEXT,
    chat_id TEXT,
    total_count INTEGER,
    done_count INTEGER DEFAULT 0,
    is_vip INTEGER DEFAULT 0,
    status TEXT DEFAULT 'active'
)
""")

cur.execute("""
CREATE TABLE IF NOT EXISTS completed_tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    order_id INTEGER,
    chat_id TEXT,
    order_type TEXT,
    penalized INTEGER DEFAULT 0
)
""")
conn.commit()


# ================= HOLATLAR (FSM) =================
class OrderState(StatesGroup):
    waiting_sub_channel = State()
    waiting_sub_count = State()
    waiting_react_link = State()
    waiting_react_count = State()


class AdminState(StatesGroup):
    waiting_user_id_add = State()
    waiting_amount_add = State()


# ================= TUGMALAR =================
def main_menu(user_id: int):
    kb = [
        [KeyboardButton(text="📢 Ball yig‘ish (Obuna)"), KeyboardButton(text="👍 Reaksiya vazifalari")],
        [KeyboardButton(text="➕ Buyurtma berish"), KeyboardButton(text="🎁 Kunlik bonus")],
        [KeyboardButton(text="👥 Do‘stlarni taklif qilish"), KeyboardButton(text="⚡ VIP / Ball olish")],
        [KeyboardButton(text="📊 Top foydalanuvchilar"), KeyboardButton(text="👤 Kabinet")],
        [KeyboardButton(text="🛡️ Obunani tekshirish")],
    ]
    if user_id == ADMIN_ID:
        kb.append([KeyboardButton(text="🛠️ Admin panel")])
    return ReplyKeyboardMarkup(keyboard=kb, resize_keyboard=True)


# ================= YORDAMCHI FUNKSIYALAR =================
def get_user(user_id: int):
    cur.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    return cur.fetchone()


def register_user(user_id: int, full_name: str, invited_by: int = 0):
    if not get_user(user_id):
        cur.execute(
            "INSERT INTO users (user_id, full_name, balance, invited_by) VALUES (?, ?, 10, ?)",
            (user_id, full_name, invited_by),
        )
        if invited_by and invited_by != user_id and get_user(invited_by):
            cur.execute(
                "UPDATE users SET balance = balance + ?, referrals = referrals + 1 WHERE user_id = ?",
                (REF_REWARD, invited_by),
            )
            conn.commit()
            return True
        conn.commit()
    return False


async def check_subscription(user_id: int, chat_id: str) -> bool:
    try:
        member = await bot.get_chat_member(chat_id=chat_id, user_id=user_id)
        return member.status in ["member", "administrator", "creator"]
    except Exception:
        return False
 # ================= /START =================
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    args = message.text.split()
    invited_by = 0
    if len(args) > 1 and args[1].isdigit():
        invited_by = int(args[1])

    rewarded = register_user(message.from_user.id, message.from_user.full_name, invited_by)
    if rewarded:
        try:
            await bot.send_message(
                invited_by,
                f"🎉 Yangi do‘stingiz ({message.from_user.full_name}) sizning havolangiz orqali qo‘shildi!\n"
                f"Sizga +{REF_REWARD} ball berildi!",
            )
        except Exception:
            pass

    await message.answer(
        f"👋 Assalomu alaykum, <b>{message.from_user.full_name}</b>!\n\n"
        f"Bu bot orqali kanallarga obuna bo‘lib va postlarga reaksiya bosib <b>ball yig‘ishingiz</b>, "
        f"yig‘ilgan ballar evaziga esa <b>o‘z kanalingizga obunachi va reaksiya</b> buyurtma qilishingiz mumkin!\n\n"
        f"🎁 Boshlang‘ich bonus sifatida hisobingizda <b>10 ball</b> mavjud.",
        parse_mode="HTML",
        reply_markup=main_menu(message.from_user.id),
    )


# ================= KABINET =================
@dp.message(F.text == "👤 Kabinet")
async def cabinet(message: types.Message):
    u = get_user(message.from_user.id)
    if not u:
        register_user(message.from_user.id, message.from_user.full_name)
        u = get_user(message.from_user.id)

    cur.execute("SELECT COUNT(*) FROM orders WHERE owner_id = ?", (message.from_user.id,))
    my_orders = cur.fetchone()[0]
    vip_status = "⚡ VIP faol" if u[6] == 1 else "Oddiy"

    await message.answer(
        f"👤 <b>Shaxsiy kabinet</b>\n\n"
        f"🆔 ID: <code>{u[0]}</code>\n"
        f"💰 Balans: <b>{u[2]} ball</b>\n"
        f"👥 Taklif qilgan do‘stlar: <b>{u[3]} ta</b>\n"
        f"📦 Buyurtmalar soni: <b>{my_orders} ta</b>\n"
        f"⭐ Status: <b>{vip_status}</b>",
        parse_mode="HTML",
    )


# ================= KUNLIK BONUS =================@dp.message(F.text == "🎁 Kunlik bonus")
@dp.message(F.text == "🎁 Kunlik bonus")
async def daily_bonus(message: types.Message):
    u = get_user(message.from_user.id)
    now = int(time.time())
    last_bonus = u[5]
    if now - last_bonus >= 86400:
        cur.execute(
            "UPDATE users SET balance = balance + ?, last_bonus = ? WHERE user_id = ?",
            (DAILY_BONUS, now, message.from_user.id),
        )
        conn.commit()
        await message.answer(
            f"🎁 Tabriklaymiz! Sizga <b>+{DAILY_BONUS} ball</b> kunlik bonus berildi!",
            parse_mode="HTML",
        )

    else:
        qolgan = 86400 - (now - last_bonus)
        soat = qolgan // 3600
        daqiqa = (qolgan % 3600) // 60
        await message.answer(f"⏳ Kunlik bonusni olgansiz.\nKeyingi bonusgacha: <b>{soat} soat {daqiqa} daqiqa</b> qoldi.", parse_mode="HTML")


# ================= REFERAL =================
@dp.message(F.text == "👥 Do‘stlarni taklif qilish")
async def referal_info(message: types.Message):
    me = await bot.get_me()
    ref_link = f"https://t.me/{me.username}?start={message.from_user.id}"
    u = get_user(message.from_user.id)
    await message.answer(
        f"👥 <b>Do‘stlarni taklif qiling va ball oling!</b>\n\n"
        f"Har bir taklif qilgan do‘stingiz uchun <b>+{REF_REWARD} ball</b> beriladi.\n"
        f"Siz taklif qilganlar: <b>{u[3]} ta</b>\n\n"
        f"🔗 Sizning shaxsiy havolangiz:\n<code>{ref_link}</code>",
        parse_mode="HTML",
    )


# ================= BALL YIG'ISH (OBUNA) =================
@dp.message(F.text == "📢 Ball yig‘ish (Obuna)")
async def earn_sub(message: types.Message):
    user_id = message.from_user.id
    cur.execute("""
        SELECT id, target, chat_id FROM orders
        WHERE order_type = 'sub' AND status = 'active' AND owner_id != ?
        AND id NOT IN (SELECT order_id FROM completed_tasks WHERE user_id = ?)
        ORDER BY is_vip DESC, id ASC LIMIT 1
    """, (user_id, user_id))
    task = cur.fetchone()
    if not task:
        await message.answer("📭 Hozircha yangi obuna vazifalari tugadi. Birozdan so‘ng qayta tekshiring!")
        return

    order_id, target, chat_id = task
    clean_username = target.replace("@", "")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Kanalga o‘tish", url=f"https://t.me/{clean_username}")],
        [InlineKeyboardButton(text="✅ Obunani tekshirish", callback_data=f"checksub_{order_id}")],
    ])
    await message.answer(
        f"📢 <b>Vazifa #{order_id}</b>\n\n"
        f"Kanalga obuna bo‘ling va <b>+{SUB_REWARD} ball</b> oling:\n"
        f"👉 {target}\n\n"
        f"⚠️ <i>Eslatma: Kanaldan chiqib ketsangiz, ballar qaytarib olinadi!</i>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("checksub_"))
async def verify_sub(call: types.CallbackQuery):
    order_id = int(call.data.split("_")[1])
    user_id = call.from_user.id

    cur.execute("SELECT id FROM completed_tasks WHERE user_id = ? AND order_id = ?", (user_id, order_id))
    if cur.fetchone():
        await call.answer("Siz bu vazifani bajarib bo‘lgansiz!", show_alert=True)
        return

    cur.execute("SELECT target, chat_id, total_count, done_count, status FROM orders WHERE id = ?", (order_id,))
    order = cur.fetchone()
    if not order or order[4] != "active":
        await call.answer("Bu buyurtma yakunlangan.", show_alert=True)
        return

    target, chat_id, total_count, done_count, _ = order
    is_member = await check_subscription(user_id, chat_id)
    if not is_member:
        await call.answer("❌ Siz hali kanalga obuna bo‘lmadingiz!", show_alert=True)
        return

    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (SUB_REWARD, user_id))
    cur.execute(
        "INSERT INTO completed_tasks (user_id, order_id, chat_id, order_type) VALUES (?, ?, ?, 'sub')",
        (user_id, order_id, chat_id),
    )
    new_done = done_count + 1
    new_status = "completed" if new_done >= total_count else "active"
    cur.execute("UPDATE orders SET done_count = ?, status = ? WHERE id = ?", (new_done, new_status, order_id))
    conn.commit()

    await call.message.edit_text(f"✅ Tabriklaymiz! Obuna tasdiqlandi va hisobingizga <b>+{SUB_REWARD} ball</b> qo‘shildi!", parse_mode="HTML")


# ================= REAKSIYA VAZIFALARI =================
@dp.message(F.text == "👍 Reaksiya vazifalari")
async def earn_react(message: types.Message):
    user_id = message.from_user.id
    cur.execute("""
        SELECT id, target, chat_id FROM orders
        WHERE order_type = 'react' AND status = 'active' AND owner_id != ?
        AND id NOT IN (SELECT order_id FROM completed_tasks WHERE user_id = ?)
        ORDER BY is_vip DESC, id ASC LIMIT 1
    """, (user_id, user_id))
    task = cur.fetchone()

    if not task:
        await message.answer("📭 Hozircha reaksiya vazifalari yo‘q. Keyinroq qayta urinib ko‘ring!")
        return

    order_id, post_link, chat_id = task
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👍 Postga o‘tish", url=post_link)],
        [InlineKeyboardButton(text="✅ Reaksiya bosdim", callback_data=f"checkreact_{order_id}")],
    ])
    await message.answer(
        f"👍 <b>Reaksiya vazifasi #{order_id}</b>\n\n"
        f"Postga kirib reaksiya (👍/❤️/🔥) bosing va <b>+{REACT_REWARD} ball</b> oling!\n"
        f"🔗 Post: {post_link}",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.callback_query(F.data.startswith("checkreact_"))
async def verify_react(call: types.CallbackQuery):
    order_id = int(call.data.split("_")[1])
    user_id = call.from_user.id

    cur.execute("SELECT id FROM completed_tasks WHERE user_id = ? AND order_id = ?", (user_id, order_id))
    if cur.fetchone():
        await call.answer("Bu vazifa bajarilgan!", show_alert=True)
        return
        cur.execute("SELECT chat_id, total_count, done_count, status FROM orders WHERE id = ?", (order_id,))
    order = cur.fetchone()
    if not order or order[3] != "active":
        await call.answer("Vazifa tugagan.", show_alert=True)
        return

    chat_id, total_count, done_count, _ = order
    if chat_id and chat_id.startswith("@"):
        is_member = await check_subscription(user_id, chat_id)
        if not is_member:
            await call.answer("⚠️ Avval post joylangan kanalga obuna bo‘lib, keyin reaksiya bosing!", show_alert=True)
            return

    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (REACT_REWARD, user_id))
    cur.execute(
        "INSERT INTO completed_tasks (user_id, order_id, chat_id, order_type) VALUES (?, ?, ?, 'react')",
        (user_id, order_id, chat_id),
    )
    new_done = done_count + 1
    new_status = "completed" if new_done >= total_count else "active"
    cur.execute("UPDATE orders SET done_count = ?, status = ? WHERE id = ?", (new_done, new_status, order_id))
    conn.commit()

    await call.message.edit_text(f"✅ Rahmat! Reaksiya vazifasi uchun <b>+{REACT_REWARD} ball</b> berildi!", parse_mode="HTML")


# ================= BUYURTMA BERISH =================
@dp.message(F.text == "➕ Buyurtma berish")
async def create_order_menu(message: types.Message):
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"📢 Obunachi yig‘ish ({SUB_PRICE} ball/ta)", callback_data="order_sub")],
        [InlineKeyboardButton(text=f"👍 Reaksiya yig‘ish ({REACT_PRICE} ball/ta)", callback_data="order_react")],
    ])
    await message.answer(
        "➕ <b>Qanday buyurtma bermoqchisiz?</b>\n\n"
        f"• 1 ta obunachi = <b>{SUB_PRICE} ball</b>\n"
        f"• 1 ta reaksiya = <b>{REACT_PRICE} ball</b>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "order_sub")
async def start_sub_order(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(OrderState.waiting_sub_channel)
    await call.message.answer(
        "📢 <b>Kanal usernameni yuboring</b> (masalan: <code>@kanalim</code>).\n\n"
        "⚠️ <b>Muhim:</b> Oldin botni o‘sha kanalga <b>Admin</b> qilib qo‘ying!",
        parse_mode="HTML",
    )


@dp.message(OrderState.waiting_sub_channel)
async def get_sub_channel(message: types.Message, state: FSMContext):
    channel = message.text.strip()
    if not channel.startswith("@"):
        await message.answer("❌ Iltimos, kanal usernameni @ bilan yuboring (masalan: @mychannel).")
        return

    me = await bot.get_me()
    is_admin = await check_subscription(me.id, channel)
    if not is_admin:
        await message.answer(
            "❌ Bot bu kanalda topilmadi yoki Admin emas!\n"
            "Botni kanalga <b>Admin</b> qilib qo‘ying va qayta yuboring.",
            parse_mode="HTML",
        )
        return

    await state.update_data(channel=channel)
    await state.set_state(OrderState.waiting_sub_count)
    await message.answer(f"🔢 Nechta obunachi kerak? (Minimum 5 ta, 1 ta = {SUB_PRICE} ball):")


@dp.message(OrderState.waiting_sub_count)
async def get_sub_count(message: types.Message, state: FSMContext):
    if not message.text.isdigit() or int(message.text) < 5:
        await message.answer("❌ Kamida 5 ta raqam kiriting (masalan: 10).")
        return

    count = int(message.text)
    cost = count * SUB_PRICE
    u = get_user(message.from_user.id)
    if u[2] < cost:
        await message.answer(f"❌ Balansingiz yetarli emas! Kerak: <b>{cost} ball</b>, sizda: <b>{u[2]} ball</b>.", parse_mode="HTML")
        await state.clear()
        return

    data = await state.get_data()
    channel = data["channel"]
    is_vip = u[6]

    cur.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, message.from_user.id))
    cur.execute(
        "INSERT INTO orders (owner_id, order_type, target, chat_id, total_count, is_vip) VALUES (?, 'sub', ?, ?, ?, ?)",
        (message.from_user.id, channel, channel, count, is_vip),
     )
    conn.commit()
    await state.clear()
    await message.answer(
        f"✅ <b>Obunachi buyurtmasi qabul qilindi!</b>\n\n"
        f"📢 Kanal: {channel}\n"
        f"👥 Soni: <b>{count} ta</b>\n"
        f"💰 Yechilgan ball: <b>{cost} ball</b>",
        parse_mode="HTML",
    )


@dp.callback_query(F.data == "order_react")
async def start_react_order(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(OrderState.waiting_react_link)
    await call.message.answer(
        "👍 <b>Ommaviy kanaldagi post havolasini yuboring</b>\n"
        "(Masalan: <code>https://t.me/kanalim/125</code>)\n\n"
        "<i>Botni kanalga admin qilib qo‘ysangiz, tekshiruv aniq ishlaydi.</i>",
        parse_mode="HTML",
    )


@dp.message(OrderState.waiting_react_link)
async def get_react_link(message: types.Message, state: FSMContext):
    link = message.text.strip()
    if not link.startswith("https://t.me/"):
        await message.answer("❌ To‘g‘ri Telegram post havolasini yuboring (https://t.me/...).")
        return

    parts = link.replace("https://t.me/", "").split("/")
    chat_id = f"@{parts[0]}" if parts and not parts[0].startswith("c") else ""
    await state.update_data(link=link, chat_id=chat_id)
    await state.set_state(OrderState.waiting_react_count)
    await message.answer(f"🔢 Nechta reaksiya kerak? (Minimum 5 ta, 1 ta = {REACT_PRICE} ball):")


@dp.message(OrderState.waiting_react_count)
async def get_react_count(message: types.Message, state: FSMContext):
    if not message.text.isdigit() or int(message.text) < 5:
        await message.answer("❌ Kamida 5 ta raqam kiriting.")
        return

    count = int(message.text)
    cost = count * REACT_PRICE
    u = get_user(message.from_user.id)
    if u[2] < cost:
        await message.answer(f"❌ Balans yetarli emas! Kerak: <b>{cost} ball</b>, sizda: <b>{u[2]} ball</b>.", parse_mode="HTML")
        await state.clear()
        return

    data = await state.get_data()
    cur.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (cost, message.from_user.id))
    cur.execute(
        "INSERT INTO orders (owner_id, order_type, target, chat_id, total_count, is_vip) VALUES (?, 'react', ?, ?, ?, ?)",
        (message.from_user.id, data["link"], data["chat_id"], count, u[6]),
    )
    conn.commit()
    await state.clear()
    await message.answer(f"✅ <b>Reaksiya buyurtmasi joylandi!</b>\nSoni: <b>{count} ta</b> | Sarflandi: <b>{cost} ball</b>", parse_mode="HTML")


# ================= ANTI-CHIQISH NAZORATI =================
@dp.message(F.text == "🛡️ Obunani tekshirish")
async def anti_leave_check(message: types.Message):
    user_id = message.from_user.id
    cur.execute(
        "SELECT id, chat_id FROM completed_tasks WHERE user_id = ? AND order_type = 'sub' AND penalized = 0",
        (user_id,),
    )
    tasks = cur.fetchall()
    if not tasks:
        await message.answer("🛡️ Sizda tekshiriladigan faol obunalar yo‘q — hammasi joyida!")
        return

    left_count = 0
    for task_id, chat_id in tasks:
        still_member = await check_subscription(user_id, chat_id)
        if not still_member:
            left_count += 1
            cur.execute("UPDATE completed_tasks SET penalized = 1 WHERE id = ?", (task_id,))
            cur.execute("UPDATE users SET balance = MAX(0, balance - ?) WHERE user_id = ?", (ANTI_LEAVE_PENALTY, user_id))

    conn.commit()
    if left_count > 0:
        await message.answer(
            f"⚠️ Siz <b>{left_count} ta</b> kanaldan chiqib ketganingiz aniqlandi!\n"
            f"Har biri uchun <b>-{ANTI_LEAVE_PENALTY} ball</b> jarima yechildi.",
            parse_mode="HTML",
        )
    else:
        await message.answer("✅ Ajoyib! Siz barcha kanallarda obuna bo‘lib turibsiz, jarima yo‘q.")
 # ================= TOP REYTING =================
@dp.message(F.text == "📊 Top foydalanuvchilar")
async def top_users(message: types.Message):
    cur.execute("SELECT full_name, balance, referrals FROM users ORDER BY balance DESC LIMIT 10")
    rows = cur.fetchall()
    text = "🏆 <b>Eng faol TOP-10 foydalanuvchilar:</b>\n\n"
    for idx, row in enumerate(rows, 1):
        text += f"{idx}. <b>{row[0]}</b> — 💰 {row[1]} ball | 👥 {row[2]} do‘st\n"
    await message.answer(text, parse_mode="HTML")


 # ================= VIP / BALL SOTIB OLISH =================
@dp.message(F.text == "⚡ VIP / Ball olish")
async def vip_section(message: types.Message):
    await message.answer(
        "⚡ <b>VIP Status va Ball sotib olish</b>\n\n"
        "💎 <b>VIP imkoniyatlari:</b>\n"
        "• 🎁 VIP ulanganda darhol <b>+120 ball</b> beriladi\n"
        "• 📉 Buyurtmalarda ball tejaladi (1 ta obunachi = <b>5 ball</b>)\n"
        "• 🧧 Kunlik bonus <b>25 ball</b> gacha oshiriladi\n"
        "• 🛡 Kanaldan chiqqanda jarima faqat <b>5 ball</b> yechiladi\n"
        "• 🚀 Buyurtmalaringiz ro‘yxatda ustuvor bajariladi\n\n"
        "💰 <b>VIP tariflar:</b>\n"
        "• 1 oylik VIP — <b>25 000 so‘m</b>\n"
        "• 3 oylik VIP — <b>50 000 so‘m</b>\n"
        "• 1 yillik VIP — <b>120 000 so‘m</b>\n\n"
        f"📩 VIP yoki ball olish uchun adminga murojaat qiling (ID raqamingiz: <code>{message.from_user.id}</code>).",
        parse_mode="HTML",
    )

# ================= ADMIN PANEL =================
class AdminState(StatesGroup):
    waiting_user_id_add = State()
    waiting_amount_add = State()
    waiting_vip_user_id = State()


@dp.message(F.text == "🛠 Admin panel")
async def admin_panel(message: types.Message):
    if message.from_user.id != ADMIN_ID:8862362498
        return
    cur.execute("SELECT COUNT(*) FROM users")
    u_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders WHERE status = 'active'")
    o_count = cur.fetchone()[0]

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Foydalanuvchiga ball berish", callback_data="adm_add_ball")],
        [InlineKeyboardButton(text="⚡ VIP berish (+120 ball)", callback_data="adm_give_vip")],
    ])
    await message.answer(
        f"🛠 <b>Admin Panel</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{u_count} ta</b>\n"
        f"📦 Faol buyurtmalar: <b>{o_count} ta</b>",
        parse_mode="HTML",
        reply_markup=kb,
    )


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
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, uid))
    conn.commit()
    await state.clear()
    await message.answer(f"💰 Foydalanuvchi ({uid}) balansiga {amount} ball o'zgartirish kiritildi!", parse_mode="Markdown")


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
    cur.execute("UPDATE users SET is_vip = 1, balance = balance + 120 WHERE user_id = ?", (uid,))
    conn.commit()
    await state.clear()
    await message.answer(f"⚡ Foydalanuvchi ({uid}) ga <b>VIP status</b> yoqildi va <b>+120 ball</b> berildi!", parse_mode="HTML")
    try:
        await bot.send_message(
            uid,
            "⚡ <b>Tabriklaymiz! Sizga VIP status faollashtirildi!</b>\n"
            "🎁 Hisobingizga <b>+120 ball</b> bonus qo‘shildi!",
            parse_mode="HTML",
        )
    except Exception:
        pass

# ================= RENDER UCHUN WEB SERVER + BOT START =================
async def health_check(request):
    return web.Response(text="Bot ishlayapti!")


async def main():
    app = web.Application()
    app.router.add_get("/", health_check)
    runner = web.AppRunner(app)
    await runner.setup()
    port = int(os.getenv("PORT", 10000))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

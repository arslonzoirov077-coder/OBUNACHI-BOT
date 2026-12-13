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
        "• <b>VIP status afzalligi:</b> Sizning buyurtmalaringiz ro‘yxatda eng birinchi o‘rinda chiqadi va tezroq to‘ladi!\n"
        "• Ball yig‘ishni kutmasdan tezkor ball sotib olishingiz mumkin.\n\n"
        f"📩 Ball yoki VIP olish uchun adminga murojaat qiling (ID raqamingiz: <code>{message.from_user.id}</code>).",
        parse_mode="HTML",
    )


# ================= ADMIN PANEL =================
@dp.message(F.text == "🛠️ Admin panel")
async def admin_panel(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    cur.execute("SELECT COUNT(*) FROM users")
    u_count = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM orders WHERE status = 'active'")
    o_count = cur.fetchone()[0]

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="➕ Foydalanuvchiga ball berish", callback_data="adm_add_ball")],
    ])
    await message.answer(
        f"🛠️ <b>Admin Panel</b>\n\n"
        f"👥 Jami foydalanuvchilar: <b>{u_count} ta</b>\n"
        f"📦 Faol buyurtmalar: <b>{o_count} ta</b>",
        parse_mode="HTML",
        reply_markup=kb,
    )


@dp.callback_query(F.data == "adm_add_ball")
async def adm_ask_id(call: types.CallbackQuery, state: FSMContext):
    if call.from_user.id != ADMIN_ID:
        return
    await state.set_state(AdminState.waiting_user_id_add)
    await call.message.answer("🆔 Ball beriladigan foydalanuvchining Telegram ID raqamini yuboring:")


@dp.message(AdminState.waiting_user_id_add)
async def adm_get_id(message: types.Message, state: FSMContext):
    if not message.text.isdigit():
        await message.answer("❌ Faqat raqam kiriting.")
        return
    await state.update_data(target_uid=int(message.text))
    await state.set_state(AdminState.waiting_amount_add)
    await message.answer("💰 Necha ball qo‘shmoqchisiz? (Masalan: 100):")


@dp.message(AdminState.waiting_amount_add)
async def adm_get_amount(message: types.Message, state: FSMContext):
    if not message.text.lstrip("-").isdigit():
        await message.answer("❌ Raqam kiriting.")
        return
    amount = int(message.text)
    data = await state.get_data()
    uid = data["target_uid"]
    cur.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, uid))
    conn.commit()
    await state.clear()
    await message.answer(f"✅ Foydalanuvchi ({uid}) balansiga {amount} ball o‘zgartirish kiritildi!", parse_mode="Markdown")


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

if __name__ =="__main__":
    asyncio.run(main())

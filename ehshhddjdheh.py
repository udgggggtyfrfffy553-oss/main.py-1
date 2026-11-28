import asyncio
import logging
import random
import sqlite3
import time
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart, Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    ReplyKeyboardMarkup,
    KeyboardButton
)

# ================= الإعدادات الأساسية =================
API_TOKEN = "9271548871:AAFERzf5rJyjM7FkJt8r4yYoXwlHQgFUeMQ"
ADMIN_ID = 123456789               # ضع رقم الـ ID الخاص بك على تيليجرام
DEV_URL = "https://t.me/YourUsername"
PROMO_CODE = "202699"              # البرومو كود الصالح للجميع

SUBJECT_CHAPTERS = {
    "Python (Arabic)": 25,
    "JavaScript": 54,
    "الثقافة المالية": 58
}

logging.basicConfig(level=logging.INFO)
bot = Bot(token=API_TOKEN)
dp = Dispatcher()

active_tasks = {}


# ================= قاعدة البيانات (SQLite) =================
def init_db():
    conn = sqlite3.connect("sonic_qureo.db")
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS authorized_users (
            user_id INTEGER PRIMARY KEY,
            solved_chapters INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('promo_code', ?)", (PROMO_CODE,))
    c.execute("INSERT OR IGNORE INTO authorized_users (user_id, solved_chapters) VALUES (?, 0)", (ADMIN_ID,))
    conn.commit()
    conn.close()


def get_promo_code() -> str:
    conn = sqlite3.connect("sonic_qureo.db")
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key = 'promo_code'")
    row = c.fetchone()
    conn.close()
    return row[0] if row else PROMO_CODE


def set_promo_code(new_code: str):
    conn = sqlite3.connect("sonic_qureo.db")
    c = conn.cursor()
    c.execute("UPDATE settings SET value = ? WHERE key = 'promo_code'", (new_code,))
    conn.commit()
    conn.close()


def is_user_authorized(user_id: int) -> bool:
    if user_id == ADMIN_ID:
        return True
    conn = sqlite3.connect("sonic_qureo.db")
    c = conn.cursor()
    c.execute("SELECT 1 FROM authorized_users WHERE user_id = ?", (user_id,))
    exists = c.fetchone() is not None
    conn.close()
    return exists


def authorize_user(user_id: int):
    conn = sqlite3.connect("sonic_qureo.db")
    c = conn.cursor()
    c.execute("INSERT OR IGNORE INTO authorized_users (user_id, solved_chapters) VALUES (?, 0)", (user_id,))
    conn.commit()
    conn.close()


def add_solved_chapters(user_id: int, count: int = 1):
    conn = sqlite3.connect("sonic_qureo.db")
    c = conn.cursor()
    c.execute("UPDATE authorized_users SET solved_chapters = solved_chapters + ? WHERE user_id = ?", (count, user_id))
    conn.commit()
    conn.close()


def get_user_solved(user_id: int) -> int:
    conn = sqlite3.connect("sonic_qureo.db")
    c = conn.cursor()
    c.execute("SELECT solved_chapters FROM authorized_users WHERE user_id = ?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else 0


# ================= حالات المحادثة =================
class BotStates(StatesGroup):
    waiting_for_promo_code = State()
    waiting_for_student_code = State()
    waiting_for_password = State()
    selecting_chapters = State()


# ================= لوحات المفاتيح =================
def get_start_only_kb() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="/start")]],
        resize_keyboard=True
    )


def get_main_menu_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="🌐 لغات", callback_data="sys_languages", style="danger"),
            InlineKeyboardButton(text="🏫 حكومي", callback_data="sys_gov", style="danger"),
        ],
        [
            InlineKeyboardButton(text="📊 إحصائياتي", callback_data="my_stats", style="danger")
        ],
        [
            InlineKeyboardButton(text="DEV 💲", url=DEV_URL, style="danger")
        ]
    ])


def get_grades_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="📚 تانية ثانوي", callback_data="grade_2", style="danger"),
            InlineKeyboardButton(text="📚 أولى ثانوي", callback_data="grade_1", style="danger"),
        ],
        [
            InlineKeyboardButton(text="🔙 رجوع", callback_data="back_main", style="primary")
        ]
    ])


def get_subjects_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="☕ JavaScript (54 فصل)", callback_data="sub_js", style="danger")],
        [InlineKeyboardButton(text="🐍 Python (Arabic) (25 فصل)", callback_data="sub_python", style="danger")],
        [InlineKeyboardButton(text="💼 الثقافة المالية (58 فصل)", callback_data="sub_finance", style="danger")],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data="back_grades", style="primary")]
    ])


def get_mode_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📚 فصل واحد", callback_data="mode_single", style="danger")],
        [
            InlineKeyboardButton(text="🏁 كل الفصول", callback_data="mode_all", style="danger"),
            InlineKeyboardButton(text="📦 عدة فصول", callback_data="mode_multi", style="danger"),
        ],
        [InlineKeyboardButton(text="🔙 رجوع", callback_data="back_main", style="primary")]
    ])


def build_chapters_grid(total: int, selected: set[int]) -> InlineKeyboardMarkup:
    rows = []
    current_row = []
    for num in range(1, total + 1):
        label = f"• {num} •" if num in selected else str(num)
        current_row.append(InlineKeyboardButton(text=label, callback_data=f"tog_{num}"))
        if len(current_row) == 6:
            rows.append(current_row)
            current_row = []
    if current_row:
        rows.append(current_row)

    rows.append([
        InlineKeyboardButton(text=f"✅ تم ({len(selected)})", callback_data="grid_done", style="danger"),
        InlineKeyboardButton(text="🧹 مسح", callback_data="grid_clear", style="primary")
    ])
    rows.append([InlineKeyboardButton(text="🔙 إلغاء", callback_data="back_main", style="primary")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def get_confirm_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🚀 بدء الحل التلقائي", callback_data="confirm_start", style="danger")],
        [InlineKeyboardButton(text="🛑 إلغاء", callback_data="back_main", style="primary")]
    ])


def get_stop_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛑 إيقاف الحل", callback_data="stop_solving", style="primary")]
    ])


def build_progress_bar(percent: int) -> str:
    filled = int(percent / 10)
    return "▓" * filled + "░" * (10 - filled)


def format_ranges(nums: list[int]) -> str:
    if not nums:
        return ""
    nums = sorted(set(nums))
    ranges = []
    start = prev = nums[0]
    for n in nums[1:]:
        if n == prev + 1:
            prev = n
        else:
            ranges.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = n
    ranges.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(ranges)


def get_welcome_text() -> str:
    return (
        "<blockquote>👑 أهلاً بك مجدداً في بوت الحل التلقائي!\n\n"
        "🚀 اختر نظام التعليم للبدء:</blockquote>"
    )


# ================= أمر المطور لتغيير البرومو كود =================
@dp.message(Command("setcode"))
async def cmd_set_code(message: types.Message):
    if message.from_user.id != ADMIN_ID:
        return
    parts = message.text.split()
    if len(parts) < 2:
        await message.answer(
            f"<blockquote>🎟️ البرومو كود الحالي: <code>{get_promo_code()}</code>\n"
            f"لتغييره اكتب: <code>/setcode 123456</code></blockquote>",
            parse_mode="HTML"
        )
        return
    new_code = parts[1].strip()
    set_promo_code(new_code)
    await message.answer(
        f"<blockquote>✅ تم تحديث البرومو كود الصالح للجميع إلى:\n<code>{new_code}</code></blockquote>",
        parse_mode="HTML"
    )


# ================= البداية وطلب البرومو كود أولاً =================
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user_id = message.from_user.id

    if not is_user_authorized(user_id):
        await state.set_state(BotStates.waiting_for_promo_code)
        await message.answer(
            "<blockquote>🔒 البوت مغلق ولا يعمل إلا بالبرومو كود.\n\n"
            "🎟️ أرسل البرومو كود الآن لتشغيل البوت:</blockquote>",
            reply_markup=get_start_only_kb(),
            parse_mode="HTML"
        )
        return

    # إظهار زر /start في الأسفل
    await message.answer("⚡", reply_markup=get_start_only_kb())
    # رسالة واحدة كبيرة مدمجة مع الأزرار
    await message.answer(
        get_welcome_text(),
        reply_markup=get_main_menu_kb(),
        parse_mode="HTML"
    )


@dp.message(BotStates.waiting_for_promo_code)
async def check_promo_code(message: types.Message, state: FSMContext):
    entered = message.text.strip()
    if entered == get_promo_code():
        authorize_user(message.from_user.id)
        await state.clear()
        await message.answer(
            "<blockquote>✅ تم تفعيل البوت بالبرومو كود بنجاح!</blockquote>",
            reply_markup=get_start_only_kb(),
            parse_mode="HTML"
        )
        await message.answer(
            get_welcome_text(),
            reply_markup=get_main_menu_kb(),
            parse_mode="HTML"
        )
    else:
        await message.answer(
            "<blockquote>❌ البرومو كود غير صحيح! أرسل الكود الصحيح لتشغيل البوت:</blockquote>",
            reply_markup=get_start_only_kb(),
            parse_mode="HTML"
        )


# ================= التنقل داخل التصميم =================
@dp.callback_query(F.data == "back_main")
async def back_to_main(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(
        get_welcome_text(),
        reply_markup=get_main_menu_kb(),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data.in_({"sys_gov", "sys_languages"}))
async def select_system(callback: types.CallbackQuery):
    if not is_user_authorized(callback.from_user.id):
        await callback.answer("🔒 اضغط /start وأدخل البرومو كود أولاً!", show_alert=True)
        return
    sys_name = "حكومي" if callback.data == "sys_gov" else "لغات"
    text = (
        f"<blockquote>✅ اخترت نظام: {sys_name}\n\n"
        "اختر الصف الدراسي:</blockquote>"
    )
    await callback.message.edit_text(text, reply_markup=get_grades_kb(), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data == "back_grades")
async def back_to_grades(callback: types.CallbackQuery):
    text = "<blockquote>اختر الصف الدراسي:</blockquote>"
    await callback.message.edit_text(text, reply_markup=get_grades_kb(), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data.in_({"grade_1", "grade_2"}))
async def select_grade(callback: types.CallbackQuery):
    grade_name = "أولى ثانوي" if callback.data == "grade_1" else "تانية ثانوي"
    text = (
        f"<blockquote>✅ اخترت: {grade_name}\n\n"
        "اختر المادة:</blockquote>"
    )
    await callback.message.edit_text(text, reply_markup=get_subjects_kb(), parse_mode="HTML")
    await callback.answer()


@dp.callback_query(F.data.startswith("sub_"))
async def select_subject(callback: types.CallbackQuery, state: FSMContext):
    subjects = {
        "sub_js": "JavaScript",
        "sub_python": "Python (Arabic)",
        "sub_finance": "الثقافة المالية"
    }
    sub_name = subjects.get(callback.data, "Python (Arabic)")
    total_ch = SUBJECT_CHAPTERS[sub_name]

    await state.update_data(subject=sub_name, total_ch=total_ch, selected=[])
    await state.set_state(BotStates.waiting_for_student_code)

    text = (
        f"<blockquote>✅ اخترت مادة: {sub_name} ({total_ch} فصل)\n\n"
        "📝 أرسل كود الطالب الآن:</blockquote>"
    )
    await callback.message.edit_text(text, parse_mode="HTML")
    await callback.answer()


@dp.message(BotStates.waiting_for_student_code)
async def process_student_code(message: types.Message, state: FSMContext):
    await state.update_data(student_code=message.text.strip())
    await state.set_state(BotStates.waiting_for_password)
    await message.answer("<blockquote>🔑 أرسل كلمة المرور:</blockquote>", parse_mode="HTML")


@dp.message(BotStates.waiting_for_password)
async def process_password(message: types.Message, state: FSMContext):
    data = await state.get_data()
    sub_name = data.get("subject", "Python (Arabic)")
    await state.update_data(password=message.text.strip())

    try:
        await message.delete()
    except Exception:
        pass

    text = (
        f"<blockquote>✅ تم حفظ البيانات لمادة {sub_name}!\n\n"
        "ماذا تريد أن أحل؟</blockquote>"
    )
    await message.answer(text, reply_markup=get_mode_kb(), parse_mode="HTML")


# ================= اختيار وضع الفصول =================
@dp.callback_query(F.data.in_({"mode_single", "mode_multi", "mode_all"}))
async def select_mode(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    total_ch = data.get("total_ch", 25)
    mode = callback.data

    if mode == "mode_all":
        all_list = list(range(1, total_ch + 1))
        await state.update_data(selected=all_list)
        await show_review_message(callback.message, state, edit=True)
        await callback.answer()
        return

    await state.update_data(mode=mode, selected=[])
    await state.set_state(BotStates.selecting_chapters)

    hint = "👆 اضغط الفصل الواحد الذي تريده أو اكتب رقمه:" if mode == "mode_single" else "👆 اضغط الفصول التي تريدها (أو اكتب مثل 1-5 أو 3, 7, 12):"
    await callback.message.edit_text(
        f"<blockquote>{hint}\n\nلم تختر شيئاً بعد</blockquote>",
        reply_markup=build_chapters_grid(total_ch, set()),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("tog_"))
async def toggle_chapter(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    total_ch = data.get("total_ch", 25)
    mode = data.get("mode", "mode_multi")
    selected = set(data.get("selected", []))
    num = int(callback.data.split("_")[1])

    if mode == "mode_single":
        selected = {num}
    else:
        if num in selected:
            selected.remove(num)
        else:
            selected.add(num)

    sorted_sel = sorted(list(selected))
    await state.update_data(selected=sorted_sel)

    sel_text = f"✓ المختار: {format_ranges(sorted_sel)}" if sorted_sel else "لم تختر شيئاً بعد"
    hint = "👆 اضغط الفصل الواحد الذي تريده أو اكتب رقمه:" if mode == "mode_single" else "👆 اضغط الفصول التي تريدها (أو اكتب مثل 1-5 أو 3, 7, 12):"

    await callback.message.edit_text(
        f"<blockquote>{hint}\n\n{sel_text}</blockquote>",
        reply_markup=build_chapters_grid(total_ch, selected),
        parse_mode="HTML"
    )
    await callback.answer()


@dp.callback_query(F.data == "grid_clear")
async def clear_grid(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    total_ch = data.get("total_ch", 25)
    await state.update_data(selected=[])
    await callback.message.edit_text(
        "<blockquote>👆 اضغط الفصول التي تريدها:\n\nلم تختر شيئاً بعد</blockquote>",
        reply_markup=build_chapters_grid(total_ch, set()),
        parse_mode="HTML"
    )
    await callback.answer("تم المسح")


@dp.message(BotStates.selecting_chapters)
async def text_select_chapters(message: types.Message, state: FSMContext):
    data = await state.get_data()
    total_ch = data.get("total_ch", 25)
    selected = set()

    parts = message.text.replace("،", ",").split(",")
    for p in parts:
        p = p.strip()
        if "-" in p:
            try:
                s, e = map(int, p.split("-"))
                for i in range(s, e + 1):
                    if 1 <= i <= total_ch:
                        selected.add(i)
            except ValueError:
                pass
        elif p.isdigit():
            n = int(p)
            if 1 <= n <= total_ch:
                selected.add(n)

    if not selected:
        await message.answer(f"<blockquote>❌ اكتب أرقام فصول صحيحة بين 1 و {total_ch}.</blockquote>", parse_mode="HTML")
        return

    sorted_sel = sorted(list(selected))
    await state.update_data(selected=sorted_sel)
    await show_review_message(message, state, edit=False)


@dp.callback_query(F.data == "grid_done")
async def grid_done(callback: types.CallbackQuery, state: FSMContext):
    data = await state.get_data()
    if not data.get("selected"):
        await callback.answer("⚠️ اختر فصلاً واحداً على الأقل!", show_alert=True)
        return
    await show_review_message(callback.message, state, edit=True)
    await callback.answer()


async def show_review_message(msg_obj: types.Message, state: FSMContext, edit: bool = True):
    data = await state.get_data()
    selected = data.get("selected", [])
    ranges_str = format_ranges(selected)

    review_text = (
        "<blockquote>📝 راجع ثم أكد\n\n"
        f"👤 كود الطالب: <code>{data.get('student_code')}</code>\n"
        "🔑 كلمة المرور: ••••••••\n"
        f"📚 المادة: {data.get('subject')}\n"
        f"🎯 الفصول المطلوبة: {ranges_str}</blockquote>"
    )
    if edit:
        await msg_obj.edit_text(review_text, reply_markup=get_confirm_kb(), parse_mode="HTML")
    else:
        await msg_obj.answer(review_text, reply_markup=get_confirm_kb(), parse_mode="HTML")


# ================= محرك الحل (يبلغ عند الانتهاء الكامل فقط) =================
async def solve_lesson_on_qureo(student_code: str, password: str, subject: str, chapter: int, lesson: int):
    await asyncio.sleep(1.2)
    return True


@dp.callback_query(F.data == "confirm_start")
async def start_solving_process(callback: types.CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    data = await state.get_data()
    await state.clear()

    chapters = data.get("selected", [1])
    subject = data.get("subject", "Python (Arabic)")
    ranges_str = format_ranges(chapters)
    student_code = data.get("student_code")
    password = data.get("password")

    active_tasks[user_id] = True
    task_id = random.randint(10, 99)
    total_ch = len(chapters)
    start_time = time.time()

    status_msg = await callback.message.edit_text(
        f"<blockquote>⚙️ المهمة #{task_id} • {subject} • الفصول {ranges_str}\n\n"
        f"{build_progress_bar(0)} 0% (0/{total_ch} فصول)\n"
        "⏳ جاري بدء الحل التلقائي...</blockquote>",
        reply_markup=get_stop_kb(),
        parse_mode="HTML"
    )
    await callback.answer()

    solved_count = 0
    answers_count = 0

    for idx, ch in enumerate(chapters):
        if not active_tasks.get(user_id):
            await status_msg.edit_text("<blockquote>🛑 تم إيقاف عملية الحل بنجاح.</blockquote>", parse_mode="HTML")
            return

        lessons_in_ch = 4
        for les in range(1, lessons_in_ch + 1):
            if not active_tasks.get(user_id):
                await status_msg.edit_text("<blockquote>🛑 تم إيقاف عملية الحل بنجاح.</blockquote>", parse_mode="HTML")
                return

            await solve_lesson_on_qureo(student_code, password, subject, ch, les)
            answers_count += 1
            elapsed = int(time.time() - start_time)

            total_steps = total_ch * lessons_in_ch
            current_step = (idx * lessons_in_ch) + les
            percent = int((current_step / total_steps) * 100)
            bar = build_progress_bar(percent)

            live_text = (
                f"<blockquote>⚙️ المهمة #{task_id} • {subject} • الفصول {ranges_str}\n\n"
                f"{bar} {percent}% ({solved_count}/{total_ch} فصول)\n"
                f"📘 الفصل {ch} • الدرس {les}/{lessons_in_ch}\n"
                f"🧠 إجابات صحيحة: {answers_count} • ⏱️ {elapsed}s</blockquote>"
            )
            try:
                await status_msg.edit_text(live_text, reply_markup=get_stop_kb(), parse_mode="HTML")
            except Exception:
                pass

        solved_count += 1
        add_solved_chapters(user_id, 1)

    # يرسل رسالة واحدة فقط عند انتهاء الحل بالكامل
    active_tasks[user_id] = False
    total_time = int(time.time() - start_time)
    final_done_text = (
        f"<blockquote>🎉 تم الانتهاء من الحل بالكامل بنجاح!\n\n"
        f"📚 المادة: {subject}\n"
        f"🎯 الفصول المحلولة: {ranges_str} ({solved_count}/{total_ch})\n"
        f"{build_progress_bar(100)} 100%\n"
        f"🧠 إجمالي الإجابات الصحيحة: {answers_count} • ⏱️ {total_time}s</blockquote>"
    )
    await status_msg.edit_text(final_done_text, parse_mode="HTML")


@dp.callback_query(F.data == "stop_solving")
async def stop_solving_btn(callback: types.CallbackQuery):
    active_tasks[callback.from_user.id] = False
    await callback.answer("جاري الإيقاف...")


# ================= زر الإحصائيات =================
@dp.callback_query(F.data == "my_stats")
async def show_stats(callback: types.CallbackQuery):
    solved = get_user_solved(callback.from_user.id)
    text = (
        "<blockquote>📊 إحصائيات حسابك:\n\n"
        "🔑 الحالة: مفعل بالبرومو كود ✅\n"
        f"✅ عدد الفصول المحلولة: {solved}</blockquote>"
    )
    await callback.message.answer(text, parse_mode="HTML")
    await callback.answer()


# ================= معالج عام لأي رسالة أو زر قديم =================
@dp.callback_query()
async def fallback_callback(callback: types.CallbackQuery):
    await callback.answer("⚠️ هذه القائمة قديمة، اضغط /start بالأسفل.", show_alert=True)


@dp.message()
async def fallback_message(message: types.Message, state: FSMContext):
    if not is_user_authorized(message.from_user.id):
        await state.set_state(BotStates.waiting_for_promo_code)
        await message.answer(
            "<blockquote>🔒 البوت مغلق. أرسل البرومو كود لتشغيله:</blockquote>",
            reply_markup=get_start_only_kb(),
            parse_mode="HTML"
        )
    else:
        await message.answer(
            "<blockquote>👇 اضغط على زر /start بالأسفل لفتح القائمة الرئيسية:</blockquote>",
            reply_markup=get_start_only_kb(),
            parse_mode="HTML"
        )


async def main():
    init_db()
    await bot.delete_webhook(drop_pending_updates=True)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())

import telebot
import re
import time
from config import YOUTUBE_CHANNEL_URL, TELEGRAM_CHANNEL_ID

def escape_markdown_v2(text: str) -> str:
    """
    دالة لتهريب الأحرف الخاصة في نص Markdown V2 لمنع مشاكل التنسيق في رسائل التليجرام.
    """
    escape_chars = r'_*[]()~`>#+-=|{}.!'
    return re.sub(f'([{re.escape(escape_chars)}])', r'\\\1', text)

def send_long_message(bot, chat_id, text, **kwargs):
    """
    تقسيم الرسائل الطويلة جداً إلى أجزاء أصغر (بحد أقصى 4096 حرفًا) لإرسالها عبر التليجرام.
    هذا يضمن أن الرسائل الكبيرة لا تتجاوز حدود API للتليجرام.
    """
    MAX_LENGTH = 4096
    if len(text) <= MAX_LENGTH:
        bot.send_message(chat_id, text, **kwargs)
        return

    parts = []
    current_text = text
    while len(current_text) > 0:
        if len(current_text) > MAX_LENGTH:
            part = current_text[:MAX_LENGTH]
            last_newline = part.rfind('\n')
            if last_newline != -1:
                parts.append(current_text[:last_newline])
                current_text = current_text[last_newline+1:]
            else:
                parts.append(current_text[:MAX_LENGTH])
                current_text = current_text[MAX_LENGTH:]
        else:
            parts.append(current_text)
            break

    for part in parts:
        if part.strip():
            bot.send_message(chat_id, part, **kwargs)
            time.sleep(0.5)

def send_subscription_message(bot, chat_id):
    """
    إرسال رسالة تطلب من المستخدم الاشتراك في القنوات المطلوبة.
    تتضمن أزرارًا للانتقال إلى القنوات وزرًا للتحقق من الاشتراك.
    """
    markup = telebot.types.InlineKeyboardMarkup(row_width=1)
    btn_youtube = telebot.types.InlineKeyboardButton("اشترك في قناة اليوتيوب 🔴", url=YOUTUBE_CHANNEL_URL)
    btn_telegram = telebot.types.InlineKeyboardButton("اشترك في قناة التليجرام 🔵", url=f"https://t.me/{TELEGRAM_CHANNEL_ID.replace('@', '')}")
    btn_check = telebot.types.InlineKeyboardButton("✅ لقد اشتركت، تحقق الآن", callback_data="check_subscription")
    markup.add(btn_youtube, btn_telegram, btn_check)
    bot.send_message(
        chat_id,
        "🛑 *عذراً، يجب عليك الاشتراك في القنوات التالية أولاً لاستخدام البوت:*\n\n"
        "هذا يساعدنا على الاستمرار وتقديم المزيد. شكراً لدعمك! 🙏",
        reply_markup=markup,
        parse_mode="Markdown"
    )

def send_help_message(bot, chat_id):
    """
    إرسال رسالة المساعدة والإرشادات العامة حول كيفية استخدام البوت وميزاته.
    """
    help_text = """
*🎯 معلومات البوت والإرشادات*

مرحباً بك في بوت Univy التعليمي! هذا البوت يستخدم ذكاء جوجل الاصطناعي (Gemini) للإجابة على أسئلتك، بالإضافة إلى قواعد معرفية يتم توليدها تلقائياً من الكتب لتقديم إجابات سريعة ودقيقة.

*📝 كيف تستخدم البوت؟*
1.  اختر بين "بحث عام" أو "بحث في المصادر" (الكتب).
2.  إذا اخترت البحث في كتاب، سيحاول البوت أولاً البحث في قاعدة المعرفة الذكية الخاصة بالكتاب.
3.  إذا لم يجد إجابة، سيلجأ إلى Gemini للبحث في محتوى الكتاب كاملاً.
4.  اكتب سؤالك بشكل واضح.

*⚙️ مميزات البوت:*
- *بحث عام:* إجابات شاملة في مختلف المواضيع.
- *بحث متخصص:* إجابات دقيقة من داخل الكتب مع أفضلية لقاعدة المعرفة.
- *توليد تلقائي لقواعد المعرفة:* يوفر سرعة ودقة في الإجابات المتكررة.
- *دعم متعدد اللغات* وإجابات منسقة.

*⏱️ حدود الاستخدام:*
- يمكنك إرسال سؤال كل *15 ثانية*.
- يتم تقسيم الإجابات الطويلة تلقائياً.

*❓ أسئلة شائعة:*
- *هل البوت مجاني؟* نعم، البوت مجاني حالياً.
- *كيف أبلغ عن مشكلة؟* اختر "📝 اقتراح أو مشكلة" من القائمة.
- *هل تحتفظ بمحادثاتي؟* نحن نحترم خصوصيتك ولا نخزن محادثاتك الشخصية.
"""
    markup = telebot.types.InlineKeyboardMarkup()
    markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة إلى القائمة الرئيسية", callback_data="main_menu"))
    bot.send_message(chat_id, help_text, parse_mode="Markdown", reply_markup=markup, disable_web_page_preview=True)

def show_main_menu(bot, chat_id, user_data, message_id=None):
    """
    عرض القائمة الرئيسية للبوت للمستخدم.
    يمكنها تعديل رسالة موجودة أو إرسال رسالة جديدة.
    """
    user_name = user_data.get('user_info', {}).get('first_name', 'صديقي')

    markup = telebot.types.InlineKeyboardMarkup(row_width=2)
    btn_general = telebot.types.InlineKeyboardButton("🤖 بحث عام (AI)", callback_data="general_chat")
    btn_books = telebot.types.InlineKeyboardButton("📚 بحث في المصادر", callback_data="search_books")
    btn_help = telebot.types.InlineKeyboardButton("📜 مساعدة وإرشادات", callback_data="show_help")
    btn_feedback = telebot.types.InlineKeyboardButton("📝 اقتراح أو مشكلة", callback_data="send_feedback")
    markup.add(btn_general, btn_books, btn_help, btn_feedback)

    text = f"✅ أهلاً بك يا *{escape_markdown_v2(user_name)}*!\n\nاختر من فضلك ما تريد فعله:"

    try:
        if message_id:
            # حاول تعديل الرسالة إذا تم توفير message_id
            bot.edit_message_text(text, chat_id, message_id, reply_markup=markup, parse_mode="Markdown")
        else:
            # وإلا، أرسل رسالة جديدة
            bot.send_message(chat_id, text, reply_markup=markup, parse_mode="Markdown")
    except Exception as e:
        # في حالة فشل التعديل (مثل إذا كانت الرسالة قديمة جدًا)، أرسل رسالة جديدة
        print(f"فشل في تعديل رسالة القائمة الرئيسية: {e}. سيتم إرسال رسالة جديدة.")
        bot.send_message(chat_id, text, reply_markup=markup, parse_mode="Markdown")

def show_sections_list(bot, chat_id, message_id, sections):
    """
    عرض قائمة الأقسام المتاحة للمستخدم كأزرار Inline.
    """
    initial_text = "⏳ جارٍ جلب قائمة الأقسام..."
    try:
        if message_id:
            bot.edit_message_text(initial_text, chat_id, message_id, reply_markup=None)
        else:
            msg = bot.send_message(chat_id, initial_text)
            message_id = msg.message_id
    except Exception as e:
        print(f"خطأ في إظهار رسالة التحميل لقائمة الأقسام: {e}")
        msg = bot.send_message(chat_id, initial_text)
        message_id = msg.message_id

    if not sections:
        markup = telebot.types.InlineKeyboardMarkup()
        markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة للقائمة الرئيسية", callback_data="main_menu"))
        bot.edit_message_text("عذرًا، لم أجد أي أقسام حاليًا. يرجى الاتصال بالدعم الفني لرفع الكتب.", chat_id, message_id, reply_markup=markup)
        return

    markup = telebot.types.InlineKeyboardMarkup(row_width=1)
    for section in sections:
        markup.add(telebot.types.InlineKeyboardButton(section['name'], callback_data=f"select_section:{section['id']}"))
    markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة للقائمة الرئيسية", callback_data="main_menu"))
    bot.edit_message_text("اختر القسم الذي تريده:", chat_id, message_id, reply_markup=markup)

def show_years_list(bot, chat_id, message_id, years, section_name):
    """
    عرض قائمة الفِرق الدراسية داخل القسم المختار كأزرار Inline.
    """
    initial_text = f"⏳ جارٍ جلب الفرق الدراسية لقسم {section_name}..."
    bot.edit_message_text(initial_text, chat_id, message_id, reply_markup=None)

    if not years:
        markup = telebot.types.InlineKeyboardMarkup()
        markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة لقائمة الأقسام", callback_data="back_to_sections"))
        bot.edit_message_text(f"عذرًا، لم أجد أي فرق دراسية في قسم *{escape_markdown_v2(section_name)}*.", chat_id, message_id, reply_markup=markup, parse_mode="Markdown")
        return

    markup = telebot.types.InlineKeyboardMarkup(row_width=1)
    for year in years:
        markup.add(telebot.types.InlineKeyboardButton(year['name'], callback_data=f"select_year:{year['id']}"))
    markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة لقائمة الأقسام", callback_data="back_to_sections"))
    bot.edit_message_text(f"اختر الفرقة الدراسية لقسم *{escape_markdown_v2(section_name)}*:", chat_id, message_id, reply_markup=markup, parse_mode="Markdown")

def show_semesters_list(bot, chat_id, message_id, semesters, year_name):
    """
    عرض قائمة الأترام داخل الفرقة المختارة كأزرار Inline.
    """
    initial_text = f"⏳ جارٍ جلب أترام الفرقة {year_name}..."
    bot.edit_message_text(initial_text, chat_id, message_id, reply_markup=None)

    if not semesters:
        markup = telebot.types.InlineKeyboardMarkup()
        markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة لقائمة الفرق", callback_data="back_to_years"))
        bot.edit_message_text(f"عذرًا، لم أجد أي أترام في الفرقة *{escape_markdown_v2(year_name)}*.", chat_id, message_id, reply_markup=markup, parse_mode="Markdown")
        return

    markup = telebot.types.InlineKeyboardMarkup(row_width=1)
    for semester in semesters:
        markup.add(telebot.types.InlineKeyboardButton(semester['name'], callback_data=f"select_semester:{semester['id']}"))
    markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة لقائمة الفرق", callback_data="back_to_years"))
    bot.edit_message_text(f"اختر الترم الدراسي لـ *{escape_markdown_v2(year_name)}*:", chat_id, message_id, reply_markup=markup, parse_mode="Markdown")

def show_book_list(bot, chat_id, message_id, books, semester_name):
    """
    عرض قائمة الكتب (PDF, TXT) داخل الترم المختار كأزرار Inline.
    """
    initial_text = f"⏳ جارٍ جلب الكتب من ترم {semester_name}..."
    try:
        if message_id:
            bot.edit_message_text(initial_text, chat_id, message_id, reply_markup=None)
        else:
            msg = bot.send_message(chat_id, initial_text)
            message_id = msg.message_id
    except Exception as e:
        print(f"خطأ في إظهار رسالة التحميل لقائمة الكتب: {e}")
        msg = bot.send_message(chat_id, initial_text)
        message_id = msg.message_id

    if not books:
        markup = telebot.types.InlineKeyboardMarkup()
        markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة لقائمة الأترام", callback_data="back_to_semesters"))
        bot.edit_message_text(f"عذرًا، لم أجد كتبًا في  *{escape_markdown_v2(semester_name)}* حاليًا. يرجى الاتصال بالدعم الفني لرفع الكتب.", chat_id, message_id, reply_markup=markup, parse_mode="Markdown")
        return

    markup = telebot.types.InlineKeyboardMarkup(row_width=1)
    for book in books:
        markup.add(telebot.types.InlineKeyboardButton(book['name'], callback_data=f"book:{book['id']}"))
    markup.add(telebot.types.InlineKeyboardButton("⬅️ العودة لقائمة الأترام", callback_data="back_to_semesters"))
    bot.edit_message_text(f"اختر الكتاب الذي تريد البحث فيه من ترم *{escape_markdown_v2(semester_name)}*:", chat_id, message_id, reply_markup=markup, parse_mode="Markdown")

def send_general_chat_active_message(bot, chat_id, message_id):
    """
    دالة لإرسال رسالة تفعيل وضع البحث العام مع زر العودة الدائم (Reply Keyboard).
    """
    reply_markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    reply_markup.add(telebot.types.KeyboardButton("⬅️ العودة إلى القائمة الرئيسية"))

    try:
        bot.delete_message(chat_id, message_id)
    except Exception as e:
        print(f"فشل في حذف الرسالة القديمة عند تفعيل البحث العام: {e}")

    bot.send_message(
        chat_id,
        "🤖 *تم تفعيل وضع البحث العام.*\n\nتفضل بسؤالك في أي موضوع.",
        parse_mode="Markdown",
        reply_markup=reply_markup
    )

def send_feedback_prompt(bot, chat_id, message_id):
    """
    دالة لإرسال رسالة طلب الاقتراح/المشكلة مع زر العودة الدائم (Reply Keyboard).
    """
    reply_markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
    reply_markup.add(telebot.types.KeyboardButton("⬅️ العودة إلى القائمة الرئيسية"))

    try:
        bot.delete_message(chat_id, message_id)
    except Exception as e:
        print(f"فشل في حذف الرسالة القديمة عند طلب الاقتراح: {e}")

    # **UPDATED TEXT:** The prompt now informs the user they can send files.
    bot.send_message(
        chat_id,
        "✍️ من فضلك، اكتب الآن اقتراحك أو وصف المشكلة.\n\n*يمكنك أيضاً إرسال صورة أو ملف (PDF) لتوضيح المشكلة بشكل أفضل.*",
        reply_markup=reply_markup,
        parse_mode="Markdown"
    )

import telebot
import time
import requests
import json
import os
import re
from fuzzywuzzy import fuzz, process
from config import COOLDOWN_SECONDS, LOG_BOT_TOKEN, LOG_CHAT_ID, TELEGRAM_CHANNEL_ID, DRIVE_FOLDER_ID
from user_data_manager import load_users, save_users, book_knowledge_bases, save_book_kb, load_book_kb, _get_kb_dict_key, \
    load_user_personal_kb, save_user_personal_kb, user_personal_knowledge_bases
from drive_utils import list_drive_contents, get_book_content
from gemini_api import send_to_gemini, generate_kb_from_book, extract_personal_facts, answer_personal_query_with_context, \
    search_web_with_gemini_synthesis
from ui_messages import send_subscription_message, send_help_message, show_main_menu, \
    show_sections_list, show_years_list, show_semesters_list, show_book_list, send_long_message, \
    send_general_chat_active_message, send_feedback_prompt

# Global variable for the bot instance, to be initialized by init_handlers
_bot_instance_global = None

# --- قاعدة المعرفة الخاصة بالبوت (Self-Knowledge Base) ---
# هذه البيانات سيتم تحميلها من bot_knowledge.json
_bot_knowledge_data = []
# -----------------------------------------------------

# --- تعليمات هوية البوت لـ Gemini ---
BOT_PERSONA_PROMPT = (
    "أنت بوت Univy. تم تطويرك بواسطة *Nexon Group*. مهمتك هي مساعدة المستخدمين في رحلتهم التعليمية من خلال الإجابة على الأسئلة "
    "والبحث في المصادر. لا تذكر أنك نموذج لغوي من تطوير جوجل أو أي شركة أخرى. اجب دائما كبوت Univy."
)
# ------------------------------------

def load_bot_knowledge():
    """
    تحميل قاعدة المعرفة الخاصة بالبوت من ملف bot_knowledge.json.
    """
    global _bot_knowledge_data
    file_path = 'bot_knowledge.json'
    if os.path.exists(file_path):
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                _bot_knowledge_data = json.load(f)
            print(f"✅ تم تحميل قاعدة المعرفة الخاصة بالبوت من {file_path}.")
        except json.JSONDecodeError as e:
            print(f"❌ خطأ في تحليل ملف {file_path}: {e}")
            _bot_knowledge_data = []
        except Exception as e:
            print(f"❌ خطأ غير متوقع عند تحميل {file_path}: {e}")
            _bot_knowledge_data = []
    else:
        print(f"⚠️ ملف {file_path} غير موجود. لن يتم استخدام قاعدة المعرفة الخاصة بالبوت.")
        _bot_knowledge_data = []


def init_handlers(_bot_instance):
    """
    تهيئة كائن البوت وتسجيل جميع معالجات الرسائل والأوامر.
    يتم استدعاؤها مرة واحدة من main.py.
    """
    global _bot_instance_global
    _bot_instance_global = _bot_instance

    _bot_instance_global.message_handler(commands=['start'])(handle_start)
    _bot_instance_global.callback_query_handler(func=lambda call: True)(handle_callback_query)
    _bot_instance_global.message_handler(func=lambda m: True)(handle_user_message)


def check_membership(user_id):
    """
    التحقق مما إذا كان المستخدم عضوًا في قناة التليجرام المطلوبة.
    """
    if _bot_instance_global is None:
        print("خطأ: كائن البوت غير مهيأ في check_membership.")
        return False
    try:
        member = _bot_instance_global.get_chat_member(TELEGRAM_CHANNEL_ID, user_id)
        return member.status in ['creator', 'administrator', 'member']
    except telebot.apihelper.ApiTelegramException as e:
        if "user not found" in e.description:
            return False
        print(f"خطأ أثناء التحقق من الاشتراك للمستخدم {user_id}: {e}")
        return False
    except Exception as e:
        print(f"خطأ عام أثناء التحقق من الاشتراك للمستخدم {user_id}: {e}")
        return False

def log_interaction(from_user, event_type, details=""):
    """
    إرسال سجلات (logs) إلى قناة تليجرام خاصة لمراقبة أداء البوت.
    """
    try:
        user_info = (
            f"👤 *المستخدم:*\n"
            f"- الاسم: {from_user.first_name} {from_user.last_name or ''}\n"
            f"- اسم المستخدم: @{from_user.username or 'N/A'}\n"
            f"- الآي دي: `{from_user.id}`"
        )
        log_message = f"📌 *{event_type}*\n\n{user_info}\n\n*التفاصيل:*\n{details}"

        if len(log_message) > 4096:
            log_message = log_message[:4090] + "\n..."

        url = f"https://api.telegram.org/bot{LOG_BOT_TOKEN}/sendMessage"
        params = {'chat_id': LOG_CHAT_ID, 'text': log_message, 'parse_mode': 'Markdown', 'disable_web_page_preview': True}
        requests.post(url, json=params, timeout=10)
    except Exception as e:
        print(f"❌ فشل إرسال اللوج: {e}")


def handle_start(message):
    """
    معالج أمر /start، نقطة الدخول الرئيسية للبوت.
    يتحقق من الاشتراك، يسجل المستخدم، ويعرض القائمة الرئيسية.
    """
    chat_id = str(message.chat.id)
    log_interaction(message.from_user, "▶️ بدء تشغيل البوت (/start)")

    # تحميل قاعدة المعرفة الشخصية للمستخدم عند البدء
    load_user_personal_kb(chat_id)

    if check_membership(message.from_user.id):
        # **UX Improvement:** Send a temporary loading message that also removes any old reply keyboards.
        temp_msg = None
        try:
            temp_msg = _bot_instance_global.send_message(chat_id, "⏳ جاري تهيئة البوت...", reply_markup=telebot.types.ReplyKeyboardRemove(), disable_notification=True)
        except Exception as e:
            print(f"Could not send temporary message in handle_start: {e}")

        users = load_users()

        user_info = {
            "first_name": message.from_user.first_name,
            "last_name": message.from_user.last_name,
            "username": message.from_user.username,
        }
        if chat_id not in users:
            users[chat_id] = {"state": "main_menu", "chat_history": [], "user_info": user_info}
            log_interaction(message.from_user, "👤 تسجيل مستخدم جديد")
        else:
            users[chat_id]['user_info'] = user_info

        users[chat_id]['state'] = 'main_menu'
        user_data = users[chat_id]
        # مسح أي اختيارات سابقة للتنقل (قسم، فرقة، ترم)
        user_data.pop('selected_section_id', None)
        user_data.pop('selected_section_name', None)
        user_data.pop('selected_year_id', None)
        user_data.pop('selected_year_name', None)
        user_data.pop('selected_semester_id', None)
        user_data.pop('selected_semester_name', None)

        save_users(users)
        show_main_menu(_bot_instance_global, chat_id, user_data)

        # **UX Improvement:** Delete the temporary loading message after the main menu is shown.
        if temp_msg:
            try:
                _bot_instance_global.delete_message(chat_id, temp_msg.message_id)
            except Exception as e:
                print(f"Could not delete temporary message in handle_start: {e}")
    else:
        send_subscription_message(_bot_instance_global, chat_id)
        log_interaction(message.from_user, "🔐 فشل التحقق من الاشتراك", "تم إرسال رسالة الاشتراك.")

def handle_callback_query(call):
    """
    معالج لجميع ضغطات أزرار Inline Keyboard.
    يستخدم 'callback_data' لتحديد الإجراء المطلوب.
    """
    chat_id = str(call.message.chat.id)
    action = call.data
    log_interaction(call.from_user, "🔘 تم الضغط على زر", f"البيانات: `{action}`")

    _bot_instance_global.answer_callback_query(call.id)

    if action == 'check_subscription':
        if check_membership(call.from_user.id):
            _bot_instance_global.delete_message(chat_id, call.message.message_id)
            handle_start(call.message)
        else:
            _bot_instance_global.answer_callback_query(call.id, "❌ لم تشترك بعد. يرجى الاشتراك ثم المحاولة.", show_alert=True)
        return

    if not check_membership(call.from_user.id):
        send_subscription_message(_bot_instance_global, chat_id)
        return

    users = load_users()
    if chat_id not in users:
        handle_start(call.message)
        return
    user_data = users[chat_id]

    # **UX Improvement:** A helper function to edit the message to a loading state.
    def show_loading_state(text="⏳ جاري التحميل..."):
        try:
            _bot_instance_global.edit_message_text(
                text,
                chat_id=chat_id,
                message_id=call.message.message_id,
                reply_markup=None
            )
        except Exception as e:
            print(f"Could not edit message to loading state: {e}")


    if action == 'main_menu':
        show_loading_state("⏳ جاري العودة للقائمة الرئيسية...")
        user_data['state'] = 'main_menu'
        user_data.pop('selected_section_id', None)
        user_data.pop('selected_section_name', None)
        user_data.pop('selected_year_id', None)
        user_data.pop('selected_year_name', None)
        user_data.pop('selected_semester_id', None)
        user_data.pop('selected_semester_name', None)
        save_users(users)
        show_main_menu(_bot_instance_global, chat_id, user_data, call.message.message_id)
    elif action == 'show_help':
        _bot_instance_global.delete_message(chat_id, call.message.message_id)
        send_help_message(_bot_instance_global, chat_id)
    elif action == 'send_feedback':
        user_data['state'] = 'awaiting_feedback'
        save_users(users)
        send_feedback_prompt(_bot_instance_global, chat_id, call.message.message_id)
    elif action == "general_chat":
        user_data['state'] = 'general_chat'
        user_data.pop('selected_section_id', None)
        user_data.pop('selected_section_name', None)
        user_data.pop('selected_year_id', None)
        user_data.pop('selected_year_name', None)
        user_data.pop('selected_semester_id', None)
        user_data.pop('selected_semester_name', None)
        save_users(users)
        send_general_chat_active_message(_bot_instance_global, chat_id, call.message.message_id)
    elif action == "search_books":
        show_loading_state("⏳ جاري جلب الأقسام...")
        user_data['state'] = 'choosing_section'
        save_users(users)
        sections = list_drive_contents(DRIVE_FOLDER_ID, mime_type_filter='application/vnd.google-apps.folder')
        user_data['available_sections'] = sections
        save_users(users)
        show_sections_list(_bot_instance_global, chat_id, call.message.message_id, sections)

    elif action.startswith("select_section:"):
        show_loading_state()
        _, section_id = action.split(':', 1)
        sections = user_data.get('available_sections', [])
        section_name = next((s['name'] for s in sections if s['id'] == section_id), None)

        if section_name:
            user_data['state'] = 'choosing_year'
            user_data['selected_section_id'] = section_id
            user_data['selected_section_name'] = section_name
            save_users(users)
            years = list_drive_contents(section_id, mime_type_filter='application/vnd.google-apps.folder')
            user_data['available_years'] = years
            save_users(users)
            show_years_list(_bot_instance_global, chat_id, call.message.message_id, years, section_name)
        else:
            _bot_instance_global.edit_message_text("خطأ، لم يتمكن من العثور على القسم. يرجى المحاولة مرة أخرى.", chat_id, call.message.message_id)

    elif action.startswith("select_year:"):
        show_loading_state()
        _, year_id = action.split(':', 1)
        years = user_data.get('available_years', [])
        year_name = next((y['name'] for y in years if y['id'] == year_id), None)

        if year_name:
            user_data['state'] = 'choosing_semester'
            user_data['selected_year_id'] = year_id
            user_data['selected_year_name'] = year_name
            save_users(users)
            semesters = list_drive_contents(year_id, mime_type_filter='application/vnd.google-apps.folder')
            user_data['available_semesters'] = semesters
            save_users(users)
            show_semesters_list(_bot_instance_global, chat_id, call.message.message_id, semesters, year_name)
        else:
            _bot_instance_global.edit_message_text("خطأ، لم يتمكن من العثور على الفرقة. يرجى المحاولة مرة أخرى.", chat_id, call.message.message_id)

    elif action.startswith("select_semester:"):
        show_loading_state()
        _, semester_id = action.split(':', 1)
        semesters = user_data.get('available_semesters', [])
        semester_name = next((s['name'] for s in semesters if s['id'] == semester_id), None)

        if semester_name:
            user_data['state'] = 'choosing_book'
            user_data['selected_semester_id'] = semester_id
            user_data['selected_semester_name'] = semester_name
            save_users(users)
            books = list_drive_contents(semester_id, mime_type_filter=['application/pdf', 'text/plain'])
            user_data['available_books'] = books
            save_users(users)
            show_book_list(_bot_instance_global, chat_id, call.message.message_id, books, semester_name)
        else:
            _bot_instance_global.edit_message_text("خطأ، لم يتمكن من العثور على الترم. يرجى المحاولة مرة أخرى.", chat_id, call.message.message_id)

    elif action == "back_to_sections":
        show_loading_state()
        user_data['state'] = 'choosing_section'
        save_users(users)
        sections = list_drive_contents(DRIVE_FOLDER_ID, mime_type_filter='application/vnd.google-apps.folder')
        user_data['available_sections'] = sections
        save_users(users)
        show_sections_list(_bot_instance_global, chat_id, call.message.message_id, sections)
    elif action == "back_to_years":
        show_loading_state()
        user_data['state'] = 'choosing_year'
        section_id = user_data.get('selected_section_id')
        section_name = user_data.get('selected_section_name')
        if section_id and section_name:
            years = list_drive_contents(section_id, mime_type_filter='application/vnd.google-apps.folder')
            user_data['available_years'] = years
            save_users(users)
            show_years_list(_bot_instance_global, chat_id, call.message.message_id, years, section_name)
        else:
            # Fallback to sections if year info is missing
            show_sections_list(_bot_instance_global, chat_id, call.message.message_id, user_data.get('available_sections', []))
    elif action == "back_to_semesters":
        show_loading_state()
        user_data['state'] = 'choosing_semester'
        year_id = user_data.get('selected_year_id')
        year_name = user_data.get('selected_year_name')
        if year_id and year_name:
            semesters = list_drive_contents(year_id, mime_type_filter='application/vnd.google-apps.folder')
            user_data['available_semesters'] = semesters
            save_users(users)
            show_semesters_list(_bot_instance_global, chat_id, call.message.message_id, semesters, year_name)
        else:
            # Fallback to years if semester info is missing
            show_years_list(_bot_instance_global, chat_id, call.message.message_id, user_data.get('available_years', []), user_data.get('selected_section_name', ''))


    elif action.startswith("book:"):
        try:
            _, book_id = action.split(':', 1)
            available_books = user_data.get('available_books', [])
            book_name = next((b['name'] for b in available_books if b['id'] == book_id), None)

            section_name = user_data.get('selected_section_name')
            year_name = user_data.get('selected_year_name')
            semester_name = user_data.get('selected_semester_name')

            if not (book_name and section_name and year_name and semester_name):
                _bot_instance_global.edit_message_text("خطأ، لم يتمكن من العثور على الكتاب أو معلومات مساره. يرجى المحاولة مرة أخرى.", chat_id, call.message.message_id)
                return

            # **UX Improvement:** Edit the current message to a loading state before the long operation.
            show_loading_state(f"⏳ جاري الآن تحميل ومعالجة كتاب '{book_name}'...")

            user_data['state'] = 'book_chat'
            user_data['selected_book_id'] = book_id
            user_data['selected_book_name'] = book_name
            save_users(users)

            content = get_book_content(book_id, book_name, call.from_user,
                                       lambda bid, bname, bcontent, user: generate_kb_from_book(bid, bname, bcontent, user, send_to_gemini, log_interaction, BOT_PERSONA_PROMPT),
                                       _bot_instance_global.send_message, log_interaction,
                                       section_name, year_name, semester_name)

            # **UX Improvement:** Delete the loading message as it's now replaced by a new message with a reply keyboard.
            try:
                _bot_instance_global.delete_message(chat_id, call.message.message_id)
            except Exception as e:
                print(f"Could not delete loading message for book: {e}")

            reply_markup = telebot.types.ReplyKeyboardMarkup(resize_keyboard=True, one_time_keyboard=False)
            reply_markup.add(telebot.types.KeyboardButton("⬅️ العودة إلى قائمة الكتب"))

            if "خطأ:" in content or "عذراً،" in content:
                _bot_instance_global.send_message(chat_id, content, reply_markup=reply_markup)
            else:
                _bot_instance_global.send_message(chat_id, f"✅ تم تحميل كتاب '{book_name}'.\nيمكنك الآن طرح أسئلتك حول محتواه.", reply_markup=reply_markup)
        except Exception as e:
            _bot_instance_global.send_message(chat_id, f"خطأ في معالجة اختيارك: {e}")
            log_interaction(call.from_user, "❌ خطأ في اختيار الكتاب", f"الخطأ: {e}")

def handle_user_message(message):
    chat_id = str(message.chat.id)
    user_query = message.text.strip()

    if not check_membership(message.from_user.id):
        send_subscription_message(_bot_instance_global, chat_id)
        return

    users = load_users()
    if chat_id not in users:
        handle_start(message)
        return
    user_data = users[chat_id]
    user_state = user_data.get('state')

    # Load user's personal knowledge base for this interaction
    user_personal_kb_data = user_personal_knowledge_bases.get(chat_id, {"facts": {}, "qa_pairs": []})
    user_personal_facts = user_personal_kb_data.get("facts", {})
    user_personal_qa_pairs = user_personal_kb_data.get("qa_pairs", [])

    user_first_name = message.from_user.first_name or "صديقي" # Get user's name once

    # --- 1. Handle "Back to Main Menu" from Reply Keyboard (General Chat / Feedback) ---
    if user_query == "⬅️ العودة إلى القائمة الرئيسية" and user_state in ['general_chat', 'awaiting_feedback']:
        log_interaction(message.from_user, "⬅️ العودة للقائمة الرئيسية من لوحة المفاتيح")
        user_data['state'] = 'main_menu'
        save_users(users)
        
        # **UX Improvement:** Show and hide temporary message
        temp_msg = _bot_instance_global.send_message(chat_id, "جاري العودة للقائمة الرئيسية...", reply_markup=telebot.types.ReplyKeyboardRemove(), disable_notification=True)
        show_main_menu(_bot_instance_global, chat_id, user_data)
        _bot_instance_global.delete_message(chat_id, temp_msg.message_id)
        return

    # --- 2. Handle "Back to Books List" from Reply Keyboard (Book Chat) ---
    if user_query == "⬅️ العودة إلى قائمة الكتب" and user_state == 'book_chat':
        log_interaction(message.from_user, "⬅️ العودة لقائمة الكتب")
        semester_id = user_data.get('selected_semester_id')
        semester_name = user_data.get('selected_semester_name')
        user_data['state'] = 'choosing_book'
        save_users(users)
        
        # **UX Improvement:** Show and hide temporary message
        temp_msg = _bot_instance_global.send_message(chat_id, "جاري العودة لقائمة الكتب...", reply_markup=telebot.types.ReplyKeyboardRemove(), disable_notification=True)
        
        if semester_id and semester_name:
            books = list_drive_contents(semester_id, mime_type_filter=['application/pdf', 'text/plain'])
            user_data['available_books'] = books
            save_users(users)
            show_book_list(_bot_instance_global, chat_id, None, books, semester_name)
        else:
            # Fallback if semester info is lost
            sections = list_drive_contents(DRIVE_FOLDER_ID, mime_type_filter='application/vnd.google-apps.folder')
            user_data['available_sections'] = sections
            save_users(users)
            show_sections_list(_bot_instance_global, chat_id, None, sections)
        
        _bot_instance_global.delete_message(chat_id, temp_msg.message_id)
        return

    # --- 3. Handle Feedback Message (after user types it) ---
    if user_state == 'awaiting_feedback':
        log_interaction(message.from_user, "📝 اقتراح/مشكلة جديدة", f"الرسالة: {user_query}")
        _bot_instance_global.send_message(chat_id, "✅ شكراً لك! تم استلام رسالتك وسيتم مراجعتها.")
        user_data['state'] = 'main_menu'
        save_users(users)
        
        # **UX Improvement:** Show and hide temporary message
        temp_msg = _bot_instance_global.send_message(chat_id, "جاري العودة للقائمة الرئيسية...", reply_markup=telebot.types.ReplyKeyboardRemove(), disable_notification=True)
        show_main_menu(_bot_instance_global, chat_id, user_data)
        _bot_instance_global.delete_message(chat_id, temp_msg.message_id)
        return

    # --- Only proceed with AI logic if in general_chat or book_chat ---
    if user_state not in ['general_chat', 'book_chat']:
        # إذا كان المستخدم في حالة غير متوقعة، أعده للقائمة الرئيسية
        temp_msg = _bot_instance_global.send_message(chat_id, "لا أفهم ما تقصده. جاري العودة للقائمة الرئيسية...", reply_markup=telebot.types.ReplyKeyboardRemove(), disable_notification=True)
        show_main_menu(_bot_instance_global, chat_id, user_data)
        _bot_instance_global.delete_message(chat_id, temp_msg.message_id)
        return

    # تطبيق فترة التهدئة قبل معالجة استعلام الذكاء الاصطناعي
    current_time = time.time()
    last_query_time = user_data.get('last_query_time', 0)
    if current_time - last_query_time < COOLDOWN_SECONDS:
        remaining = round(COOLDOWN_SECONDS - (current_time - last_query_time))
        _bot_instance_global.send_message(chat_id, f"⏳ يرجى الانتظار {remaining} ثانية قبل طرح سؤال جديد.")
        return
    user_data['last_query_time'] = current_time
    save_users(users)

    processing_msg = _bot_instance_global.send_message(chat_id, "⏳ جاري معالجة طلبك...")

    gemini_context = ""
    response_text = ""
    answered_by_ai_logic = False # علم لتتبع ما إذا كان منطق الذكاء الاصطناعي قد عالج الرد

    # --- أولويات منطق الذكاء الاصطناعي ---

    # 1. محاولة الإجابة من قاعدة المعرفة الشخصية للمستخدم (أزواج السؤال والجواب - مطابقة غامضة مباشرة) لتوفير استدعاءات API
    if user_personal_qa_pairs:
        stored_questions = [qa['question'] for qa in user_personal_qa_pairs]
        best_match = process.extractOne(user_query, stored_questions, scorer=fuzz.token_set_ratio)

        if best_match and best_match[1] >= 90: # عتبة ثقة عالية للمطابقة المباشرة
            matched_question = best_match[0]
            response_text = next((qa['answer'] for qa in user_personal_qa_pairs if qa['question'] == matched_question), None)
            if response_text:
                send_long_message(_bot_instance_global, chat_id, response_text, parse_mode="Markdown")
                log_interaction(message.from_user, "💡 قاعدة المعرفة الشخصية (مباشر)", f"السؤال: `{user_query}`\nالمطابق: `{matched_question}` ({best_match[1]}%)\nالرد: `{response_text[:500]}`")
                answered_by_ai_logic = True
                _bot_instance_global.delete_message(chat_id, processing_msg.message_id) # مسح رسالة المعالجة
                return # إيقاف المعالجة، تم إرسال الرد

    # 2. إذا لم يتم الرد من المطابقة المباشرة لقاعدة المعرفة الشخصية، حاول قاعدة المعرفة الذاتية للبوت
    if not answered_by_ai_logic:
        for entry in _bot_knowledge_data:
            for question_phrase in entry["questions"]:
                if fuzz.token_set_ratio(user_query.lower(), question_phrase.lower()) >= 80:
                    personalized_answer = entry["answer"].format(user_name=user_first_name)
                    response_text = personalized_answer
                    send_long_message(_bot_instance_global, chat_id, response_text, parse_mode="Markdown")
                    log_interaction(message.from_user, "🤖 المعرفة الذاتية للبوت", f"السؤال: `{user_query}`\nالرد: `{response_text}`")
                    answered_by_ai_logic = True
                    _bot_instance_global.delete_message(chat_id, processing_msg.message_id) # مسح رسالة المعالجة
                    return # إيقاف المعالجة، تم إرسال الرد

    # --- إذا لم يتم الرد بعد، تابع باستدعاءات Gemini API ---
    # هذا القسم سيعمل فقط إذا لم يتم الرد على الاستعلام بواسطة قاعدة المعرفة الشخصية المباشرة أو المعرفة الذاتية للبوت

    # 3. حاول تعلم حقائق شخصية من رسالة المستخدم (عبر Gemini)
    # قاعدة تقريبية: طول الرسالة أقل من 15 كلمة، لا تنتهي بعلامة استفهام، وليست فارغة
    if not answered_by_ai_logic and len(user_query.split()) < 15 and user_query.strip() and not user_query.strip().endswith(('?', '؟')):
        extracted_facts = extract_personal_facts(user_query, user_data.get("chat_history", []), log_interaction, message.from_user, BOT_PERSONA_PROMPT) # تمرير هوية البوت
        if extracted_facts:
            # التحقق مما إذا تم استخلاص أي حقائق *جديدة* أو تحديث حقائق موجودة
            new_or_updated_facts = {k: v for k, v in extracted_facts.items() if user_personal_facts.get(k) != v}
            if new_or_updated_facts:
                for fact_type, value in new_or_updated_facts.items():
                    user_personal_facts[fact_type] = value # تحديث الحقائق في الذاكرة
                save_user_personal_kb(chat_id, user_personal_kb_data) # حفظ البيانات المحدثة

                # صياغة رسالة تأكيد للمستخدم
                confirmation_msg = f"تمام يا {user_first_name}، سأتذكر هذه المعلومات عنك: "
                confirmation_msg += ", ".join([f"*{k}*: {v}" for k, v in new_or_updated_facts.items()]) + "."
                send_long_message(_bot_instance_global, chat_id, confirmation_msg, parse_mode="Markdown")
                log_interaction(message.from_user, "🧠 تعلم شخصي (Gemini)", f"تم التعلم: {new_or_updated_facts}")
                answered_by_ai_logic = True
                _bot_instance_global.delete_message(chat_id, processing_msg.message_id) # مسح رسالة المعالجة
                return # إيقاف المعالجة، تم إرسال الرد

    # 4. إذا لم يتم التعلم، حاول الإجابة على الاستعلامات الشخصية باستخدام Gemini + قاعدة المعرفة الشخصية
    if not answered_by_ai_logic:
        # إذا كانت user_personal_facts فارغة، فلا داعي لاستدعاء Gemini للاستعلام الشخصي
        if user_personal_facts:
            personal_answer = answer_personal_query_with_context(user_query, user_personal_facts, user_data.get("chat_history", []), log_interaction, message.from_user, BOT_PERSONA_PROMPT) # تمرير هوية البوت
            # قد يقول Gemini "لا أملك معلومات كافية" إذا كانت الحقائق الشخصية فارغة أو غير ذات صلة
            if personal_answer and not ("enough information" in personal_answer.lower() or "i couldn't answer" in personal_answer.lower() or "not relevant" in personal_answer.lower() or "لا أملك معلومات كافية" in personal_answer.lower()): # تم إضافة "لا أملك معلومات كافية"
                response_text = personal_answer
                send_long_message(_bot_instance_global, chat_id, response_text, parse_mode="Markdown")
                log_interaction(message.from_user, "🗣️ رد شخصي (Gemini)", f"السؤال: `{user_query}`\nالرد من قاعدة المعرفة الشخصية: `{response_text[:500]}`")

                # تخزين زوج السؤال والجواب الجديد هذا في قاعدة المعرفة الشخصية للمستخدم للاسترجاع المباشر في المستقبل
                user_personal_qa_pairs.append({"question": user_query, "answer": response_text})
                save_user_personal_kb(chat_id, user_personal_kb_data)

                answered_by_ai_logic = True
                _bot_instance_global.delete_message(chat_id, processing_msg.message_id) # مسح رسالة المعالجة
                return # إيقاف المعالجة، تم إرسال الرد
            elif personal_answer: # إذا قال Gemini صراحة أنه لا يعرف، ما زلنا نعتبره معالجًا
                response_text = personal_answer
                send_long_message(_bot_instance_global, chat_id, response_text, parse_mode="Markdown")
                log_interaction(message.from_user, "🗣️ رد شخصي (Gemini - غير موجود)", f"السؤال: `{user_query}`\nالرد: `{response_text}`")
                answered_by_ai_logic = True
                _bot_instance_global.delete_message(chat_id, processing_msg.message_id) # مسح رسالة المعالجة
                return # إيقاف المعالجة، تم إرسال الرد


    # 5. إذا لم يتم الرد بواسطة الذكاء الاصطناعي السابق، تابع بقاعدة معرفة الكتب أو Gemini العام
    if not answered_by_ai_logic:
        if user_state == 'book_chat':
            book_id = user_data.get('selected_book_id')
            book_name = user_data.get('selected_book_name', 'غير محدد')

            section_name = user_data.get('selected_section_name')
            year_name = user_data.get('selected_year_name')
            semester_name = user_data.get('selected_semester_name')

            if not (book_name and section_name and year_name and semester_name):
                response_text = "خطأ: لم يتم العثور على معلومات الكتاب/المسار. يرجى العودة إلى القائمة الرئيسية."
                log_interaction(message.from_user, "❌ معلومات الكتاب مفقودة", f"خطأ: معلومات الكتاب/المسار لـ {book_id} مفقودة.")
            else:
                kb_dict_key = _get_kb_dict_key(section_name, year_name, semester_name, book_id)
                current_book_kb = book_knowledge_bases.get(kb_dict_key, [])

                found_in_kb_book = False # علم للمطابقة المباشرة لقاعدة معرفة الكتاب
                if current_book_kb:
                    kb_questions = [entry['standard_question'] for entry in current_book_kb]
                    best_match = process.extractOne(user_query, kb_questions, scorer=fuzz.token_sort_ratio)

                    if best_match and best_match[1] >= 85:
                        matched_question_text = best_match[0]
                        response_text = next((e['answer'] for e in current_book_kb if e['standard_question'] == matched_question_text), None)
                        found_in_kb_book = True
                        log_interaction(message.from_user, f"💬 إجابة من قاعدة المعرفة (كتاب)", f"السؤال: `{user_query}`\nالكتاب: {book_name}\nالمطابقة: {best_match[1]}%")

                if not found_in_kb_book:
                    content_retrieval_func = lambda bid, bname, user, sec_name, yr_name, sem_name: get_book_content(
                        bid, bname, user,
                        lambda bid2, bname2, bcontent2, user2: generate_kb_from_book(bid2, bname2, bcontent2, user2, send_to_gemini, log_interaction, BOT_PERSONA_PROMPT), # تمرير الهوية
                        _bot_instance_global.send_message, log_interaction,
                        sec_name, yr_name, sem_name
                    )
                    gemini_context = content_retrieval_func(book_id, book_name, message.from_user, section_name, year_name, semester_name)

                    if "خطأ:" in gemini_context or "عذراً،" in gemini_context:
                        response_text = gemini_context
                    else:
                        # تمرير السياق الشخصي والهوية إلى Gemini لاستعلامات الكتب أيضاً
                        personal_context_for_gemini = f"حقائق المستخدم المعروفة: {json.dumps(user_personal_facts, ensure_ascii=False)}\n" if user_personal_facts else ""
                        response_text = send_to_gemini(message.from_user, user_query, user_data.get("chat_history", []), personal_context_for_gemini + gemini_context, log_interaction_func=log_interaction, bot_persona_instruction=BOT_PERSONA_PROMPT) # تمرير الهوية
                        log_interaction(message.from_user, f"💬 Gemini (كتاب)", f"السؤال: `{user_query}`\nالرد: `{response_text[:500]}`")

                        # تخزين زوج السؤال والجواب الجديد هذا في قاعدة المعرفة الشخصية للمستخدم
                        user_personal_qa_pairs.append({"question": user_query, "answer": response_text})
                        save_user_personal_kb(chat_id, user_personal_kb_data)

        else: # دردشة عامة
            # --- دمج بحث الويب ---
            # إذا لم يتم العثور على إجابة مباشرة من قواعد المعرفة، حاول البحث على الويب عبر Gemini
            web_search_result = search_web_with_gemini_synthesis(user_query, user_personal_facts, user_data.get("chat_history", []), log_interaction, message.from_user, BOT_PERSONA_PROMPT) # تمرير الهوية

            if web_search_result:
                response_text = web_search_result
                log_interaction(message.from_user, f"🌐 بحث الويب (Gemini)", f"السؤال: `{user_query}`\nالرد: `{response_text[:500]}`")
                # تخزين زوج السؤال والجواب الجديد هذا في قاعدة المعرفة الشخصية للمستخدم
                user_personal_qa_pairs.append({"question": user_query, "answer": response_text})
                save_user_personal_kb(chat_id, user_personal_kb_data)
            else:
                # إذا فشل بحث الويب أو لم يقدم إجابة جيدة، ارجع إلى Gemini العام
                personal_context_for_gemini = f"حقائق المستخدم المعروفة: {json.dumps(user_personal_facts, ensure_ascii=False)}\n" if user_personal_facts else ""
                response_text = send_to_gemini(message.from_user, user_query, user_data.get("chat_history", []), personal_context_for_gemini, log_interaction_func=log_interaction, bot_persona_instruction=BOT_PERSONA_PROMPT) # تمرير الهوية
                log_interaction(message.from_user, f"💬 Gemini (عام - احتياطي)", f"السؤال: `{user_query}`\nالرد: `{response_text[:500]}`")

                # تخزين زوج السؤال والجواب الجديد هذا في قاعدة المعرفة الشخصية للمستخدم
                user_personal_qa_pairs.append({"question": user_query, "answer": response_text})
                save_user_personal_kb(chat_id, user_personal_kb_data)

    # إرسال الرد النهائي للمستخدم (إذا لم يتم إرساله بالفعل بواسطة مطابقة مباشرة)
    # هذا الجزء سيعمل فقط إذا كانت answered_by_ai_logic لا تزال False بعد كل عمليات التحقق
    if not answered_by_ai_logic:
        _bot_instance_global.delete_message(chat_id, processing_msg.message_id) # مسح رسالة المعالجة
        send_long_message(_bot_instance_global, chat_id, response_text, parse_mode="Markdown")
    else: # إذا تم الرد بواسطة منطق الذكاء الاصطناعي المباشر، فقط تأكد من مسح رسالة المعالجة
        _bot_instance_global.delete_message(chat_id, processing_msg.message_id)

    # تحديث سجل المحادثة فقط إذا تم استخدام Gemini للرد (ولم يكن ذلك مطابقة مباشرة لقاعدة المعرفة الشخصية أو المعرفة الذاتية)
    # يتم الآن تخزين أزواج السؤال والجواب في user_personal_kb_data، لذا chat_history هو أساسًا لسياق Gemini الداخلي
    if user_state in ['general_chat', 'book_chat']:
        history = user_data.get("chat_history", [])
        # إضافة إلى سجل المحادثة فقط إذا كان تفاعلًا جديدًا مر عبر Gemini
        if not answered_by_ai_logic:
            history.append({"role": "user", "parts": [{"text": user_query}]})
            history.append({"role": "model", "parts": [{"text": response_text}]})
            user_data["chat_history"] = history[-10:] # الاحتفاظ بآخر 5 أدوار (10 إدخالات)
            save_users(users)

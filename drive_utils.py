import io
import fitz # PyMuPDF لتحليل ملفات PDF
from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload
from config import SCOPES, SERVICE_ACCOUNT_FILE, DRIVE_FOLDER_ID # استيراد من config

# ذاكرة مؤقتة عالمية لمحتوى الكتب المخزنة في الذاكرة لتسريع الوصول
# هذا الكاش سيتم ملؤه عند تحميل الكتاب لأول مرة
book_cache = {} 

def get_drive_service():
    """
    إعداد وتجهيز خدمة Google Drive API باستخدام ملف صلاحيات حساب الخدمة.
    """
    try:
        creds = service_account.Credentials.from_service_account_file(
            SERVICE_ACCOUNT_FILE, scopes=SCOPES)
        return build('drive', 'v3', credentials=creds)
    except Exception as e:
        print(f"خطأ في إعداد خدمة Google Drive: {e}")
        return None

def list_drive_contents(parent_folder_id, mime_type_filter=None):
    """
    جلب قائمة بالمجلدات الفرعية أو الملفات من مجلد Google Drive محدد.

    Args:
        parent_folder_id (str): معرف المجلد الأب في Google Drive.
        mime_type_filter (str or list, optional): فلتر لنوع الـ MIME.
            - 'application/vnd.google-apps.folder' للمجلدات.
            - 'application/pdf', 'text/plain' للملفات.
            - إذا كان None، يجلب الكل.

    Returns:
        list: قائمة بالملفات/المجلدات (id, name, mimeType)، أو قائمة فارغة في حالة الخطأ.
    """
    service = get_drive_service()
    if not service: 
        return []

    # استعلام البحث في Google Drive API
    query = f"'{parent_folder_id}' in parents and trashed=false"
    if mime_type_filter:
        if isinstance(mime_type_filter, list):
            # إذا كان الفلتر قائمة، أنشئ شرط 'OR' لأنواع MIME المتعددة
            mime_types_str = " or ".join([f"mimeType='{m}'" for m in mime_type_filter])
            query += f" and ({mime_types_str})"
        else:
            # إذا كان الفلتر نوع MIME واحد
            query += f" and mimeType='{mime_type_filter}'"
    
    try:
        results = service.files().list(q=query, fields="files(id, name, mimeType)").execute()
        return results.get('files', [])
    except Exception as e:
        print(f"خطأ في جلب المحتويات من المجلد {parent_folder_id}: {e}")
        return []

def get_drive_folder_id_by_name(parent_folder_id, folder_name):
    """
    البحث عن معرف مجلد فرعي بالاسم داخل مجلد أب معين في Google Drive.

    Args:
        parent_folder_id (str): معرف المجلد الأب.
        folder_name (str): اسم المجلد الفرعي المراد البحث عنه.

    Returns:
        str: معرف المجلد إذا تم العثور عليه، وإلا None.
    """
    service = get_drive_service()
    if not service: 
        return None

    query = f"'{parent_folder_id}' in parents and mimeType='application/vnd.google-apps.folder' and name='{folder_name}' and trashed=false"
    try:
        results = service.files().list(q=query, fields="files(id)").execute()
        files = results.get('files', [])
        return files[0]['id'] if files else None
    except Exception as e:
        print(f"خطأ في جلب معرف المجلد '{folder_name}': {e}")
        return None

def get_book_content(file_id, book_name, from_user, generate_kb_func, send_message_func, log_interaction_func):
    """
    جلب محتوى الكتاب (PDF أو TXT) من الذاكرة المؤقتة (Cache) أو تحميله من Google Drive.
    بعد التحميل، تقوم بتوليد قاعدة المعرفة (KB) إذا لم تكن موجودة لهذا الكتاب.

    Args:
        file_id (str): معرف الملف (الكتاب) في Google Drive.
        book_name (str): اسم الكتاب.
        from_user (telebot.types.User): كائن المستخدم الذي طلب الكتاب.
        generate_kb_func (function): دالة لتوليد قاعدة المعرفة (عادةً من gemini_api.py).
        send_message_func (function): دالة لإرسال رسائل التليجرام (عادةً bot.send_message).
        log_interaction_func (function): دالة لتسجيل التفاعلات (عادةً log_interaction).

    Returns:
        str: محتوى الكتاب كنص، أو رسالة خطأ إذا فشلت العملية.
    """
    # استيراد هنا لتجنب Circular Import مع user_data_manager
    # هذه الطريقة (الاستيراد داخل الدالة) ليست الأفضل دائمًا ولكنها حل سريع لمشكلة الاستيراد الدائري
    # البديل الأفضل هو إعادة هيكلة بحيث لا توجد تبعيات دائرية، أو تمرير book_knowledge_bases كـ argument
    from user_data_manager import book_knowledge_bases, save_book_kb 

    if file_id in book_cache:
        print(f"جلب الكتاب '{book_name}' من الذاكرة المؤقتة (Cache).")
        return book_cache[file_id]

    service = get_drive_service()
    if not service: 
        return "خطأ: لا يمكن الاتصال بخدمة Google Drive."

    try:
        request = service.files().get_media(fileId=file_id)
        file_io = io.BytesIO()
        downloader = MediaIoBaseDownload(file_io, request)
        done = False
        while not done:
            status, done = downloader.next_chunk()
        file_io.seek(0) # ارجع لمقدمة الملف بعد التحميل
        
        text = ""
        if book_name.lower().endswith('.pdf'):
            with fitz.open(stream=file_io, filetype="pdf") as doc:
                if doc.is_encrypted:
                    return f"خطأ: الكتاب '{book_name}' مشفر ولا يمكن قراءته."
                
                text = "".join(page.get_text() for page in doc)
                if not text.strip(): # إذا كان النص فارغًا بعد الاستخراج (قد يكون صور فقط)
                    return f"عذراً، كتاب '{book_name}' يحتوي على صور فقط أو لا يحتوي على نص قابل للاستخراج."

        elif book_name.lower().endswith('.txt'):
            text = file_io.read().decode('utf-8', errors='ignore')
        else:
            return f"عذراً، نوع الملف '{book_name.split('.')[-1]}' غير مدعوم حالياً."
        
        book_cache[file_id] = text
        print(f"تمت معالجة وتخزين الكتاب '{book_name}' في الكاش.")

        # بعد تحميل كتاب جديد، تحقق من وجود قاعدة المعرفة أو قم بتوليدها
        # يتم استدعاء generate_kb_func (الممررة كـ argument) هنا
        if file_id not in book_knowledge_bases or not book_knowledge_bases.get(file_id):
            send_message_func(from_user.id, f"⏳ لأول مرة، جاري تجهيز قاعدة المعرفة لكتاب '{book_name}'. قد يستغرق هذا دقيقة...")
            generated_kb = generate_kb_func(file_id, book_name, text, from_user)
            book_knowledge_bases[file_id] = generated_kb
            save_book_kb(file_id, generated_kb)
            send_message_func(from_user.id, f"✅ تم تجهيز قاعدة المعرفة لكتاب '{book_name}'. يمكنك الآن طرح أسئلتك!")
        
        return text
        
    except Exception as e:
        print(f"خطأ في جلب محتوى الكتاب '{book_name}': {e}")
        log_interaction_func(from_user, "❌ خطأ في تحميل الكتاب", f"الكتاب: {book_name}\nالخطأ: {e}")
        return f"حدث خطأ أثناء محاولة الوصول للكتاب: {book_name}"
import json
import os
from threading import Lock
from config import KB_BASE_DIR, USERS_KB_DIR 

# قفل لمنع التضارب عند قراءة/كتابة الملفات من عدة عمليات (Thread-safe file access)
file_lock = Lock()  

# ذاكرة مؤقتة عالمية لتخزين قواعد المعرفة المولّدة للكتب في الذاكرة
# المفتاح سيكون مسارًا فريدًا للكتاب (مثال: "قسم/فرقة/ترم/book_id")
book_knowledge_bases = {}  

# ذاكرة مؤقتة عالمية لتخزين قواعد المعرفة الشخصية للمستخدمين
# المفتاح سيكون chat_id للمستخدم، والقيمة ستكون قاموسًا يحتوي على {"facts": {}, "qa_pairs": []}
user_personal_knowledge_bases = {}

def _get_kb_full_path(section_name, year_name, semester_name, book_id):
    """
    بناء المسار الكامل لملف قاعدة المعرفة لكتاب معين داخل الهيكل الجديد.
    ويضمن إنشاء المجلدات إذا لم تكن موجودة.
    """
    # بناء المسار للمجلد الفرعي
    folder_path = os.path.join(KB_BASE_DIR, section_name, year_name, semester_name)
    # التأكد من وجود المجلدات، وإنشائها إذا لم تكن موجودة
    os.makedirs(folder_path, exist_ok=True)
    # بناء المسار الكامل لملف JSON
    return os.path.join(folder_path, f"kb_{book_id}.json")

def _get_kb_dict_key(section_name, year_name, semester_name, book_id):
    """
    بناء مفتاح فريد لاستخدامه في قاموس book_knowledge_bases في الذاكرة.
    هذا المفتاح يعكس المسار الهرمي للكتاب.
    """
    return f"{section_name}/{year_name}/{semester_name}/{book_id}"

def _get_user_kb_full_path(chat_id):
    """
    بناء المسار الكامل لملف قاعدة المعرفة الشخصية لمستخدم معين.
    ويضمن إنشاء مجلد users_personal_kb إذا لم يكن موجودًا.
    """
    os.makedirs(USERS_KB_DIR, exist_ok=True)
    return os.path.join(USERS_KB_DIR, f"user_{chat_id}.json")

def load_json_file(file_path, default_value):
    """
    دالة عامة لتحميل ملف JSON مع معالجة الأخطاء المحتملة.

    Args:
        file_path (str): المسار إلى ملف JSON.
        default_value (any): القيمة الافتراضية التي تُرجع إذا لم يتم العثور على الملف أو كان تالفًا.

    Returns:
        dict or list: محتوى ملف JSON، أو القيمة الافتراضية.
    """
    try:
        with file_lock: # استخدام القفل لضمان الوصول الآمن للملف
            if os.path.exists(file_path):
                with open(file_path, "r", encoding='utf-8') as f:
                    return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError) as e:
        print(f"تحذير: لم يتم العثور على ملف {file_path} أو أنه تالف. سيتم استخدام القيمة الافتراضية. الخطأ: {e}")
    except Exception as e:
        print(f"خطأ غير متوقع عند تحميل {file_path}: {e}")
    return default_value

def save_json_file(file_path, data):
    """
    دالة عامة لحفظ البيانات في ملف JSON.

    Args:
        file_path (str): المسار إلى ملف JSON.
        data (dict or list): البيانات المراد حفظها.
    """
    with file_lock: # استخدام القفل لضمان الوصول الآمن للملف
        try:
            with open(file_path, "w", encoding='utf-8') as f:
                # حفظ البيانات بصيغة JSON مع تنسيق (indent=4) لسهولة القراءة
                # ensure_ascii=False يسمح بحفظ الأحرف العربية مباشرة
                json.dump(data, f, indent=4, ensure_ascii=False)
        except Exception as e:
            print(f"خطأ في حفظ الملف {file_path}: {e}")

def load_users():
    """
    تحميل بيانات المستخدمين من ملف 'users.json'.
    """
    return load_json_file("users.json", {})

def save_users(data):
    """
    حفظ بيانات المستخدمين في ملف 'users.json'.

    Args:
        data (dict): قاموس يحتوي على بيانات المستخدمين.
    """
    save_json_file("users.json", data)

def load_book_kb(section_name, year_name, semester_name, book_id):
    """
    تحميل قاعدة المعرفة (Knowledge Base) لكتاب معين من ملف JSON الخاص به.
    يتم تخزينها في الذاكرة المؤقتة (book_knowledge_bases) باستخدام مفتاح فريد.

    Args:
        section_name (str): اسم القسم.
        year_name (str): اسم الفرقة.
        semester_name (str): اسم الترم.
        book_id (str): معرف الكتاب.
    """
    kb_file_path = _get_kb_full_path(section_name, year_name, semester_name, book_id)
    kb_dict_key = _get_kb_dict_key(section_name, year_name, semester_name, book_id)
    
    kb_data = load_json_file(kb_file_path, [])
    book_knowledge_bases[kb_dict_key] = kb_data # تخزينها في الذاكرة المؤقتة
    if kb_data:
        print(f"تم تحميل قاعدة المعرفة للكتاب {kb_dict_key} من الملف.")
    else:
        print(f"لا توجد قاعدة معرفة موجودة للكتاب {kb_dict_key}. سيتم توليدها عند الحاجة.")

def save_book_kb(section_name, year_name, semester_name, book_id, kb_data):
    """
    حفظ قاعدة المعرفة (Knowledge Base) لكتاب معين في ملف JSON.
    ويتم تحديثها في الذاكرة المؤقتة أيضًا.

    Args:
        section_name (str): اسم القسم.
        year_name (str): اسم الفرقة.
        semester_name (str): اسم الترم.
        book_id (str): معرف الكتاب.
        kb_data (list): قائمة قواميس الأسئلة والإجابات التي تمثل قاعدة المعرفة.
    """
    kb_file_path = _get_kb_full_path(section_name, year_name, semester_name, book_id)
    kb_dict_key = _get_kb_dict_key(section_name, year_name, semester_name, book_id)
    
    save_json_file(kb_file_path, kb_data)
    book_knowledge_bases[kb_dict_key] = kb_data # تحديثها في الذاكرة المؤقتة
    print(f"تم حفظ قاعدة المعرفة للكتاب {kb_dict_key}.")

def load_user_personal_kb(chat_id):
    """
    تحميل قاعدة المعرفة الشخصية لمستخدم معين من ملف JSON الخاص به.
    يتم تخزينها في الذاكرة المؤقتة (user_personal_knowledge_bases).

    Args:
        chat_id (str): معرف الدردشة للمستخدم.
    
    Returns:
        dict: قاموس الحقائق الشخصية للمستخدم، أو قاموس فارغ إذا لم يتم العثور على الملف.
    """
    kb_file_path = _get_user_kb_full_path(chat_id)
    # القيمة الافتراضية هي قاموس يحتوي على "facts" فارغة و "qa_pairs" فارغة
    default_kb_structure = {"facts": {}, "qa_pairs": []}
    user_kb_data = load_json_file(kb_file_path, default_kb_structure) 
    
    # التأكد من أن الهيكل يحتوي على المفاتيح الأساسية
    if "facts" not in user_kb_data:
        user_kb_data["facts"] = {}
    if "qa_pairs" not in user_kb_data:
        user_kb_data["qa_pairs"] = []

    user_personal_knowledge_bases[chat_id] = user_kb_data
    if user_kb_data["facts"] or user_kb_data["qa_pairs"]:
        print(f"تم تحميل قاعدة المعرفة الشخصية للمستخدم {chat_id} من الملف.")
    else:
        print(f"لا توجد قاعدة معرفة شخصية موجودة للمستخدم {chat_id}. سيتم إنشاؤها عند الحاجة.")
    return user_kb_data

def save_user_personal_kb(chat_id, kb_data):
    """
    حفظ قاعدة المعرفة الشخصية لمستخدم معين في ملف JSON.
    ويتم تحديثها في الذاكرة المؤقتة أيضًا.

    Args:
        chat_id (str): معرف الدردشة للمستخدم.
        kb_data (dict): قاموس يحتوي على الحقائق الشخصية للمستخدم.
    """
    kb_file_path = _get_user_kb_full_path(chat_id)
    save_json_file(kb_file_path, kb_data)
    user_personal_knowledge_bases[chat_id] = kb_data # تحديثها في الذاكرة المؤقتة
    print(f"تم حفظ قاعدة المعرفة الشخصية للمستخدم {chat_id}.")

def load_all_kbs_on_startup():
    """
    تهيئة المجلدات الأساسية لقواعد المعرفة.
    (لن يتم تحميل جميع قواعد المعرفة عند بدء التشغيل، بل عند الطلب).
    """
    print("جاري تهيئة مجلدات قواعد المعرفة...")
    os.makedirs(KB_BASE_DIR, exist_ok=True) # لمجلدات قواعد معرفة الكتب
    os.makedirs(USERS_KB_DIR, exist_ok=True) # لمجلدات قواعد معرفة المستخدمين
    print("اكتمل تهيئة مجلدات قواعد المعرفة.")
    # يمكن إضافة منطق هنا إذا كنت تريد مسح الكاش عند إعادة تشغيل البوت
    # book_knowledge_bases.clear()
    # user_personal_knowledge_bases.clear()

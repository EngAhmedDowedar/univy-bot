import os
from dotenv import load_dotenv
from itertools import cycle

# تحميل المتغيرات من ملف .env (يجب أن يكون في نفس المجلد)
load_dotenv()

# --- إعدادات البوت واللوجات ---
LOG_BOT_TOKEN = os.getenv('LOG_BOT_TOKEN')
LOG_CHAT_ID = os.getenv('LOG_CHAT_ID')
BOT_TOKEN = os.getenv('TELEGRAM_BOT_TOKEN')
API_KEYS_STRING = os.getenv('API_KEYS')

# التحقق من وجود المتغيرات المطلوبة لضمان عمل البوت
required_vars = {
    'LOG_BOT_TOKEN': LOG_BOT_TOKEN,
    'LOG_CHAT_ID': LOG_CHAT_ID,
    'TELEGRAM_BOT_TOKEN': BOT_TOKEN,
    'API_KEYS': API_KEYS_STRING,
    'DRIVE_FOLDER_ID': os.getenv('DRIVE_FOLDER_ID') # تأكد من وجود هذا المتغير في .env
}
missing_vars = [name for name, value in required_vars.items() if not value]
if missing_vars:
    print(f"خطأ فادح: المتغيرات التالية مفقودة في ملف .env: {', '.join(missing_vars)}")
    raise ValueError("أحد متغيرات البيئة المطلوبة غير موجود!")

# --- إعدادات Gemini API ---
# تقسيم مفاتيح الـ API المخزنة كسلسلة نصية إلى قائمة
API_KEYS = [key.strip() for key in API_KEYS_STRING.split(',')]
# استخدام cycle لتبديل مفاتيح الـ API وتوزيع الضغط عليها
api_key_cycler = cycle(API_KEYS) 
MODEL = 'gemini-1.5-flash' # اسم النموذج المستخدم من Gemini

# --- إعدادات Google Drive API ---
# نطاقات الصلاحيات المطلوبة للوصول إلى Google Drive (للقراءة فقط)
SCOPES = ['https://www.googleapis.com/auth/drive.readonly'] # تم تصحيح النطاق
# اسم ملف صلاحيات حساب الخدمة الخاص بـ Google Drive
SERVICE_ACCOUNT_FILE = 'credentials.json' 
# معرف المجلد الرئيسي في Google Drive الذي يحتوي على أقسام الكلية
DRIVE_FOLDER_ID = os.getenv('DRIVE_FOLDER_ID') 

# --- إعدادات الاشتراك الإجباري ---
# رابط قناة اليوتيوب المطلوب الاشتراك فيها
YOUTUBE_CHANNEL_URL = os.getenv('YOUTUBE_CHANNEL_URL', 'https://www.youtube.com/@DowedarTech')
TELEGRAM_CHANNEL_ID = os.getenv('TELEGRAM_CHANNEL_ID', '@Nexon_Group_tech')

# --- إعدادات تحديد المعدل (Rate Limiting) ---
# الفترة الزمنية بالثواني التي يجب على المستخدم انتظارها بين كل سؤال
COOLDOWN_SECONDS = int(os.getenv('COOLDOWN_SECONDS', '10'))

# --- إعدادات قواعد المعرفة المحلية ---
# المجلد الأساسي لتخزين ملفات قواعد المعرفة الخاصة بالكتب
KB_BASE_DIR = 'knowledge_bases' 
# المجلد الأساسي لتخزين ملفات قواعد المعرفة الشخصية للمستخدمين
USERS_KB_DIR = 'users_personal_kb'
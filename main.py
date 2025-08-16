import telebot
import time
from config import BOT_TOKEN # استيراد توكن البوت من ملف الإعدادات
from user_data_manager import load_all_kbs_on_startup # استيراد دالة تحميل قواعد المعرفة من ملف إدارة بيانات المستخدم
from telegram_handlers import init_handlers, load_bot_knowledge # استيراد دالة تهيئة المعالجات ودالة تحميل معرفة البوت

# ==============================================================================
# إنشاء كائن البوت الرئيسي
# ==============================================================================
print("DEBUG: جاري إنشاء كائن البوت TeleBot...")
try:
    bot = telebot.TeleBot(BOT_TOKEN)
    print("DEBUG: تم إنشاء كائن البوت بنجاح.")
except Exception as e:
    print(f"ERROR: فشل إنشاء كائن البوت: {e}")
    exit(1) # الخروج إذا فشل إنشاء البوت

# ==============================================================================
# تهيئة معالجات رسائل التليجرام
# ==============================================================================
print("DEBUG: جاري تهيئة معالجات التليجرام...")
try:
    init_handlers(bot)
    print("DEBUG: تم تهيئة المعالجات بنجاح.")
except Exception as e:
    print(f"ERROR: فشل تهيئة المعالجات: {e}")
    exit(1) # الخروج إذا فشلت تهيئة المعالجات

# ==============================================================================
# نقطة انطلاق البوت
# ==============================================================================
if __name__ == "__main__":
    
    print(f"🚀 [Dowedar Bot] - بدء تشغيل البوت...")
    print(f"Timestamp: {time.strftime('%Y-%m-%d %H:%M:%S')}")
    print("-" * 30)
    print("✅ تم تحميل المتغيرات البيئية بنجاح.")
    
    print("DEBUG: جاري تهيئة مجلدات قواعد المعرفة...")
    try:
        # تهيئة مجلدات قواعد المعرفة (الكتب والمستخدمين)
        load_all_kbs_on_startup() 
        print("DEBUG: تم تهيئة مجلدات قواعد المعرفة بنجاح.")
    except Exception as e:
        print(f"ERROR: فشل تهيئة مجلدات قواعد المعرفة: {e}")
        exit(1)

    print("DEBUG: جاري تحميل قاعدة المعرفة الخاصة بالبوت...")
    try:
        # تحميل قاعدة المعرفة الخاصة بالبوت (Self-Knowledge Base)
        load_bot_knowledge()
        print("DEBUG: تم تحميل قاعدة المعرفة الخاصة بالبوت بنجاح.")
    except Exception as e:
        print(f"ERROR: فشل تحميل قاعدة المعرفة الخاصة بالبوت: {e}")
        exit(1)

    print("-" * 30)
    print("⏳ البوت الآن قيد التشغيل وجاهز لاستقبال الرسائل...")
    print("DEBUG: جاري بدء infinity_polling...")
    try:
        bot.infinity_polling(skip_pending=True)
        print("DEBUG: infinity_polling انتهى (هذا لا ينبغي أن يحدث في التشغيل العادي).")
    except Exception as e:
        print(f"CRITICAL ERROR: فشل infinity_polling: {e}")
        # يمكنك هنا إرسال إشعار إلى قناة اللوج إذا أردت
        # log_interaction(None, "CRITICAL ERROR", f"Bot polling failed: {e}")
    finally:
        print("DEBUG: تم إيقاف البوت.")

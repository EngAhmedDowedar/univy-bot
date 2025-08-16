import requests
import re
import time
import json # تأكد من استيراد مكتبة json

# Assuming google_search is available as a tool in the environment
# If not, you'd need to import it or define a mock for local testing
try:
    import google_search # This import will work in environments where the tool is provided
except ImportError:
    print("google_search tool not found. Web search functionality will be limited.")
    # Define a mock for local development if google_search is not available
    class MockGoogleSearch:
        def search(self, queries):
            print(f"Mock Google Search for queries: {queries}")
            # Simulate a basic search result structure
            results = []
            for q in queries:
                results.append({
                    "query": q,
                    "results": [
                        {"snippet": f"Mock snippet 1 for '{q}'", "source_title": "Mock Source 1", "url": "http://mock1.com"},
                        {"snippet": f"Mock snippet 2 for '{q}'", "source_title": "Mock Source 2", "url": "http://mock2.com"}
                    ]
                })
            return results
    google_search = MockGoogleSearch()


from config import api_key_cycler, MODEL # استيراد مفتاح الـ API والنموذج من ملف الإعدادات

def generate_kb_from_book(book_id, book_name, book_content, from_user, send_to_gemini_func, log_interaction_func, bot_persona_instruction=""):
    """
    تستخدم هذه الدالة نموذج Gemini لتوليد قاعدة معرفة (KB) من نص كتاب.
    يتم استخلاص الأسئلة الشائعة وإجاباتها المختصرة من محتوى الكتاب.

    Args:
        book_id (str): معرف الكتاب.
        book_name (str): اسم الكتاب.
        book_content (str): محتوى الكتاب كنص.
        from_user (telebot.types.User): كائن المستخدم الذي طلب توليد الـ KB.
        send_to_gemini_func (function): دالة استدعاء لـ send_to_gemini (لتجنب الاستيراد الدائري).
        log_interaction_func (function): دالة استدعاء لـ log_interaction (لتسجيل التفاعلات).
        bot_persona_instruction (str, optional): تعليمات هوية البوت.
    Returns:
        list: قائمة من القواميس تحتوي على أزواج (سؤال, إجابة) كقاعدة معرفة، أو قائمة فارغة في حالة الفشل.
    """
    print(f"⚠️ جاري توليد قاعدة المعرفة للكتاب '{book_name}' بواسطة Gemini...")
    # نأخذ جزءًا من الكتاب (أول 30000 حرف) لتجنب تجاوز حدود الـ API لـ Gemini
    content_for_gemini = book_content[:30000] 

    kb_generation_prompt = f"""
أنت خبير في استخلاص المعلومات. بناءً على النص التالي من كتاب '{book_name}'، قم بتوليد قائمة من الأسئلة الشائعة وإجاباتها المختصرة.
صيغ الإجابات يجب أن تكون واضحة ومنظمة بتنسيق Markdown.
الهدف هو إنشاء قاعدة معرفة للرد على المستخدمين.

أخرج القائمة بصيغة JSON فقط، بهذا الشكل:
```json
[
    {{"standard_question": "سؤال شائع من النص", "answer": "إجابة هذا السؤال"}},
    {{"standard_question": "سؤال آخر من النص", "answer": "إجابة هذا السؤال الآخر"}}
]
```
تأكد من أن الإجابات تستند فقط إلى النص المرفق. لا تقم بتضمين أي نص إضافي، فقط الـ JSON.
يجب أن تحتوي القائمة على 5 إلى 20 سؤال وجواب.
--- بداية النص المرجعي ---
{content_for_gemini}
--- نهاية النص المرجعي ---
"""
    # تمرير bot_persona_instruction فارغة هنا لأنها ليست ضرورية لتوليد KB
    gemini_response = send_to_gemini_func(from_user, kb_generation_prompt, log_interaction_func=log_interaction_func, bot_persona_instruction=bot_persona_instruction)

    try:
        # البحث عن كتلة JSON داخل الرد إذا كانت ملفوفة بعلامات Markdown
        json_match = re.search(r'```json\n(.*?)\n```', gemini_response, re.DOTALL)
        json_str = json_match.group(1) if json_match else gemini_response
        
        generated_kb = []
        if json_str: # التأكد من أن السلسلة النصية ليست فارغة قبل محاولة التحليل
            generated_kb = json.loads(json_str)
        
        if isinstance(generated_kb, list): # التحقق من أن الرد هو قائمة JSON
            # تصفية أي إدخالات غير صالحة لضمان وجود مفتاحي "standard_question" و "answer"
            generated_kb = [entry for entry in generated_kb if "standard_question" in entry and "answer" in entry]
            print(f"✅ تم توليد قاعدة معرفة تحتوي على {len(generated_kb)} إدخال للكتاب '{book_name}'.")
            log_interaction_func(from_user, "💡 تم توليد KB جديدة", f"للكتاب: {book_name}\nعدد الإدخالات: {len(generated_kb)}")
            return generated_kb
        else:
            raise ValueError("البيانات المستلمة ليست قائمة JSON صالحة.")
            
    except (json.JSONDecodeError, ValueError, AttributeError) as e:
        # معالجة الأخطاء في تحليل JSON أو تنسيق البيانات
        print(f"❌ فشل تحليل JSON من رد Gemini لـ KB الكتاب '{book_name}'. الخطأ: {e}. الرد: {gemini_response[:500]}...")
        log_interaction_func(from_user, "❌ فشل توليد KB", f"للكتاب: {book_name}\nالرد غير صالح: `{gemini_response[:1000]}`")
        return []

def send_to_gemini(from_user, prompt, chat_history=None, context="", log_interaction_func=None, bot_persona_instruction=""):
    """
    إرسال الطلب إلى Gemini API مع معالجة الأخطاء ومحاولات إعادة الإرسال.
    يتم حقن تعليمات هوية البوت في بداية المحادثة.

    Args:
        from_user (telebot.types.User): كائن المستخدم الذي أرسل الطلب.
        prompt (str): النص الأساسي للطلب إلى Gemini.
        chat_history (list, optional): سجل المحادثة السابق مع Gemini.
        context (str, optional): نص إضافي (مثل محتوى الكتاب أو الحقائق الشخصية) لتوجيه إجابة Gemini.
        log_interaction_func (function, optional): دالة لتسجيل التفاعلات.
        bot_persona_instruction (str, optional): تعليمات خاصة بهوية البوت ليتم حقنها في بداية المحادثة.
    Returns:
        str: رد Gemini، أو رسالة خطأ.
    """
    headers = {'Content-Type': 'application/json'}
    final_prompt = prompt
    if context:
        # دمج السياق مع السؤال النهائي الموجه لـ Gemini
        final_prompt = (
            f"أجب على السؤال التالي بناءً على النص المرفق فقط. إذا كانت الإجابة غير موجودة، قل 'الإجابة غير متوفرة في المصدر'.\n\n"
            f"--- بداية النص المرجعي ---\n{context}\n--- نهاية النص المرجعي ---\n\n"
            f"السؤال: {prompt}"
        )

    contents = []
    # حقن تعليمات هوية البوت في بداية المحادثة
    if bot_persona_instruction:
        contents.append({"role": "user", "parts": [{"text": bot_persona_instruction}]})
        contents.append({"role": "model", "parts": [{"text": "تمام، فهمت هويتي ومهمتي."}]}) # رد افتراضي للبوت لتأكيد فهمه للهوية

    # إضافة سجل المحادثة السابق
    if chat_history:
        contents.extend(chat_history)
    
    # إضافة السؤال الحالي للمستخدم
    contents.append({"role": "user", "parts": [{"text": final_prompt}]}) 

    data = {"contents": contents, "generationConfig": {"temperature": 0.7, "maxOutputTokens": 8192}}
    
    max_retries = 3 
    for attempt in range(max_retries):
        try:
            current_api_key = next(api_key_cycler) 
            url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={current_api_key}'
            
            response = requests.post(url, headers=headers, json=data, timeout=120) 
            
            if response.status_code == 429: 
                wait_time = (2 ** attempt) + 1 
                print(f"واجهنا خطأ 429 (Too Many Requests). سننتظر {wait_time} ثانية...")
                if log_interaction_func: 
                    log_interaction_func(from_user, "⚠️ ضغط على API", f"محاولة {attempt + 1} فشلت. سيتم الانتظار {wait_time} ثانية.")
                time.sleep(wait_time)
                continue

            response.raise_for_status() 
            
            result = response.json()
            
            if 'candidates' in result and result['candidates'][0].get('content', {}).get('parts'):
                return result['candidates'][0]['content']['parts'][0]['text']
            
            if log_interaction_func:
                log_interaction_func(from_user, "⚠️ تحذير من Gemini", f"الرد من API لم يكن بالتنسيق المتوقع أو تم حظره.\n{result}")
            return "لم أتمكن من توليد رد. قد يكون المحتوى غير مناسب أو حدث خطأ ما. يرجى المحاولة مرة أخرى."

        except requests.exceptions.RequestException as e:
            print(f"خطأ في اتصال Gemini API: {e}")
            if log_interaction_func:
                log_interaction_func(from_user, "❌ خطأ في اتصال Gemini", f"تفاصيل الخطأ:\n{e}")
            if attempt < max_retries - 1: 
                time.sleep((2 ** attempt) + 1)
            else: 
                return "حدثت مشكلة في الاتصال بالخادم بعد عدة محاولات. يرجى المحاولة لاحقًا."
        except Exception as e:
            print(f"خطأ غير متوقع في Gemini: {e}")
            if log_interaction_func:
                log_interaction_func(from_user, "❌ خطأ غير متوقع في Gemini", f"تفاصيل الخطأ:\n{e}")
            return "حدث خطأ غير متوقع. يرجى المحاولة مرة أخرى."
            
    return "الخادم يواجه ضغطًا عاليًا. يرجى المحاولة مرة أخرى بعد دقيقة."


def extract_personal_facts(user_query, chat_history, log_interaction_func, from_user, bot_persona_instruction=""):
    """
    تطلب هذه الدالة من نموذج Gemini استخلاص الحقائق الشخصية من استعلام المستخدم.
    """
    prompt = f"""
حلل رسالة المستخدم التالية واستخلص أي حقائق شخصية مذكورة. 
ركز على الحقائق مثل: الاسم، المهنة، العمر، الأشياء المفضلة، الموقع.
إذا تم تحديد حقيقة، أخرجها ككائن JSON. إذا لم يتم العثور على حقائق شخصية، أخرج كائن JSON فارغًا {{}}.

تنسيق JSON المتوقع:
{{
    "name": "اسم المستخدم",
    "profession": "مهنة المستخدم",
    "age": "عمر المستخدم",
    "favorite_thing": "الشيء المفضل للمستخدم",
    "location": "موقع المستخدم"
}}

مثال:
المستخدم: "اسمي أحمد وأنا أعمل مهندس برمجيات."
الناتج: {{"name": "أحمد", "profession": "مهندس برمجيات"}}

المستخدم: "عمري 30 سنة."
الناتج: {{"age": "30"}}

المستخدم: "مرحباً!"
الناتج: {{}}

رسالة المستخدم: "{user_query}"
"""
    contents = []
    if bot_persona_instruction:
        contents.append({"role": "user", "parts": [{"text": bot_persona_instruction}]})
        contents.append({"role": "model", "parts": [{"text": "تمام، فهمت هويتي ومهمتي."}]})
    if chat_history:
        contents.extend(chat_history)
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    data = {"contents": contents, 
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 500}}
    
    headers = {'Content-Type': 'application/json'}
    current_api_key = next(api_key_cycler)
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={current_api_key}'

    try:
        response = requests.post(url, headers=headers, json=data, timeout=60)
        response.raise_for_status() 
        result = response.json()
        
        if 'candidates' in result and result['candidates'][0].get('content', {}).get('parts'):
            gemini_raw_text = result['candidates'][0]['content']['parts'][0]['text'].strip()
            json_match = re.search(r'```json\n(.*?)\n```', gemini_raw_text, re.DOTALL)
            json_str = json_match.group(1) if json_match else gemini_raw_text

            try:
                extracted_facts = json.loads(json_str) 
                if isinstance(extracted_facts, dict): 
                    print(f"Gemini استخلص الحقائق: {extracted_facts}")
                    return extracted_facts
                else:
                    print(f"Gemini أعاد قيمة غير قاموسية لاستخلاص الحقائق: {extracted_facts}")
                    if log_interaction_func:
                        log_interaction_func(from_user, "⚠️ خطأ في استخلاص الحقائق من Gemini", f"ناتج غير قاموسي: `{gemini_raw_text}`")
                    return {}
            except json.JSONDecodeError: 
                print(f"Gemini أعاد JSON غير صالح لاستخلاص الحقائق: {json_str}")
                if log_interaction_func:
                    log_interaction_func(from_user, "⚠️ خطأ في استخلاص الحقائق من Gemini", f"JSON غير صالح: `{gemini_raw_text}`")
                return {}
        return {} 
    except requests.exceptions.RequestException as e:
        print(f"خطأ أثناء استخلاص الحقائق من Gemini: {e}")
        if log_interaction_func:
            log_interaction_func(from_user, "❌ خطأ API في استخلاص الحقائق من Gemini", f"الخطأ: {e}")
        return {}
    except Exception as e:
        print(f"خطأ غير متوقع أثناء استخلاص الحقائق من Gemini: {e}")
        if log_interaction_func:
            log_interaction_func(from_user, "❌ خطأ غير متوقع في استخلاص الحقائق", f"الخطأ: {e}")
        return {}


def answer_personal_query_with_context(user_query, personal_facts, chat_history, log_interaction_func, from_user, bot_persona_instruction=""):
    """
    تطلب هذه الدالة من نموذج Gemini الإجابة على استعلام المستخدم باستخدام الحقائق الشخصية المخزنة كسياق.
    """
    personal_context_str = json.dumps(personal_facts, ensure_ascii=False) 

    prompt = f"""
أنت مساعد مفيد. أجب على سؤال المستخدم بناءً على المعلومات الشخصية المقدمة.
إذا كانت المعلومات الشخصية غير ذات صلة أو غير كافية للإجابة على السؤال، فاذكر أنك لا تملك معلومات كافية.

المعلومات الشخصية للمستخدم:
```json
{personal_context_str}
```

سؤال المستخدم: "{user_query}"
"""
    contents = []
    if bot_persona_instruction:
        contents.append({"role": "user", "parts": [{"text": bot_persona_instruction}]})
        contents.append({"role": "model", "parts": [{"text": "تمام، فهمت هويتي ومهمتي."}]})
    if chat_history:
        contents.extend(chat_history)
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    data = {"contents": contents, 
            "generationConfig": {"temperature": 0.5, "maxOutputTokens": 1000}}
    
    headers = {'Content-Type': 'application/json'}
    current_api_key = next(api_key_cycler)
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={current_api_key}'

    try:
        response = requests.post(url, headers=headers, json=data, timeout=60)
        response.raise_for_status()
        result = response.json()
        
        if 'candidates' in result and result['candidates'][0].get('content', {}).get('parts'):
            return result['candidates'][0]['content']['parts'][0]['text']
        return "لم أتمكن من الإجابة بناءً على معلوماتك الشخصية."
    except requests.exceptions.RequestException as e:
        print(f"خطأ أثناء الإجابة على الاستعلام الشخصي بواسطة Gemini: {e}")
        if log_interaction_func:
            log_interaction_func(from_user, "❌ خطأ API في الاستعلام الشخصي من Gemini", f"الخطأ: {e}")
        return "أواجه مشكلة في الوصول إلى معلوماتك الشخصية حاليًا. يرجى المحاولة مرة أخرى."
    except Exception as e:
        print(f"خطأ غير متوقع أثناء الإجابة على الاستعلام الشخصي بواسطة Gemini: {e}")
        if log_interaction_func:
            log_interaction_func(from_user, "❌ خطأ غير متوقع في الاستعلام الشخصي", f"الخطأ: {e}")
        return "حدث خطأ غير متوقع أثناء محاولة الإجابة على سؤالك الشخصي."


def search_web_with_gemini_synthesis(user_query, personal_facts, chat_history, log_interaction_func, from_user, bot_persona_instruction=""):
    """
    تستخدم هذه الدالة نموذج Gemini لتوليد استعلامات بحث، ثم تقوم بالبحث على الويب باستخدام أداة google_search،
    وبعد ذلك تقوم بتركيب إجابة شاملة من نتائج البحث.
    """
    print(f"🌐 جاري بدء البحث على الويب لـ: {user_query}")
    
    # الخطوة 1: اطلب من Gemini توليد استعلامات بحث
    query_generation_prompt = f"""
بناءً على استعلام المستخدم التالي وسجل المحادثة، قم بتوليد ما يصل إلى 3 استعلامات بحث موجزة وفعالة يمكن استخدامها للعثور على معلومات ذات صلة على الويب.
أخرج هذه الاستعلامات كمصفوفة JSON من السلاسل النصية. لا تضمن أي نص آخر.

مثال:
استعلام المستخدم: "ما هي عاصمة فرنسا؟"
الناتج: ["عاصمة فرنسا", "حقائق عن باريس"]

استعلام المستخدم: "أخبرني عن فيزياء الكم."
الناتج: ["شرح فيزياء الكم", "مقدمة في فيزياء الكم", "أساسيات ميكانيكا الكم"]

استعلام المستخدم: "{user_query}"
سجل المحادثة: {json.dumps(chat_history[-2:], ensure_ascii=False)}
"""
    contents_query_gen = []
    if bot_persona_instruction:
        contents_query_gen.append({"role": "user", "parts": [{"text": bot_persona_instruction}]})
        contents_query_gen.append({"role": "model", "parts": [{"text": "تمام، فهمت هويتي ومهمتي."}]})
    if chat_history:
        contents_query_gen.extend(chat_history)
    contents_query_gen.append({"role": "user", "parts": [{"text": query_generation_prompt}]})

    query_data = {"contents": contents_query_gen, 
                  "generationConfig": {"temperature": 0.2, "maxOutputTokens": 200}}
    
    headers = {'Content-Type': 'application/json'}
    current_api_key = next(api_key_cycler)
    url = f'https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={current_api_key}'

    search_queries = []
    try:
        response = requests.post(url, headers=headers, json=query_data, timeout=30)
        response.raise_for_status()
        result = response.json()
        if 'candidates' in result and result['candidates'][0].get('content', {}).get('parts'):
            raw_queries_text = result['candidates'][0]['content']['parts'][0]['text'].strip()
            json_match = re.search(r'\[.*?\]', raw_queries_text, re.DOTALL) 
            if json_match:
                search_queries = json.loads(json_match.group(0))
            else:
                search_queries = [q.strip().strip('"') for q in raw_queries_text.strip('[]').split(',') if q.strip()]
            print(f"تم توليد استعلامات البحث: {search_queries}")
            if log_interaction_func:
                log_interaction_func(from_user, "🔍 توليد استعلامات Gemini", f"المستخدم: `{user_query}`\nتم التوليد: `{search_queries}`")
        else:
            print("فشل Gemini في توليد استعلامات البحث.")
            if log_interaction_func:
                log_interaction_func(from_user, "❌ فشل توليد استعلامات Gemini", f"المستخدم: `{user_query}`\nلم يتم توليد استعلامات.")
            return None 
    except (requests.exceptions.RequestException, json.JSONDecodeError, Exception) as e:
        print(f"خطأ في توليد استعلامات البحث بواسطة Gemini: {e}")
        if log_interaction_func:
            log_interaction_func(from_user, "❌ خطأ في توليد استعلامات Gemini", f"المستخدم: `{user_query}`\nالخطأ: {e}")
        return "حدث خطأ أثناء توليد استعلامات البحث." # رسالة خطأ باللغة العربية

    if not search_queries:
        return None

    # الخطوة 2: أداء البحث على الويب باستخدام الاستعلامات المولدة
    search_results_raw = ""
    try:
        search_results_objects = google_search.search(queries=search_queries)
        
        for res_obj in search_results_objects:
            # تم تصحيح الوصول إلى المفاتيح هنا
            if res_obj and res_obj.get('results'): 
                for item in res_obj['results']: # تم تصحيح الوصول هنا
                    if item.get('snippet'): # تم تصحيح الوصول هنا
                        search_results_raw += f"المصدر: {item.get('source_title', 'N/A')}\nالرابط: {item.get('url', 'N/A')}\nالمقتطف: {item.get('snippet')}\n\n" # تم تصحيح الوصول هنا
        
        if not search_results_raw.strip():
            print("بحث الويب لم يعد بأي مقتطفات مفيدة.")
            if log_interaction_func:
                log_interaction_func(from_user, "⚠️ بحث الويب فارغ", f"المستخدم: `{user_query}`\nلا توجد مقتطفات.")
            return None

        print(f"تم الحصول على نتائج بحث الويب (أول 200 حرف): {search_results_raw[:200]}...")
        if log_interaction_func:
            log_interaction_func(from_user, "🔍 نتائج بحث الويب", f"المستخدم: `{user_query}`\nالنتائج: `{search_results_raw[:1000]}`")

    except Exception as e:
        print(f"خطأ في أداء بحث الويب: {e}")
        if log_interaction_func:
            log_interaction_func(from_user, "❌ خطأ أداة بحث الويب", f"المستخدم: `{user_query}`\nالخطأ: {e}")
        return "حدث خطأ أثناء أداء بحث الويب." # رسالة خطأ باللغة العربية

    # الخطوة 3: اطلب من Gemini تركيب إجابة من نتائج البحث
    personal_context_str = json.dumps(personal_facts, ensure_ascii=False) if personal_facts else "{}"

    synthesis_prompt = f"""
بناءً على نتائج بحث الويب التالية واستعلام المستخدم الأصلي، قم بتركيب إجابة شاملة وموجزة.
ادمج المعلومات الشخصية للمستخدم إذا كانت ذات صلة.
إذا كانت نتائج البحث لا تحتوي على معلومات كافية، فاذكر أنك لم تتمكن من العثور على إجابة محددة.

المعلومات الشخصية للمستخدم:
```json
{personal_context_str}
```

استعلام المستخدم الأصلي: "{user_query}"

نتائج بحث الويب:
---
{search_results_raw}
---

الإجابة المركبة:
"""
    contents_synthesis = []
    if bot_persona_instruction:
        contents_synthesis.append({"role": "user", "parts": [{"text": bot_persona_instruction}]})
        contents_synthesis.append({"role": "model", "parts": [{"text": "تمام، فهمت هويتي ومهمتي."}]})
    if chat_history:
        contents_synthesis.extend(chat_history)
    contents_synthesis.append({"role": "user", "parts": [{"text": synthesis_prompt}]})

    synthesis_data = {"contents": contents_synthesis, 
                      "generationConfig": {"temperature": 0.5, "maxOutputTokens": 2000}}
    
    try:
        response = requests.post(url, headers=headers, json=synthesis_data, timeout=90)
        response.raise_for_status()
        result = response.json()
        
        if 'candidates' in result and result['candidates'][0].get('content', {}).get('parts'):
            synthesized_answer = result['candidates'][0]['content']['parts'][0]['text']
            print(f"الإجابة المركبة: {synthesized_answer[:200]}...")
            return synthesized_answer
        else:
            print("فشل Gemini في تركيب إجابة من نتائج البحث.")
            if log_interaction_func:
                log_interaction_func(from_user, "❌ فشل تركيب Gemini", f"المستخدم: `{user_query}`\nلا يوجد تركيب.")
            return None
    except (requests.exceptions.RequestException, Exception) as e:
        print(f"خطأ في تركيب الإجابة بواسطة Gemini: {e}")
        if log_interaction_func:
            log_interaction_func(from_user, "❌ خطأ تركيب Gemini", f"المستخدم: `{user_query}`\nالخطأ: {e}")
        return "حدث خطأ أثناء تركيب الإجابة من نتائج البحث."


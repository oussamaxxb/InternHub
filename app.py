from flask import Flask, render_template, request, redirect, url_for, flash, session
from datetime import date, datetime, timedelta
from database import get_db_connection
import os
from functools import wraps
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)
app.secret_key = 'some_random_secret_key'


# ════════════════════════════════════════════════
#  مُزخرِفات الحماية (Decorators)
#  -------------------------------------------------
#  المُزخرِف = دالة تُغلّف دالة أخرى وتضيف لها سلوكاً.
#  هنا نستخدمه لفحص تسجيل الدخول والصلاحيات قبل
#  تنفيذ أي route، بدل تكرار الفحص في كل دالة.
# ════════════════════════════════════════════════

def login_required(f):
    """يمنع الوصول لأي route إذا لم يكن المستخدم مسجّل الدخول."""
    @wraps(f)                       # wraps يحافظ على اسم الدالة الأصلية (مهم لـ Flask)
    def wrapper(*args, **kwargs):
        if 'user_id' not in session:           # لا توجد جلسة ⇒ غير مسجّل
            flash('الرجاء تسجيل الدخول أولاً', 'error')
            return redirect(url_for('home'))
        return f(*args, **kwargs)              # مسجّل ⇒ نفّذ الدالة الأصلية عادياً
    return wrapper


def role_required(*allowed_roles):
    """
    يسمح بالوصول فقط للأدوار المحددة.
    مثال:  @role_required('company')        ← الشركة فقط
           @role_required('company','admin') ← الشركة أو الأدمن
    """
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            if 'user_id' not in session:                  # غير مسجّل أصلاً
                flash('الرجاء تسجيل الدخول أولاً', 'error')
                return redirect(url_for('home'))
            if session.get('user_role') not in allowed_roles:   # دور غير مسموح
                flash('ليس لديك صلاحية للوصول إلى هذه الصفحة', 'error')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return wrapper
    return decorator

# ── helper: جلب بيانات المستخدم الحالي ──────────
def get_current_user():
    if 'user_id' not in session:
        return None
    conn = get_db_connection()
    cursor = conn.cursor(dictionary=True)
    cursor.execute("SELECT * FROM users WHERE id = %s", (session['user_id'],))
    user = cursor.fetchone()
    cursor.close()
    conn.close()
    return user

# ── helper: تسجيل نشاط جديد ──────────
def log_activity(user_id, activity_type, description, entity=None):
    """تسجيل أي عملية يقوم بها المستخدم في user_activities"""
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO user_activities (user_id, activity_type, description, related_entity) VALUES (%s, %s, %s, %s)",
            (user_id, activity_type, description, entity)
        )
        conn.commit()
        cursor.close()
        conn.close()


# ── helper: عدّاد الرسائل غير المقروءة (للسايدبار) ──────────
def get_unread_messages_count(user_id):
    conn = get_db_connection()
    if not conn:
        return 0
    cursor = conn.cursor()
    cursor.execute("""
        SELECT COUNT(*) FROM messages m
        JOIN conversations c ON m.conversation_id = c.id
        WHERE c.user_id = %s AND m.sender_type = 'recruiter' AND m.is_read = 0
    """, (user_id,))
    count = cursor.fetchone()[0]
    cursor.close()
    conn.close()
    return count


# ── helper: عدّاد الإشعارات غير المقروءة ──────────
def get_unread_notifications_count(user_id):
    conn = get_db_connection()
    if not conn:
        return 0
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM notifications WHERE user_id = %s AND is_read = 0",
        (user_id,)
    )
    count = cursor.fetchone()[0]
    cursor.close()
    conn.close()
    return count



# ── يمرّر عدّادات السايدبار لكل الصفحات تلقائياً ──
@app.context_processor
def inject_sidebar_counts():
    if 'user_id' in session:
        user_id = session['user_id']
        return {
            'sidebar_unread_messages': get_unread_messages_count(user_id),
            'sidebar_unread_notifications': get_unread_notifications_count(user_id),
        }
    return {'sidebar_unread_messages': 0, 'sidebar_unread_notifications': 0}

# ════════════════════════════════════════════════
#  1. الصفحة الرئيسية
# ════════════════════════════════════════════════
@app.route('/')
def home():
    return render_template('login.html')


# ════════════════════════════════════════════════
#  2. تسجيل حساب جديد
# ════════════════════════════════════════════════
@app.route('/signup', methods=['POST'])
def signup():
    fname = request.form.get('firstName')
    lname = request.form.get('lastName')
    email = request.form.get('email')
    pwd   = request.form.get('signupPassword')
    role  = request.form.get('user_role')

    # تحقق بسيط من اكتمال الحقول
    if not all([fname, lname, email, pwd, role]):
        flash('الرجاء ملء جميع الحقول', 'error')
        return redirect(url_for('home'))

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            # التحقق من عدم وجود الإيميل مسبقاً
            cursor.execute("SELECT id FROM users WHERE email = %s", (email,))
            if cursor.fetchone():
                flash('هذا البريد الإلكتروني مسجّل بالفعل', 'error')
                return redirect(url_for('home'))

            hashed_pwd = generate_password_hash(pwd)
            query = "INSERT INTO users (first_name, last_name, email, password, role) VALUES (%s, %s, %s, %s, %s)"
            cursor.execute(query, (fname, lname, email, hashed_pwd, role))
            conn.commit()
            flash('تم التسجيل بنجاح! يمكنك الآن تسجيل الدخول.', 'success')
            return redirect(url_for('home'))
        except Exception as e:
            print(f"Signup error: {e}")
            flash('حدث خطأ أثناء التسجيل، حاول مرة أخرى', 'error')
            return redirect(url_for('home'))
        finally:
            cursor.close()
            conn.close()
    flash('فشل الاتصال بقاعدة البيانات', 'error')
    return redirect(url_for('home'))


# ════════════════════════════════════════════════
#  3. تسجيل الدخول
# ════════════════════════════════════════════════
@app.route('/login', methods=['POST'])
def login():
    email = request.form.get('loginEmail')
    pwd   = request.form.get('loginPassword')

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT * FROM users WHERE email = %s", (email,))
        user = cursor.fetchone()
        cursor.close()
        conn.close()

        if user and check_password_hash(user['password'], pwd):
            # حساب معطّل من طرف الأدمن؟
            if not user.get('is_active', 1):
                flash('تم تعطيل هذا الحساب. تواصل مع الإدارة.', 'error')
                return redirect(url_for('home'))

            session['user_id']   = user['id']
            session['user_name'] = user['first_name']
            session['user_role'] = user['role']

            # ── توجيه كل دور إلى صفحته الرئيسية ──
            if user['role'] == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user['role'] == 'company':
                return redirect(url_for('company_dashboard'))
            else:                                  # student
                return redirect(url_for('dashboard'))
        else:
            flash('البريد الإلكتروني أو كلمة المرور غير صحيحة', 'error')
            return redirect(url_for('home'))

    flash('فشل الاتصال بقاعدة البيانات', 'error')
    return redirect(url_for('home'))


# ════════════════════════════════════════════════
#  4. الملف الشخصي
# ════════════════════════════════════════════════
@app.route('/profile')
@login_required
def profile():
    user_id = session['user_id']
    user_data = get_current_user() 
    
    conn = get_db_connection()
    user_applications = []
    user_docs = [] # تعريف المتغير لضمان عدم حدوث خطأ إذا لم يفتح الاتصال
    user_skills = []        # تفادي NameError لو فشل الاتصال
    user_experiences = []   # تفادي NameError لو فشل الاتصال
    completion = {'percent': 0, 'tasks': []}   # نسبة إكمال الملف
    
    if conn:
        cursor = conn.cursor(dictionary=True)
        
        # 1. جلب طلبات التوظيف
        query_apps = """
            SELECT a.status, a.applied_at, o.title, o.company_name
            FROM applications a
            JOIN offers o ON a.offer_id = o.id
            WHERE a.user_id = %s
            ORDER BY a.applied_at DESC
        """
        cursor.execute(query_apps, (user_id,))
        user_applications = cursor.fetchall() # جلب النتائج فوراً قبل تنفيذ أي أمر آخر
        
        # 2. جلب المستندات
        query_docs = "SELECT * FROM user_documents WHERE user_id = %s"
        cursor.execute(query_docs, (user_id,))
        user_docs = cursor.fetchall() # جلب نتائج المستندات
        
        # 3. جلب بيانات المستخدم كاملةً (كل الأعمدة — مهم لـ role في السايدبار)
        cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user_data = cursor.fetchone()

        cursor.execute("SELECT * FROM user_skills WHERE user_id = %s", (user_id,))
        user_skills = cursor.fetchall()

        cursor.execute("SELECT * FROM user_experience WHERE user_id = %s", (user_id,))
        user_experiences = cursor.fetchall()

        cursor.close()
        conn.close()

        # ── حساب نسبة إكمال الملف الشخصي ديناميكياً ──
        # كل مهمة لها عنوان، نقاط، وشرط إنجاز محسوب من البيانات الفعلية.
        tasks = [
            {'text': 'Basic information', 'pts': 20,
             'done': bool(user_data and user_data.get('first_name') and user_data.get('email'))},
            {'text': 'Upload your CV', 'pts': 20,
             'done': len(user_docs) > 0},
            {'text': 'Add skills', 'pts': 15,
             'done': len(user_skills) > 0},
            {'text': 'Add work experience', 'pts': 20,
             'done': len(user_experiences) > 0},
            {'text': 'Write your bio', 'pts': 25,
             'done': bool(user_data and user_data.get('bio'))},
        ]
        # المجموع = نقاط المهام المنجزة (إجمالي النقاط الممكنة = 100)
        percent = sum(t['pts'] for t in tasks if t['done'])
        completion = {'percent': percent, 'tasks': tasks}

        # ── إحصائيات رأس الملف الشخصي ──
        total_apps = len(user_applications)
        # عدد التدريبات المقبولة
        accepted = sum(1 for a in user_applications if a.get('status') == 'accepted')
        profile_stats = {
            'applications': total_apps,
            'accepted'    : accepted,
            'skills'      : len(user_skills),
        }

    return render_template('profile.html',
                           user         = user_data,
                           applications = user_applications,
                           documents    = user_docs,
                           skills        = user_skills,
                           experiences  = user_experiences,
                           completion   = completion,
                           profile_stats = profile_stats if conn else
                                          {'applications':0,'accepted':0,'skills':0})

@app.route('/update-bio', methods=['POST'])
def update_bio():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    
    new_bio = request.form.get('bio')
    user_id = session['user_id']
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        # تحديث عمود bio في جدول users
        cursor.execute("UPDATE users SET bio = %s WHERE id = %s", (new_bio, user_id))
        conn.commit()
        cursor.close()
        conn.close()
        
    return redirect(url_for('profile'))



@app.route('/add-skill', methods=['POST'])
def add_skill():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    
    skill_name = request.form.get('skill_name')
    user_id = session['user_id']
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO user_skills (user_id, skill_name) VALUES (%s, %s)", (user_id, skill_name))
        conn.commit()
        cursor.close()
        conn.close()
    return redirect(url_for('profile'))

@app.route('/delete-skill/<int:skill_id>', methods=['POST'])
def delete_skill(skill_id):
    if 'user_id' not in session:
        return redirect(url_for('home'))
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM user_skills WHERE id = %s AND user_id = %s", (skill_id, session['user_id']))
        conn.commit()
        cursor.close()
        conn.close()
    return redirect(url_for('profile'))



@app.route('/add-experience', methods=['POST'])
def add_experience():
    if 'user_id' not in session: return redirect(url_for('home'))
    
    company = request.form.get('company')
    role = request.form.get('role')
    start = request.form.get('start_date')
    end = request.form.get('end_date')
    desc = request.form.get('description')
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute("INSERT INTO user_experience (user_id, company, role, start_date, end_date, description) VALUES (%s, %s, %s, %s, %s, %s)",
                       (session['user_id'], company, role, start, end, desc))
        conn.commit()
        cursor.close()
        conn.close()
    return redirect(url_for('profile'))

@app.route('/delete-experience/<int:exp_id>', methods=['POST'])
def delete_experience(exp_id):
    if 'user_id' not in session: return redirect(url_for('home'))
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM user_experience WHERE id = %s AND user_id = %s", (exp_id, session['user_id']))
        conn.commit()
        cursor.close()
        conn.close()
    return redirect(url_for('profile'))


UPLOAD_FOLDER = 'static/uploads'
app.config['UPLOAD_FOLDER'] = UPLOAD_FOLDER
ALLOWED_EXTENSIONS = {'pdf', 'doc', 'docx'}

def allowed_file(filename):
    """يتأكد أن امتداد الملف ضمن المسموح."""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

def save_uploaded_file(file):
    """
    يحفظ ملفاً مرفوعاً باسم فريد ويعيد (اسم العرض، الاسم المخزَّن، الحجم، النوع).
    يُرجع None لو الملف غير صالح.
    """
    if not file or file.filename == '' or not allowed_file(file.filename):
        return None
    original = secure_filename(file.filename)
    ext = original.rsplit('.', 1)[1].lower()
    # اسم فريد: timestamp + الاسم الأصلي (يمنع تصادم ملفين بنفس الاسم)
    unique = f"{int(datetime.now().timestamp())}_{original}"
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    path = os.path.join(app.config['UPLOAD_FOLDER'], unique)
    file.save(path)
    size_kb = os.path.getsize(path) // 1024
    size_str = f"{size_kb} KB" if size_kb < 1024 else f"{size_kb // 1024} MB"
    return {'display': original, 'stored': unique, 'size': size_str, 'type': ext.upper()}


@app.route('/upload-document', methods=['POST'])
@login_required
def upload_document():
    if 'file' not in request.files:
        flash('لم يتم اختيار ملف', 'error')
        return redirect(url_for('profile'))

    info = save_uploaded_file(request.files['file'])
    if not info:
        flash('ملف غير صالح. المسموح: PDF, DOC, DOCX', 'error')
        return redirect(url_for('profile'))

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute(
            "INSERT INTO user_documents (user_id, file_name, file_path, file_size, file_type) "
            "VALUES (%s, %s, %s, %s, %s)",
            (session['user_id'], info['display'], info['stored'], info['size'], info['type'])
        )
        conn.commit()
        cursor.close()
        conn.close()
        flash('تم رفع الملف بنجاح', 'success')

    return redirect(url_for('profile'))



@app.route('/delete-document/<int:doc_id>', methods=['POST'])
def delete_document(doc_id):
    if 'user_id' not in session:
        return redirect(url_for('home'))
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor(dictionary=True)
        # 1. جلب اسم الملف لحذفه من المجلد أولاً (اختياري لكنه أفضل للنظافة)
        cursor.execute("SELECT file_path FROM user_documents WHERE id = %s AND user_id = %s", (doc_id, session['user_id']))
        doc = cursor.fetchone()
        
        if doc:
            # حذف السجل من قاعدة البيانات
            cursor.execute("DELETE FROM user_documents WHERE id = %s", (doc_id,))
            conn.commit()
            
            # حذف الملف الحقيقي من مجلد uploads لكي لا تمتلئ الذاكرة
            file_path = os.path.join(app.config['UPLOAD_FOLDER'], doc['file_path'])
            if os.path.exists(file_path):
                os.remove(file_path)
                
        cursor.close()
        conn.close()
        
    return redirect(url_for('profile'))

# ════════════════════════════════════════════════
#  5. تعديل الملف الشخصي
# ════════════════════════════════════════════════
@app.route('/profile/edit', methods=['POST'])
def edit_profile():
    if 'user_id' not in session:
        return redirect(url_for('home'))

    phone      = request.form.get('phone')
    university = request.form.get('university')
    location   = request.form.get('location')
    bio        = request.form.get('bio')
    speciality = request.form.get('speciality')
    grad_year  = request.form.get('grad_year')
    skills     = request.form.get('skills')

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        query = """
            UPDATE users SET
                phone      = %s,
                university = %s,
                location   = %s,
                bio        = %s,
                speciality = %s,
                grad_year  = %s,
                skills     = %s
            WHERE id = %s
        """
        cursor.execute(query, (phone, university, location, bio,
                               speciality, grad_year, skills,
                               session['user_id']))
        conn.commit()
        cursor.close()
        conn.close()

    return redirect(url_for('profile'))


# ════════════════════════════════════════════════
#  Dashboard — لوحة التحكم
# ════════════════════════════════════════════════
@app.route('/dashboard')
@login_required
def dashboard():
    
    user_id = session['user_id']
    user_data = get_current_user()
    
    # متغيرات افتراضية
    stats = {'applications': 0, 'saved': 0, 'interviews': 0, 'matches': 0}
    recommended = []
    activities = []
    upcoming = []
    profile_strength = 0
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor(dictionary=True)
        
        # 1) إحصائيات
        cursor.execute("SELECT COUNT(*) AS cnt FROM applications WHERE user_id = %s", (user_id,))
        stats['applications'] = cursor.fetchone()['cnt']
        
        cursor.execute("SELECT COUNT(*) AS cnt FROM saved_offers WHERE user_id = %s", (user_id,))
        stats['saved'] = cursor.fetchone()['cnt']
        
        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM applications WHERE user_id = %s AND status = 'interview'",
            (user_id,)
        )
        stats['interviews'] = cursor.fetchone()['cnt']
        
        # New matches = العروض النشطة في نفس تخصص المستخدم
        cursor.execute(
            "SELECT COUNT(*) AS cnt FROM offers WHERE deadline >= CURDATE()"
        )
        stats['matches'] = cursor.fetchone()['cnt']
        
        # 2) العروض المقترحة (آخر 3 عروض)
        cursor.execute("""
            SELECT id, title, company_name, location, duration, stipend
            FROM offers WHERE deadline >= CURDATE()
            ORDER BY is_featured DESC, created_at DESC
            LIMIT 3
        """)
        recommended = cursor.fetchall()
        for o in recommended:
            words = o['company_name'].split()
            o['initials'] = (words[0][0] + words[1][0]).upper() if len(words) > 1 else o['company_name'][:2].upper()
        
        # 3) آخر النشاطات (5 آخر نشاطات)
        cursor.execute("""
            SELECT * FROM user_activities WHERE user_id = %s
            ORDER BY created_at DESC LIMIT 5
        """, (user_id,))
        activities = cursor.fetchall()
        
        # 4) المواعيد القادمة (مقابلات + deadlines)
        cursor.execute("""
            SELECT 'interview' AS type, a.interview_date AS event_date,
                   o.company_name AS title, 'Interview' AS subtitle
            FROM applications a
            JOIN offers o ON a.offer_id = o.id
            WHERE a.user_id = %s AND a.status = 'interview' AND a.interview_date >= CURDATE()
            UNION ALL
            SELECT 'deadline' AS type, o.deadline AS event_date,
                   o.title AS title, o.company_name AS subtitle
            FROM applications a
            JOIN offers o ON a.offer_id = o.id
            WHERE a.user_id = %s AND o.deadline >= CURDATE()
            ORDER BY event_date ASC LIMIT 5
        """, (user_id, user_id))
        upcoming_raw = cursor.fetchall()
        
        # تنسيق التاريخ
        for u in upcoming_raw:
            if u['event_date']:
                u['day'] = u['event_date'].day
                u['month'] = u['event_date'].strftime('%b')
                upcoming.append(u)
        
        # 5) قوة الملف الشخصي (Profile Strength)
        cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        u = cursor.fetchone()
        score = 0
        if u.get('first_name') and u.get('last_name') and u.get('email'): score += 25
        if u.get('bio'): score += 20
        if u.get('phone') and u.get('university'): score += 15
        
        cursor.execute("SELECT COUNT(*) AS cnt FROM user_skills WHERE user_id = %s", (user_id,))
        if cursor.fetchone()['cnt'] > 0: score += 15
        
        cursor.execute("SELECT COUNT(*) AS cnt FROM user_experience WHERE user_id = %s", (user_id,))
        if cursor.fetchone()['cnt'] > 0: score += 15
        
        cursor.execute("SELECT COUNT(*) AS cnt FROM user_documents WHERE user_id = %s", (user_id,))
        if cursor.fetchone()['cnt'] > 0: score += 10
        
        profile_strength = min(score, 100)
        
        cursor.close()
        conn.close()
    
    # تحية حسب الوقت
    hour = datetime.now().hour
    if hour < 12: greeting = "Good morning"
    elif hour < 18: greeting = "Good afternoon"
    else: greeting = "Good evening"
    
    return render_template(
        'dashboard.html',
        user=user_data,
        stats=stats,
        recommended=recommended,
        activities=activities,
        upcoming=upcoming,
        profile_strength=profile_strength,
        greeting=greeting,
        today=date.today(),
    )


# ════════════════════════════════════════════════
#  7. عروض التدريب  ← الجديد
# ════════════════════════════════════════════════
@app.route('/offers')
@login_required
def offers():
    # ── قراءة معاملات الفلتر من الـ URL ──────────
    search   = request.args.get('search',   '').strip()
    location = request.args.get('location', '').strip()
    duration = request.args.get('duration', '').strip()
    domain   = request.args.get('domain',   '').strip()
    sort     = request.args.get('sort',     'recent')
    page     = int(request.args.get('page', 1))
    per_page = 12

    conn   = get_db_connection()
    cursor = conn.cursor(dictionary=True)

    # ── بناء الاستعلام ديناميكياً ─────────────────
    query  = "SELECT * FROM offers WHERE deadline >= CURDATE()"
    params = []

    if search:
        query += " AND (title LIKE %s OR company_name LIKE %s OR skills LIKE %s)"
        like = f"%{search}%"
        params += [like, like, like]

    if location:
        query += " AND location = %s"
        params.append(location)

    if domain:
        query += " AND domain = %s"
        params.append(domain)

    if duration:
        # تطابق جزئي لأن القيم مثل "3 months"
        query += " AND duration LIKE %s"
        params.append(f"%{duration}%")

    # ── الترتيب ───────────────────────────────────
    order_map = {
        'recent'   : 'created_at DESC',
        'deadline' : 'deadline ASC',
        'stipend'  : 'stipend DESC',
    }
    query += f" ORDER BY is_featured DESC, {order_map.get(sort, 'created_at DESC')}"

    # ── إجمالي النتائج للـ pagination ─────────────
    cursor.execute(query, params)
    all_offers   = cursor.fetchall()
    total        = len(all_offers)
    total_pages  = max(1, (total + per_page - 1) // per_page)
    page         = max(1, min(page, total_pages))

    # ── تقسيم الصفحات يدوياً ──────────────────────
    start  = (page - 1) * per_page
    offers_page = all_offers[start : start + per_page]

    # ── حساب الأيام المتبقية لكل عرض ─────────────
    today = date.today()
    for o in offers_page:
        delta = (o['deadline'] - today).days
        o['days_left'] = delta
        # تحويل skills من نص إلى قائمة
        o['skills_list'] = [s.strip() for s in (o['skills'] or '').split(',') if s.strip()]

    # ── مجموعتا العروض المحفوظة / المُقدَّم عليها ──
    # نجلبهما كـ set لأن البحث في set أسرع (O(1)) من القائمة.
    user_id = session['user_id']
    cursor.execute("SELECT offer_id FROM saved_offers WHERE user_id = %s", (user_id,))
    saved_ids = {r['offer_id'] for r in cursor.fetchall()}

    cursor.execute("SELECT offer_id FROM applications WHERE user_id = %s", (user_id,))
    applied_ids = {r['offer_id'] for r in cursor.fetchall()}

    # نضيف لكل عرض علامتين منطقيتين يستخدمهما القالب
    for o in offers_page:
        o['is_saved']   = o['id'] in saved_ids
        o['is_applied'] = o['id'] in applied_ids

    # ── قوائم الفلاتر (distinct values) ──────────
    cursor.execute("SELECT DISTINCT location FROM offers WHERE deadline >= CURDATE() ORDER BY location")
    locations = [r['location'] for r in cursor.fetchall()]

    cursor.execute("SELECT DISTINCT domain FROM offers WHERE deadline >= CURDATE() ORDER BY domain")
    domains = [r['domain'] for r in cursor.fetchall()]

    # ── إحصائيات الـ domain sidebar ───────────────
    cursor.execute("""
        SELECT domain, COUNT(*) as cnt
        FROM offers
        WHERE deadline >= CURDATE()
        GROUP BY domain
        ORDER BY cnt DESC
    """)
    domain_stats = cursor.fetchall()
    total_active = sum(d['cnt'] for d in domain_stats)

    cursor.close()
    conn.close()

    user_data = get_current_user()


    return render_template(
        'offers.html',
        user         = user_data,
        offers       = offers_page,
        total        = total,
        page         = page,
        total_pages  = total_pages,
        locations    = locations,
        domains      = domains,
        domain_stats = domain_stats,
        total_active = total_active,
        # إعادة قيم الفلتر للـ HTML
        search       = search,
        sel_location = location,
        sel_duration = duration,
        sel_domain   = domain,
        sel_sort     = sort,
    )



@app.route('/apply/<int:offer_id>', methods=['GET', 'POST'])
@login_required
def apply(offer_id):
    user_id = session['user_id']
    conn = get_db_connection()
    if not conn:
        flash('فشل الاتصال بقاعدة البيانات', 'error')
        return redirect(url_for('offers'))

    cursor = conn.cursor(dictionary=True)

    # جلب العرض (للعرض في النموذج وللتحقق من وجوده)
    cursor.execute("SELECT * FROM offers WHERE id = %s", (offer_id,))
    offer = cursor.fetchone()
    if not offer:
        cursor.close(); conn.close()
        flash('هذا العرض غير موجود', 'error')
        return redirect(url_for('offers'))

    # هل سبق التقديم؟
    cursor.execute("SELECT id FROM applications WHERE user_id=%s AND offer_id=%s",
                   (user_id, offer_id))
    if cursor.fetchone():
        cursor.close(); conn.close()
        flash('لقد قدّمت على هذا العرض مسبقاً', 'info')
        return redirect(url_for('my_applications'))

    # ════════ POST: حفظ الطلب ════════
    if request.method == 'POST':
        message = request.form.get('message', '').strip()
        # المستندات المختارة من المرفوعة مسبقاً (قائمة IDs)
        selected_docs = request.form.getlist('documents')

        try:
            # 1) إنشاء الطلب
            cursor.execute(
                "INSERT INTO applications (user_id, offer_id, message) VALUES (%s,%s,%s)",
                (user_id, offer_id, message)
            )
            application_id = cursor.lastrowid

            # 2) لو رفع ملفاً جديداً وقت التقديم، نحفظه أولاً في مستنداته
            new_file = request.files.get('new_document')
            if new_file and new_file.filename:
                info = save_uploaded_file(new_file)
                if info:
                    cursor.execute(
                        "INSERT INTO user_documents (user_id, file_name, file_path, file_size, file_type) "
                        "VALUES (%s,%s,%s,%s,%s)",
                        (user_id, info['display'], info['stored'], info['size'], info['type'])
                    )
                    selected_docs.append(str(cursor.lastrowid))

            # 3) ربط كل مستند مختار بالطلب
            for doc_id in selected_docs:
                if str(doc_id).isdigit():
                    cursor.execute(
                        "INSERT INTO application_documents (application_id, document_id) VALUES (%s,%s)",
                        (application_id, int(doc_id))
                    )

            # 4) إشعار للطالب + تسجيل نشاط
            log_activity(user_id, 'apply', f"Applied to {offer['title']}", offer['company_name'])
            cursor.execute(
                "INSERT INTO notifications (user_id, type, title, message, link) "
                "VALUES (%s,'application',%s,%s,'/my-applications')",
                (user_id, 'Application Submitted',
                 f"Your application to {offer['company_name']} was submitted successfully")
            )
            conn.commit()
            flash('تم إرسال طلبك بنجاح', 'success')
            return redirect(url_for('my_applications'))

        except Exception as e:
            print(f"apply error: {e}")
            conn.rollback()
            flash('تعذّر إرسال الطلب', 'error')
        finally:
            cursor.close()
            conn.close()
        return redirect(url_for('my_applications'))

    # ════════ GET: عرض النموذج ════════
    # جلب مستندات الطالب ليختار منها
    cursor.execute("SELECT * FROM user_documents WHERE user_id = %s", (user_id,))
    documents = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template('apply.html',
                           user      = get_current_user(),
                           offer     = offer,
                           documents = documents)


# ════════════════════════════════════════════════
#  حفظ / إلغاء حفظ عرض
#  -------------------------------------------------
#  زرّان منفصلان: واحد يحفظ، وآخر يلغي الحفظ.
#  كلاهما يعيد المستخدم إلى الصفحة التي جاء منها.
# ════════════════════════════════════════════════
@app.route('/save-offer/<int:offer_id>', methods=['POST'])
@login_required
def save_offer(offer_id):
    user_id = session['user_id']
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        try:
            # INSERT IGNORE: لو العرض محفوظ مسبقاً، لا يحدث خطأ بسبب القيد UNIQUE
            cursor.execute(
                "INSERT IGNORE INTO saved_offers (user_id, offer_id) VALUES (%s, %s)",
                (user_id, offer_id)
            )
            conn.commit()
            flash('تم حفظ العرض', 'success')
        except Exception as e:
            print(f"save_offer error: {e}")
            flash('تعذّر حفظ العرض', 'error')
        finally:
            cursor.close()
            conn.close()
    # العودة للصفحة السابقة (offers أو offer detail)
    return redirect(request.referrer or url_for('offers'))


@app.route('/unsave-offer/<int:offer_id>', methods=['POST'])
@login_required
def unsave_offer(offer_id):
    user_id = session['user_id']
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        try:
            cursor.execute(
                "DELETE FROM saved_offers WHERE user_id = %s AND offer_id = %s",
                (user_id, offer_id)
            )
            conn.commit()
            flash('تمت إزالة العرض من المحفوظات', 'info')
        except Exception as e:
            print(f"unsave_offer error: {e}")
            flash('تعذّرت الإزالة', 'error')
        finally:
            cursor.close()
            conn.close()
    return redirect(request.referrer or url_for('offers'))


# ════════════════════════════════════════════════
#  صفحة تفاصيل عرض واحد
#  -------------------------------------------------
#  تعرض الوصف الكامل + المهارات + زر التقديم/الحفظ.
# ════════════════════════════════════════════════
@app.route('/offer/<int:offer_id>')
@login_required
def offer_detail(offer_id):
    user_id = session['user_id']
    conn = get_db_connection()
    if not conn:
        flash('فشل الاتصال بقاعدة البيانات', 'error')
        return redirect(url_for('offers'))

    cursor = conn.cursor(dictionary=True)

    # ── جلب العرض ──
    cursor.execute("SELECT * FROM offers WHERE id = %s", (offer_id,))
    offer = cursor.fetchone()
    if not offer:
        cursor.close()
        conn.close()
        flash('هذا العرض غير موجود', 'error')
        return redirect(url_for('offers'))

    # ── تجهيز بيانات العرض للقالب ──
    today = date.today()
    offer['days_left']   = (offer['deadline'] - today).days if offer['deadline'] else 0
    offer['skills_list'] = [s.strip() for s in (offer['skills'] or '').split(',') if s.strip()]

    # ── هل الطالب حفظه / قدّم عليه؟ ──
    cursor.execute("SELECT id FROM saved_offers WHERE user_id=%s AND offer_id=%s", (user_id, offer_id))
    offer['is_saved'] = cursor.fetchone() is not None

    cursor.execute("SELECT id FROM applications WHERE user_id=%s AND offer_id=%s", (user_id, offer_id))
    offer['is_applied'] = cursor.fetchone() is not None

    # ── عروض مشابهة (نفس المجال، باستثناء الحالي) ──
    cursor.execute(
        "SELECT id, title, company_name, location, company_logo, logo_gradient "
        "FROM offers WHERE domain = %s AND id != %s AND deadline >= CURDATE() LIMIT 3",
        (offer['domain'], offer_id)
    )
    similar = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('offer_detail.html',
                           user    = get_current_user(),
                           offer   = offer,
                           similar = similar)





@app.route('/my-applications')
@login_required
def my_applications():
 
    user_id = session['user_id']
    # قراءة فلتر التبويب من الـ URL  (?tab=interview)
    tab = request.args.get('tab', 'all').strip().lower()
 
    conn = get_db_connection()
    applications = []
    user_data    = None
    stats        = {'all': 0, 'pending': 0, 'interview': 0, 'accepted': 0, 'rejected': 0}
    notes        = []
 
    if conn:
        cursor = conn.cursor(dictionary=True)
 
        # 1) بيانات المستخدم
        cursor.execute("SELECT * FROM users WHERE id = %s", (user_id,))
        user_data = cursor.fetchone()
 
        # 2) إحصائيات (count لكل حالة) لعرضها في التبويبات و hero-banner
        cursor.execute("""
            SELECT status, COUNT(*) AS cnt
            FROM applications
            WHERE user_id = %s
            GROUP BY status
        """, (user_id,))
        for row in cursor.fetchall():
            s = row['status']
            stats[s] = row['cnt']
            stats['all'] += row['cnt']
 
        # pending = submitted + reviewed (كل ما لم يصل بعد للمقابلة)
        stats['pending'] = stats.get('submitted', 0) + stats.get('reviewed', 0)
 
        # 3) جلب الطلبات حسب التبويب المختار
        base_query = """
            SELECT a.id AS app_id, a.status, a.applied_at, a.interview_date,
                   o.id AS offer_id, o.title, o.location, o.duration,
                   o.company_name, o.company_id, o.deadline
            FROM applications a
            JOIN offers o ON a.offer_id = o.id
            WHERE a.user_id = %s
        """
        params = [user_id]
 
        if tab == 'pending':
            base_query += " AND a.status IN ('submitted', 'reviewed')"
        elif tab == 'interview':
            base_query += " AND a.status = 'interview'"
        elif tab == 'accepted':
            base_query += " AND a.status = 'accepted'"
        elif tab == 'rejected':
            base_query += " AND a.status = 'rejected'"
        # tab == 'all'  ⇒ بدون شرط إضافي
 
        base_query += " ORDER BY a.applied_at DESC"
        cursor.execute(base_query, params)
        applications = cursor.fetchall()
 
        # 4) معالجة كل طلب: حساب progress + تنسيق
        for app_row in applications:
            status = app_row['status']
            # progress = الخطوة الحالية في الـ timeline (0..3)
            progress_map = {
                'submitted': 0,
                'reviewed' : 1,
                'interview': 2,
                'accepted' : 3,
                'rejected' : 3,
            }
            app_row['progress'] = progress_map.get(status, 0)
 
            # شارة (badge) لكل حالة
            badge_map = {
                'submitted': ('Submitted',    'badge-gray'),
                'reviewed' : ('Under Review', 'badge-teal'),
                'interview': ('Interview',    'badge-gold'),
                'accepted' : ('Accepted',     'badge-green'),
                'rejected' : ('Rejected',     'badge-red'),
            }
            label, cls = badge_map.get(status, ('Submitted', 'badge-gray'))
            app_row['badge_label'] = label
            app_row['badge_class'] = cls
 
            # initials للشعار (أول حرفين من الشركة)
            company = app_row['company_name'] or 'XX'
            words = company.split()
            app_row['initials'] = (
                (words[0][0] + words[1][0]).upper() if len(words) > 1
                else company[:3].upper()
            )
 
        # 5) ملاحظات الموظفين (أحدث 5 ملاحظات لطلبات المستخدم)
        cursor.execute("""
            SELECT rn.note_text, rn.created_at, o.company_name
            FROM recruiter_notes rn
            JOIN applications a ON rn.application_id = a.id
            JOIN offers o ON a.offer_id = o.id
            WHERE a.user_id = %s
            ORDER BY rn.created_at DESC
            LIMIT 5
        """, (user_id,))
        notes = cursor.fetchall()
 
        cursor.close()
        conn.close()
 
    # تنبيه المقابلة القادمة (إن وجدت)
    upcoming_interview = next(
        (a for a in applications if a['status'] == 'interview' and a['interview_date']),
        None
    )
    days_to_interview = None
    if upcoming_interview:
        delta = (upcoming_interview['interview_date'] - date.today()).days
        days_to_interview = delta if delta >= 0 else None
 
    return render_template(
        'my_applications.html',
        user               = user_data,
        applications       = applications,
        stats              = stats,
        notes              = notes,
        active_tab         = tab,
        upcoming_interview = upcoming_interview,
        days_to_interview  = days_to_interview,
    )





@app.route('/withdraw-application/<int:app_id>', methods=['POST'])
def withdraw_application(app_id):
    if 'user_id' not in session:
        return redirect(url_for('home'))
 
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        # نحذف فقط إذا كان الطلب يخص المستخدم الحالي (أمان)
        cursor.execute(
            "DELETE FROM applications WHERE id = %s AND user_id = %s",
            (app_id, session['user_id'])
        )
        conn.commit()
        cursor.close()
        conn.close()
 
    return redirect(url_for('my_applications'))







# ════════════════════════════════════════════════
#  Messages — صفحة الرسائل
# ════════════════════════════════════════════════
@app.route('/messages')
@app.route('/messages/<int:conv_id>')
@login_required
def messages(conv_id=None):
    """
    صفحة الرسائل تعمل للطالب والشركة معاً.
    الاختلاف:
      - الطالب يرى محادثاته (user_id = هو) ويُرسل كـ 'user'
      - الشركة ترى محادثاتها (company_id = هي) وتُرسل كـ 'recruiter'
    """
    user_id   = session['user_id']
    user_role = session.get('user_role', 'student')
    user_data = get_current_user()

    # تحديد العمود ونوع المرسل حسب الدور
    is_company    = (user_role == 'company')
    my_column     = 'company_id' if is_company else 'user_id'
    other_sender  = 'user' if is_company else 'recruiter'   # رسائل الطرف الآخر
    my_sender     = 'recruiter' if is_company else 'user'   # ما أرسله أنا

    conn = get_db_connection()
    conversations = []
    active_conv   = None
    messages_list = []
    unread_count  = 0

    if conn:
        cursor = conn.cursor(dictionary=True)

        # 1) جلب كل المحادثات حسب الدور
        # ملاحظة: نستخدم اسم الطرف الآخر في display_name:
        #   - الطالب يرى اسم الشركة (موجود في conversations.company_name)
        #   - الشركة ترى اسم الطالب (نضمّه من users)
        if is_company:
            cursor.execute(f"""
                SELECT c.*,
                       CONCAT(u.first_name, ' ', u.last_name) AS display_name,
                       (SELECT content FROM messages
                        WHERE conversation_id = c.id
                        ORDER BY sent_at DESC LIMIT 1) AS last_message,
                       (SELECT sent_at FROM messages
                        WHERE conversation_id = c.id
                        ORDER BY sent_at DESC LIMIT 1) AS last_time,
                       (SELECT COUNT(*) FROM messages
                        WHERE conversation_id = c.id
                        AND sender_type = %s AND is_read = 0) AS unread
                FROM conversations c
                JOIN users u ON c.user_id = u.id
                WHERE c.{my_column} = %s
                ORDER BY last_time DESC
            """, (other_sender, user_id))
        else:
            cursor.execute(f"""
                SELECT c.*,
                       c.company_name AS display_name,
                       (SELECT content FROM messages
                        WHERE conversation_id = c.id
                        ORDER BY sent_at DESC LIMIT 1) AS last_message,
                       (SELECT sent_at FROM messages
                        WHERE conversation_id = c.id
                        ORDER BY sent_at DESC LIMIT 1) AS last_time,
                       (SELECT COUNT(*) FROM messages
                        WHERE conversation_id = c.id
                        AND sender_type = %s AND is_read = 0) AS unread
                FROM conversations c
                WHERE c.{my_column} = %s
                ORDER BY last_time DESC
            """, (other_sender, user_id))
        conversations = cursor.fetchall()

        # 2) حساب initials + الألوان لكل محادثة (من display_name)
        for c in conversations:
            name = c['display_name'] or 'XX'
            words = name.split()
            c['initials'] = (words[0][0] + words[1][0]).upper() if len(words) > 1 else name[:2].upper()
            colors = (c['avatar_color'] or '#4a7c59,#6d9f7e').split(',')
            c['color1'] = colors[0]
            c['color2'] = colors[1] if len(colors) > 1 else colors[0]

        # 3) عدد المحادثات غير المقروءة
        unread_count = sum(1 for c in conversations if c['unread'] > 0)

        # 4) اختيار المحادثة النشطة
        if conv_id:
            active_conv = next((c for c in conversations if c['id'] == conv_id), None)
        elif conversations:
            active_conv = conversations[0]

        # 5) جلب رسائل المحادثة النشطة + تحديد رسائل الطرف الآخر كمقروءة
        if active_conv:
            cursor.execute("""
                SELECT * FROM messages
                WHERE conversation_id = %s
                ORDER BY sent_at ASC
            """, (active_conv['id'],))
            messages_list = cursor.fetchall()

            cursor.execute("""
                UPDATE messages SET is_read = 1
                WHERE conversation_id = %s AND sender_type = %s
            """, (active_conv['id'], other_sender))
            conn.commit()

        cursor.close()
        conn.close()

    return render_template(
        'messages.html',
        user          = user_data,
        conversations = conversations,
        active_conv   = active_conv,
        messages_list = messages_list,
        unread_count  = unread_count,
        my_sender     = my_sender,    # القالب يستخدمه لتمييز "رسائلي" من "رسائل الطرف الآخر"
    )


@app.route('/send-message/<int:conv_id>', methods=['POST'])
@login_required
def send_message(conv_id):
    """إرسال رسالة. نوع المرسل يُحدَّد من الدور تلقائياً."""
    content = request.form.get('content', '').strip()
    if not content:
        return redirect(url_for('messages', conv_id=conv_id))

    user_id     = session['user_id']
    is_company  = session.get('user_role') == 'company'
    sender_type = 'recruiter' if is_company else 'user'
    my_column   = 'company_id' if is_company else 'user_id'

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        # حماية: المحادثة تخصّني فعلاً (إما user_id أو company_id حسب دوري)
        cursor.execute(f"SELECT id FROM conversations WHERE id=%s AND {my_column}=%s",
                       (conv_id, user_id))
        if cursor.fetchone():
            cursor.execute(
                "INSERT INTO messages (conversation_id, sender_type, content, is_read) "
                "VALUES (%s, %s, %s, 1)",
                (conv_id, sender_type, content)
            )
            cursor.execute("UPDATE conversations SET last_message_at = NOW() WHERE id = %s",
                           (conv_id,))
            conn.commit()
        cursor.close()
        conn.close()

    return redirect(url_for('messages', conv_id=conv_id))


# ════════════════════════════════════════════════
#  بدء محادثة جديدة (الشركة → الطالب من صفحة Applicants)
# ════════════════════════════════════════════════
@app.route('/start-conversation/<int:applicant_user_id>', methods=['POST'])
@role_required('company')
def start_conversation(applicant_user_id):
    """
    تفتح محادثة بين الشركة الحالية والطالب.
    لو المحادثة موجودة مسبقاً، تعيد توجيهنا إليها بدل إنشاء مكرّر.
    """
    company_id = session['user_id']
    company    = get_current_user()

    conn = get_db_connection()
    if not conn:
        flash('فشل الاتصال بقاعدة البيانات', 'error')
        return redirect(url_for('company_applicants'))

    cursor = conn.cursor(dictionary=True)
    try:
        # 1) هل توجد محادثة سابقة بين هذه الشركة وهذا الطالب؟
        cursor.execute(
            "SELECT id FROM conversations WHERE user_id=%s AND company_id=%s LIMIT 1",
            (applicant_user_id, company_id)
        )
        existing = cursor.fetchone()

        if existing:
            conv_id = existing['id']
        else:
            # 2) إنشاء محادثة جديدة
            cursor.execute("""
                INSERT INTO conversations (user_id, company_id, company_name, avatar_color)
                VALUES (%s, %s, %s, %s)
            """, (
                applicant_user_id, company_id,
                company.get('company_name') or 'Company',
                '#4a7c59,#6d9f7e'
            ))
            conv_id = cursor.lastrowid
            conn.commit()
            flash('تم فتح محادثة جديدة', 'success')

        cursor.close()
        conn.close()
        return redirect(url_for('messages', conv_id=conv_id))

    except Exception as e:
        print(f"start_conversation error: {e}")
        flash('تعذّر فتح المحادثة', 'error')
        cursor.close()
        conn.close()
        return redirect(url_for('company_applicants'))





# ════════════════════════════════════════════════
#  Notifications — الإشعارات
# ════════════════════════════════════════════════
@app.route('/notifications')
def notifications():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    
    user_id = session['user_id']
    user_data = get_current_user()
    
    conn = get_db_connection()
    notifs = []
    if conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT * FROM notifications WHERE user_id = %s
            ORDER BY is_read ASC, created_at DESC
        """, (user_id,))
        notifs = cursor.fetchall()
        
        # حساب "منذ كم" (relative time)
        now = datetime.now()
        for n in notifs:
            delta = now - n['created_at']
            if delta.days >= 1:
                n['time_ago'] = f"{delta.days}d ago"
            elif delta.seconds >= 3600:
                n['time_ago'] = f"{delta.seconds // 3600}h ago"
            else:
                n['time_ago'] = f"{max(1, delta.seconds // 60)}m ago"
        
        cursor.close()
        conn.close()
    
    return render_template('notifications.html', user=user_data, notifications=notifs)


@app.route('/notifications/read/<int:notif_id>', methods=['POST'])
def mark_notification_read(notif_id):
    if 'user_id' not in session:
        return redirect(url_for('home'))
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE notifications SET is_read = 1 WHERE id = %s AND user_id = %s",
            (notif_id, session['user_id'])
        )
        conn.commit()
        cursor.close()
        conn.close()
    return redirect(url_for('notifications'))


@app.route('/notifications/read-all', methods=['POST'])
def mark_all_notifications_read():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute("UPDATE notifications SET is_read = 1 WHERE user_id = %s", (session['user_id'],))
        conn.commit()
        cursor.close()
        conn.close()
    return redirect(url_for('notifications'))




# ════════════════════════════════════════════════
#  Settings — الإعدادات
# ════════════════════════════════════════════════
@app.route('/settings')
def settings():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    user_data = get_current_user()
    return render_template('settings.html', user=user_data)


@app.route('/settings/change-password', methods=['POST'])
def change_password():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    
    old_pwd = request.form.get('old_password')
    new_pwd = request.form.get('new_password')
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("SELECT password FROM users WHERE id = %s", (session['user_id'],))
        user = cursor.fetchone()
        
        if user and check_password_hash(user['password'], old_pwd):
            cursor.execute("UPDATE users SET password = %s WHERE id = %s",
                           (generate_password_hash(new_pwd), session['user_id']))
            conn.commit()
            flash('Password updated successfully', 'success')
        else:
            flash('Old password incorrect', 'error')
        
        cursor.close()
        conn.close()
    
    return redirect(url_for('settings'))


@app.route('/settings/delete-account', methods=['POST'])
def delete_account():
    if 'user_id' not in session:
        return redirect(url_for('home'))
    
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = %s", (session['user_id'],))
        conn.commit()
        cursor.close()
        conn.close()
    session.clear()
    return redirect(url_for('home'))



# ════════════════════════════════════════════════
#  8. تسجيل الخروج
# ════════════════════════════════════════════════
@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('home'))


# ════════════════════════════════════════════════
#  Routes مؤقتة — placeholder
#  ⚠ ستُستبدل بالكامل في المرحلة 3 (company) والمرحلة 5 (admin).
#  وُجدت الآن فقط حتى لا ينكسر التوجيه بعد الدخول.
# ════════════════════════════════════════════════
#  عرض بروفايل مستخدم آخر (عام)
#  -------------------------------------------------
#  أي مستخدم مسجّل يمكنه رؤية بروفايل عام لمستخدم آخر.
#  المحتوى يختلف حسب دور الشخص المعروض:
#    - طالب: مهاراته وخبراته وتخصصه
#    - شركة: اسمها وعروضها المنشورة
#  لا نعرض معلومات حساسة (لا طلبات، لا رسائل، لا إعدادات).
# ════════════════════════════════════════════════
@app.route('/user/<int:profile_id>')
@login_required
def user_profile(profile_id):
    conn = get_db_connection()
    if not conn:
        flash('فشل الاتصال بقاعدة البيانات', 'error')
        return redirect(url_for('dashboard'))

    cursor = conn.cursor(dictionary=True)

    # جلب بيانات المستخدم المطلوب
    cursor.execute("SELECT * FROM users WHERE id = %s", (profile_id,))
    profile = cursor.fetchone()
    if not profile:
        cursor.close(); conn.close()
        flash('هذا المستخدم غير موجود', 'error')
        return redirect(url_for('dashboard'))

    skills, experiences, company_offers_list = [], [], []

    if profile['role'] == 'student':
        cursor.execute("SELECT * FROM user_skills WHERE user_id = %s", (profile_id,))
        skills = cursor.fetchall()
        cursor.execute("SELECT * FROM user_experience WHERE user_id = %s", (profile_id,))
        experiences = cursor.fetchall()
    elif profile['role'] == 'company':
        # عروض الشركة النشطة فقط
        cursor.execute("""
            SELECT id, title, location, domain, duration
            FROM offers WHERE company_id = %s AND deadline >= CURDATE()
            ORDER BY created_at DESC
        """, (profile_id,))
        company_offers_list = cursor.fetchall()

    cursor.close()
    conn.close()

    return render_template('user_profile.html',
                           user        = get_current_user(),
                           profile     = profile,
                           skills      = skills,
                           experiences = experiences,
                           company_offers = company_offers_list)


# ════════════════════════════════════════════════
# ════════════════════════════════════════════════
#  جانب الشركة (Company)
# ════════════════════════════════════════════════

@app.route('/company/dashboard')
@role_required('company')
def company_dashboard():
    """لوحة الشركة: إحصائيات سريعة + آخر المتقدمين."""
    company_id = session['user_id']
    conn = get_db_connection()
    stats = {'offers': 0, 'applicants': 0, 'pending': 0, 'accepted': 0}
    recent_apps = []

    if conn:
        cursor = conn.cursor(dictionary=True)

        # عدد عروض الشركة
        cursor.execute("SELECT COUNT(*) AS c FROM offers WHERE company_id = %s", (company_id,))
        stats['offers'] = cursor.fetchone()['c']

        # إجمالي المتقدمين على عروض هذه الشركة (JOIN يربط الطلب بالعرض)
        cursor.execute("""
            SELECT COUNT(*) AS c
            FROM applications a
            JOIN offers o ON a.offer_id = o.id
            WHERE o.company_id = %s
        """, (company_id,))
        stats['applicants'] = cursor.fetchone()['c']

        # الطلبات قيد المراجعة (submitted أو reviewed)
        cursor.execute("""
            SELECT COUNT(*) AS c
            FROM applications a JOIN offers o ON a.offer_id = o.id
            WHERE o.company_id = %s AND a.status IN ('submitted','reviewed')
        """, (company_id,))
        stats['pending'] = cursor.fetchone()['c']

        # الطلبات المقبولة
        cursor.execute("""
            SELECT COUNT(*) AS c
            FROM applications a JOIN offers o ON a.offer_id = o.id
            WHERE o.company_id = %s AND a.status = 'accepted'
        """, (company_id,))
        stats['accepted'] = cursor.fetchone()['c']

        # آخر 5 متقدمين
        cursor.execute("""
            SELECT a.id, a.user_id, a.status, a.applied_at,
                   u.first_name, u.last_name, u.email,
                   o.title
            FROM applications a
            JOIN offers o ON a.offer_id = o.id
            JOIN users  u ON a.user_id  = u.id
            WHERE o.company_id = %s
            ORDER BY a.applied_at DESC
            LIMIT 5
        """, (company_id,))
        recent_apps = cursor.fetchall()

        cursor.close()
        conn.close()

    return render_template('company_dashboard.html',
                           user        = get_current_user(),
                           stats       = stats,
                           recent_apps = recent_apps)


@app.route('/company/offers')
@role_required('company')
def company_offers():
    """قائمة عروض الشركة مع عدد المتقدمين على كل عرض."""
    company_id = session['user_id']
    conn = get_db_connection()
    offers_list = []

    if conn:
        cursor = conn.cursor(dictionary=True)
        # لكل عرض نحسب عدد المتقدمين بـ subquery
        cursor.execute("""
            SELECT o.*,
                   (SELECT COUNT(*) FROM applications a WHERE a.offer_id = o.id)
                       AS applicant_count
            FROM offers o
            WHERE o.company_id = %s
            ORDER BY o.created_at DESC
        """, (company_id,))
        offers_list = cursor.fetchall()

        # حساب الأيام المتبقية لكل عرض
        today = date.today()
        for o in offers_list:
            o['days_left'] = (o['deadline'] - today).days if o['deadline'] else 0

        cursor.close()
        conn.close()

    return render_template('company_offers.html',
                           user   = get_current_user(),
                           offers = offers_list)


@app.route('/company/new-offer', methods=['GET', 'POST'])
@role_required('company')
def company_new_offer():
    """نشر عرض تدريب جديد. GET يعرض النموذج، POST يحفظ."""
    user = get_current_user()

    if request.method == 'POST':
        # ── قراءة بيانات النموذج ──
        title       = request.form.get('title', '').strip()
        location    = request.form.get('location', '').strip()
        domain      = request.form.get('domain', '').strip()
        duration    = request.form.get('duration', '').strip()
        stipend     = request.form.get('stipend', '').strip()
        description = request.form.get('description', '').strip()
        skills      = request.form.get('skills', '').strip()
        slots       = request.form.get('slots', '1').strip()
        deadline    = request.form.get('deadline', '').strip()

        # ── تحقق بسيط من الحقول الإلزامية ──
        if not all([title, location, domain, duration, deadline]):
            flash('الرجاء ملء جميع الحقول الإلزامية', 'error')
            return render_template('company_new_offer.html', user=user)

        conn = get_db_connection()
        if conn:
            cursor = conn.cursor()
            try:
                # company_logo = أول حرفين من اسم الشركة
                logo = (user.get('company_name') or 'IN')[:2].upper()
                cursor.execute("""
                    INSERT INTO offers
                      (company_id, title, company_name, location, domain,
                       duration, stipend, description, skills, slots,
                       company_logo, deadline)
                    VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                """, (
                    user['id'], title, user.get('company_name') or 'Company',
                    location, domain, duration, stipend, description, skills,
                    int(slots) if slots.isdigit() else 1, logo, deadline
                ))
                conn.commit()
                log_activity(user['id'], 'offer', f"Posted offer: {title}")
                flash('تم نشر العرض بنجاح', 'success')
                return redirect(url_for('company_offers'))
            except Exception as e:
                print(f"new_offer error: {e}")
                flash('تعذّر نشر العرض، تحقق من البيانات', 'error')
            finally:
                cursor.close()
                conn.close()

    # GET — عرض النموذج فارغاً
    return render_template('company_new_offer.html', user=user)


@app.route('/company/delete-offer/<int:offer_id>', methods=['POST'])
@role_required('company')
def company_delete_offer(offer_id):
    """حذف عرض — فقط إذا كان يخصّ هذه الشركة."""
    company_id = session['user_id']
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        # شرط company_id يمنع شركةً من حذف عرض شركة أخرى
        cursor.execute("DELETE FROM offers WHERE id = %s AND company_id = %s",
                       (offer_id, company_id))
        conn.commit()
        flash('تم حذف العرض', 'info')
        cursor.close()
        conn.close()
    return redirect(url_for('company_offers'))


@app.route('/company/applicants')
@role_required('company')
def company_applicants():
    """كل المتقدمين على عروض الشركة، مع إمكانية الفلترة حسب الحالة."""
    company_id = session['user_id']
    status_filter = request.args.get('status', 'all').strip().lower()
    conn = get_db_connection()
    applicants = []
    counts = {'all': 0, 'submitted': 0, 'reviewed': 0,
              'interview': 0, 'accepted': 0, 'rejected': 0}

    if conn:
        cursor = conn.cursor(dictionary=True)

        # الاستعلام الأساسي يربط 3 جداول
        base = """
            SELECT a.id, a.user_id, a.status, a.applied_at, a.interview_date, a.message,
                   u.first_name, u.last_name, u.email, u.university, u.speciality,
                   o.title, o.id AS offer_id
            FROM applications a
            JOIN offers o ON a.offer_id = o.id
            JOIN users  u ON a.user_id  = u.id
            WHERE o.company_id = %s
        """
        params = [company_id]
        if status_filter != 'all':
            base += " AND a.status = %s"
            params.append(status_filter)
        base += " ORDER BY a.applied_at DESC"

        cursor.execute(base, params)
        applicants = cursor.fetchall()

        # لكل متقدم، نجلب المستندات التي أرفقها مع طلبه
        for a in applicants:
            cursor.execute("""
                SELECT d.id, d.file_name, d.file_path, d.file_type, d.file_size
                FROM application_documents ad
                JOIN user_documents d ON ad.document_id = d.id
                WHERE ad.application_id = %s
            """, (a['id'],))
            a['documents'] = cursor.fetchall()

        # عدّادات كل حالة (للتبويبات)
        cursor.execute("""
            SELECT a.status, COUNT(*) AS c
            FROM applications a JOIN offers o ON a.offer_id = o.id
            WHERE o.company_id = %s
            GROUP BY a.status
        """, (company_id,))
        for row in cursor.fetchall():
            counts[row['status']] = row['c']
        counts['all'] = sum(v for k, v in counts.items() if k != 'all')

        cursor.close()
        conn.close()

    return render_template('company_applicants.html',
                           user          = get_current_user(),
                           applicants    = applicants,
                           counts        = counts,
                           status_filter = status_filter)


@app.route('/company/update-status/<int:app_id>', methods=['POST'])
@role_required('company')
def company_update_status(app_id):
    """
    تغيير حالة طلب توظيف. هذه الدالة تُفعّل المنطق المعطّل:
    عند التغيير ننشئ إشعاراً للطالب تلقائياً.
    """
    company_id = session['user_id']
    new_status = request.form.get('status', '').strip().lower()
    interview_date = request.form.get('interview_date', '').strip()

    valid = ['submitted', 'reviewed', 'interview', 'accepted', 'rejected']
    if new_status not in valid:
        flash('حالة غير صالحة', 'error')
        return redirect(request.referrer or url_for('company_applicants'))

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor(dictionary=True)
        try:
            # أولاً نتأكد أن الطلب يخصّ عرضاً لهذه الشركة (حماية)
            cursor.execute("""
                SELECT a.user_id, o.title, o.company_name
                FROM applications a
                JOIN offers o ON a.offer_id = o.id
                WHERE a.id = %s AND o.company_id = %s
            """, (app_id, company_id))
            row = cursor.fetchone()

            if not row:
                flash('هذا الطلب غير موجود أو لا يخصّك', 'error')
            else:
                # تحديث الحالة (+ تاريخ المقابلة لو الحالة interview)
                if new_status == 'interview' and interview_date:
                    cursor.execute(
                        "UPDATE applications SET status=%s, interview_date=%s WHERE id=%s",
                        (new_status, interview_date, app_id))
                else:
                    cursor.execute(
                        "UPDATE applications SET status=%s WHERE id=%s",
                        (new_status, app_id))

                # ── إنشاء إشعار للطالب ──
                msg_map = {
                    'reviewed' : f"تمت مراجعة طلبك لـ {row['title']}",
                    'interview': f"تمت دعوتك لمقابلة بخصوص {row['title']}",
                    'accepted' : f"مبروك! تم قبول طلبك لـ {row['title']}",
                    'rejected' : f"نأسف، لم يُقبل طلبك لـ {row['title']}",
                }
                if new_status in msg_map:
                    cursor.execute("""
                        INSERT INTO notifications (user_id, type, title, message, link)
                        VALUES (%s, 'application', %s, %s, '/my-applications')
                    """, (row['user_id'], 'تحديث على طلبك', msg_map[new_status]))

                conn.commit()
                flash('تم تحديث حالة الطلب', 'success')
        except Exception as e:
            print(f"update_status error: {e}")
            flash('تعذّر تحديث الحالة', 'error')
        finally:
            cursor.close()
            conn.close()

    return redirect(request.referrer or url_for('company_applicants'))


@app.route('/admin/dashboard')
@role_required('admin')
def admin_dashboard():
    """لوحة الأدمن: إحصائيات عامة عن المنصة كلها."""
    conn = get_db_connection()
    stats = {'students': 0, 'companies': 0, 'offers': 0, 'applications': 0}
    recent_users = []

    if conn:
        cursor = conn.cursor(dictionary=True)

        # عدّ المستخدمين حسب الدور في استعلام واحد
        cursor.execute("SELECT role, COUNT(*) AS c FROM users GROUP BY role")
        for row in cursor.fetchall():
            if row['role'] == 'student':
                stats['students'] = row['c']
            elif row['role'] == 'company':
                stats['companies'] = row['c']

        cursor.execute("SELECT COUNT(*) AS c FROM offers")
        stats['offers'] = cursor.fetchone()['c']

        cursor.execute("SELECT COUNT(*) AS c FROM applications")
        stats['applications'] = cursor.fetchone()['c']

        # آخر 5 مستخدمين مسجّلين
        cursor.execute("""
            SELECT id, first_name, last_name, email, role, created_at
            FROM users ORDER BY created_at DESC LIMIT 5
        """)
        recent_users = cursor.fetchall()

        cursor.close()
        conn.close()

    return render_template('admin_dashboard.html',
                           user         = get_current_user(),
                           stats        = stats,
                           recent_users = recent_users)


@app.route('/admin/users')
@role_required('admin')
def admin_users():
    """إدارة المستخدمين: عرض الكل مع فلترة حسب الدور."""
    role_filter = request.args.get('role', 'all').strip().lower()
    conn = get_db_connection()
    users_list = []
    counts = {'all': 0, 'student': 0, 'company': 0, 'admin': 0}

    if conn:
        cursor = conn.cursor(dictionary=True)

        base = "SELECT id, first_name, last_name, email, role, is_active, created_at FROM users"
        params = []
        if role_filter != 'all':
            base += " WHERE role = %s"
            params.append(role_filter)
        base += " ORDER BY created_at DESC"
        cursor.execute(base, params)
        users_list = cursor.fetchall()

        # عدّادات لكل دور
        cursor.execute("SELECT role, COUNT(*) AS c FROM users GROUP BY role")
        for row in cursor.fetchall():
            counts[row['role']] = row['c']
        counts['all'] = sum(v for k, v in counts.items() if k != 'all')

        cursor.close()
        conn.close()

    return render_template('admin_users.html',
                           user        = get_current_user(),
                           users       = users_list,
                           counts      = counts,
                           role_filter = role_filter)


@app.route('/admin/toggle-user/<int:target_id>', methods=['POST'])
@role_required('admin')
def admin_toggle_user(target_id):
    """تفعيل/تعطيل حساب مستخدم. لا يمكن للأدمن تعطيل نفسه."""
    if target_id == session['user_id']:
        flash('لا يمكنك تعطيل حسابك الخاص', 'error')
        return redirect(url_for('admin_users'))

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        # قلب القيمة: 1 يصبح 0 والعكس
        cursor.execute("UPDATE users SET is_active = NOT is_active WHERE id = %s", (target_id,))
        conn.commit()
        flash('تم تحديث حالة الحساب', 'success')
        cursor.close()
        conn.close()
    return redirect(url_for('admin_users'))


@app.route('/admin/delete-user/<int:target_id>', methods=['POST'])
@role_required('admin')
def admin_delete_user(target_id):
    """حذف مستخدم نهائياً. لا يمكن للأدمن حذف نفسه."""
    if target_id == session['user_id']:
        flash('لا يمكنك حذف حسابك الخاص', 'error')
        return redirect(url_for('admin_users'))

    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        # بفضل ON DELETE CASCADE في schema، تُحذف كل بيانات المستخدم تلقائياً
        cursor.execute("DELETE FROM users WHERE id = %s", (target_id,))
        conn.commit()
        flash('تم حذف المستخدم', 'info')
        cursor.close()
        conn.close()
    return redirect(url_for('admin_users'))


@app.route('/admin/offers')
@role_required('admin')
def admin_offers():
    """إدارة كل العروض على المنصة (من كل الشركات)."""
    conn = get_db_connection()
    offers_list = []

    if conn:
        cursor = conn.cursor(dictionary=True)
        cursor.execute("""
            SELECT o.*,
                   (SELECT COUNT(*) FROM applications a WHERE a.offer_id = o.id)
                       AS applicant_count
            FROM offers o
            ORDER BY o.created_at DESC
        """)
        offers_list = cursor.fetchall()

        today = date.today()
        for o in offers_list:
            o['days_left'] = (o['deadline'] - today).days if o['deadline'] else 0

        cursor.close()
        conn.close()

    return render_template('admin_offers.html',
                           user   = get_current_user(),
                           offers = offers_list)


@app.route('/admin/delete-offer/<int:offer_id>', methods=['POST'])
@role_required('admin')
def admin_delete_offer(offer_id):
    """الأدمن يحذف أي عرض (بلا قيد الملكية، فهو مشرف)."""
    conn = get_db_connection()
    if conn:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM offers WHERE id = %s", (offer_id,))
        conn.commit()
        flash('تم حذف العرض', 'info')
        cursor.close()
        conn.close()
    return redirect(url_for('admin_offers'))


if __name__ == '__main__':
    app.run(debug=True)
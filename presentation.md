# Presentation Guide — Auth, Sessions, Google Login & Redis
### Campus Lost & Found Portal (LPU UMS)

> **Isko bilkul story ki tarah step-by-step padho.** Pehle yahan **Admin & Student Login, Registration, Forgot Password, Routes par Login Kaise Rehta Hai, Google Login, aur Redis Cache** ko depth me aur easy language me explain kiya gaya hai.

---

## 1. Sabse Pehle Base Samjho: Data Save Kahan Hota Hai? (`auth_user`)

Hamare system me strictly **2 roles** hain: **Student** aur **HeadOffice (Admin)**.
Dono ke liye alag-alag tables nahi banayi hain — dono Django ki built-in **`auth_user`** table me save hote hain.

| Column | Kaam |
| :--- | :--- |
| `id` | Har user ka unique number |
| `username` | Login naam (jaise `admin`, `ankit`) |
| `email` | User ka email (unique check form me lagaya hai) |
| `password` | Encrypted (hashed) password — seedha padha nahi jaata |
| `is_staff` & `is_superuser` | **True = HeadOffice (Admin)**, **False = Student** |
| `is_active` | **True = Login kar sakta hai**, **False = Pending Admin Approval ya Disapproved** |

*(Iske sath Student approval track karne ke liye custom table **`items_studentregistrationrequest`** (`StudentRegistrationRequest` in `items/models.py`) banayi hai.)*

---

## 2. Login Page (`/login/`) — Admin & Student Role Security

**Files:** `templates/items/login.html`, `items/views.py` → `login_view`

Jab koi `/login/` page par aata hai:
1. **Role Selector Dropdown (`Student` vs `HeadOffice (Admin)`):**
   - Form me ek hidden field `<input type="hidden" name="login_role">` hai jo dropdown change hote hi update hoti hai (`autoFillRole(role)` in `login.html`).
   - Jaise hi **HeadOffice (Admin)** select hota hai, **"Continue with Google"** button hide ho jaata hai (Admin sirf credentials se login karega).
2. **Email ya Username Se Login:**
   - User **Email** ya **Username** aur **Password** daal kar submit karta hai.
   - `login_view` pehle `authenticate(username=identifier, password=password)` chalata hai; agar `@` hai toh `User.objects.filter(email__iexact=identifier)` se username nikal kar `authenticate` karta hai.
3. **Dono Taraf Ka Symmetric Role Lock:**
   - **Agar `login_role == 'admin'` aur user Student hai (`not is_admin(user)`):** Login **block**, error dikhta hai: *"Access denied: This account is a Student account, not a HeadOffice (Admin) account."*
   - **Agar `login_role == 'student'` aur user Admin hai (`is_admin(user)`):** Login **block**, error dikhta hai: *"Access denied: This account is a HeadOffice (Admin) account. Please select 'HeadOffice (Admin)' to log in."*
4. **Pending / Disapproved Student Check:**
   - Agar password sahi hai par `user.is_active == False`, toh server `StudentRegistrationRequest` check karke batata hai:
     - `PENDING`: *"Your account is pending HeadOffice Admin approval."*
     - `REJECTED`: *"Your registration request was disapproved by Admin. Reason: ..."*
5. Sab sahi hone par **`login(request, user)`** chalta hai!

---

## 3. Registration Pages (`/register/` aur `/register/admin/`)

### A. Admin Registration (`/register/admin/`) — Owner Email OTP Protection
**Files:** `items/views.py` → `admin_register_view`, `admin_register_verify_view`, `templates/items/admin_register.html`, `templates/items/admin_register_verify.html`

1. Koi bhi student khud ko Admin na bana le, isliye `/register/admin/` par form submit hote hi **Admin account turant nahi banta**.
2. Server form data (`username`, `email`, hashed password) aur ek **6-digit OTP** session (`pending_admin_reg`) me 10 minute ke liye store karta hai.
3. **`django.core.mail`** se wo 6-digit OTP **HeadOffice Owner (`ADMIN_APPROVAL_EMAIL = ankitmina2512@gmail.com`)** ke email par jaata hai.
4. `/register/admin/verify/` par jab sahi OTP enter hota hai (max 5 attempts), **tabhi** `auth_user` me `is_staff = True`, `is_superuser = True` ke sath Admin account create hota hai.

### B. Student Registration (`/register/`) — Email OTP Popup + Admin Approval
**Files:** `items/views.py` → `register_view`, `student_register_verify_view`, `items/forms.py` → `StudentRegisterForm`, `templates/items/register.html`

1. **Duplicate & Status Checks (`register_view` + `StudentRegisterForm`):**
   - **Pending Block:** Agar us username/email ki request pehle se `PENDING` hai (jab tak Admin approve ya disapprove na kare), toh dubara submit nahi kar sakta.
   - **Active Duplicate Block (`clean_username` & `clean_email`):** Agar email/username pehle se kisi active Student ya Admin ka hai toh error aata hai.
   - **Disapproved Re-Apply:** Agar Admin ne pehle `REJECTED` kiya tha, toh Student wahi email/username se dobara apply kar sakta hai!
2. **Step 1 — Email OTP Popup (`#studentOtpModal`):**
   - Form valid hote hi **User ya Admin request abhi nahi banti**.
   - Server 6-digit OTP session (`pending_student_reg`) me save karke **Student ke email par bhejta hai**, aur `/register/?verify=1` par **OTP Verification Popup** khul jaata hai.
3. **Step 2 — OTP Verify → Admin Approval Request (`/register/verify/`):**
   - Popup me sahi OTP daalne par (max 5 attempts, 10 min validity) `auth_user` me **`is_active = False`** ke sath Student aur **`StudentRegistrationRequest(status='PENDING')`** ban jaata hai.
4. **Step 3 — Admin Panel Approval / Rejection (`/manage/student-requests/`):**
   - Admin Student ki details dekh kar **Approve** karta hai (`is_active = True` + email *"You Can Now Login!"*) ya **Disapprove** modal popup me rejection reason type karta hai (`status = 'REJECTED'` + reason emailed to student).
5. **Student Delete Account (`/account/delete/`):**
   - Student dropdown se apna account delete kare toh uska `User`, reported `Item`s, `Claim`s sab DB se remove hokar cache clear ho jaata hai.

---

## 4. Forgot Password (`/forgot-password/`) — Admin & Student Dono Ke Liye

**Files:** `items/urls.py`, `items/forms.py` → `CampusPasswordResetForm`, `templates/items/auth/`, `lostandfound_project/settings.py`

1. **Step 1 — Email Submit (`/forgot-password/`):**
   - User/Admin apna registered email daalta hai.
   - Hamara custom **`CampusPasswordResetForm`** check karta hai:
     - Agar email DB me nahi hai → error: *"No account found with this email address."*
     - Agar account inactive/pending hai → error dikhata hai.
     - **Special Fix:** Agar account **Google Sign-In** se bana tha (`has_usable_password() == False`), toh wo bhi reset link paa sakta hai!
2. **Step 2 — Secret Token + Gmail SMTP Email (`/forgot-password/done/`):**
   - Django User ID se **`uidb64`** aur ek one-time cryptographic **`token`** banata hai (alag DB table nahi banti — password change hote hi purana link apne aap expire ho jaata hai).
   - **Gmail SMTP (`smtp.gmail.com:587`, `EMAIL_USE_TLS=True`)** ke through `.env` credentials se reset link user ke inbox me bheja jaata hai.
3. **Step 3 — Reset Confirm & Complete (`/reset/<uidb64>/<token>/` → `/reset/done/`):**
   - Link par click karke user 2 baar naya password daalta hai → hashed password `auth_user.password` me update ho jaata hai (Admin ka `is_staff`/`is_superuser` same rehta hai!).

---

## 5. Routes Change Karne Par User/Admin Logged-In Kaise Rehta Hai?

> **Main Question:** Jab Admin ya Student `/` se `/manage/`, `/report/`, ya `/security/` par jaata hai (alag-alag URL routes open karta hai), toh har page ko kaise pata rehta hai ki ye wahi logged-in Admin/Student hai?

### Step A — Login Ke Waqt Kya Hota Hai? (`login(request, user)`)
1. Server ek random unique ID banata hai (jaise `xyz987abc123`).
2. Database ki **`django_session`** table me 1 row save hoti hai:
   - **`session_key`:** `xyz987abc123` *(Primary Key)*
   - **`session_data`:** Encoded data jisme **`_auth_user_id`** (user ki ID) store hoti hai
   - **`expire_date`:** Session expiry date (default 2 weeks)
3. Server browser ko cookie me sirf **`sessionid = xyz987abc123`** bhejta hai *(cookie me password ya `is_staff` nahi hota)*.

### Step B — Har Naye Route Par Middlewares Kaise Kaam Karti Hain?
**File:** `lostandfound_project/settings.py` (`MIDDLEWARE` lines 30 & 33)

Jab bhi browser koi naya URL route (`/manage/`, `/report/`, `/my-items/`) open karta hai, browser apne aap **`Cookie: sessionid=xyz987abc123`** header sath bhejta hai. View chalne se pehle Django ki **2 built-in middlewares** har request par chalti hain:

1. **`SessionMiddleware` (Line 30 — Pehle chalta hai):**
   - Cookie se `sessionid` padhta hai → `django_session` table se us `session_key` ki row nikal kar **`request.session`** ready karta hai.
2. **`AuthenticationMiddleware` (Line 33 — Uske turant baad chalta hai):**
   - `request.session` se **`_auth_user_id`** padhta hai → **`auth_user`** table se poora User record nikal kar **`request.user`** me set kar deta hai *(cookie na mile toh `AnonymousUser` set hota hai)*.

### Step C — Route Gatekeepers (Security Checks)
Ab jab `request.user` set ho gaya, har route apna check lagata hai:
- **Student/User Routes (`/report/`, `/my-items/`, `/account/delete/`):** `@login_required` check karta hai `request.user.is_authenticated` — `False` ho toh `/login/?next=...` par bhej deta hai.
- **Admin Routes (`/manage/...`, `/security/`):** `@user_passes_test(is_admin)` check karta hai `user.is_authenticated and (user.is_superuser or user.is_staff)` — Student aaye toh `/login/` par redirect!
- **Logout (`/logout/`):** `django_session` se session row delete ho jaati hai aur user logged out ho jaata hai.

---

## 6. Google Login (`/auth/firebase/`) — Complete Flow

**Files:** `templates/items/_firebase_oauth_button.html`, `items/firebase_auth.py`, `items/views.py` → `firebase_login_view`

1. **Frontend Popup:** Student `/login/` ya `/register/` par **"Continue with Google"** dabata hai → Firebase JS SDK Google popup kholta hai → Google ek verified **ID Token (JWT)** deta hai → `fetch('/auth/firebase/')` se backend par jaata hai.
2. **Backend Token Verify:** `verify_firebase_id_token(id_token)` (`firebase_auth.py`) token verify karke `email`, `name`, `uid` nikalta hai.
3. **Account Lookup / Creation (`get_or_create_user_from_firebase`):**
   - Pehle **`User.objects.filter(email__iexact=email).first()`** check karta hai:
   - **Rule 1 — Admin Email Blocked (`403`):** Agar us Google email se Admin account (`is_admin(user)`) mila → login **block**, error: *"This email is registered as a HeadOffice (Admin) account. Please log in using Admin username & password."*
   - **Rule 2 — First-Time Google Student (NO OTP Popup):** Agar email pehle se DB me nahi hai (`created = True`) → naya Student **`is_active = False`** ke sath banta hai + seedha **`StudentRegistrationRequest(status='PENDING')`** Admin panel ke paas chala jaata hai *(Google email pehle hi verify kar deta hai isliye alag Email OTP popup ki zaroorat nahi!)*.
   - **Rule 3 — Existing Student Account Reuse (No Duplicate):** Agar Student ne pehle manual account banaya tha aur same email se Google login kare, toh **naya account nahi banta** — wahi existing Student account milta hai!
   - **Rule 4 — Pending / Rejected Check:** Agar existing account abhi `PENDING` ya `REJECTED` hai (`not user.is_active`), toh Google login `403` error dikha kar rok deta hai.
   - **Rule 5 — Approved Active Student:** `login(request, user)` chalta hai → `django_session` + `sessionid` cookie mil jaati hai!

---

## 7. Redis Cache — Kya Hai, Kaise Kaam Karta Hai & Poora Flow

**Files:** `lostandfound_project/settings.py` (lines 128–149), `items/views.py` → `board_view` & `invalidate_board_cache()`

### A. Redis Kya Hai aur Kahan Chalta Hai?
- **Redis** ek **Server-Side In-Memory (RAM-based) Key-Value Store** hai.
- **Important Viva Point:** Redis user ke mobile/laptop me nahi, **backend SERVER ki RAM me chalta hai** (`redis://127.0.0.1:6379/1`) — isliye alag-alag devices (iPhone, Android, Laptop) se aane wale sabhi users ko usi shared Server Redis se super-fast data milta hai!

### B. Notice Board (`/`) Par Kaise Kaam Karta Hai?
1. **Cache Miss (Pehli Request par):**
   - Pehla student Notice Board (`/`) kholta hai → `board_view` `cache.get('board_items_default')` check karta hai → `None` milta hai.
   - Django SQLite DB se data fetch karke **Redis RAM** me 3 keys save kar deta hai:
     | Cache Key | Kya Store Hota Hai | Expiry Timeout |
     | :--- | :--- | :--- |
     | `board_items_default` | Default Notice Board ke latest 50 items | **60 Seconds** |
     | `board_categories` | Categories dropdown list | **300 Seconds (5 min)** |
     | `board_locations` | Campus Locations dropdown list | **300 Seconds (5 min)** |
2. **Cache Hit (Agli Requests par):**
   - Agle 60 seconds tak aane wale sabhi students ko **bina DB query chalaye** seedha Redis RAM se microsecond speed par response milta hai!
3. **Cache Invalidation (`invalidate_board_cache()`):**
   - Jab bhi koi naya item report hota hai, claim submit hota hai, handover execute hota hai, ya Admin koi item/category/location add/edit/delete karta hai — Django turant:
     ```python
     cache.delete_many(['board_items_default', 'board_categories', 'board_locations'])
     ```
     chala kar purana cache flush kar deta hai, taaki users ko kabhi purana data na dikhe!
4. **Crash-Proof Fallback:**
   - `settings.py` me `IGNORE_EXCEPTIONS = True` aur `LocMemCache` fallback configured hai — agar Redis server band bhi ho toh website bina crash hue chalti rehti hai.

---

## 8. Session Aur Cookie Ka Concept Project Me Kahan-Kahan Use Kiya Hai?

*(Agar Sir poochhein: "Pure project me `session` aur `cookie` kahan-kahan use hue hain?")*

| # | Kahan Use Hua Hai? | Session / Cookie Me Kya Store Hota Hai? | Files |
| :--- | :--- | :--- | :--- |
| **1** | **User & Admin Login Authentication** | Login karne par `django_session` table me `_auth_user_id` save hota hai aur browser me **`sessionid` cookie** jaati hai — har page par `AuthenticationMiddleware` isi se `request.user` set karta hai. Logout par session delete ho jaata hai. | `items/views.py` (`login_view`, `firebase_login_view`, `logout_view`), `settings.py` (`SessionMiddleware`, `AuthenticationMiddleware`) |
| **2** | **Student Registration Email OTP Popup** | Jab Student `/register/` form bharta hai, tab DB me user nahi banta — form data, `password_hash`, `6-digit OTP`, `expires_at` (10 min), aur `attempts` **`request.session['pending_student_reg']`** me store hota hai jab tak OTP verify na ho. | `items/views.py` (`register_view`, `student_register_verify_view`) |
| **3** | **Admin Registration Owner OTP** | `/register/admin/` par bhi naye Admin ka data, `6-digit OTP`, expiry aur wrong-attempt count **`request.session['pending_admin_reg']`** me save rehta hai jab tak Owner ka OTP verify na ho. | `items/views.py` (`admin_register_view`, `admin_register_verify_view`) |
| **4** | **Flash Alert Messages (`messages`)** | Redirect ke baad jo green/red alerts dikhte hain (jaise *"Welcome back"*, *"OTP sent"*, *"Handover completed"*), wo Django ke `MessageMiddleware` se session/cookie me temporarily save hokar agle page par dikhte hain. | `settings.py` (`MessageMiddleware`), all views & templates |
| **5** | **CSRF Security Protection** | Browser me **`csrftoken` cookie** save hoti hai aur har `POST` form (`{% csrf_token %}`) ya `fetch()` (`X-CSRFToken`) header ke sath match hoti hai taaki koi fake external website form submit na kar sake. | `settings.py` (`CsrfViewMiddleware`), `templates/items/_firebase_oauth_button.html`, all forms |

---

## 9. "Continue with Google" Click Karne Se End Tak Ka Poora Flow

**Files:** `templates/items/_firebase_oauth_button.html`, `items/firebase_auth.py`, `items/views.py` (`firebase_login_view`), `lostandfound_project/settings.py`

Jaise hi Student `/login/` ya `/register/` par **"Continue with Google"** button par click karta hai, step-by-step ye 7 cheezein hoti hain:

1. **Button Click → JavaScript Run (`signInWithFirebaseGoogle()`):**
   - `templates/items/_firebase_oauth_button.html` me button disable hota hai aur check hota hai ki `.env` me `FIREBASE_API_KEY` aur `FIREBASE_PROJECT_ID` configured hain (`firebaseEnabled`).
   - *(Note: `/login/` par agar **HeadOffice (Admin)** dropdown select ho, toh ye Google button hide rehta hai.)*
2. **Google Account Picker Popup:**
   - Firebase JS SDK `firebase.auth().signInWithPopup(provider)` chalata hai (`prompt: 'select_account'`), jisse official Google popup khulta hai.
   - Student apna Gmail account select karta hai → Google verify karke ek **signed JWT ID Token (`idToken`)** browser ko deta hai.
3. **Browser Se Django Server Ko Request (`fetch('/auth/firebase/')`):**
   - JavaScript CSRF token (`X-CSRFToken`) ke sath `POST /auth/firebase/` par JSON `{ "id_token": idToken }` bhejta hai.
4. **Backend Token Verification (`items/firebase_auth.py` → `verify_firebase_id_token`):**
   - `firebase_login_view` (`items/views.py`) ye token `verify_firebase_id_token()` ko deta hai.
   - Ye Firebase Admin SDK (`secrets/` JSON credentials ya Google public certificates) se check karta hai ki token asli hai aur hamare Firebase `projectId` ka hi hai, phir usme se **`email`**, **`name`**, aur **`uid`** nikalta hai.
5. **Account Lookup / Creation (`get_or_create_user_from_firebase`):**
   - Server database me **`User.objects.filter(email__iexact=email).first()`** se user dhoondhta hai:
     - **Pehle se hai (`created = False`):** Naya account nahi banta — wahi same account milta hai (chahe pehle manual register kiya ho!).
     - **Nahi hai (`created = True`):** Naya Student account **`is_active = False`** aur `set_unusable_password()` ke sath banta hai.
6. **4 Security & Approval Checks (`firebase_login_view`):**
   - **Check 1 — First-Time Google Student (`created = True`):** Koi Email OTP popup nahi aata (kyunki Google email already verify kar chuka hai) → seedha **`StudentRegistrationRequest(status='PENDING')`** aur `AuditEntry` banti hai, aur `403` JSON message dikhta hai: *"Registration request submitted via Google! You can log in once HeadOffice Admin approves your account."*
   - **Check 2 — Admin Email Blocked (`is_admin(user)`):** Agar wo Google email kisi **Admin** ka nikla → `403` error: *"This email is registered as a HeadOffice (Admin) account. Please log in using Admin username & password."*
   - **Check 3 — Pending / Disapproved Student (`not user.is_active`):** Agar account abhi `PENDING` hai ya Admin ne `REJECTED` kiya hai → `403` error me pending status ya Admin ka `rejection_reason` dikhta hai.
   - **Check 4 — Approved Active Student (`is_active = True`):** Sab pass!
7. **Session Cookie + Redirect (`/`):**
   - `login(request, user)` chalta hai → `django_session` me session save hota hai → browser ko **`sessionid` cookie** milti hai → backend `{ "success": true, "redirect_url": "/" }` bhejta hai → JavaScript `window.location.href = '/'` se Student ko Notice Board par le jaata hai!

---

## 10. Report Lost / Found Page (`/report/`) Ka Poora Flow

**Files:** `items/views.py` (`report_item_view`, `_attach_uploaded_photo`), `items/forms.py` (`ItemReportForm`), `items/models.py` (`Item`, `PrivateDetail`, `CustodyRecord`), `items/utils.py` (`strip_exif_and_resize`), `items/matching.py`, `templates/items/report_item.html`

Jab bhi koi user navbar me **"Report (<60s)"** (`/report/`) par click karta hai, shuru se end tak ye **6 steps** chalte hain:

### Step 1 — Login Guard (`@login_required`) & Form Pre-fill (`GET`)
1. Sabse pehle **`@login_required`** check karta hai ki user logged in hai ya nahi — bina login ke `/report/` kholne par seedha `/login/?next=/report/` par redirect ho jaata hai.
2. Logged-in user ke liye `report_item_view` automatically **`reporter_name`** aur **`reporter_contact`** (email) ko `request.user` se pre-fill kar deta hai.
3. **`reporter_contact`** ab strictly **`EmailField`** hai — agar koi phone number daale toh error aata hai: *"Enter a valid email address."*

### Step 2 — LOST vs FOUND Selection & Mandatory Private Details
- Form me user `item_type` (`LOST` ya `FOUND`), `title`, `category`, `location`, `event_date`, aur `description` bharta hai.
- **JavaScript (`togglePrivateSection()`) + Backend Validation (`ItemReportForm.clean()`):**
  - Agar **`LOST`** select hai → yellow **Private Ownership Verification Setup** box chhupa rehta hai.
  - Agar **`FOUND`** select hai → yellow box open hota hai aur teeno fields (**`secret_detail`**, **`verification_question`**, **`expected_answer`**) **mandatory** ho jaati hain (browser HTML `required` + server `ItemReportForm.clean()` dono se) — bina bhare Found report submit nahi ho sakti!

### Step 3 — Photo Upload + Live Preview + EXIF/GPS Privacy Strip
1. User photo ko file picker se choose kar sakta hai ya seedha clipboard se paste (`Ctrl+V` / `Cmd+V` → `photo_base64` fallback) kar sakta hai, aur screen par live preview dikhta hai.
2. `_attach_uploaded_photo()` photo ko `item.photo` par attach karta hai.
3. `item.save()` chalte hi **`strip_exif_and_resize()` (`items/utils.py`, Pillow library)** automatically photo se hidden camera/GPS **EXIF metadata hata deta hai** aur image ko max `1080x1080` clean JPEG (`_clean.jpg`) me save karta hai — taaki kisi student ki location leak na ho!

### Step 4 — Database Tables Me Save (`POST`)
- **`items_item` (`Item`):** Public details (`title`, `description`, `category`, `location`, `photo`, `reporter_user`, `status='REPORTED'`) save hoti hain.
- **Agar `FOUND` item hai toh 2 extra records aur bante hain:**
  1. **`items_privatedetail` (`PrivateDetail`):** `secret_detail`, `verification_question`, aur `expected_answer` alag table me save hote hain *(ye public Notice Board ya `/api/board/` par kabhi show nahi hote!)*.
  2. **`items_custodyrecord` (`CustodyRecord`):** Initial Campus Security Office Holding custody entry ban jaati hai.
- **`items_auditentry` (`AuditEntry`):** Report ka audit log save hota hai.

### Step 5 — Auto-Matching Engine + Email Alert (`items/matching.py`)
- Item save hote hi **`find_and_save_matches_for_item(item)`** automatically run hota hai (Category 35 + Keywords 35 + Location 20 + Date 10 = 100 pts).
- Agar opposite type ke item ke sath **`score >= 40`** mila:
  - **`items_matchsuggestion`** me match record save hota hai (`status='SUGGESTED'`).
  - Item status `MATCH_SUGGESTED` ho jaata hai.
  - **Lost item ke reporter ko automatically email alert** (`send_match_notification_to_lost_reporter`) chala jaata hai aur uske `/my-items/` dashboard par match dikhne lagta hai!

### Step 6 — Redis Cache Flush & Redirect (`/items/<id>/`)
- **`invalidate_board_cache()`** purana Redis/LocMem Notice Board cache delete karta hai taaki `/` par naya item turant dikhe.
- User ko success message (`"Item reported successfully!"`) ke sath naye item ke detail page (`/items/<id>/`) par redirect kar diya jaata hai.

---

## 11. Project Numbers Cheat-Sheet: Total Routes, Tables & Middlewares

*(Agar Viva me Sir seedha ginti poochhein, toh ye exact numbers aur list aap turant bata sakte ho!)*

---

### A. Total URL Routes = **40 Routes** (`39` App Routes + `1` Django Admin Route)
**Files:** `items/urls.py` (`39` routes) + `lostandfound_project/urls.py` (`admin/`)

| Group | Count | Routes |
| :--- | :---: | :--- |
| **Public & Student Flow** | **5** | `/`, `/items/<id>/`, `/report/`, `/items/<id>/claim/`, `/my-items/` |
| **Auth, OTP & Account** | **8** | `/login/`, `/logout/`, `/account/delete/`, `/register/`, `/register/verify/`, `/register/admin/`, `/register/admin/verify/`, `/auth/firebase/` |
| **Forgot / Reset Password** | **4** | `/forgot-password/`, `/forgot-password/done/`, `/reset/<uidb64>/<token>/`, `/reset/done/` |
| **Admin CRUD & Approvals (`/manage/`)** | **15** | `/manage/`, Student Requests (`3`), Category CRUD (`4`), Location CRUD (`4`), Item CRUD (`3`) |
| **HeadOffice Custody Desk (`/security/`)** | **4** | `/security/`, `/claims/<id>/handover/`, `/claims/<id>/<decision>/`, `/items/<id>/dispose/` |
| **Analytics & REST APIs** | **3** | `/analytics/`, `/api/board/`, `/api/items/<id>/matches/` |
| **Django Built-in Backend** | **1** | `/admin/` (`lostandfound_project/urls.py`) |

---

### B. Total Database Tables = **22 Tables** (`12` Custom + `10` Built-in)
**Database:** `db.sqlite3` (`items/models.py` + Django built-in apps)

1. **12 Custom Project Tables (`items/models.py`):**
   - `items_itemcategory`, `items_location`, `items_item`, `items_privatedetail`, `items_matchsuggestion`, `items_claim`, `items_verificationchallenge`, `items_custodyrecord`, `items_handover`, `items_disposalrecord`, `items_auditentry`, `items_studentregistrationrequest`
2. **10 Built-in Django System Tables:**
   - `auth_user`, `auth_group`, `auth_permission`, `auth_group_permissions`, `auth_user_groups`, `auth_user_user_permissions`, `django_session`, `django_migrations`, `django_content_type`, `django_admin_log`

---

### C. Total Middlewares = **7 Middlewares**
**File:** `lostandfound_project/settings.py` (`MIDDLEWARE` lines 28–36)

| # | Middleware | Kaam |
| :---: | :--- | :--- |
| **1** | `SecurityMiddleware` | HTTPS aur security headers handle karta hai |
| **2** | `SessionMiddleware` | `sessionid` cookie se `django_session` load karke `request.session` banata hai |
| **3** | `CommonMiddleware` | URL formatting (trailing slash wagairah) handle karta hai |
| **4** | `CsrfViewMiddleware` | Har `POST` request par CSRF token verify karta hai (fake requests se safety) |
| **5** | `AuthenticationMiddleware` | Session se `_auth_user_id` padh kar `auth_user` se `request.user` set karta hai |
| **6** | `MessageMiddleware` | Redirect ke baad flash alert messages (`messages`) dikhata hai |
| **7** | `XFrameOptionsMiddleware` | Clickjacking protection (site ko fake iframe me khulne se rokta hai) |




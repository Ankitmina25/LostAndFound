# My Project Module Presentation Script — Authentication & Admin Panel
### Project: Campus Lost & Found Portal (4-Member Group Project)

> **Kaise Use Karna Hai:** Ye script bilkul waise likhi hai jaise aap class me board/projector ke samne khade hokar apna part explain karoge. Har section ke aage wo exact file & page bhi diya hai jo aap screen par live dikha sakte ho.

---

## 🎤 1. Opening Introduction (Shuruat Kaise Karni Hai)

*"Good morning Sir/Ma'am and everyone. Hamare **4-member group** me hamara project **Campus Lost & Found Portal** hai. Baaki members ne public board, item reporting/matching aur analytics par kaam kiya, aur **is project me mera module tha:**"*
1. **Complete Login System** *(Normal Email/Username Login, Google OAuth, Session Management & Forgot Password)*
2. **Registration System** *(Student Approval Workflow, OTP-Protected Admin Registration & Account Deletion)*
3. **Complete Admin Main Panel** *(`/manage/` CRUD Portal, Student Request Approval aur `/security/` Custody & OTP Handover Desk)*

---

## 🧱 2. Sabse Pehle: Database & 2-Role Design (`auth_user`)

*(Screen par dikhao: `items/models.py` ya `/admin/auth/user/`)*

*"Sir, sabse pehle main batata hoon ki humne users aur admin ka data database me kaise design kiya hai:*
- *Hamare system me strictly **2 roles** hain: **Student** aur **HeadOffice (Admin)**.*
- *Humne dono ke liye alag-alag tables nahi banayi — dono Django ki built-in **`auth_user`** table me save hote hain.*
- *Us table ke 2 boolean columns — **`is_staff`** aur **`is_superuser`** — role decide karte hain:*
  - *Agar `is_staff = False` → toh wo **Student** hai.*
  - *Agar `is_staff = True` (ya `is_superuser = True`) → toh wo **HeadOffice Admin** hai.*
- *Iske alawa Student ke registration approval track karne ke liye maine **`StudentRegistrationRequest`** table (`items/models.py`) banayi hai, aur Claim ke secure handover ke liye **`Claim`** table me **`pickup_otp`** column add kiya hai."*

---

## 🔐 3. Login Page & Session Flow (`/login/`)

*(Screen par dikhao: `/login/` page, `templates/items/login.html`, aur `items/views.py` → `login_view`)*

### A. Normal Login + Role Security Check
*"Sir, jab koi `/login/` page par aata hai, toh top-right par ek role selector dropdown dikhta hai: **Student** ya **HeadOffice (Admin)**.*
1. *User apna **Email ya Username** aur **Password** daalta hai. Maine `login_view` ko aisa banaya hai ki user username se bhi login kar sake aur email se bhi (`User.objects.filter(email__iexact=identifier)`).*
2. *Django ka `authenticate()` function encrypted password check karta hai.*
3. ***Important Security Check:** Maine ek hidden field `login_role` lagayi hai. Agar koi dropdown me **HeadOffice (Admin)** select karke kisi **Student** ka email/password daalta hai, toh `login_view` usse turant block kar deta hai aur error dikhata hai — `'Access denied: This account is a Student account, not a HeadOffice (Admin) account.'`"*

### B. Session, Cookie & Middleware (Har Page Par Admin Kaise Pehchana Jaata Hai?)
*(Code reference: `lostandfound_project/settings.py` → `MIDDLEWARE` lines 30 & 33)*

*"Sir, jab login successful hota hai, toh `login(request, user)` function chalta hai:*
1. *Server database ki **`django_session`** table me 1 row banata hai: **`session_key`** (unique ID), **`session_data`** (jisme `_auth_user_id` save hota hai), aur **`expire_date`**.*
2. *Browser ko cookie me sirf **`sessionid`** (`session_key`) milta hai — usme password ya role nahi hota.*
3. *Jab Admin next page (jaise `/manage/`) kholta hai, toh **`settings.py`** me configured 2 built-in middlewares kaam karti hain:*
   - *Pehle **`SessionMiddleware`** cookie se `sessionid` padh kar `django_session` table se `request.session` load karta hai.*
   - *Uske baad **`AuthenticationMiddleware`** session se `_auth_user_id` nikal kar `auth_user` table se poora User object **`request.user`** me set kar deta hai — jisse views aur templates ko pata chalta hai ki user logged-in hai aur `is_staff` True hai ya False!"*

### C. Google Sign-In Protection (`/auth/firebase/`)
*(Files: `templates/items/_firebase_oauth_button.html`, `items/firebase_auth.py`, `items/views.py` → `firebase_login_view`)*

*"Sir, Student ease ke liye maine **Firebase Google OAuth** bhi integrate kiya hai:*
- *Jaise hi dropdown me **HeadOffice (Admin)** choose hota hai, JavaScript se **Continue with Google** button hide ho jaata hai — kyunki Admin sirf credentials se login karega.*
- *Agar Student login par koi aisa Google email choose kare jo kisi **Admin** ka hai, toh backend me `firebase_login_view` use `403` error dekar block kar deta hai.*
- *Aur agar Student ne pehle manual account banaya hai aur baad me same email se Google login kare, toh `email__iexact` check ki wajah se naya duplicate account nahi banta — wahi same account open hota hai!"*

### D. Forgot Password (`/forgot-password/`)
*(Files: `items/urls.py`, `templates/items/auth/`, `lostandfound_project/settings.py`)*

*"Sir, password bhool jaane par user `/forgot-password/` par apna email daalta hai. Django ka `PasswordResetView` ek unique secret token link generate karta hai aur **Gmail SMTP (`django.core.mail`)** ke through user ko email bhejta hai. Link par click karke user naya password set kar sakta hai."*

---

## 📝 4. Registration System & Account Security

*(Screen par dikhao: `/register/`, `/register/admin/`, aur `/account/delete/`)*

### A. Duplicate Email Protection (`items/forms.py` → `StudentRegisterForm.clean_email`)
*"Sir, by default Django sirf `username` unique rakhta hai, `email` nahi. Toh maine `StudentRegisterForm` me custom **`clean_email()`** validation likhi hai — ek baar kisi email se Student ya Admin account ban gaya, toh same email se dobara koi account nahi ban sakta."*

### B. Student Registration + Admin Approval Workflow (`/register/`)
*(Files: `items/views.py` → `register_view`, `items/models.py` → `StudentRegistrationRequest`)*

*"Sir, taaki koi fake ya unauthorized person login na kar sake, humne Student registration par **Admin Approval** lagaya hai:*
1. *Jab Student `/register/` par sign-up karta hai (ya first-time **Google Sign-In** karta hai), toh account **`is_active = False`** ke sath save hota hai aur **`StudentRegistrationRequest`** table me status **`PENDING`** chala jaata hai.*
2. *Jab tak Admin approve nahi karta, Student login nahi kar sakta — login karne par use pending status dikhta hai.*
3. *Jab Admin panel se approve karta hai tab `is_active = True` hota hai aur Student ke email par confirmation jaati hai."*

### C. OTP-Protected Admin Registration (`/register/admin/`)
*(Files: `items/views.py` → `admin_register_view`, `admin_register_verify_view`)*

*"Sir, koi bhi student khud ko Admin na bana le, isliye Admin registration par maine **2-Step Owner OTP Protection** banayi hai:*
1. *`/register/admin/` par form submit karte hi **account turant nahi banta** — form data aur ek **6-digit OTP** 10 minute ke liye session me store hota hai.*
2. *Wo 6-digit OTP **`django.core.mail`** se **HeadOffice Owner (`ankitmina2512@gmail.com`)** ke email par jaata hai.*
3. *`/register/admin/verify/` par jab Owner ka diya sahi OTP enter hota hai (max 5 attempts), **tabhi** `auth_user` me `is_staff = True` aur `is_superuser = True` ke sath Admin account create hota hai."*

### D. Student Delete Account (`/account/delete/`)
*(Files: `items/views.py` → `delete_account_view`, `templates/items/delete_account.html`, `templates/base.html`)*

*"Student ke profile dropdown me **Delete Account** option bhi hai. Confirm karne par student ke saare reported `Item`s, uske `Claim`s, aur `auth_user` record database se permanently delete ho jaate hain, `invalidate_board_cache()` se board refresh hota hai, aur user logout ho jaata hai. Admin accounts is page se self-delete nahi ho sakte."*

---

## 🛠️ 5. Admin Main Panel (`/manage/`) — Gatekeeper & CRUD Operations

*(Screen par dikhao: `/manage/` Dashboard aur ek-ek karke har CRUD page)*

### Step 1 — Gatekeeper (`@user_passes_test(is_admin)`)
*"Sir, maine ek helper function **`is_admin(user)`** banaya hai (`user.is_authenticated and (user.is_superuser or user.is_staff)`). Har Admin aur Custody view ke upar `@user_passes_test(is_admin)` decorator laga hai — agar koi Student URL type karke `/manage/` ya `/security/` kholne ki koshish kare, toh wo seedha `/login/` par redirect ho jaata hai."*

### Step 2 — Admin Dashboard (`/manage/` → `admin_dashboard_view`)
*"Login ke baad Admin `/manage/` par aata hai, jo hamara **Control Room** hai. Yahan dikhta hai:*
- ***Live Stat Cards:*** *Total Items, Categories, Locations, Pending Claims, Total Claims, aur Total Users.*
- ***Student Registration Requests Card:*** *Kitne naye students approval ke liye wait kar rahe hain (`pending_student_requests`).*
- ***Recently Reported Items (Latest 5)*** *aur ***System Audit Trail (Last 10 actions)*** — matlab kisne kab kya action liya."*

### Step 3 — Student Registration Requests (`/manage/student-requests/`)
*(Files: `student_request_list_view`, `student_request_approve_view`, `student_request_reject_view`, `templates/items/admin/student_request_list.html`)*

*"Yahan Admin naye registered students ki details (`username`, `email`, `date`) check karta hai:*
- ***Approve Button:*** *Click karte hi `user.is_active = True` hota hai, status `APPROVED` set hota hai, aur student ke email par **'Your Account is Approved — You Can Now Login!'** mail chala jaata hai.*
- ***Disapprove Button (Popup Modal):*** *Disapprove click karne par ek **Bootstrap Modal Popup** khulta hai jahan Admin rejection ka reason type karta hai. Submit karte hi status `REJECTED` save hota hai, user inactive rehta hai, reason student ko email hota hai, aur agar student login try kare toh wahi reason screen par dikhta hai."*

### Step 4 — Category CRUD (`/manage/categories/`)
*(Model: `ItemCategory`, Form: `CategoryForm`, Views: `category_list_view`, `category_create_view`, `category_edit_view`, `category_delete_view`)*

*"Admin yahan item categories (jaise Electronics, Wallets, Bags) manage karta hai:*
- ***Create & Update:*** `name`, `description`, aur **`retention_days`** (ye decide karta hai ki kitne din baad unclaimed found item Disposal Queue me jaayega).*
- ***Read:*** Saari categories aur har category me kitne items hain wo count dikhta hai.*
- ***Delete:*** Pehle `confirm_delete.html` par confirmation page aata hai, confirm karne par delete hota hai aur `invalidate_board_cache()` chalta hai."*

### Step 5 — Campus Location CRUD (`/manage/locations/`)
*(Model: `Location`, Form: `LocationForm`, Views: `location_list_view`, `location_create_view`, `location_edit_view`, `location_delete_view`)*

*"Same Create, Read, Update, Delete flow campus ki locations ke liye — jisme `name` (jaise Central Library) aur `campus_zone` (jaise Academic Block) configure hota hai."*

### Step 6 — Items CRUD (`/manage/items/`)
*(Model: `Item`, Form: `AdminItemEditForm`, Views: `admin_item_list_view`, `admin_item_edit_view`, `admin_item_delete_view`)*

*"Yahan Admin system ke saare Lost & Found items control karta hai:*
- ***Search & Filters:*** Keyword search (`q`), Type filter (`LOST`/`FOUND`), aur Status filter (`REPORTED`, `MATCH_SUGGESTED`, `CLAIM_PENDING`, `CLAIM_APPROVED`, `HANDED_OVER`, `DISPOSED`).*
- ***Edit (`AdminItemEditForm`):*** Admin item ki details ya status update kar sakta hai. Agar naya photo upload hota hai, toh **`Item.save()`** automatically Pillow library se **EXIF/GPS metadata strip** karta hai taaki privacy bani rahe.*
- ***Cache Invalidation:*** Item edit ya delete hote hi **`invalidate_board_cache()`** call hota hai taaki public Notice Board par purana cached data flush ho jaaye aur turant fresh data dikhe."*

---

## 🛡️ 6. HeadOffice Custody & OTP Handover Desk (`/security/`) + `admin.py`

*(Screen par dikhao: `/security/` page)*

1. **Claim Verification (`evaluate_claim_view`):**
   *"Jab koi Student kisi Found item par claim submit karta hai, Admin `/security/` par uska verification challenge answer check karta hai. **Approve** karne par server ek random 6-digit **`OTP-XXXXXX`** generate karke **`Claim.pickup_otp`** me save karta hai aur **Student ke email par bhej deta hai**."*
2. **OTP-Verified Handover (`execute_handover_view`):**
   *"Jab Student saman lene office aata hai, wo apna email wala OTP batata hai. Admin `/claims/<id>/handover/` par wo OTP enter karta hai. Server check karta hai: `entered_otp == claim.pickup_otp`. Agar galat OTP ho toh handover cancel ho jaata hai! Sahi OTP par optional proof photo ke sath `Handover`, `CustodyRecord`, aur `AuditEntry` save hote hain aur item `HANDED_OVER` mark ho jaata hai."*
3. **Disposal Queue (`dispose_item_view`):**
   *"Jo Found items apni category ke `retention_days` se zyada din tak unclaimed rahein (`item.is_aged_unclaimed`), wo yahan list hote hain aur Admin unhe `DISPOSED` mark kar sakta hai."*
4. **Django Built-in Backend (`items/admin.py` → `/admin/`):**
   *"Custom `/manage/` panel ke alawa maine `items/admin.py` me bhi saare **12 custom models** register kiye hain (`PrivateDetailInline` aur read-only `AuditEntryAdmin` ke sath), taaki superuser `/admin/` par direct database tables inspect kar sake."*

---

## 🎯 7. Viva Rapid-Fire Questions (Jo Sir Aapse Pooch Sakte Hain)

| Sir ka Sawal | Aapka Crisp Answer |
| :--- | :--- |
| **"Alag se Admin table kyun nahi banayi?"** | *"Sir, Django ki `auth_user` table me `is_staff` aur `is_superuser` columns pehle se hain. Unhi flags se Student (`False`) aur Admin (`True`) alag hote hain — redundant table ki zaroorat nahi padi."* |
| **"Student URL daal kar `/manage/` khol le toh?"** | *"Har admin/custody view par `@user_passes_test(is_admin)` laga hai. `is_staff` False hone par Django student ko turant `/login/` par redirect kar deta hai."* |
| **"Admin login par koi Student email daal de ya Google login kare toh?"** | *"Dono blocked hain. Login form par `login_role='admin'` Student credentials reject karta hai, aur `firebase_login_view` Admin email par Google OAuth block karta hai."* |
| **"Koi fake Student khud ko Admin register kar le toh?"** | *"Possible nahi hai — `/register/admin/` par account tab tak nahi banta jab tak Owner email (`ankitmina2512@gmail.com`) par gaya 6-digit OTP verify na ho."* |
| **"Admin edit/delete ke baad Notice Board par purana data kyun nahi dikhta?"** | *"Kyunki Notice Board Redis/LocMem cache me cached hota hai (`60s`), aur har Admin create/edit/delete ke baad `invalidate_board_cache()` purana cache delete kar deta hai."* |
| **"Database me aapke module se kaunsi tables judi hain?"** | *"Django ki built-in `auth_user` aur `django_session` ke sath hamari custom tables `StudentRegistrationRequest`, `ItemCategory`, `Location`, `Item`, `Claim` (`pickup_otp`), `CustodyRecord`, `Handover`, `DisposalRecord`, aur `AuditEntry`."* |

---

### 📂 Mere Module Ki Main Files (Quick Check)
- **Views (Login, Register, Approval, Admin CRUD, Custody):** `items/views.py`
- **Forms & Email Validation:** `items/forms.py`
- **Models & DB Schema:** `items/models.py`
- **Google OAuth Token & Account Merge:** `items/firebase_auth.py`
- **URL Routing:** `items/urls.py`
- **Django Backend Admin Panel:** `items/admin.py`
- **Settings (Middlewares, SMTP, Cache):** `lostandfound_project/settings.py`
- **HTML Templates:** `templates/base.html`, `templates/items/login.html`, `templates/items/register.html`, `templates/items/admin_register*.html`, `templates/items/delete_account.html`, `templates/items/admin/*.html`, `templates/items/security_dashboard.html`, `templates/items/execute_handover.html`

---

## 🔍 8. Deep-Dive Technical Flows (Agar Sir Depth Me Poochein)

### A. Redis Cache Kya Kaam Kar Raha Hai & Kaise Kaam Karta Hai?
*(Files: `lostandfound_project/settings.py` lines 128–149, `items/views.py` → `board_view` & `invalidate_board_cache`)*

*"Sir, **Redis** ek **In-Memory (RAM-based) Key-Value store** hai jo Notice Board ko super-fast banane ke liye use hota hai:*
1. **Configuration (`settings.py`):** Jab `USE_REDIS=True` hota hai, Django `django_redis.cache.RedisCache` (`redis://127.0.0.1:6379/1`) use karta hai. Aur agar Redis server band bhi ho, toh `IGNORE_EXCEPTIONS = True` aur `LocMemCache` fallback ki wajah se site crash nahi hoti.
2. **Cache Miss (Pehli Request par):** Jab pehla student Notice Board (`/`) kholta hai, `board_view` check karta hai `cache.get('board_items_default')`. Pehli baar ye `None` milta hai, toh Django SQLite database se latest 50 items, categories, aur locations fetch karta hai aur Redis RAM me save kar deta hai:
   - `board_items_default` → **60 seconds** ke liye
   - `board_categories` → **300 seconds (5 min)** ke liye
   - `board_locations` → **300 seconds (5 min)** ke liye
3. **Cache Hit (Agli Requests par):** Agle 60 seconds tak jitne bhi students `/` kholenge, unhe database query chalaye bina seedha **Redis RAM** se data serve ho jaata hai — DB load zero rehta hai.
4. **Cache Invalidation (`invalidate_board_cache()`):** Jaise hi koi naya item report hota hai, ya Admin koi Category/Location/Item add, edit, delete, ya handover karta hai, `invalidate_board_cache()` turant `cache.delete_many(['board_items_default', 'board_categories', 'board_locations'])` chala deta hai. Purana cache flush ho jaata hai aur agli request par fresh data dikhta hai."*

---

### B. Dropdown Me "Admin" Choose Karne Par Student Login Block Kaise Hota Hai?
*(Files: `templates/items/login.html` & `items/views.py` → `login_view`)*

*"Sir, agar sirf UI me dropdown rakh dete toh backend ko pata hi nahi chalta ki user ne Student select kiya ya HeadOffice (Admin). Isse maine Frontend + Backend dono ko jod kar achieve kiya hai:*
1. **Frontend (`templates/items/login.html`):**
   - Form ke andar ek **hidden input field** banayi hai: `<input type="hidden" name="login_role" id="loginRoleInput" value="student">`.
   - Jab user top-right dropdown (`#roleSelector`) me **HeadOffice (Admin)** choose karta hai, JavaScript function `autoFillRole('admin')` 2 kaam karta hai:
     1. `loginRoleInput.value = 'admin'` set karta hai (taaki ye POST form ke sath server par jaaye).
     2. Google Sign-In section (`#googleLoginContainer`) ko **hide (`display = 'none'`)** kar deta hai.
2. **Backend (`items/views.py` → `login_view`):**
   - Form submit hone par server `selected_role = request.POST.get('login_role')` padhta hai.
   - `authenticate()` se user verify hone ke baad server check lagata hai:
     ```python
     if selected_role == 'admin' and not is_admin(user):
         messages.error(request, "Access denied: This account is a Student account, not a HeadOffice (Admin) account.")
     ```
   - Kyunki Student ka `is_staff` aur `is_superuser` dono `False` hote hain, `is_admin(user)` `False` aata hai — toh **`login(request, user)` call hi nahi hota**, session nahi banta, aur screen par error aa jaata hai!"*

---

### C. User Ke Account (`/my-items/`) Me Match Suggestions Section Ka Flow
*(Files: `items/matching.py`, `items/notifications.py`, `items/views.py` → `report_item_view` & `my_items_view`, `templates/items/my_items.html`)*

*"Sir, jab koi Student apna Lost item report karta hai aur koi doosra student waisa Found item report karta hai, toh dono ko aapas me match karne aur Student ke dashboard par dikhane ka flow 4 steps me chalta hai:*
1. **Trigger (`report_item_view`):** Jaise hi `/report/` par koi naya `LOST` ya `FOUND` item save hota hai, `find_and_save_matches_for_item(item)` (`items/matching.py`) run hota hai.
2. **100-Point Scoring (`calculate_match_score`):** Ye engine opposite type ke active items (`REPORTED` / `MATCH_SUGGESTED`) ke sath 4 criteria par score nikalta hai:
   - **Category Match:** `35 pts` *(alag category ho toh seedha `0`)*
   - **Title + Description Keywords (`tokenize`):** up to `35 pts` *(stopwords hata kar common words match karta hai)*
   - **Location Proximity:** Exact same location par `20 pts`, same `campus_zone` par `10 pts`
   - **Date Proximity:** 3 din ke andar `10 pts`, 7 din ke andar `5 pts`
3. **Save + Email Alert (`score >= 40`):** Agar score `40` ya zyada hai, toh **`items_matchsuggestion`** table (`MatchSuggestion`) me record save hota hai (`status='SUGGESTED'`), item status `MATCH_SUGGESTED` hota hai, aur `send_match_notification_to_lost_reporter(match)` Lost reporter ko email alert bhejta hai.
4. **Student Dashboard Display (`/my-items/`):**
   - Jab Student login karke `/my-items/` (`my_items_view`) kholta hai, toh server uske saare `LOST` reports ke liye `MatchSuggestion.objects.filter(lost_item__in=lost_reports, status='SUGGESTED').order_by('-score')` query karta hai.
   - Template `templates/items/my_items.html` me **"Possible Matches Found for Your Lost Items!"** green card dikhta hai — jisme Lost Item, Matched Found Item, Location, **Match % badge**, aur direct **"Claim This Item"** button hota hai, jisse Student turant claim submit kar sakta hai!"*

---

### D. Admin (aur User) Forgot Password Ka Poora Flow (`/forgot-password/`)
*(Files: `items/urls.py` lines 37–51, `lostandfound_project/settings.py` lines 155–167, `templates/items/auth/`)*

*"Sir, Admin (ya Student) dono ka account ek hi `auth_user` table me hota hai, isliye dono ke liye Django ka built-in **4-Step Password Reset Flow** kaam karta hai — bina kisi extra custom token table ke:*

1. **Step 1 — Email Daalna (`/forgot-password/` → `PasswordResetView`):**
   - Login page par **"Forgot your password?"** click karne par `templates/items/auth/password_reset_form.html` khulta hai.
   - Admin apna registered **Email** daal kar submit karta hai.
   - Server `auth_user` table me check karta hai ki kya us email se koi active account hai (`is_active = True`).
2. **Step 2 — Secret Link Generate + Gmail SMTP Email (`/forgot-password/done/` → `PasswordResetDoneView`):**
   - Account milne par Django automatically **2 secret cheezein** banata hai:
     - **`uidb64`:** Admin ki User ID (`id`) ka Base64 encoded form.
     - **`token`:** Ek **One-Time Cryptographic Token** jo user ke current password hash aur `last_login` se banta hai (ek baar use hone ya password badalte hi ye token expire/invalid ho jaata hai).
   - `settings.py` me configured **Gmail SMTP (`smtp.gmail.com:587`, `EMAIL_USE_TLS=True`)** aur `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` (`.env`) ki madad se Django `password_reset_email.txt` template wala reset link Admin ke inbox me bhej deta hai aur screen par `password_reset_done.html` dikhata hai.
3. **Step 3 — Link Par Click + Naya Password Set Karna (`/reset/<uidb64>/<token>/` → `PasswordResetConfirmView`):**
   - Admin apne Gmail me aaye link par click karta hai.
   - Django `uidb64` aur `token` verify karta hai. Sahi hone par `password_reset_confirm.html` khulta hai jahan Admin 2 baar apna **Naya Password** daalta hai.
   - Django naye password ko **hash (encrypt)** karke `auth_user.password` column me update kar deta hai (aur `is_staff = True` / `is_superuser = True` waise ka waisa rehta hai!).
4. **Step 4 — Reset Complete (`/reset/done/` → `PasswordResetCompleteView`):**
   - Screen par `password_reset_complete.html` dikhta hai *"Password reset complete"* + **Login button**, jahan se Admin naye password ke sath login kar sakta hai!"*

> **Viva Tip:** Agar Sir poochhein *"Password reset token database me kaunsi table me save hota hai?"*, toh seedha bolna: *"Sir, ye database me alag table me save nahi hota — Django ka `default_token_generator` user ke existing password hash + timestamp + `SECRET_KEY` se cryptographic HMAC token banata hai, isliye password change hote hi purana link apne aap invalid ho jaata hai."*

---

## 🎓 9. Student Registration, Login, Google Auth & Delete Account Ka Poora Flow

*(Files: `items/views.py`, `items/forms.py`, `items/firebase_auth.py`, `items/models.py`, `templates/items/register.html`, `login.html`, `delete_account.html`)*

*"Sir, Admin ke sath-sath **Student** ka bhi Login & Registration flow maine hi banaya hai taaki dono roles securely alag rahein:"*

### A. Student Manual Registration (`/register/` → `register_view` + `student_register_verify_view`)
1. Student `/register/` page (`templates/items/register.html`) par apna **`username`**, **`email`**, aur **`password`** (2 baar) bharta hai.
2. **Duplicate, Pending & Re-Apply Check (`register_view` + `StudentRegisterForm.clean_email()`):**
   - **Pending hone par blocked:** Agar us username ya email ki ek request pehle se `PENDING` hai (jab tak Admin approve ya disapprove na kar de), toh student dobara request nahi bhej sakta — error dikhta hai: *"A registration request for this username or email is already pending Admin approval."*
   - **Active/Approved hone par blocked:** Agar email/username pehle se active Student ya Admin ke paas hai toh error dikhta hai: *"An account with this email already exists."*
   - **Disapproved (`REJECTED`) hone par Re-Apply allowed:** Agar Admin ne pehle request disapprove kar di thi, toh student same email/username se turant `/register/` par dobara submit kar sakta hai — OTP verify hote hi uska user update होकर status wapas `PENDING` ho jaata hai aur Admin ki list me phir se dikhne lagta hai!
3. **Email OTP Verification Popup (`/register/verify/`):**
   - Form submit hote hi **account ya Admin request turant nahi banti**!
   - Server ek **6-digit OTP** banakar `request.session['pending_student_reg']` me save karta hai aur student ke email par bhejta hai, aur `/register/` par **OTP Verification Popup Modal** (`#studentOtpModal`) open ho jaata hai.
   - Student jab popup me sahi OTP enter karta hai (`student_register_verify_view`, max 5 attempts, 10 min validity), **tabhi** `auth_user` me `is_active = False` ke sath account aur **`StudentRegistrationRequest(status='PENDING')`** request Admin panel ke paas jaati hai!

### B. Student First-Time Google Registration (`/auth/firebase/` → `firebase_login_view`)
1. Student `/login/` ya `/register/` par **"Continue with Google"** dabata hai → Firebase popup se ID Token aata hai → `verify_firebase_id_token()` verify karta hai.
2. `get_or_create_user_from_firebase()` check karta hai ki kya ye email pehle se `auth_user` me hai (`email__iexact`):
   - **Agar naya student hai (`created = True`):** `is_active = False` ke sath account banta hai + `StudentRegistrationRequest(status='PENDING')` banta hai, aur `403` JSON message dikhta hai ki Admin approval ke baad login kar paoge. *(Same manual flow!)*
   - **Agar pehle se manual student account hai (`created = False`):** Naya account nahi banta — wahi existing account use hota hai!
   - **Agar Admin email nikle:** Google login turant block (`403`) ho jaata hai.

### C. Admin Approval / Disapproval (`/manage/student-requests/`)
1. Admin dashboard se `/manage/student-requests/` kholta hai jahan sabhi pending students dikhte hain.
2. **Approve:** Admin **Approve** dabata hai → `user.is_active = True`, `status = 'APPROVED'`, aur Student ko Gmail SMTP se email jaati hai: *"Your Account is Approved — You Can Now Login!"*
3. **Disapprove (Modal Popup):** Admin **Disapprove** dabata hai → Popup modal me `rejection_reason` type karta hai → `status = 'REJECTED'`, `user.is_active` `False` rehta hai, aur wahi reason Student ko email ho jaata hai.

### D. Student Login (`/login/` → `login_view`)
1. Login page par default role **Student** selected rehta hai (`login_role = 'student'`). Agar is dropdown par koi **Admin** ka email/password daalta hai, toh login block ho jaata hai (`"Access denied: This account is a HeadOffice (Admin) account..."`).
2. Student apna **Username ya Email** aur **Password** daalta hai (ya **Continue with Google** use karta hai):
   - **Pending hone par:** Warning dikhti hai: *"Your account is pending HeadOffice Admin approval."*
   - **Rejected hone par:** Error dikhta hai: *"Your registration request was disapproved by Admin. Reason: ..."*
   - **Approved hone par (`is_active = True`):** `login(request, user)` chalta hai → `django_session` table me session save hota hai → browser ko `sessionid` cookie milti hai → Student `/` Notice Board par aa jaata hai!
3. Login ke baad Student `/report/`, `/my-items/`, `/items/<id>/claim/`, `/analytics/`, `/forgot-password/` sab access kar sakta hai — lekin `/manage/` aur `/security/` par jaane par `@user_passes_test(is_admin)` use `/login/` par bhej deta hai.

### E. Student Delete Account (`/account/delete/` → `delete_account_view`)
1. Student profile dropdown → **"Delete Account"** par click karta hai (`templates/items/delete_account.html`).
2. Confirm karne par server us student ke saare **`Claim`s**, saare reported **`Item`s**, `invalidate_board_cache()` (taaki board par purana cache na rahe), aur **`auth_user`** + **`StudentRegistrationRequest`** record DB se permanently delete kar deta hai aur user ko logout karke `/` par bhej deta hai.




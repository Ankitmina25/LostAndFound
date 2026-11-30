# Admin Module — Complete Class Presentation Script
### Campus Lost & Found System

> **Isko ek simple kahani (story) ki tarah padho.** Aaj presentation me aap bilkul isi 4-Part order me step-by-step bol sakte ho.

---

## 🟢 PART 1: Admin Login, Session, Google Login & Forgot Password

### Step 1 — Pehle Samjho: Database Me Data Save Kahan Hota Hai?
*"Sir, hamare system me sirf **2 roles** hain: **Student** aur **HeadOffice (Admin)**. Dono ka data Django ki built-in **`auth_user`** table me save hota hai — alag se koi Admin table nahi banayi hai."*

- **`username`** — Login naam (jaise `admin` ya `Ankit25`)
- **`email`** — User ka email
- **`password`** — Encrypted (hashed) form me save hota hai, koi padh nahi sakta
- **`is_staff`** & **`is_superuser`** — **Yahi dono switch decide karte hain:**
  - `True` = **HeadOffice (Admin)**
  - `False` = **Student**

---

### Step 2 — Admin Login Page (`/login/`) Par Kya Hota Hai?
**Files:** `templates/items/login.html`, `items/views.py` → `login_view`

1. Login page par ek role dropdown hai: **Student** vs **HeadOffice (Admin)** (hidden field `login_role` form ke sath server par jaata hai).
2. User apna **Email ya Username** aur **Password** daal kar submit karta hai.
3. Server `authenticate()` se `auth_user` table me password check karta hai.
4. **Role Security Check:** Agar user ne **HeadOffice (Admin)** select kiya hai aur kisi **Student** ka email/password daala hai, toh `login_view` login **block** kar deta hai aur error dikhata hai:
   > *"Access denied: This account is a Student account, not a HeadOffice (Admin) account."*
5. Agar credentials sahi hain aur role match karta hai, toh `login(request, user)` chalta hai.

---

### Step 3 — Session & Cookie: Server Ko Har Page Par Kaise Pata Chalta Hai?
*"Sir, login hone ke baad `login()` function **cinema ticket** ki tarah kaam karta hai:"*
1. Server database ki **`django_session`** table me ek unique **Session ID** save karta hai (jisme user ki ID store hoti hai).
2. Browser ko ek **`sessionid` cookie** milti hai.
3. Agli baar jab Admin `/manage/` ya `/security/` kholta hai, browser apne aap wo `sessionid` cookie server ko bhejta hai — server use padhkar pehchan leta hai ki ye Admin hai.

---

### Step 4 — Google Sign-In (`/auth/firebase/`) & Admin Protection
**Files:** `templates/items/_firebase_oauth_button.html`, `items/firebase_auth.py`, `items/views.py` → `firebase_login_view`

1. User **"Continue with Google"** dabata hai → Firebase Google popup se **ID Token** aata hai.
2. `firebase_auth.py` Google ke servers se us token ko verify karta hai.
3. **Admin Safety Check:** Agar us Google email se pehle se koi **Admin** account bana hai (`is_admin(user)`), toh `firebase_login_view` Google login **block (`403`)** kar deta hai aur error dikhata hai:
   > *"This email is registered as a HeadOffice (Admin) account. Please log in using Admin username & password."*
4. Agar Student email hai, toh login karke `sessionid` cookie de deta hai.

---

### Step 5 — Forgot Password (`/forgot-password/`)
**Files:** `items/urls.py`, `templates/items/auth/`, `lostandfound_project/settings.py`

1. User `/forgot-password/` par apna registered email daalta hai.
2. Django ka built-in `PasswordResetView` ek **secret token link** banata hai aur **Gmail SMTP (`django.core.mail`)** se email bhejta hai.
3. User link (`/reset/<uidb64>/<token>/`) par click karke naya password set karta hai, jo `auth_user` me encrypted save ho jaata hai.

---

## 🟡 PART 2: Registration (Student vs OTP Admin) & Delete Account

### Step 6 — Student Registration (`/register/`) + Duplicate Email Check
**Files:** `items/forms.py` → `StudentRegisterForm`, `items/views.py` → `register_view`

- Student `username`, `email`, aur `password` bharta hai.
- **`clean_email()` Check:** Agar wo email pehle se kisi Student ya Admin account me use ho chuka hai (case-insensitive), toh form error dekar rok deta hai:
  > *"An account with this email already exists. Please use a different email."*
- Naya email hone par `auth_user` me `is_staff = False` ke sath account banta hai aur user login ho jaata hai.
- **Student Delete Account (`/account/delete/`):** Student apne profile dropdown se **"Delete Account"** par jaakar confirm karke apna account permanently delete kar sakta hai (`delete_account_view`). Admin accounts yahan se self-delete nahi ho sakte.

---

### Step 7 — Admin Registration (`/register/admin/`) — 2-Step OTP Security
**Files:** `items/views.py` → `admin_register_view`, `admin_register_verify_view`, `templates/items/admin_register.html`, `templates/items/admin_register_verify.html`

*"Sir, koi bhi student khud ko Admin na bana le, isliye Admin registration par OTP protection hai:"*
1. Applicant `/register/admin/` par form bharta hai (yahan bhi duplicate email block hota hai).
2. Submit karne par **account turant nahi banta** — data aur ek **6-digit OTP** 10 minute ke liye session (`pending_admin_reg`) me save hota hai.
3. Wo 6-digit OTP **`django.core.mail`** se **Owner ke email (`ankitmina2512@gmail.com`)** par jaata hai.
4. `/register/admin/verify/` par jab sahi OTP daala jaata hai (max 5 tries), **tabhi** `auth_user` me `is_staff = True` aur `is_superuser = True` ke sath Admin account banta hai.

---

## 🔵 PART 3: Admin Access & CRUD Operations (`/manage/`)

### Step 8 — Gatekeeper (`@user_passes_test(is_admin)`)
**File:** `items/views.py` → `is_admin`
- Har Admin aur Custody page ke upar `is_admin` check laga hai (`user.is_authenticated and (user.is_superuser or user.is_staff)`).
- Agar koi Student URL daal kar `/manage/` ya `/security/` kholne ki koshish kare, toh seedha `/login/` par bhej diya jaata hai.

---

### Step 9 — Admin Dashboard (`/manage/`) — Control Room
**Files:** `items/views.py` → `admin_dashboard_view`, `templates/items/admin/dashboard.html`

Admin login ke baad `/manage/` par poore system ka overview dekhta hai:
- **Total Counts:** Total `Item`, `ItemCategory`, `Location`, `Claim`, `User`, aur pending claims.
- **Recent Items:** Latest 5 lost/found items.
- **Recent Audits:** Last 10 actions (`AuditEntry` table) — kisne kab kya badla.

---

### Step 10 — Category CRUD (`/manage/categories/`)
**Files:** `items/models.py` → `ItemCategory`, `items/forms.py` → `CategoryForm`, `items/views.py` → `category_*_view`, `templates/items/admin/category_list.html`, `confirm_delete.html`

- **Create (`/manage/categories/create/`):** `name`, `description`, aur `retention_days` (kitne din unclaimed saman rakhna hai) save karta hai.
- **Read (`/manage/categories/`):** Saari categories aur unke item counts dikhte hain.
- **Update (`/manage/categories/<pk>/edit/`):** Naam, description, ya `retention_days` edit kar sakte hain.
- **Delete (`/manage/categories/<pk>/delete/`):** Pehle `confirm_delete.html` par confirmation maangta hai, fir DB se delete karta hai.

---

### Step 11 — Campus Location CRUD (`/manage/locations/`)
**Files:** `items/models.py` → `Location`, `items/forms.py` → `LocationForm`, `items/views.py` → `location_*_view`, `templates/items/admin/location_list.html`

- Campus ki jagahon (`name` jaise *Central Library*, aur `campus_zone` jaise *Academic Block*) ko **Create, Read, Update, Delete** karne ke liye same CRUD flow.

---

### Step 12 — Items CRUD (`/manage/items/`)
**Files:** `items/models.py` → `Item`, `items/forms.py` → `AdminItemEditForm`, `items/views.py` → `admin_item_*_view`, `templates/items/admin/item_list.html`, `item_edit.html`

- **Read + Search & Filter (`admin_item_list_view`):** Search box (`q`), Type filter (`LOST`/`FOUND`), aur `status` filter se kisi bhi item ko turant dhoondhna.
- **Update (`admin_item_edit_view`):** Title, description, category, location, event date, status, ya photo edit karna.
  - **Privacy Strip:** Naya photo upload karne par `_attach_uploaded_photo()` + `Item.save()` Pillow library se photo ki hidden GPS/camera **EXIF details** hata dete hain aur resize karte hain.
  - **Cache Refresh:** Save hote hi `invalidate_board_cache()` chalta hai taaki public notice board par turant updated data dikhe.
- **Delete (`admin_item_delete_view`):** Confirmation page ke baad spam/galat item delete karta hai aur board cache clear karta hai.

---

## 🟣 PART 4: HeadOffice Custody & Handover Desk (`/security/`)

**Files:** `items/views.py` → `security_dashboard_view`, `evaluate_claim_view`, `execute_handover_view`, `dispose_item_view`, `templates/items/security_dashboard.html`, `execute_handover.html`

### Step 13 — Claim Review & Email Pickup OTP (`evaluate_claim_view`)
1. Jab koi Student kisi **FOUND** item par claim karta hai (`/items/<id>/claim/`) aur verification question ka jawab deta hai, toh wo `/security/` desk par aata hai.
2. Admin jawab check karke **Approve** ya **Reject** karta hai.
3. **Approve hote hi:**
   - Server ek unique **`OTP-XXXXXX`** generate karta hai aur `Claim.pickup_otp` me save karta hai.
   - Wahi **Pickup OTP Student ke email par bheja jaata hai** (`django.core.mail`).

### Step 14 — Secure OTP Verification & Handover (`execute_handover_view`)
1. Student HeadOffice aata hai aur apna email wala **OTP** Admin ko batata hai.
2. Admin `/claims/<id>/handover/` page par wo OTP daalta hai (aur optional proof photo upload karta hai).
3. **Server Verify Karta Hai:** `entered_otp == claim.pickup_otp`:
   - **Galat OTP:** Handover cancel ho jaata hai aur error dikhta hai!
   - **Sahi OTP:** `Handover` record + `CustodyRecord` + `AuditEntry` save hota hai, item `HANDED_OVER` mark hota hai, aur board cache refresh hota hai.

### Step 15 — Disposal Queue (`dispose_item_view`)
- Jo FOUND items apni category ke `retention_days` se zyada din tak unclaimed rahein (`item.is_aged_unclaimed`), wo **Disposal Queue** me dikhte hain. Admin unhe `DISPOSED` mark karke `DisposalRecord` me log kar deta hai.

---

## 📋 Quick Viva Reference (Files + 21 DB Tables)

### A. Kaunsa Code Kahan Hai?
| Cheez | File |
|:---|:---|
| Login, Google Block, Logout, Delete Account | `items/views.py` (`login_view`, `firebase_login_view`, `delete_account_view`) |
| Student & OTP Admin Registration | `items/views.py` (`register_view`, `admin_register_view`, `admin_register_verify_view`) |
| Role Gatekeeper & Admin CRUD | `items/views.py` (`is_admin`, `admin_dashboard_view`, `category_*_view`, `location_*_view`, `admin_item_*_view`) |
| Custody Desk, OTP Email & Handover | `items/views.py` (`security_dashboard_view`, `evaluate_claim_view`, `execute_handover_view`, `dispose_item_view`) |
| Forms & Duplicate Email Check | `items/forms.py` (`StudentRegisterForm`, `CategoryForm`, `LocationForm`, `AdminItemEditForm`) |
| Google Token Verification | `items/firebase_auth.py` |
| Database Models (11 Custom Tables) | `items/models.py` |
| URLs & Forgot Password | `items/urls.py` |
| Templates (Auth, Admin CRUD, Custody) | `templates/items/`, `templates/items/admin/`, `templates/items/auth/` |

### B. Database me Total 21 Tables (11 Custom + 10 Built-in)
- **11 Custom Tables (`items/models.py`):** `items_itemcategory`, `items_location`, `items_item`, `items_privatedetail`, `items_matchsuggestion`, `items_claim` *(includes `pickup_otp`)*, `items_verificationchallenge`, `items_custodyrecord`, `items_handover`, `items_disposalrecord`, `items_auditentry`.
- **10 Built-in Django Tables (`migrate` se automatic):** `auth_user` *(Student & Admin)*, `auth_group`, `auth_permission`, `auth_group_permissions`, `auth_user_groups`, `auth_user_user_permissions`, `django_session`, `django_migrations`, `django_content_type`, `django_admin_log`.
- **1-Line Viva Definitions:**
  - **Model vs Migration:** *Model* table ka Python blueprint hota hai (`models.py`), aur *Migration* usse DB me tables banane ki step-by-step file (`makemigrations` → `migrate`).
  - **ORM:** *Object-Relational Mapping* Python code (`Item.objects.filter(...)`) ko SQL me badalta hai taaki raw SQL na likhna pade.

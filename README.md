# 🎓 Campus Lost & Found System (Track P: Python + Django + MySQL)

A secure, mobile-friendly Campus Lost & Found web application with private identifying details for ownership verification, automated matching, and supervised security handover.

---

## 🌟 Key Features & Design Architecture

1. **Private Identifying Details (Core Security Mechanism)**:
   - When someone reports a **Found** item, they record identifying markings (e.g. unique stickers, serial numbers, wallpapers) in a separate `PrivateDetail` model.
   - **Structural Leak Prevention**: Private details are strictly separated from public item models and views. The public board and API structurally omit them.
   - **Verification Challenge**: Claimants must answer a challenge question based on these hidden details before custody is released.

2. **Automated Match Engine**:
   - Calculates match confidence scores based on Category, Title & Description keyword overlap, Campus Location proximity, and Date proximity.
   - Generates match suggestions automatically upon item creation.

3. **Supervised Security Handover**:
   - Security personnel review claimant answers, approve/reject claims, and execute supervised handover with OTP/Signature and proof photo.
   - Auditable custody chain trail.

4. **Ageing & Disposal Queue**:
   - Items unclaimed past category retention periods (e.g., 30 days) automatically appear in the disposal/donation queue.

5. **Exif Stripping for Privacy**:
   - Uses Pillow (`PIL`) to automatically strip camera & GPS metadata from uploaded photos before saving to protect student privacy.

---

## 🚀 Quick Start (Running Locally)

### 1. Activate Virtual Environment
```bash
source venv/bin/activate
```

### 2. Run Database Migrations
```bash
python manage.py migrate
```

### 3. Load Demo Seed Data
```bash
python manage.py seed_data
```

### 4. Start Development Server
```bash
python manage.py runserver
```
Visit **http://127.0.0.1:8000/** in your browser!

---

## 🗄️ MySQL Database Setup (Optional / Configurable)

By default, the project works immediately with SQLite fallback so you can run it without any setup.
To connect to your **MySQL Server**:

1. Open `.env` (or copy from `.env.example`).
2. Update the values:
   ```ini
   USE_MYSQL=True
   DB_NAME=lostandfound_db
   DB_USER=root
   DB_PASSWORD=your_password
   DB_HOST=127.0.0.1
   DB_PORT=3306
   ```
3. Create the database in MySQL:
   ```sql
   CREATE DATABASE lostandfound_db CHARACTER SET utf8mb4;
   ```
4. Run migrations:
   ```bash
   python manage.py migrate
   python manage.py seed_data
   ```

---

## 👥 Demo Accounts

| Role | Username | Password | Access / Purpose |
| :--- | :--- | :--- | :--- |
| **Security Officer** | `security_guard` | `guard123` | Security Dashboard, Verification Review, Supervised Handover, Disposal Queue |
| **Student** | `rahul_sharma` | `student123` | Report lost/found items, claim items, view personal items |
| **Administrator** | `admin` | `admin123` | Django Admin portal (`/admin/`), Category & Location management |

---

## 🧪 Running Security & Core Unit Tests

To run the automated tests (verifying that private details never leak on the public board, matching engine works, and security permissions are enforced):

```bash
python manage.py test items
```

All 6 test suites cover:
- Public board HTML & JSON API response leakage prevention across all item states.
- Public detail view security.
- Matching engine score calculation.
- Challenge question verification.
- Handover permission restrictions.
- Unclaimed item ageing calculation.

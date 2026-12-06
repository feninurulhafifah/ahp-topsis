import os
import json
import math
from datetime import datetime, timezone, timedelta
from io import BytesIO

from dotenv import load_dotenv
from flask import (
    Flask, render_template, request, redirect, url_for, session, flash,
    abort, Response
)
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import text, or_
from werkzeug.security import generate_password_hash, check_password_hash

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

# Load variabel dari .env
load_dotenv()

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", os.urandom(24).hex())

# --- Konfigurasi Database (Neon / PostgreSQL) ---
DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL belum diset di Environment Variable")

# SQLAlchemy versi baru wajib menggunakan awalan 'postgresql://'
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql+psycopg2://", 1)

# Neon pooler kadang butuh sslmode=require
if "sslmode=" not in DATABASE_URL:
    DATABASE_URL += "?sslmode=require"
    
app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
    "pool_pre_ping": True,   # cek koneksi mati (pooler Supabase sering putus)
    "pool_recycle": 300,     # recycle koneksi tiap 5 menit
}

db = SQLAlchemy(app)

WIB = timezone(timedelta(hours=7))

@app.template_filter("wib")
def to_wib(dt, fmt="%d/%m/%Y, %H:%M"):
    if dt is None:
        return ""
    # Nilai dari database tidak punya info timezone, anggap UTC
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(WIB).strftime(fmt)

# --- Model User ---
class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(255), unique=True, nullable=False, index=True)
    password = db.Column(db.String(255), nullable=False)
    is_admin = db.Column(db.Boolean, default=False, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f"<User {self.email}>"

class Assessment(db.Model):
    __tablename__ = "assessments"

    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(
        db.Integer,
        db.ForeignKey("users.id"),
        nullable=False
    )
    recommended_alternative = db.Column(
        db.String(100),
        nullable=False
    )
    results_json = db.Column(db.JSON, nullable=False)
    created_at = db.Column(
        db.DateTime,
        default=datetime.utcnow
    )

    user = db.relationship("User", backref="assessments")

class AssessmentAnswer(db.Model):
    __tablename__ = "assessment_answers"

    id = db.Column(db.Integer, primary_key=True)
    assessment_id = db.Column(
        db.Integer,
        db.ForeignKey("assessments.id"),
        nullable=False
    )
    alternative = db.Column(db.String(100), nullable=False)
    criterion = db.Column(db.String(100), nullable=False)
    score = db.Column(db.Integer, nullable=False)

class Criteria(db.Model):
    __tablename__ = "criteria"
    id = db.Column(db.Integer, primary_key=True)
    nama_kriteria = db.Column(db.String(100), nullable=False)
    bobot = db.Column(db.Float, nullable=False)
    tipe = db.Column(db.String(20), nullable=False)

ALTERNATIVES = [
    "Artificial Intelligence",
    "Software Development",
    "Computer Network"
]

CRITERIA = [
    "MINAT",
    "KETERTARIKAN TEKNOLOGI",
    "PENGALAMAN / PROJECT",
    "ORIENTASI KARIER"
]

def get_weights():
    """Mengambil bobot kriteria dari database Supabase secara dinamis."""
    try:
        criteria = Criteria.query.all()
        # Mengubah list of objects menjadi dictionary {nama_kriteria: bobot}
        return {c.nama_kriteria: c.bobot for c in criteria}
    except Exception as e:
        # Fallback jika tabel belum siap atau error
        print(f"Error ambil bobot: {e}")
        return {
            "MINAT": 0.52,
            "KETERTARIKAN TEKNOLOGI": 0.20,
            "PENGALAMAN / PROJECT": 0.20,
            "ORIENTASI KARIER": 0.08
        }

def calculate_topsis(matrix):
    # Normalisasi
    normalized = {
        alt: {} for alt in ALTERNATIVES
    }

    for criterion in CRITERIA:

        denominator = math.sqrt(sum(
            matrix[alt][criterion] ** 2
            for alt in ALTERNATIVES
        ))

        if denominator == 0:
            raise ValueError("Nilai normalisasi tidak valid.")

        for alt in ALTERNATIVES:
            normalized[alt][criterion] = (
                matrix[alt][criterion] / denominator
            )

    # Normalisasi terbobot
    weighted = {
        alt: {} for alt in ALTERNATIVES
    }

    for alt in ALTERNATIVES:
        for criterion in CRITERIA:
            weighted[alt][criterion] = (
                normalized[alt][criterion]
                * WEIGHTS[criterion]
            )

    # Solusi ideal positif dan negatif
    ideal_positive = {}
    ideal_negative = {}

    for criterion in CRITERIA:

        values = [
            weighted[alt][criterion]
            for alt in ALTERNATIVES
        ]

        ideal_positive[criterion] = max(values)
        ideal_negative[criterion] = min(values)

    # Menghitung jarak dan nilai preferensi
    results = {}

    for alt in ALTERNATIVES:

        d_positive = math.sqrt(sum(
            (weighted[alt][c] - ideal_positive[c]) ** 2
            for c in CRITERIA
        ))

        d_negative = math.sqrt(sum(
            (weighted[alt][c] - ideal_negative[c]) ** 2
            for c in CRITERIA
        ))

        total = d_positive + d_negative

        ci = d_negative / total if total else 0

        results[alt] = {
            "d_positive": round(d_positive, 6),
            "d_negative": round(d_negative, 6),
            "preference": round(ci, 6)
        }

    ranking = sorted(
        results.items(),
        key=lambda x: x[1]["preference"],
        reverse=True
    )

    for rank, (alt, result) in enumerate(ranking, 1):
        result["rank"] = rank

    return {
        "results": results,
        "ranking": [
            {"alternative": alt, **result}
            for alt, result in ranking
        ],
        "recommended": ranking[0][0]
    }

BULAN_ID = [
    "JANUARI", "FEBRUARI", "MARET", "APRIL", "MEI", "JUNI",
    "JULI", "AGUSTUS", "SEPTEMBER", "OKTOBER", "NOVEMBER", "DESEMBER",
]


def tanggal_indonesia(dt):
    """Tanggal WIB dengan nama bulan Indonesia, mis. '13 NOVEMBER 2026'."""
    if dt is None:
        return ""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    d = dt.astimezone(WIB)
    return f"{d.day} {BULAN_ID[d.month - 1]} {d.year}"


# --- Inisialisasi tabel ---
def _ensure_is_admin_column():
    """create_all() tidak menambah kolom ke tabel yang sudah ada,
    jadi tambahkan kolom is_admin sendiri bila belum ada (Supabase
    maupun SQLite lokal)."""
    try:
        from sqlalchemy import inspect as _inspect
        cols = [c["name"] for c in _inspect(db.engine).get_columns("users")]
        if "is_admin" not in cols:
            db.session.execute(text(
                "ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE"
            ))
            db.session.commit()
    except Exception:
        db.session.rollback()
        app.logger.exception("Gagal menambah kolom is_admin.")


def _ensure_admin_account():
    """Pastikan ada minimal satu akun admin.

    - Bila ADMIN_EMAIL di .env cocok dengan pengguna yang sudah ada,
      pengguna itu dijadikan admin.
    - Bila belum ada admin sama sekali, buat akun admin awal dari
      ADMIN_EMAIL / ADMIN_PASSWORD (.env), atau bawaan
      admin@nusaputra.ac.id / admin123 bila tidak diisi.
      SEGERA ganti password akun ini sesudah login pertama.
    """
    try:
        if User.query.filter_by(is_admin=True).first() is not None:
            return
        admin_email = os.getenv("ADMIN_EMAIL", "admin@nusaputra.ac.id")
        admin_password = os.getenv("ADMIN_PASSWORD", "admin123")
        admin = User.query.filter_by(email=admin_email).first()
        if admin:
            admin.is_admin = True
        else:
            admin = User(
                name="Administrator",
                email=admin_email,
                password=generate_password_hash(admin_password),
                is_admin=True,
            )
            db.session.add(admin)
        db.session.commit()
        app.logger.warning(
            "Akun admin disiapkan: %s — ganti password default bila memakai akun ini.",
            admin_email,
        )
    except Exception:
        db.session.rollback()
        app.logger.exception("Gagal menyiapkan akun admin.")


with app.app_context():
    db.create_all()
    _ensure_is_admin_column()
    _ensure_admin_account()

def save_pending_assessment():
    pending = session.get("pending_assessment")

    if not pending or "user_id" not in session:
        return redirect(url_for("login"))

    try:
        assessment = Assessment(
            user_id=session["user_id"],
            recommended_alternative=pending["recommended"],
            results_json={
                "matrix": pending["matrix"],
                "results": pending["results"],
                "ranking": pending["ranking"],
                "recommended": pending["recommended"]
            }
        )

        db.session.add(assessment)
        db.session.flush()

        # Simpan jawaban pengguna
        for alt in ALTERNATIVES:
            for criterion in CRITERIA:
                db.session.add(AssessmentAnswer(
                    assessment_id=assessment.id,
                    alternative=alt,
                    criterion=criterion,
                    score=pending["matrix"][alt][criterion]
                ))

        db.session.commit()

        # Hapus hasil sementara setelah berhasil disimpan
        session.pop("pending_assessment", None)

        return redirect(url_for(
            "result",
            assessment_id=assessment.id
        ))

    except Exception:
        db.session.rollback()
        app.logger.exception("Gagal menyimpan hasil kuesioner.")

        flash("Gagal menyimpan hasil. Silakan coba kembali.", "error")
        return redirect(url_for("login"))

# --- Routes ---
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")

        if not email or not password:
            flash("Email dan password wajib diisi.", "error")
            return redirect(url_for("login"))

        user = User.query.filter_by(email=email).first()

        if user and check_password_hash(user.password, password):
            # Bila ADMIN_EMAIL di .env cocok dengan akun ini, jadikan admin.
            admin_email = os.getenv("ADMIN_EMAIL")
            if admin_email and user.email == admin_email and not user.is_admin:
                user.is_admin = True
                db.session.commit()

            session["user_id"] = user.id
            session["user_name"] = user.name
            session["user_email"] = user.email
            session["is_admin"] = bool(user.is_admin)

            flash(f"Selamat datang, {user.name}!", "success")

            # Cek apakah ada hasil quiz sementara
            if session.get("pending_assessment"):
                return save_pending_assessment()

            return redirect(url_for("dashboard"))

        flash("Email atau password salah.", "error")
        return redirect(url_for("login"))

    return render_template("login.html")

@app.route("/register", methods=["POST"])
def register():
    name = request.form.get("name", "").strip()
    email = request.form.get("email", "").strip().lower()
    password = request.form.get("password", "")

    if not name or not email or not password:
        flash("Semua field wajib diisi.", "error")
        return redirect(url_for("login"))

    if len(password) < 6:
        flash("Password minimal 6 karakter.", "error")
        return redirect(url_for("login"))

    if User.query.filter_by(email=email).first():
        flash("Email sudah terdaftar. Silakan login.", "error")
        return redirect(url_for("login"))

    new_user = User(
        name=name,
        email=email,
        password=generate_password_hash(password),
    )

    try:
        db.session.add(new_user)
        db.session.commit()
    except Exception as e:
        db.session.rollback()
        flash(f"Terjadi kesalahan saat registrasi: {e}", "error")
        return redirect(url_for("login"))

    # Langsung login otomatis: sesudah daftar tidak perlu mengetik
    # email/password lagi. Kalau ada hasil quiz sementara, simpan
    # lalu masuk ke dashboard untuk melihat nilainya.
    session["user_id"] = new_user.id
    session["user_name"] = new_user.name
    session["user_email"] = new_user.email
    session["is_admin"] = False

    flash(f"Registrasi berhasil! Selamat datang, {new_user.name}!", "success")

    if session.get("pending_assessment"):
        return save_pending_assessment()

    return redirect(url_for("dashboard"))

# @app.route("/dashboard")
# def dashboard():
#     if "user_id" not in session:
#         flash("Silakan login terlebih dahulu.", "error")
#         return redirect(url_for("login"))

#     return f"""
#     <h1>Dashboard AHP TOPSIS</h1>
#     <p>Halo, {session['user_name']} ({session['user_email']})!</p>
#     <p>Anda berhasil login.</p>

#     <a href="{url_for('quiz')}">Mulai Kuesioner</a>

#     <br><br>
#     <a href="{url_for('logout')}">Logout</a>
#     """

def dashboard_context(latest=None):
    """Konteks lengkap untuk dashboard.html."""
    assessments = (
        Assessment.query
        .filter_by(user_id=session["user_id"])
        .order_by(Assessment.created_at.desc())
        .all()
    )

    if latest is None:
        latest = assessments[0] if assessments else None

    parts = session["user_name"].split()
    initials = "".join(p[0] for p in parts[:2]).upper() or "?"

    pie = []
    pie_gradient = ""
    if latest:
        ranking = latest.results_json["ranking"]
        total = sum(r["preference"] for r in ranking)
        pie_colors = {
            "Artificial Intelligence": "#F189C0",
            "Software Development": "#01612D",
            "Computer Network": "#000000",
        }
        if total <= 0:
            shares = [1 / len(ranking)] * len(ranking)
        else:
            shares = [r["preference"] / total for r in ranking]
        start = 0.0
        parts = []
        for r, share in zip(ranking, shares):
            end = start + share * 360
            color = pie_colors.get(r["alternative"], "#888888")
            pie.append({
                "alternative": r["alternative"],
                "rank": r["rank"],
                "preference": r["preference"],
                "share_pct": round(share * 100, 1),
                "color": color,
            })
            parts.append(f"{color} {start:.1f}deg {end:.1f}deg")
            start = end
        pie_gradient = "conic-gradient(" + ", ".join(parts) + ")"

    return dict(
        user_name=session["user_name"],
        user_email=session["user_email"],
        initials=initials,
        is_admin=session.get("is_admin", False),
        latest=latest,
        assessments=assessments,
        alternatives=ALTERNATIVES,
        criteria=CRITERIA,
        weights=get_weights(), # <-- UBAH BAGIAN INI MENJADI get_weights()
        pie=pie,
        pie_gradient=pie_gradient,
    )


@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        flash("Silakan login terlebih dahulu.", "error")
        return redirect(url_for("login"))

    return render_template(
        "dashboard.html",
        **dashboard_context(),
    )

@app.route("/quiz")
def quiz():
    # Kuesioner sudah digabung ke halaman utama (index.html, #kuesioner).
    # Route lama dipertahankan supaya bookmark/link lama tetap jalan.
    return redirect(url_for("index") + "#kuesioner")


@app.route("/submit-questionnaire", methods=["POST"])
def submit_questionnaire():
    try:
        answers = json.loads(
            request.form.get("answers_json", "[]")
        )

        if not isinstance(answers, list) or len(answers) != 12:
            raise ValueError("Jawaban harus berjumlah 12.")

        matrix = {
            alt: {} for alt in ALTERNATIVES
        }

        for answer in answers:
            alt = answer.get("alternative")
            criterion = answer.get("criterion")
            score = answer.get("score")

            if alt not in ALTERNATIVES:
                raise ValueError("Alternatif tidak valid.")

            if criterion not in CRITERIA:
                raise ValueError("Kriteria tidak valid.")

            if type(score) is not int or score not in range(1, 6):
                raise ValueError("Skor harus 1 sampai 5.")

            if criterion in matrix[alt]:
                raise ValueError("Jawaban ganda ditemukan.")

            matrix[alt][criterion] = score

        # Pastikan seluruh jawaban lengkap
        for alt in ALTERNATIVES:
            if len(matrix[alt]) != 4:
                raise ValueError("Jawaban belum lengkap.")

        # Hitung TOPSIS
        result = calculate_topsis(matrix)

        # Simpan hasil sementara di session
        session["pending_assessment"] = {
            "matrix": matrix,
            **result
        }

        # Alur: buka web -> index -> quiz dulu di index.
        # - Sudah login: langsung simpan dan masuk dashboard; nilainya
        #   langsung tampil (dashboard memakai konteks lengkap).
        # - Belum login: arahkan ke halaman login/register dulu; hasil
        #   baru disimpan saat pengguna login atau daftar, lalu masuk
        #   dashboard untuk melihat nilainya.
        if "user_id" in session:
            return save_pending_assessment()

        flash(
            "Kuesioner berhasil diselesaikan. Silakan login untuk melihat hasil.",
            "success"
        )
        return redirect(url_for("login"))

    except (ValueError, TypeError, KeyError, json.JSONDecodeError) as e:
        flash(f"Terjadi kesalahan pada jawaban: {e}", "error")
        return redirect(url_for("index") + "#kuesioner")

    except Exception:
        app.logger.exception("Gagal memproses kuesioner.")
        flash("Terjadi kesalahan saat memproses kuesioner.", "error")
        return redirect(url_for("index") + "#kuesioner")


# @app.route("/result/<int:assessment_id>")
# def result(assessment_id):

#     if "user_id" not in session:
#         return redirect(url_for("login"))

#     assessment = Assessment.query.filter_by(
#         id=assessment_id,
#         user_id=session["user_id"]
#     ).first_or_404()

#     return render_template(
#         "result.html",
#         assessment=assessment,
#         ranking=assessment.results_json["ranking"],
#         recommended=assessment.recommended_alternative
#     )

@app.route("/dashboard/<int:assessment_id>")
def result(assessment_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    assessment = Assessment.query.filter_by(
        id=assessment_id,
        user_id=session["user_id"]
    ).first_or_404()

    # Tampilkan assessment ini sebagai "latest", dengan konteks dashboard
    # yang lengkap (profil, riwayat, bobot) — sama seperti /dashboard.
    return render_template(
        "dashboard.html",
        **dashboard_context(latest=assessment),
    )


def _get_assessment_for_user(assessment_id):
    """Assessment yang boleh dilihat/diunduh: milik sendiri, atau
    assessment siapa pun bila yang meminta adalah admin."""
    if "user_id" not in session:
        return None
    assessment = Assessment.query.get_or_404(assessment_id)
    if assessment.user_id != session["user_id"] and not session.get("is_admin"):
        abort(404)
    return assessment


@app.route("/hasil/<int:assessment_id>")
def receipt(assessment_id):
    """Kwitansi 'HASIL TES' (tampilan layar, bisa dicetak)."""
    assessment = _get_assessment_for_user(assessment_id)
    if assessment is None:
        flash("Silakan login terlebih dahulu.", "error")
        return redirect(url_for("login"))

    return render_template(
        "receipt.html",
        assessment=assessment,
        user=assessment.user,
        ranking=assessment.results_json["ranking"],
        tanggal=tanggal_indonesia(assessment.created_at),
        kembali_admin=request.args.get("kembali") == "admin",
    )


# --- Kwitansi HASIL TES sebagai PDF (ReportLab, tanpa library lain) ---
_PDF_NAVY = HexColor("#0A1A2F")
_PDF_INK = HexColor("#0A1A2F")
_PDF_MUTED = HexColor("#5A6472")
_PDF_LINE = HexColor("#D8DEE6")
_PDF_WHITE = HexColor("#FFFFFF")


def _pdf_text(c, text, x, y, font="Helvetica", size=10, color=_PDF_INK):
    c.setFont(font, size)
    c.setFillColor(color)
    c.drawString(x, y, text)


def _pdf_text_right(c, text, x, y, font="Helvetica", size=10, color=_PDF_INK):
    c.setFont(font, size)
    c.setFillColor(color)
    c.drawRightString(x, y, text)


def _pdf_text_center(c, text, x, y, font="Helvetica", size=10, color=_PDF_INK):
    c.setFont(font, size)
    c.setFillColor(color)
    c.drawCentredString(x, y, text)


def build_receipt_pdf(assessment, user):
    """Bangun PDF kwitansi 'HASIL TES' mengikuti desain contoh
    (latar navy, kartu putih, judul besar, tabel hasil)."""
    ranking = assessment.results_json["ranking"]
    recommended = assessment.recommended_alternative
    tanggal = tanggal_indonesia(assessment.created_at)

    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    c.setTitle(f"HASIL TES - {user.name}")
    W, H = A4

    # Latar navy penuh
    c.setFillColor(_PDF_NAVY)
    c.rect(0, 0, W, H, stroke=0, fill=1)

    # Kartu putih
    x0, y0, x1, y1 = 34, 34, W - 34, H - 34
    c.setFillColor(_PDF_WHITE)
    c.roundRect(x0, y0, x1 - x0, y1 - y0, 16, stroke=0, fill=1)

    # Dekorasi navy yang menjorok dari tepi kartu (seperti contoh)
    c.setFillColor(_PDF_NAVY)
    for tx in (250, 282):  # dua lidah di tepi atas
        c.roundRect(tx, y1 - 14, 18, 30, 9, stroke=0, fill=1)
    c.roundRect(x0 - 14, H * 0.55, 28, 64, 8, stroke=0, fill=1)  # kiri
    for ty in (H * 0.72, H * 0.65):  # dua lidah di tepi kanan
        c.roundRect(x1 - 14, ty, 28, 18, 9, stroke=0, fill=1)
    c.roundRect(W / 2 - 40, y0 - 14, 80, 28, 8, stroke=0, fill=1)  # bawah

    # Judul besar + tanda bintang
    _pdf_text(c, "HASIL", 72, H - 128, "Helvetica-Bold", 44)
    _pdf_text(c, "TES", 72, H - 174, "Helvetica-Bold", 44)
    cx, cy = 262, H - 138
    c.setStrokeColor(_PDF_NAVY)
    c.setLineWidth(7)
    c.setLineCap(1)
    for angle in (0, 45, 90, 135):
        rad = math.radians(angle)
        c.line(cx - 17 * math.cos(rad), cy - 17 * math.sin(rad),
               cx + 17 * math.cos(rad), cy + 17 * math.sin(rad))

    # Keterangan penerbit + tanggal (kanan atas)
    _pdf_text_right(c, "Universitas Nusa Putra", W - 72, H - 108,
                    "Helvetica", 8.5, _PDF_MUTED)
    _pdf_text_right(c, "Teknik Informatika", W - 72, H - 122,
                    "Helvetica", 8.5, _PDF_MUTED)
    _pdf_text_right(c, tanggal, W - 72, H - 148,
                    "Helvetica-Bold", 10.5)

    # Telah Diterima Dari / Nama / Hasil Konsentrasi
    _pdf_text(c, "Telah Diterima Dari :", 72, H - 252, "Helvetica-Bold", 11)
    _pdf_text(c, "sokin.com", 262, H - 252, "Helvetica", 11)
    for label, value, y in (
        ("Nama", user.name, H - 292),
        ("Hasil Konsentrasi", recommended, H - 324),
    ):
        _pdf_text(c, label, 170, y, "Helvetica", 11)
        _pdf_text(c, ":", 305, y, "Helvetica", 11)
        shown = value if len(value) <= 34 else value[:31] + "..."
        _pdf_text(c, shown, 325, y, "Helvetica", 11)
        c.setStrokeColor(_PDF_LINE)
        c.setLineWidth(0.7)
        c.line(325, y - 5, W - 72, y - 5)

    # Tabel hasil perangkingan
    _pdf_text(c, "Hasil Perangkingan:", 72, H - 388, "Helvetica-Bold", 11)
    tx0, tx1 = 72, W - 72
    c_no, c_alt, c_hasil = tx0, tx0 + 56, tx0 + 256
    top = H - 408
    c.setFillColor(_PDF_NAVY)
    c.rect(tx0, top - 30, tx1 - tx0, 30, stroke=0, fill=1)
    _pdf_text_center(c, "No.", c_no + 28, top - 20,
                     "Helvetica-Bold", 10.5, _PDF_WHITE)
    _pdf_text_center(c, "Alternatif", (c_alt + c_hasil) / 2, top - 20,
                     "Helvetica-Bold", 10.5, _PDF_WHITE)
    _pdf_text_center(c, "Hasil", (c_hasil + tx1) / 2, top - 20,
                     "Helvetica-Bold", 10.5, _PDF_WHITE)
    y = top - 30
    for r in ranking:
        y -= 34
        _pdf_text_center(c, str(r["rank"]), c_no + 28, y + 12,
                         "Helvetica", 10.5)
        _pdf_text(c, r["alternative"], c_alt + 12, y + 12,
                  "Helvetica", 10.5)
        hasil = ("Peringkat %d  —  %s"
                 % (r["rank"], ("%.3f" % r["preference"]).replace(".", ",")))
        _pdf_text_center(c, hasil, (c_hasil + tx1) / 2, y + 12,
                         "Helvetica", 10.5)
        c.setStrokeColor(_PDF_LINE)
        c.setLineWidth(0.7)
        c.line(tx0, y, tx1, y)
    # Baris Hasil Konsentrasi (pengganti baris Total di contoh)
    y -= 30
    c.setFillColor(_PDF_NAVY)
    c.rect(tx0, y, tx1 - tx0, 30, stroke=0, fill=1)
    _pdf_text(c, "Hasil Konsentrasi", c_alt + 12, y + 11,
              "Helvetica-Bold", 10.5, _PDF_WHITE)
    _pdf_text_center(c, recommended, (c_hasil + tx1) / 2, y + 11,
                     "Helvetica-Bold", 10.5, _PDF_WHITE)

    # Catatan
    _pdf_text(c, "Catatan:", 72, 122, "Helvetica-Bold", 10)
    _pdf_text(c, "Hasil tes telah dihitung dengan metode AHP-TOPSIS", 72, 106,
              "Helvetica", 9, _PDF_MUTED)
    _pdf_text(c, "dan dinyatakan sah.", 72, 92,
              "Helvetica", 9, _PDF_MUTED)
    _pdf_text_center(
        c, "Dokumen ini dibuat otomatis oleh SPK Konsentrasi Keahlian.",
        W / 2, 58, "Helvetica", 7.5, _PDF_MUTED)

    c.showPage()
    c.save()
    return buf.getvalue()


@app.route("/dashboard/<int:assessment_id>/unduh")
def download_result(assessment_id):
    """Unduh hasil quiz sebagai PDF kwitansi 'HASIL TES'."""
    assessment = _get_assessment_for_user(assessment_id)
    if assessment is None:
        flash("Silakan login terlebih dahulu.", "error")
        return redirect(url_for("login"))

    pdf = build_receipt_pdf(assessment, assessment.user)
    safe_name = "".join(
        ch if ch.isalnum() else "_" for ch in assessment.user.name
    ).strip("_") or "user"
    filename = f"Hasil-Tes-{safe_name}-{assessment.id}.pdf"
    return Response(
        pdf,
        mimetype="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _admin_assessments_query(q, rekomendasi):
    """Query hasil tes untuk dashboard admin dan unduh Excel,
    dengan filter yang sama (cari nama/email + konsentrasi)."""
    query = (
        Assessment.query
        .join(User, Assessment.user_id == User.id)
        .order_by(Assessment.created_at.desc())
    )
    if rekomendasi in ALTERNATIVES:
        query = query.filter(
            Assessment.recommended_alternative == rekomendasi)
    if q:
        like = f"%{q}%"
        query = query.filter(or_(
            User.name.ilike(like),
            User.email.ilike(like),
        ))
    return query


# @app.route("/admin")
# def admin():
#     """Dashboard admin: semua hasil tes dari semua pengguna."""
#     if "user_id" not in session:
#         flash("Silakan login terlebih dahulu.", "error")
#         return redirect(url_for("login"))
#     if not session.get("is_admin"):
#         flash("Halaman ini hanya untuk admin.", "error")
#         return redirect(url_for("dashboard"))

#     q = request.args.get("q", "").strip()
#     rekomendasi = request.args.get("rekomendasi", "").strip()

#     assessments = _admin_assessments_query(q, rekomendasi).all()

#     total_users = User.query.count()
#     total_assessments = Assessment.query.count()
#     dist = {
#         alt: Assessment.query.filter_by(
#             recommended_alternative=alt).count()
#         for alt in ALTERNATIVES
#     }
#     terpopuler = max(dist, key=dist.get) if total_assessments else "-"

#     return render_template(
#         "admin.html",
#         user_name=session["user_name"],
#         assessments=assessments,
#         total_users=total_users,
#         total_assessments=total_assessments,
#         dist=dist,
#         terpopuler=terpopuler,
#         alternatives=ALTERNATIVES,
#         q=q,
#         rekomendasi=rekomendasi,
#     )

# Pastikan di atas sudah import model Criteria
# from models import Criteria (atau sesuaikan dengan struktur Anda)

@app.route("/admin", methods=["GET", "POST"])
def admin():
    """Dashboard admin: statistik, tabel hasil, dan kelola bobot."""
    if "user_id" not in session:
        flash("Silakan login terlebih dahulu.", "error")
        return redirect(url_for("login"))
    if not session.get("is_admin"):
        flash("Halaman ini hanya untuk admin.", "error")
        return redirect(url_for("dashboard"))

    # --- Logika Update Bobot AHP (Jika form di-submit) ---
    if request.method == "POST":
        minat = float(request.form.get("minat", 0))
        teknologi = float(request.form.get("teknologi", 0))
        proyek = float(request.form.get("proyek", 0))
        karir = float(request.form.get("karir", 0))
        
        total = minat + teknologi + proyek + karir
        
        if round(total, 2) != 1.00:
            flash("Gagal! Total bobot harus sama dengan 1.00 (100%).", "error")
        else:
            try:
                # Update ke database Supabase
                c_minat = Criteria.query.filter_by(nama_kriteria="MINAT").first()
                c_tekno = Criteria.query.filter_by(nama_kriteria="KETERTARIKAN TEKNOLOGI").first()
                c_proyek = Criteria.query.filter_by(nama_kriteria="PENGALAMAN / PROJECT").first()
                c_karir = Criteria.query.filter_by(nama_kriteria="ORIENTASI KARIER").first()
                
                if c_minat: c_minat.bobot = minat
                if c_tekno: c_tekno.bobot = teknologi
                if c_proyek: c_proyek.bobot = proyek
                if c_karir: c_karir.bobot = karir
                
                db.session.commit()
                flash("Bobot AHP berhasil diperbarui!", "success")
            except Exception as e:
                db.session.rollback()
                flash(f"Terjadi kesalahan database: {e}", "error")
        
        return redirect(url_for("admin"))

    # --- Logika Tampilan (GET) ---
    q = request.args.get("q", "").strip()
    rekomendasi = request.args.get("rekomendasi", "").strip()
    
    assessments = _admin_assessments_query(q, rekomendasi).all()

    total_users = User.query.count()
    total_assessments = Assessment.query.count()
    dist = {
        alt: Assessment.query.filter_by(recommended_alternative=alt).count()
        for alt in ALTERNATIVES
    }
    terpopuler = max(dist, key=dist.get) if total_assessments else "-"
    
    # Ambil data bobot terbaru dari database untuk ditampilkan di form
    weights = get_weights()

    return render_template(
        "admin.html",
        user_name=session["user_name"],
        assessments=assessments,
        total_users=total_users,
        total_assessments=total_assessments,
        dist=dist,
        terpopuler=terpopuler,
        weights=weights,  # <-- Kirim bobot ke HTML
    )

@app.route("/admin/unduh-excel")
def download_excel():
    """Unduh semua hasil tes sebagai file Excel (.xlsx).

    Mengikuti filter yang sedang aktif di dashboard admin
    (?q= dan ?rekomendasi=), jadi admin bisa mengunduh hasil
    yang sudah disaring bila perlu.
    """
    if "user_id" not in session:
        flash("Silakan login terlebih dahulu.", "error")
        return redirect(url_for("login"))
    if not session.get("is_admin"):
        flash("Halaman ini hanya untuk admin.", "error")
        return redirect(url_for("dashboard"))

    q = request.args.get("q", "").strip()
    rekomendasi = request.args.get("rekomendasi", "").strip()
    assessments = _admin_assessments_query(q, rekomendasi).all()

    wb = Workbook()
    ws = wb.active
    ws.title = "Hasil Tes"
    headers = [
        "No.",
        "Nama",
        "Email",
        "Hasil Konsentrasi",
        "Artificial Intelligence (Ci)",
        "Software Development (Ci)",
        "Computer Network (Ci)",
        "Tanggal (WIB)",
    ]
    ws.append(headers)
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="0A1A2F")

    for i, a in enumerate(assessments, start=1):
        ci = {r["alternative"]: r["preference"]
              for r in a.results_json["ranking"]}
        ws.append([
            i,
            a.user.name,
            a.user.email,
            a.recommended_alternative,
            ci.get("Artificial Intelligence", 0),
            ci.get("Software Development", 0),
            ci.get("Computer Network", 0),
            to_wib(a.created_at, "%d/%m/%Y, %H:%M"),
        ])
        for col in (5, 6, 7):  # kolom Ci: tiga angka di belakang koma
            ws.cell(row=i + 1, column=col).number_format = "0.000"

    widths = [6, 22, 30, 22, 26, 26, 24, 18]
    for col, width in enumerate(widths, start=1):
        ws.column_dimensions[
            ws.cell(row=1, column=col).column_letter
        ].width = width

    buf = BytesIO()
    wb.save(buf)
    return Response(
        buf.getvalue(),
        mimetype=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
        headers={
            "Content-Disposition":
                'attachment; filename="Semua-Hasil-Tes.xlsx"'
        },
    )


@app.route("/logout")
def logout():
    session.clear()
    flash("Anda telah logout.", "success")
    return redirect(url_for("login"))

@app.route("/health")
def health():
    """Cek koneksi database."""
    try:
        db.session.execute(text("SELECT 1"))
        return {"status": "ok", "db": "connected"}
    except Exception as e:
        return {"status": "error", "db": str(e)}, 500

if __name__ == "__main__":
    app.run(debug=True)

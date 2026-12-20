# database.py
"""Lapisan data NutriScale SPPG — SQLite di data/nutriscale.db + media di data/media/."""

import io
import shutil
import sqlite3
import sys
import uuid
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

import pandas as pd
from PIL import Image

BASE_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
_BUNDLE = Path(getattr(sys, "_MEIPASS", BASE_DIR))
DATA_DIR = BASE_DIR / "data"
MEDIA_DIR = DATA_DIR / "media"
LOGO_DIR = MEDIA_DIR / "logos"
SUHU_DIR = MEDIA_DIR / "suhu"
OMPRENG_DIR = MEDIA_DIR / "ompreng"
DB_PATH = DATA_DIR / "nutriscale.db"
DB_LAMA = BASE_DIR / "nutriscale.db"
CSV_CANDIDATES = (BASE_DIR / "nutrition.csv", BASE_DIR / "dataset" / "nutrition.csv",
                  _BUNDLE / "dataset" / "nutrition.csv")

# Kolom mikro (nama kolom DB -> label). Urutan sesuai kolom CSV TKPI.
MICRO_COLS = ("serat", "kalsium", "besi", "seng", "natrium", "kalium", "vit_a", "vit_c")
CSV_MICRO_IDX = {"serat": 12, "kalsium": 14, "besi": 16, "natrium": 17, "kalium": 18,
                 "seng": 20, "vit_a": 21, "vit_c": 27}

# (kelompok, energi, protein, lemak, karbo, serat, keterangan) — acuan ZAT GIZI PER PORSI MAKAN (30–35% AKG harian).
AKG_SEED = [
    ("Porsi Kecil (TK–SD 1–3)", 450.0, 15.0, 15.0, 65.0, 8.0, "±30% AKG harian anak TK–SD awal"),
    ("Porsi Besar (SD 4–6–SMA)", 650.0, 22.0, 22.0, 95.0, 11.0, "±30–35% AKG harian anak SD akhir–SMA"),
    ("Balita", 350.0, 12.0, 12.0, 50.0, 6.0, "±30% AKG harian balita"),
    ("Ibu Hamil/Menyusui", 800.0, 30.0, 25.0, 110.0, 13.0, "±35% AKG harian ibu hamil/menyusui"),
    ("KEBUTUHAN TK/PAUD/TK LB", 480.0, 10.5, 13.5, 66.0, 6.6, "30% AKG harian 4–6 th"),
    ("KEBUTUHAN SD/MI/SDLB KELAS 1–3", 555.0, 14.7, 15.0, 78.0, 7.8, "30% AKG harian 7–9 th"),
    ("KEBUTUHAN SD/MI/SDLB KELAS 4–6 (10–12 TH)", 630.0, 16.8, 18.0, 87.0, 9.0, "30% AKG harian 10–12 th"),
    ("KEBUTUHAN SMP/MTS/SMPLB (13–15 TH)", 720.0, 18.0, 21.0, 105.0, 10.2, "30% AKG harian 13–15 th"),
    ("KEBUTUHAN SMA/SMK/MA/SMALB (16–18 TH)", 795.0, 22.5, 22.5, 120.0, 11.1, "30% AKG harian 16–18 th"),
]

# Baris evaluasi AKG di bawah TOTAL pada laporan kandungan gizi (porsi kecil / porsi besar).
KEBUTUHAN_AKG = {
    "kecil": ("KEBUTUHAN TK/PAUD/TK LB", "KEBUTUHAN SD/MI/SDLB KELAS 1–3"),
    "besar": ("KEBUTUHAN SD/MI/SDLB KELAS 4–6 (10–12 TH)", "KEBUTUHAN SMP/MTS/SMPLB (13–15 TH)",
              "KEBUTUHAN SMA/SMK/MA/SMALB (16–18 TH)"),
}

KELOMPOK_PORSI = ("kecil", "besar")
PORSI_LABEL = {"kecil": "Porsi Kecil", "besar": "Porsi Besar"}
PROFIL_FIELDS = ("nama_yayasan", "nama_sppg", "alamat_sppg", "nama_ahli_gizi", "nip_ahli_gizi",
                 "nama_kepala_sppg", "logo_kiri_path", "logo_kanan_path")
MICRO_SELECT = ", ".join(MICRO_COLS)


def parse_float(val):
    """Mengonversi string bertanda koma Indonesia (misal: '435,00') menjadi float (435.0)."""
    if val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() in ("", "-", "nan"):
        return 0.0
    try:
        return float(str(val).replace(".", "").replace(",", ".").strip())
    except ValueError:
        return 0.0


@contextmanager
def koneksi():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Inisialisasi & migrasi
# ---------------------------------------------------------------------------

def init_db():
    for d in (DATA_DIR, MEDIA_DIR, LOGO_DIR, SUHU_DIR, OMPRENG_DIR):
        d.mkdir(parents=True, exist_ok=True)
    if DB_LAMA.exists() and not DB_PATH.exists():
        shutil.move(str(DB_LAMA), str(DB_PATH))  # migrasi otomatis DB lama di root

    with koneksi() as conn:
        c = conn.cursor()
        c.execute("""CREATE TABLE IF NOT EXISTS bahan_pangan (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nama TEXT NOT NULL,
            kalori REAL, protein REAL, lemak REAL, karbohidrat REAL,
            bdd REAL DEFAULT 100, gambar TEXT, is_custom INTEGER DEFAULT 0)""")
        ada = {r[1] for r in c.execute("PRAGMA table_info(bahan_pangan)")}
        for col in MICRO_COLS:
            if col not in ada:
                c.execute(f"ALTER TABLE bahan_pangan ADD COLUMN {col} REAL DEFAULT 0")

        c.execute("""CREATE TABLE IF NOT EXISTS profil_sppg (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            nama_yayasan TEXT DEFAULT '', nama_sppg TEXT DEFAULT '', alamat_sppg TEXT DEFAULT '',
            nama_ahli_gizi TEXT DEFAULT '', nip_ahli_gizi TEXT DEFAULT '', nama_kepala_sppg TEXT DEFAULT '',
            logo_kiri_path TEXT DEFAULT '', logo_kanan_path TEXT DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS standar_akg (
            id INTEGER PRIMARY KEY AUTOINCREMENT, kelompok TEXT UNIQUE NOT NULL,
            energi REAL, protein REAL, lemak REAL, karbo REAL, serat REAL DEFAULT 0,
            keterangan TEXT DEFAULT '')""")
        if "serat" not in {r[1] for r in c.execute("PRAGMA table_info(standar_akg)")}:
            c.execute("ALTER TABLE standar_akg ADD COLUMN serat REAL DEFAULT 0")
        c.execute("""CREATE TABLE IF NOT EXISTS resep_komposit (
            id INTEGER PRIMARY KEY AUTOINCREMENT, nama TEXT NOT NULL, komponen TEXT,
            keterangan TEXT DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS resep_bahan (
            id INTEGER PRIMARY KEY AUTOINCREMENT, resep_id INTEGER NOT NULL,
            bahan_id INTEGER NOT NULL, berat_kotor REAL NOT NULL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS siklus_menu (
            id INTEGER PRIMARY KEY AUTOINCREMENT, minggu INTEGER NOT NULL, hari TEXT NOT NULL,
            komponen TEXT NOT NULL, kelompok_porsi TEXT NOT NULL,
            jenis TEXT NOT NULL, ref_id INTEGER NOT NULL, berat_kotor REAL NOT NULL,
            UNIQUE (minggu, hari, komponen, kelompok_porsi))""")
        c.execute("""CREATE TABLE IF NOT EXISTS log_suhu_makanan (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tanggal TEXT NOT NULL, kloter TEXT,
            komponen TEXT, item_menu TEXT,
            suhu_masak REAL, jam_masak TEXT, foto_masak TEXT,
            suhu_ompreng REAL, jam_ompreng TEXT, foto_ompreng_termo TEXT, foto_ompreng TEXT)""")
        c.execute("""CREATE TABLE IF NOT EXISTS foto_ompreng (
            jenis TEXT PRIMARY KEY CHECK (jenis IN ('PK', 'PB')), foto_path TEXT DEFAULT '')""")
        c.execute("""CREATE TABLE IF NOT EXISTS log_suhu_ruang (
            id INTEGER PRIMARY KEY AUTOINCREMENT, tanggal TEXT NOT NULL, sesi INTEGER NOT NULL,
            jam TEXT, titik TEXT NOT NULL, suhu REAL, foto_path TEXT,
            UNIQUE (tanggal, sesi, titik))""")

        _impor_tkpi(c)
        if not c.execute("SELECT 1 FROM profil_sppg WHERE id = 1").fetchone():
            c.execute("INSERT INTO profil_sppg (id, nama_sppg) VALUES (1, 'SPPG NutriScale')")
        c.executemany("INSERT OR IGNORE INTO standar_akg (kelompok, energi, protein, lemak, karbo, serat, keterangan) "
                      "VALUES (?, ?, ?, ?, ?, ?, ?)", AKG_SEED)
        c.executemany("UPDATE standar_akg SET serat = ? WHERE kelompok = ? AND COALESCE(serat, 0) = 0",
                      [(r[5], r[0]) for r in AKG_SEED])


def _impor_tkpi(c):
    kosong = c.execute("SELECT COUNT(*) FROM bahan_pangan").fetchone()[0] == 0
    mikro_kosong = c.execute("SELECT COUNT(*) FROM bahan_pangan WHERE kalsium > 0").fetchone()[0] == 0
    if not kosong and not mikro_kosong:
        return
    csv_path = next((p for p in CSV_CANDIDATES if p.exists()), None)
    if not csv_path:
        return
    df = pd.read_csv(csv_path, sep=";", skiprows=4, header=None, encoding="utf-8")
    if kosong:
        data = []
        for _, row in df.iterrows():
            nama = row[2] if len(row) > 2 else None
            if pd.isna(nama) or not str(nama).strip():
                continue
            bdd = parse_float(row[5]) if len(row) > 5 else 100.0
            micro = [parse_float(row[i]) if len(row) > i else 0.0 for i in CSV_MICRO_IDX.values()]
            data.append((str(nama).strip(), parse_float(row[8]), parse_float(row[9]),
                         parse_float(row[10]), parse_float(row[11]),
                         bdd if bdd > 0 else 100.0, "", 0, *micro))
        cols = ", ".join(MICRO_COLS)
        marks = ", ".join("?" * (8 + len(MICRO_COLS)))
        c.executemany(f"INSERT INTO bahan_pangan (nama, kalori, protein, lemak, karbohidrat, bdd, gambar, is_custom, {cols}) VALUES ({marks})", data)
    else:  # DB lama: lengkapi kolom mikro berdasarkan nama bahan
        peta = {}
        for _, row in df.iterrows():
            nama = row[2] if len(row) > 2 else None
            if pd.isna(nama) or not str(nama).strip():
                continue
            peta.setdefault(str(nama).strip(), [parse_float(row[i]) if len(row) > i else 0.0 for i in CSV_MICRO_IDX.values()])
        sets = ", ".join(f"{col} = ?" for col in MICRO_COLS)
        c.executemany(f"UPDATE bahan_pangan SET {sets} WHERE nama = ?",
                      [(*vals, nama) for nama, vals in peta.items()])


# ---------------------------------------------------------------------------
# Profil & standar AKG
# ---------------------------------------------------------------------------

def ambil_profil() -> dict:
    with koneksi() as conn:
        row = conn.execute("SELECT * FROM profil_sppg WHERE id = 1").fetchone()
    profil = {k: "" for k in PROFIL_FIELDS}
    if row:
        profil.update({k: row[k] or "" for k in PROFIL_FIELDS})
    return profil


def simpan_profil(data: dict):
    sets = ", ".join(f"{k} = ?" for k in PROFIL_FIELDS)
    with koneksi() as conn:
        conn.execute(f"UPDATE profil_sppg SET {sets} WHERE id = 1", [data.get(k, "") for k in PROFIL_FIELDS])


def ambil_standar_akg() -> list:
    with koneksi() as conn:
        return [dict(r) for r in conn.execute("SELECT * FROM standar_akg ORDER BY id")]


def standar_akg(kelompok: str) -> dict:
    with koneksi() as conn:
        row = conn.execute("SELECT * FROM standar_akg WHERE kelompok = ?", (kelompok,)).fetchone()
    return dict(row) if row else None


def simpan_standar_akg(kelompok: str, energi: float, protein: float, lemak: float, karbo: float,
                       keterangan: str = "", serat: float = 0.0):
    with koneksi() as conn:
        conn.execute("""INSERT INTO standar_akg (kelompok, energi, protein, lemak, karbo, serat, keterangan)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(kelompok) DO UPDATE SET energi = excluded.energi, protein = excluded.protein,
            lemak = excluded.lemak, karbo = excluded.karbo, serat = excluded.serat,
            keterangan = excluded.keterangan""",
            (kelompok, energi, protein, lemak, karbo, serat, keterangan))


def target_dari_akg(kelompok: str) -> dict:
    a = standar_akg(kelompok)
    if not a:
        return None
    return {"target_kalori": a["energi"], "target_protein": a["protein"],
            "target_lemak": a["lemak"], "target_karbo": a["karbo"]}


# ---------------------------------------------------------------------------
# Bahan pangan
# ---------------------------------------------------------------------------

_BAHAN_COLS = f"id, nama, kalori, protein, lemak, karbohidrat, bdd, {MICRO_SELECT}"


def cari_bahan_pangan(keyword: str, limit: int = 30) -> list:
    with koneksi() as conn:
        rows = conn.execute(f"SELECT {_BAHAN_COLS} FROM bahan_pangan WHERE nama LIKE ? ORDER BY nama LIMIT ?",
                            (f"%{keyword}%", limit)).fetchall()
    return [dict(r) for r in rows]


def ambil_bahan(bahan_id: int) -> dict:
    with koneksi() as conn:
        row = conn.execute(f"SELECT {_BAHAN_COLS}, is_custom FROM bahan_pangan WHERE id = ?", (bahan_id,)).fetchone()
    return dict(row) if row else None


def semua_bahan() -> list:
    with koneksi() as conn:
        return [dict(r) for r in conn.execute(f"SELECT {_BAHAN_COLS} FROM bahan_pangan ORDER BY nama")]


def daftar_bahan_editor(keyword: str = "") -> pd.DataFrame:
    with koneksi() as conn:
        return pd.read_sql_query(
            "SELECT id, nama, kalori, protein, lemak, karbohidrat, bdd FROM bahan_pangan WHERE nama LIKE ? ORDER BY id",
            conn, params=(f"%{keyword}%",))


def tambah_bahan_custom(nama: str, kalori: float, protein: float, lemak: float, karbohidrat: float, bdd: float = 100.0):
    with koneksi() as conn:
        conn.execute("INSERT INTO bahan_pangan (nama, kalori, protein, lemak, karbohidrat, bdd, is_custom) "
                     "VALUES (?, ?, ?, ?, ?, ?, 1)", (nama, kalori, protein, lemak, karbohidrat, bdd))


def update_bahan_pangan(id_bahan: int, nama: str, kalori: float, protein: float, lemak: float,
                        karbohidrat: float, bdd: float = 100.0):
    with koneksi() as conn:
        conn.execute("UPDATE bahan_pangan SET nama = ?, kalori = ?, protein = ?, lemak = ?, karbohidrat = ?, bdd = ? "
                     "WHERE id = ?", (nama, kalori, protein, lemak, karbohidrat, bdd, id_bahan))


# ---------------------------------------------------------------------------
# Resep komposit
# ---------------------------------------------------------------------------

def ambil_resep_list() -> list:
    with koneksi() as conn:
        rows = conn.execute("""SELECT r.id, r.nama, r.komponen, r.keterangan, COUNT(b.id) AS jumlah_bahan
            FROM resep_komposit r LEFT JOIN resep_bahan b ON b.resep_id = r.id
            GROUP BY r.id ORDER BY r.nama""").fetchall()
    return [dict(r) for r in rows]


def ambil_resep(resep_id: int) -> dict:
    with koneksi() as conn:
        row = conn.execute("SELECT id, nama, komponen, keterangan FROM resep_komposit WHERE id = ?", (resep_id,)).fetchone()
        if not row:
            return None
        bahan = conn.execute(f"""SELECT b.id, b.bahan_id, b.berat_kotor, p.nama, p.bdd, p.kalori, p.protein,
                p.lemak, p.karbohidrat, {", ".join("p." + c for c in MICRO_COLS)}
            FROM resep_bahan b JOIN bahan_pangan p ON p.id = b.bahan_id WHERE b.resep_id = ? ORDER BY b.id""",
            (resep_id,)).fetchall()
    return {**dict(row), "bahan": [dict(b) for b in bahan]}


def simpan_resep(nama: str, komponen: str, keterangan: str, items: list) -> int:
    """items: list dict {bahan_id, berat_kotor} (gram per satu porsi resep)."""
    with koneksi() as conn:
        cur = conn.execute("INSERT INTO resep_komposit (nama, komponen, keterangan) VALUES (?, ?, ?)",
                           (nama, komponen, keterangan))
        resep_id = cur.lastrowid
        conn.executemany("INSERT INTO resep_bahan (resep_id, bahan_id, berat_kotor) VALUES (?, ?, ?)",
                         [(resep_id, i["bahan_id"], i["berat_kotor"]) for i in items])
    return resep_id


def hapus_resep(resep_id: int):
    with koneksi() as conn:
        conn.execute("DELETE FROM resep_bahan WHERE resep_id = ?", (resep_id,))
        conn.execute("DELETE FROM resep_komposit WHERE id = ?", (resep_id,))


# ---------------------------------------------------------------------------
# Siklus menu 2 minggu
# ---------------------------------------------------------------------------

def ambil_siklus(minggu: int, hari: str = None, porsi: str = None) -> list:
    sql = """SELECT s.id, s.minggu, s.hari, s.komponen, s.kelompok_porsi, s.jenis, s.ref_id, s.berat_kotor,
        CASE s.jenis WHEN 'bahan' THEN p.nama ELSE r.nama END AS nama
        FROM siklus_menu s
        LEFT JOIN bahan_pangan p ON s.jenis = 'bahan' AND p.id = s.ref_id
        LEFT JOIN resep_komposit r ON s.jenis = 'resep' AND r.id = s.ref_id
        WHERE s.minggu = ?"""
    params = [minggu]
    if hari:
        sql += " AND s.hari = ?"
        params.append(hari)
    if porsi:
        sql += " AND s.kelompok_porsi = ?"
        params.append(porsi)
    sql += " ORDER BY s.id"
    with koneksi() as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def simpan_siklus(minggu: int, hari: str, komponen: str, porsi: str, jenis: str, ref_id: int, berat: float):
    with koneksi() as conn:
        conn.execute("""INSERT INTO siklus_menu (minggu, hari, komponen, kelompok_porsi, jenis, ref_id, berat_kotor)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(minggu, hari, komponen, kelompok_porsi) DO UPDATE SET
            jenis = excluded.jenis, ref_id = excluded.ref_id, berat_kotor = excluded.berat_kotor""",
            (minggu, hari, komponen, porsi, jenis, ref_id, berat))


def hapus_siklus(siklus_id: int):
    with koneksi() as conn:
        conn.execute("DELETE FROM siklus_menu WHERE id = ?", (siklus_id,))


def salin_skala_porsi(faktor: float = 1.5) -> int:
    """Salin semua sel Porsi Kecil ke Porsi Besar dengan berat × faktor."""
    with koneksi() as conn:
        rows = conn.execute("SELECT minggu, hari, komponen, jenis, ref_id, berat_kotor FROM siklus_menu "
                            "WHERE kelompok_porsi = 'kecil'").fetchall()
        for r in rows:
            conn.execute("""INSERT INTO siklus_menu (minggu, hari, komponen, kelompok_porsi, jenis, ref_id, berat_kotor)
                VALUES (?, ?, ?, 'besar', ?, ?, ?)
                ON CONFLICT(minggu, hari, komponen, kelompok_porsi) DO UPDATE SET
                jenis = excluded.jenis, ref_id = excluded.ref_id, berat_kotor = excluded.berat_kotor""",
                (r["minggu"], r["hari"], r["komponen"], r["jenis"], r["ref_id"], round(r["berat_kotor"] * faktor, 1)))
    return len(rows)


def _baris_bahan(b: dict, komponen: str, menu: str, berat: float) -> dict:
    return {"komponen": komponen, "menu": menu, "nama": b["nama"], "bahan_id": b["bahan_id"],
            "berat_gram": berat, "tipe_input": "kotor", "bdd": b["bdd"] or 100.0,
            "kalori": b["kalori"] or 0.0, "protein": b["protein"] or 0.0,
            "lemak": b["lemak"] or 0.0, "karbohidrat": b["karbohidrat"] or 0.0,
            **{k: b.get(k) or 0.0 for k in MICRO_COLS}}


def ambil_menu_hari(minggu: int, hari: str, porsi: str) -> list:
    """Ekspansi siklus menu 1 hari menjadi baris bahan mentah siap dihitung calculator."""
    rows = []
    for e in ambil_siklus(minggu, hari, porsi):
        if e["jenis"] == "bahan":
            b = ambil_bahan(e["ref_id"])
            if b:
                rows.append(_baris_bahan({**b, "bahan_id": b["id"]}, e["komponen"], b["nama"], e["berat_kotor"]))
        else:
            resep = ambil_resep(e["ref_id"])
            if not resep or not resep["bahan"]:
                continue
            total = sum(b["berat_kotor"] for b in resep["bahan"])
            faktor = e["berat_kotor"] / total if total else 1.0
            for b in resep["bahan"]:
                rows.append(_baris_bahan(b, e["komponen"], resep["nama"], round(b["berat_kotor"] * faktor, 1)))
    return rows


def matriks_siklus(minggu: int, porsi: str) -> dict:
    """{hari: {komponen: 'nama (gram g)'}} untuk tampilan grid."""
    hasil = {}
    for e in ambil_siklus(minggu, None, porsi):
        hasil.setdefault(e["hari"], {})[e["komponen"]] = f"{e['nama']} ({e['berat_kotor']:.0f} g)"
    return hasil


# ---------------------------------------------------------------------------
# Log suhu makanan & suhu ruang
# ---------------------------------------------------------------------------

def simpan_log_suhu_makanan(tanggal, kloter, komponen, item_menu, suhu_masak, jam_masak, foto_masak,
                            suhu_ompreng, jam_ompreng, foto_ompreng_termo, foto_ompreng):
    with koneksi() as conn:
        conn.execute("""INSERT INTO log_suhu_makanan (tanggal, kloter, komponen, item_menu, suhu_masak, jam_masak,
            foto_masak, suhu_ompreng, jam_ompreng, foto_ompreng_termo, foto_ompreng)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (tanggal, kloter, komponen, item_menu, suhu_masak, jam_masak, foto_masak,
             suhu_ompreng, jam_ompreng, foto_ompreng_termo, foto_ompreng))


def ambil_log_suhu_makanan(tanggal: str = None) -> list:
    with koneksi() as conn:
        if tanggal:
            rows = conn.execute("SELECT * FROM log_suhu_makanan WHERE tanggal = ? ORDER BY id DESC", (tanggal,)).fetchall()
        else:
            rows = conn.execute("SELECT * FROM log_suhu_makanan ORDER BY tanggal DESC, id DESC").fetchall()
    return [dict(r) for r in rows]


def hapus_log_suhu_makanan(log_id: int):
    with koneksi() as conn:
        conn.execute("DELETE FROM log_suhu_makanan WHERE id = ?", (log_id,))


def simpan_log_suhu_ruang(tanggal: str, sesi: int, jam: str, entri: dict):
    """entri: {titik: (suhu, foto_rel_path)} — upsert per (tanggal, sesi, titik)."""
    with koneksi() as conn:
        for titik, (suhu, foto) in entri.items():
            conn.execute("""INSERT INTO log_suhu_ruang (tanggal, sesi, jam, titik, suhu, foto_path)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(tanggal, sesi, titik) DO UPDATE SET jam = excluded.jam,
                suhu = excluded.suhu, foto_path = excluded.foto_path""",
                (tanggal, sesi, jam, titik, suhu, foto))


def ambil_log_suhu_ruang(tanggal=None, tanggal_akhir: str = None) -> list:
    sql, params = "SELECT * FROM log_suhu_ruang WHERE 1=1", []
    if tanggal:
        sql += " AND tanggal >= ?"
        params.append(tanggal)
    if tanggal_akhir:
        sql += " AND tanggal <= ?"
        params.append(tanggal_akhir)
    sql += " ORDER BY tanggal, sesi, titik"
    with koneksi() as conn:
        return [dict(r) for r in conn.execute(sql, params)]


def hapus_log_suhu_ruang(log_id: int):
    with koneksi() as conn:
        conn.execute("DELETE FROM log_suhu_ruang WHERE id = ?", (log_id,))


# ---------------------------------------------------------------------------
# Media (kompresi Pillow) & backup
# ---------------------------------------------------------------------------

FOTO_FOLDER = {"logo": LOGO_DIR, "suhu": SUHU_DIR, "ompreng": OMPRENG_DIR}


def simpan_foto(data: bytes, kategori: str) -> str:
    """Kompres foto (maks. lebar 800 px, kualitas 75%) lalu simpan; kembalikan path relatif basis proyek."""
    folder = FOTO_FOLDER[kategori]
    nama = f"{datetime.now():%Y%m%d_%H%M%S}_{uuid.uuid4().hex[:6]}"
    img = Image.open(io.BytesIO(data))
    if kategori == "logo":
        img = img.convert("RGBA")
        if img.width > 400:
            img = img.resize((400, round(img.height * 400 / img.width)), Image.LANCZOS)
        path = folder / f"{nama}.png"
        img.save(path, optimize=True)
    else:
        img = img.convert("RGB")
        if img.width > 800:
            img = img.resize((800, round(img.height * 800 / img.width)), Image.LANCZOS)
        path = folder / f"{nama}.jpg"
        img.save(path, "JPEG", quality=75, optimize=True)
    return f"media/{folder.name}/{path.name}"


def path_media(rel: str):
    """Path absolut dari path relatif yang tersimpan di DB (None bila file tak ada)."""
    if not rel:
        return None
    rel = rel.removeprefix("data/")  # kompatibilitas path lama "data/media/..."
    p = Path(rel) if Path(rel).is_absolute() else DATA_DIR / rel
    return p if p.exists() else None


def ambil_foto_ompreng(jenis: str) -> str:
    with koneksi() as conn:
        row = conn.execute("SELECT foto_path FROM foto_ompreng WHERE jenis = ?", (jenis,)).fetchone()
    return row["foto_path"] if row else ""


def simpan_foto_ompreng(jenis: str, foto_path: str):
    with koneksi() as conn:
        conn.execute("INSERT INTO foto_ompreng (jenis, foto_path) VALUES (?, ?) "
                     "ON CONFLICT(jenis) DO UPDATE SET foto_path = excluded.foto_path", (jenis, foto_path))


def baca_db_bytes() -> bytes:
    return DB_PATH.read_bytes()


def pulihkan_db(data: bytes) -> bool:
    if not data.startswith(b"SQLite format 3\x00"):
        return False
    tmp = DB_PATH.with_suffix(".restore.tmp")
    tmp.write_bytes(data)
    tmp.replace(DB_PATH)
    return True


if __name__ == "__main__":
    init_db()
    print("DB siap:", DB_PATH)

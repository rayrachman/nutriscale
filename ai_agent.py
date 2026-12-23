# ai_agent.py
"""Asisten AI Nutriscale — hybrid LLM (Ollama nutriscale-3b → HF Inference → fallback lokal),
RAG konteks TKPI/pedoman, dan tool calling input data dengan pratinjau (human-in-the-loop)."""

import json
import os
import re
from datetime import date, datetime

import httpx

import calculator as calc
import database as db

OLLAMA_URL = "http://127.0.0.1:11434/api/chat"
OLLAMA_TAGS = "http://127.0.0.1:11434/api/tags"
OLLAMA_MODEL = "nutriscale-3b"
OLLAMA_TIMEOUT = 0.4  # detik — di cloud tidak ada Ollama, koneksi localhost langsung ditolak
HF_MODEL_CUSTOM = "rayrachman/nutriscale-sppg-3b-gguf"
HF_MODELS = (HF_MODEL_CUSTOM, "Qwen/Qwen2.5-7B-Instruct", "Qwen/Qwen2.5-3B-Instruct")
_hf_model_terakhir = None  # model HF yang terakhir berhasil → dicoba pertama di request berikutnya
_hf_error = ""  # alasan kegagalan terakhir (ditampilkan di UI agar mudah didiagnosis)

# Identik dengan system prompt fine-tuning rayrachman/nutriscale-sppg-3b-gguf.
SYSTEM_PROMPT = (
    "Anda adalah Asisten AI resmi Nutriscale SPPG. "
    "Jika pengguna bertanya informasi, jawab ramah dan akurat HANYA berdasarkan konteks TKPI/pedoman. "
    "Jika pengguna memerintahkan pencatatan atau input data (menu, suhu makanan, atau suhu ruang), "
    "balas HANYA dengan objek JSON valid sesuai skema tool Nutriscale tanpa teks tambahan."
)

# Skema JSON tool yang dipelajari nutriscale-3b; ditambahkan ke prompt hanya untuk model HF generik.
SKEMA_TOOL = (
    "Skema JSON tool Nutriscale (balas HANYA satu objek JSON valid):\n"
    '{"tool": "simpan_siklus", "args": {"minggu": 1 atau 2, "hari": "Senin".."Jumat", '
    '"komponen": "Karbohidrat|Protein Hewani|Protein Nabati|Serat|Buah", "porsi": "kecil|besar", '
    '"nama_bahan": "<nama bahan TKPI>", "berat_kotor": <gram>}}\n'
    '{"tool": "simpan_log_suhu_makanan", "args": {"kloter": "Kloter 1", "komponen": "...", '
    '"item_menu": "...", "suhu_masak": <derajat C>, "jam_masak": "HH:MM", '
    '"suhu_ompreng": <derajat C>, "jam_ompreng": "HH:MM"}}\n'
    '{"tool": "simpan_log_suhu_ruang", "args": {"sesi": 1 atau 2, "Freezer": <derajat C>, '
    '"Chiller": <derajat C>, "Ruang Penyimpanan Kering": <derajat C>, '
    '"Ruang Penyimpanan Basah": <derajat C>}}'
)

TOOLS = ("simpan_siklus", "simpan_log_suhu_makanan", "simpan_log_suhu_ruang")


# ---------------------------------------------------------------------------
# RAG konteks lokal
# ---------------------------------------------------------------------------

# Teks pedoman mengikuti format chunk yang dipakai saat fine-tuning nutriscale-3b.
PEDOMAN = (
    (("suhu", "ompreng", "masak", "bahaya", "panas"),
     "[PEDOMAN] Batas aman suhu makanan matang masuk ompreng adalah minimal >= 60 °C. "
     "Di bawah 60 °C termasuk zona bahaya pangan."),
    (("suhu", "ruang", "freezer", "chiller", "kering", "basah", "gudang"),
     "[PEDOMAN] Suhu ruang penyimpanan dicek 2x sehari: Freezer <= -18 °C, Chiller 0–5 °C, "
     "Gudang Kering <= 25 °C, Gudang Basah 10–15 °C."),
    (("akg", "kelompok sasaran", "kelompok umur", "porsi kecil", "porsi besar", "kebutuhan gizi",
      "angka kecukupan"),
     "[PEDOMAN] Kelompok sasaran AKG di Nutriscale: Porsi Kecil (TK/PAUD & SD 1–3), "
     "Porsi Besar (SD 4–6, SMP, SMA), dan B3 (Bumil, Busui, Balita)."),
    (("laporan", "word", "cetak", "docx"),
     "[PEDOMAN] Nutriscale SPPG menghasilkan 4 laporan Word A4: Laporan Kandungan Gizi Harian, "
     "Siklus Menu 2 Minggu, Rekapitulasi Suhu Makanan, dan Diagram Suhu Ruang."),
)


KATA_UMUM = {
    "berapa", "apakah", "bagaimana", "kalori", "kalorinya", "kandungan", "gizi", "gizinya",
    "dalam", "untuk", "yang", "atau", "setiap", "saya", "tahu", "tentang", "saja", "gram",
    "makanan", "bahan", "dari", "pada", "dengan", "bisa", "tolong", "sebutkan", "jelaskan",
    "nilai", "tinggi", "rendah", "baik", "berat", "porsi", "adalah", "secara", "saja",
}


def konteks_lokal(pertanyaan: str) -> str:
    """Pedoman relevan + baris TKPI (format sama dengan data latih) dari database.cari_bahan_pangan."""
    q = pertanyaan.lower()
    bagian = [teks for kunci, teks in PEDOMAN if any(k in q for k in kunci)]
    dilihat = set()
    for kata in re.findall(r"[A-Za-z]+", pertanyaan):
        if len(kata) < 4 or kata.lower() in KATA_UMUM:
            continue
        for b in db.cari_bahan_pangan(kata, 2):
            if b["id"] in dilihat:
                continue
            dilihat.add(b["id"])
            bagian.append(
                f"[DATA TKPI per 100g] Bahan: {b['nama']} | Energi: {b['kalori']:.1f} kkal | "
                f"Protein: {b['protein']:.1f} g | Lemak: {b['lemak']:.1f} g | "
                f"Karbohidrat: {b['karbohidrat']:.1f} g | BDD: {b['bdd']:.1f}%")
            if len(bagian) >= 6:
                return "\n".join(bagian)
    return "\n".join(bagian) if bagian else "[PEDOMAN] Tidak ditemukan referensi spesifik di database lokal."


# ---------------------------------------------------------------------------
# Hybrid LLM engine
# ---------------------------------------------------------------------------

def ollama_siap() -> bool:
    """Cek Ollama lokal dengan timeout sangat singkat; di Streamlit Cloud langsung False (connection refused)."""
    if os.getenv("NUTRIScale_DISABLE_OLLAMA", "").lower() in ("1", "true", "yes"):
        return False
    try:
        resp = httpx.get(OLLAMA_TAGS, timeout=OLLAMA_TIMEOUT)
        if resp.status_code != 200:
            return False
        return any(OLLAMA_MODEL in m.get("name", "") for m in resp.json().get("models", []))
    except Exception:
        return False


def _token_hf() -> str:
    """Token HF: st.secrets dulu, fallback ke environment variable."""
    try:
        import streamlit as st
        token = st.secrets.get("HF_TOKEN")
        if token:
            return str(token).strip()
    except Exception:
        pass
    return (os.getenv("HF_TOKEN") or "").strip()


def _panggil_ollama(pesan_user: str) -> str:
    payload = {
        "model": OLLAMA_MODEL,
        "messages": [{"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{SKEMA_TOOL}"},
                     {"role": "user", "content": pesan_user}],
        "stream": False,
        "keep_alive": "30m",
        "options": {"temperature": 0.2, "num_ctx": 1024, "num_predict": 260},
    }
    resp = httpx.post(OLLAMA_URL, json=payload, timeout=240.0)
    resp.raise_for_status()
    return resp.json()["message"]["content"]


def _panggil_hf(pesan_user: str) -> tuple[str, str]:
    """Cloud inference via InferenceClient: model custom dulu, lalu Qwen 7B/3B bila tidak didukung/sibuk."""
    global _hf_model_terakhir, _hf_error
    _hf_error = ""
    token = _token_hf()
    if not token:
        _hf_error = "HF_TOKEN belum diset di Secrets/ENV"
        return "", ""
    from huggingface_hub import InferenceClient

    urutan = list(HF_MODELS)
    if _hf_model_terakhir in urutan:
        urutan.remove(_hf_model_terakhir)
        urutan.insert(0, _hf_model_terakhir)
    for model in urutan:
        try:
            client = InferenceClient(model=model, token=token, timeout=45)
            resp = client.chat_completion(
                messages=[{"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{SKEMA_TOOL}"},
                          {"role": "user", "content": pesan_user}],
                temperature=0.2, max_tokens=400)
            teks = (resp.choices[0].message.content or "").strip()
            if teks:
                _hf_model_terakhir = model
                return teks, f"HF {model}"
        except Exception as err:
            # model custom belum aktif di Serverless Inference / rate limit / timeout → coba model berikutnya
            resp = getattr(err, "response", None)
            status = getattr(resp, "status_code", None)
            body = " ".join((getattr(resp, "text", "") or "").split())[:200]
            pesan = str(err).splitlines()[0][:120] if str(err) else type(err).__name__
            _hf_error = f"{model}: HTTP {status or type(err).__name__} — {body or pesan}"
            if status in (401, 403):
                break  # token tidak valid/tidak punya izin Inference Providers → model lain pasti gagal
            continue
    return "", ""


def _fallback_lokal(konteks: str, perintah_input: bool = False) -> str:
    if perintah_input or not konteks:
        return ("Layanan AI sedang tidak tersedia (token Hugging Face belum diatur atau API sedang sibuk). "
                "Perintah input belum diproses — silakan coba lagi atau gunakan menu Rencana/Hari ini.")
    return ("Layanan AI sedang tidak tersedia (token Hugging Face belum diatur atau API sedang sibuk). "
            "Berikut jawaban langsung dari data lokal Nutriscale:\n\n" + konteks)


def _perintah_input(teks: str) -> bool:
    """Perintah pencatatan dikirim polos (tanpa konteks) agar sesuai format fine-tuning tool calling."""
    if re.search(r"\b(bagaimana|apa|kenapa|mengapa|berapa|jelaskan|saja)\b", teks, re.I):
        return False
    return bool(re.search(r"\b(simpan|catat|masukkan|input|tambahkan|tambah)\b", teks, re.I))


def tanya(pertanyaan: str) -> dict:
    """Jawab pertanyaan/perintah. Return {jawaban, tool (None bila bukan perintah input), sumber, engine}."""
    pertanyaan = (pertanyaan or "").strip()
    if not pertanyaan:
        return {"jawaban": "Silakan tulis pertanyaan atau perintah pencatatan.", "tool": None,
                "sumber": "", "engine": "-"}
    perintah_input = _perintah_input(pertanyaan)
    konteks, teks, engine = "", "", "-"
    try:
        if perintah_input:
            pesan_user = pertanyaan
        else:
            konteks = konteks_lokal(pertanyaan)
            pesan_user = f"Konteks:\n{konteks}\n\nPertanyaan: {pertanyaan}"
        if ollama_siap():
            try:
                teks, engine = _panggil_ollama(pesan_user).strip(), f"Ollama {OLLAMA_MODEL}"
            except Exception:
                teks, engine = "", ""
        if not teks:
            teks, engine = _panggil_hf(pesan_user)
        if not teks:
            teks = _fallback_lokal(konteks, perintah_input)
            engine = "Lokal (offline)"
    except Exception:
        teks = _fallback_lokal(konteks, perintah_input)
        engine = "Lokal (offline)"
    return {"jawaban": teks.strip(), "tool": deteksi_tool(teks) if engine != "Lokal (offline)" else None,
            "sumber": konteks, "engine": engine, "detail": _hf_error if engine != "Ollama " + OLLAMA_MODEL else ""}


# ---------------------------------------------------------------------------
# Tool calling: deteksi, validasi, eksekusi
# ---------------------------------------------------------------------------

def deteksi_tool(teks: str) -> dict | None:
    """Ambil objek {"tool": ..., "args": {...}} dari keluaran LLM (None bila bukan perintah input)."""
    teks = teks or ""
    decoder = json.JSONDecoder()
    for m in re.finditer(r"\{", teks):
        try:
            data, _ = decoder.raw_decode(teks, m.start())
        except ValueError:
            continue
        if isinstance(data, dict) and data.get("tool") in TOOLS and isinstance(data.get("args"), dict):
            return {"tool": data["tool"], "args": data["args"]}
    return None


def _angka(val):
    try:
        return float(str(val).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _jam(val) -> str:
    m = re.search(r"(\d{1,2})[:.](\d{2})", str(val or ""))
    if not m or not (0 <= int(m.group(1)) <= 23 and 0 <= int(m.group(2)) <= 59):
        return ""
    return f"{int(m.group(1)):02d}:{m.group(2)}"


def _tanggal(val) -> str:
    try:
        return datetime.strptime(str(val), "%Y-%m-%d").date().isoformat()
    except Exception:
        return date.today().isoformat()


def _cari_bahan(nama) -> dict | None:
    nama = str(nama or "").strip()
    kandidat = [nama, nama.split(",")[0].strip(), nama.split()[0] if nama else ""]
    for kunci in kandidat:
        if not kunci:
            continue
        hasil = db.cari_bahan_pangan(kunci, 50)
        if hasil:
            return next((b for b in hasil if b["nama"].lower() == nama.lower()), hasil[0])
    return None


def _titik_ruang(kunci: str) -> str:
    k = str(kunci).lower().replace("_", " ")
    for titik in calc.TITIK_RUANG:
        if titik.lower() == k.strip():
            return titik
    for kata, titik in (("freezer", "Freezer"), ("chiller", "Chiller"),
                        ("kering", "Ruang Penyimpanan Kering"), ("basah", "Ruang Penyimpanan Basah")):
        if kata in k:
            return titik
    return ""


def validasi_tool(tool: dict) -> tuple[bool, str, dict | None]:
    """Validasi + normalisasi args tool. Return (ok, pesan pratinjau, aksi siap-eksekusi)."""
    if not isinstance(tool, dict) or tool.get("tool") not in TOOLS:
        return False, "Aksi tool tidak dikenal.", None
    args = tool.get("args") or {}
    nama = tool["tool"]

    if nama == "simpan_siklus":
        try:
            minggu = int(args.get("minggu"))
        except (TypeError, ValueError):
            minggu = 0
        if minggu not in (1, 2):
            return False, "Minggu harus 1 atau 2.", None
        hari = next((h for h in calc.HARI if h.lower() == str(args.get("hari", "")).strip().lower()), "")
        if not hari:
            return False, f"Hari tidak valid: {args.get('hari')!r}.", None
        komponen = next((k for k in calc.KOMPONEN
                         if k.lower() == str(args.get("komponen", "")).strip().lower()), "")
        if not komponen:
            return False, f"Komponen tidak valid: {args.get('komponen')!r}.", None
        porsi = str(args.get("porsi", "")).strip().lower()
        if porsi not in db.KELOMPOK_PORSI:
            return False, f"Porsi harus 'kecil' atau 'besar' (diterima: {args.get('porsi')!r}).", None
        berat = _angka(args.get("berat_kotor"))
        if berat is None or berat <= 0:
            return False, "Berat kotor harus angka > 0 gram.", None
        bahan = _cari_bahan(args.get("nama_bahan"))
        if not bahan:
            return False, f"Bahan {args.get('nama_bahan')!r} tidak ditemukan di database TKPI.", None
        aksi = {"minggu": minggu, "hari": hari, "komponen": komponen, "porsi": porsi,
                "jenis": "bahan", "ref_id": bahan["id"], "nama_bahan": bahan["nama"], "berat_kotor": berat}
        return True, (f"Menu {hari} minggu {minggu} ({db.PORSI_LABEL[porsi]}) · {komponen}: "
                      f"{bahan['nama']} {berat:g} g"), aksi

    if nama == "simpan_log_suhu_makanan":
        suhu_masak, suhu_ompreng = _angka(args.get("suhu_masak")), _angka(args.get("suhu_ompreng"))
        if suhu_masak is None or suhu_ompreng is None:
            return False, "Suhu masak dan suhu ompreng harus berupa angka.", None
        jam_masak, jam_ompreng = _jam(args.get("jam_masak")), _jam(args.get("jam_ompreng"))
        if not jam_masak or not jam_ompreng:
            return False, "Jam masak/ompreng harus berformat HH:MM.", None
        aksi = {"tanggal": _tanggal(args.get("tanggal") or date.today().isoformat()),
                "kloter": str(args.get("kloter", "")).strip() or "Kloter 1",
                "komponen": str(args.get("komponen", "")).strip(),
                "item_menu": str(args.get("item_menu", "")).strip(),
                "suhu_masak": suhu_masak, "jam_masak": jam_masak,
                "suhu_ompreng": suhu_ompreng, "jam_ompreng": jam_ompreng}
        status = "sesuai" if suhu_ompreng >= calc.BATAS_SUHU_PANAS else "ZONA BAHAYA (< 60 C)"
        return True, (f"Suhu makanan {aksi['kloter']} · {aksi['komponen']} ({aksi['item_menu']}): "
                      f"masak {suhu_masak:g} C @{jam_masak}, ompreng {suhu_ompreng:g} C @{jam_ompreng} — {status}"), aksi

    # simpan_log_suhu_ruang
    try:
        sesi = int(args.get("sesi"))
    except (TypeError, ValueError):
        sesi = 0
    if sesi not in (1, 2):
        return False, "Sesi harus 1 atau 2.", None
    titik = {}
    for kunci, nilai in args.items():
        if kunci == "sesi":
            continue
        nama_titik, suhu = _titik_ruang(kunci), _angka(nilai)
        if nama_titik and suhu is not None:
            titik[nama_titik] = suhu
    hilang = [t for t in calc.TITIK_RUANG if t not in titik]
    if hilang:
        return False, "Suhu belum lengkap untuk titik: " + ", ".join(hilang) + ".", None
    aksi = {"tanggal": _tanggal(args.get("tanggal") or date.today().isoformat()), "sesi": sesi,
            "jam": _jam(args.get("jam")) or datetime.now().strftime("%H:%M"), "titik": titik}
    rinci = ", ".join(f"{t} {s:g} C" for t, s in titik.items())
    return True, f"Suhu ruang {aksi['tanggal']} Cek {sesi} ({aksi['jam']}): {rinci}", aksi


def eksekusi_tool(tool: dict) -> tuple[bool, str]:
    """Validasi lalu tulis ke SQLite. Return (ok, pesan)."""
    ok, pesan, aksi = validasi_tool(tool)
    if not ok:
        return False, pesan
    nama = tool["tool"]
    try:
        if nama == "simpan_siklus":
            db.simpan_siklus(aksi["minggu"], aksi["hari"], aksi["komponen"], aksi["porsi"],
                             aksi["jenis"], aksi["ref_id"], aksi["berat_kotor"])
            return True, f"Menu tersimpan ke grid: {pesan}."
        if nama == "simpan_log_suhu_makanan":
            db.simpan_log_suhu_makanan(aksi["tanggal"], aksi["kloter"], aksi["komponen"], aksi["item_menu"],
                                       aksi["suhu_masak"], aksi["jam_masak"], "",
                                       aksi["suhu_ompreng"], aksi["jam_ompreng"], "", "")
            return True, f"Log suhu makanan tersimpan: {pesan}."
        db.simpan_log_suhu_ruang(aksi["tanggal"], aksi["sesi"], aksi["jam"],
                                 {t: (s, "") for t, s in aksi["titik"].items()})
        return True, f"Log suhu ruang tersimpan: {pesan}."
    except Exception as err:
        return False, f"Gagal menyimpan ke database: {err}"


if __name__ == "__main__":
    # Self-check memakai database sementara — tidak menyentuh data/nutriscale.db.
    import tempfile
    from pathlib import Path

    db.DB_PATH = Path(tempfile.mkdtemp()) / "nutriscale_uji.db"
    db.init_db()

    konteks = konteks_lokal("berapa kalori tempe?")
    assert "[DATA TKPI per 100g]" in konteks and "Keripik tempe" in konteks, konteks
    assert "[PEDOMAN]" in konteks_lokal("berapa batas suhu aman ompreng?")

    teks_json = '{"tool": "simpan_siklus", "args": {"minggu": 1, "hari": "Rabu", "komponen": "Protein Hewani", ' \
                '"porsi": "besar", "nama_bahan": "Ayam goreng kentucky, dada", "berat_kotor": 75}}'
    tool = deteksi_tool("Berikut datanya:\n" + teks_json)
    assert tool and tool["tool"] == "simpan_siklus"
    assert deteksi_tool("Ini jawaban biasa tanpa perintah.") is None
    ok, pesan = eksekusi_tool(tool)
    assert ok, pesan
    isi = db.ambil_menu_hari(1, "Rabu", "besar")
    assert isi and isi[0]["berat_gram"] == 75 and "Ayam" in isi[0]["nama"], isi

    tool_ruang = {"tool": "simpan_log_suhu_ruang", "args": {"sesi": 2, "Freezer": -22, "Chiller": 2,
                                                            "Ruang Penyimpanan Kering": 23, "Ruang Penyimpanan Basah": 14}}
    ok, pesan = eksekusi_tool(tool_ruang)
    assert ok, pesan
    rows = db.ambil_log_suhu_ruang(date.today().isoformat(), date.today().isoformat())
    assert len(rows) == 4 and {r["titik"] for r in rows} == set(calc.TITIK_RUANG), rows

    tool_makanan = {"tool": "simpan_log_suhu_makanan", "args": {
        "kloter": "Kloter 1", "komponen": "Protein Nabati", "item_menu": "Tempe orek",
        "suhu_masak": 86, "jam_masak": "07:30", "suhu_ompreng": 69, "jam_ompreng": "07:15"}}
    ok, pesan = eksekusi_tool(tool_makanan)
    assert ok and len(db.ambil_log_suhu_makanan(date.today().isoformat())) == 1, pesan
    assert not validasi_tool({"tool": "simpan_siklus", "args": {"minggu": 3}})[0]

    # Jalur cloud tanpa token & tanpa Ollama: tidak boleh exception, fallback deterministik dari data lokal.
    os.environ.pop("HF_TOKEN", None)
    os.environ["NUTRIScale_DISABLE_OLLAMA"] = "1"
    assert _token_hf() == ""
    assert _panggil_hf("tes") == ("", "")
    assert "data lokal" in _fallback_lokal(konteks)
    assert "belum diproses" in _fallback_lokal("", True)
    hasil_offline = tanya("berapa kalori tempe?")
    assert hasil_offline["engine"] == "Lokal (offline)", hasil_offline
    assert "data lokal" in hasil_offline["jawaban"]
    assert "[DATA TKPI per 100g]" in hasil_offline["sumber"]
    assert "HF_TOKEN" in hasil_offline["detail"], hasil_offline["detail"]
    # Pertanyaan kalori bahan tidak boleh menyeret pedoman AKG / bahan tak relevan
    konteks_tempe = konteks_lokal("Berapa kalori 100g tempe?")
    assert "Kelompok sasaran AKG" not in konteks_tempe and "Keripik tempe" in konteks_tempe, konteks_tempe
    print("Self-check ai_agent.py OK")

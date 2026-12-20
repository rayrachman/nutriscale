# 🥗 Nutriscale SPPG — Platform Manajemen Operasional & Analisis Gizi

**Nutriscale SPPG** adalah aplikasi web interaktif dan desktop offline berbasis **Python** yang dirancang untuk mendigitalisasi alur kerja harian ahli gizi dan tim operasional pada **Satuan Pelayanan Pemenuhan Gizi (SPPG)**.

Aplikasi ini mengintegrasikan **1.200+ database bahan pangan Indonesia (TKPI)**, perencanaan siklus menu 2 minggu, pemantauan suhu masakan & ruang penyimpanan, validasi kecukupan gizi (AKG) per kelompok sasaran, serta generator **4 laporan resmi Word (.docx) siap cetak ukuran A4**.

> 🎯 **Goal:** Standardisasi dan otomatisasi perencanaan menu, kontrol keamanan pangan (suhu), serta pelaporan gizi SPPG dalam satu platform yang ringan dan mudah digunakan.

### 🌐 Live Demo

🚀 **[Nutriscale SPPG Web Demo](https://nutriscale.streamlit.app)**

*(Mendukung tampilan responsif untuk browser desktop maupun perangkat mobile).*

---

## ✨ Fitur Utama

### 📅 Perencanaan Siklus Menu 2 Minggu
* **Matriks Siklus 10 Hari Kerja (Senin–Jumat):** Penyusunan menu Minggu Pertama dan Minggu Kedua berdasarkan komponen gizi standar (*Karbohidrat, Protein Hewani, Protein Nabati, Serat, dan Buah*).
* **Smart TKPI Search & Perhitungan BDD:** Pencarian instan 1.200+ bahan pangan Indonesia dengan perhitungan otomatis `Berat Bersih = Berat Kotor × (%BDD / 100)`.
* **Salin & Skalakan Porsi (*Copy Portion*):** Duplikasi susunan resep dari *Porsi Kecil* ke *Porsi Besar* dengan faktor pengali gramasi otomatis.
* **Validasi % AKG Real-Time:** Pengecekan otomatis tingkat pemenuhan energi, protein, lemak, karbohidrat, dan serat terhadap standar AKG masing-masing kelompok sasaran (TK/PAUD, SD 1–3, SD 4–6, SMP, SMA, hingga B3).
* **Pencari Bahan Pengganti Otomatis:** Rekomendasi 5 bahan pangan alternatif TKPI dengan profil energi dan protein terdekat.
* **Kalkulator Belanja Massal:** Konversi otomatis kebutuhan bahan mentah ke satuan kilogram/liter berdasarkan jumlah penerima manfaat (`PK`, `PB`, dan `B3`).

### 🌡️ Pemantauan Suhu & Keamanan Pangan Harian
* **Log Suhu Makanan per Kloter:** Pencatatan waktu, suhu (°C), dan foto bukti termometer pada 2 titik kritis (**Proses Masak** dan **Masuk Ompreng**), lengkap dengan peringatan zona bahaya pangan (*danger zone*).
* **Log Suhu Ruang (2x Sehari):** Pemantauan suhu Cek 1 & Cek 2 pada 4 titik standar (**Freezer**, **Chiller**, **Ruang Penyimpanan Kering**, dan **Ruang Penyimpanan Basah**) dengan deteksi ambang batas aman otomatis.

### 📄 Generator 4 Laporan Resmi Word (.docx) Kertas A4
Dilengkapi **Live Preview A4** di layar, kop surat resmi 2 logo (Instansi & Yayasan/SPPG), serta blok tanda tangan ganda (**Pengawas Gizi** & **Kepala SPPG**):
1. **Laporan Harian Kandungan Gizi Makanan** (A4 Portrait — termasuk foto ompreng, rincian Porsi Kecil & Porsi Besar, serta evaluasi % kecukupan AKG).
2. **Laporan Siklus Menu 2 Minggu** (A4 Landscape — tabel matriks Minggu Pertama & Minggu Kedua).
3. **Laporan Harian Rekapitulasi Suhu Makanan** (A4 Portrait — tabel gabungan Proses Masak & Masuk Ompreng beserta lampiran foto termometer).
4. **Diagram Pencatatan Suhu Ruang** (A4 Landscape — tabel rekap periode dilengkapi grafik tren suhu dan pita sorotan zona aman).

### ⚙️ Profil SPPG & Manajemen Data Offline
* Kustomisasi identitas yayasan, nama unit SPPG, alamat, pejabat penandatangan, serta unggah logo kop surat.
* Pengelolaan standar AKG, database bahan pangan TKPI, serta fitur **Backup & Restore Database SQLite**.

---

## 🛠️ Technology Stack

* **Bahasa Pemrograman:** Python 3.10+
* **Antarmuka Web & Demo:** Streamlit (Custom Rose Pink Glassmorphism UI)
* **Desktop Wrapper:** PyWebView & PyInstaller (Standalone Windows `.exe`)
* **Pengolahan Data & Grafik:** Pandas, NumPy, Matplotlib, Pillow
* **Generator Dokumen:** python-docx (A4 Portrait & Landscape)
* **Database:** SQLite3

---

## 📁 Struktur Proyek

```text
nutriscale/
├── .streamlit/          # Konfigurasi tema Rose Pink Streamlit
├── assets/              # Logo monogram Nutriscale (.png & .ico)
├── dataset/             # Data sumber Tabel Komposisi Pangan Indonesia (TKPI)
├── app.py               # Aplikasi utama (Web & Desktop UI)
├── calculator.py        # Logika perhitungan BDD, % AKG, substitusi & belanja massal
├── database.py          # Inisialisasi & migrasi skema database SQLite
├── desktop.py           # Peluncur jendela aplikasi desktop native (PyWebView)
├── exporter.py          # Generator 4 template laporan resmi Word (.docx)
├── style.css            # Stylesheet kustom & komponen responsif
├── build_exe.bat        # Skrip kompilasi aplikasi mandiri Windows (.exe)
├── requirements.txt     # Daftar dependensi Python
└── README.md            # Dokumentasi proyek
```

---

## 🚀 Cara Menjalankan Lokal

### 1. Clone Repositori & Masuk ke Folder
```bash
git clone https://github.com/rayrachman/nutriscale.git
cd nutriscale
```

### 2. Instal Dependensi
```bash
pip install -r requirements.txt
```

### 3. Jalankan Mode Web (Streamlit)
```bash
streamlit run app.py
```
Aplikasi akan terbuka di `http://localhost:8501`.

### 4. Jalankan Mode Desktop Windows atau Build `.exe`
```bash
# Menjalankan langsung sebagai aplikasi desktop
python desktop.py

# Mem-build menjadi satu file aplikasi mandiri (dist\Nutriscale.exe)
build_exe.bat
```
*(Database `data\nutriscale.db` dan folder media foto akan dibuat otomatis secara permanen di samping file `Nutriscale.exe`).*

---

## 👨‍💻 Developer

**Moch Rayhan Aulia Rachman**  
Information Technology → Data Science & Machine Learning  
GitHub: [@rayrachman](https://github.com/rayrachman)

---

## 📌 Disclaimer

Nutriscale adalah perangkat lunak pendukung manajemen data, perhitungan gizi, dan pelaporan operasional SPPG. Hasil perhitungan dalam aplikasi ini bertujuan membantu efisiensi kerja dan tidak menggantikan keputusan profesional ahli gizi maupun tenaga kesehatan yang berwenang.

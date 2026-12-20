# Nutriscale SPPG — Nutrition & Operations Management Platform

**Nutriscale SPPG** is a Python-based web and offline desktop application designed to digitize daily workflows for nutritionists and operational teams at **Satuan Pelayanan Pemenuhan Gizi (SPPG)**.

The platform integrates **1,200+ Indonesian Food Composition Table (TKPI) records**, two-week menu cycle planning, food safety temperature monitoring, target-group Recommended Dietary Allowance (AKG) validation, and an automated generator for **four standardized print-ready A4 Microsoft Word (`.docx`) reports**.

> **Objective:** Standardize and automate menu planning, food safety temperature control, and nutritional reporting for SPPG units within a lightweight, offline-capable platform.

### Live Demo

- **[Nutriscale SPPG Web Demo](https://nutriscale.streamlit.app)** *(Responsive across desktop and mobile browsers)*

---

## Key Features

### 1. Two-Week Menu Cycle Planning
- **10-Workday Cycle Matrix (Monday–Friday):** Structure Week 1 and Week 2 menus across five standard nutritional components (*Carbohydrates, Animal Protein, Plant Protein, Fiber/Vegetables, and Fruit*).
- **TKPI Search & Edible Portion (BDD) Calculation:** Instant lookup across 1,200+ Indonesian food items with automated net-weight calculation (`Net Weight = Gross Weight × (%BDD / 100)`).
- **Portion Scaling & Duplication:** Copy menu compositions from *Small Portion (PK)* to *Large Portion (PB)* with automatic gram weight scaling factors.
- **Real-Time % AKG Validation:** Automated evaluation of energy, protein, fat, carbohydrate, and fiber fulfillment against target-group AKG standards (Preschool/TK, Elementary Grades 1–3, Elementary Grades 4–6, Junior High, Senior High, and Pregnant/Lactating/Toddlers [B3]).
- **Automated Ingredient Substitution:** Non-AI similarity matching that recommends the top five TKPI ingredient alternatives based on normalized energy and protein profiles per 100 g.
- **Bulk Procurement Calculator:** Automatic conversion of daily raw ingredient requirements into kilograms and liters based on beneficiary counts (`PK`, `PB`, and `B3`).

### 2. Daily Food Safety & Temperature Monitoring
- **Batch Food Temperature Logs:** Record timestamps, temperatures (°C), and thermometer photo evidence across two critical control points (**Cooking Process** and **Tray Portioning / Ompreng**) with automated danger-zone alerts (`< 60 °C`).
- **Storage Room Temperature Logs (Twice Daily):** Track Session 1 and Session 2 readings across four standard storage zones (**Freezer**, **Chiller**, **Dry Storage**, and **Wet Storage**) with automated threshold validation.

### 3. Automated A4 Word (`.docx`) Report Generator
Includes an on-screen **Live A4 Preview**, dual-logo institutional letterheads, and dual signature blocks (**Nutrition Supervisor** and **Head of SPPG**):
1. **Daily Nutritional Content Report** *(A4 Portrait)* — Includes tray photos, Small & Large Portion breakdowns, and % AKG adequacy evaluation.
2. **Two-Week Menu Cycle Schedule** *(A4 Landscape)* — Structured Week 1 and Week 2 operational matrices.
3. **Daily Food Temperature Recapitulation** *(A4 Portrait)* — Combined Cooking Process and Tray Portioning logs with embedded thermometer photos.
4. **Storage Room Temperature Trend Report** *(A4 Landscape)* — Period recapitulation tables paired with temperature trend charts and highlighted safe-zone bands.

### 4. SPPG Profile & Offline Data Management
- Customizable institution/foundation identity, SPPG unit name, address, signatories, and letterhead logos.
- Editable AKG reference values, custom TKPI food entries, and built-in **SQLite Database Backup & Restore**.

---

## Technology Stack

- **Language:** Python 3.10+
- **Web Interface:** Streamlit (Custom CSS & Responsive Layout)
- **Desktop Packaging:** PyWebView & PyInstaller (Standalone Windows Executable)
- **Data Processing & Visualization:** Pandas, NumPy, Matplotlib, Pillow
- **Document Generation:** python-docx (A4 Portrait & Landscape)
- **Database:** SQLite3

---

## Project Structure

```text
nutriscale/
├── .streamlit/          # Streamlit theme configuration
├── assets/              # Application monogram logo (.png & .ico)
├── dataset/             # Indonesian Food Composition Table (TKPI) source data
├── app.py               # Main application interface (Web & Desktop)
├── calculator.py        # BDD, % AKG, substitution, and bulk procurement logic
├── database.py          # SQLite schema initialization and data access layer
├── desktop.py           # Native desktop window launcher (PyWebView)
├── exporter.py          # Automated A4 Word (.docx) report generator
├── style.css            # Custom stylesheet and responsive breakpoints
├── build_exe.bat        # Windows standalone executable build script
├── requirements.txt     # Python dependencies
└── README.md            # Project documentation
```

---

## Getting Started

### 1. Clone the Repository
```bash
git clone https://github.com/rayrachman/nutriscale.git
cd nutriscale
```

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Run in Web Mode (Streamlit)
```bash
streamlit run app.py
```
The application will be accessible at `http://localhost:8501`.

### 4. Run in Desktop Mode or Build Windows Executable
```bash
# Launch directly as a desktop window
python desktop.py

# Build a standalone Windows executable (dist\Nutriscale.exe)
build_exe.bat
```
*(The local database `data\nutriscale.db` and uploaded media directory are generated automatically alongside `Nutriscale.exe` for persistent offline storage).*

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.

---

## Developer

**Moch Rayhan Aulia Rachman**  
Information Technology — Data Science & Machine Learning  
GitHub: [@rayrachman](https://github.com/rayrachman)

---

## Disclaimer

Nutriscale SPPG is a decision-support and operational reporting tool designed to assist nutritionists and SPPG teams. Automated nutritional calculations and substitution suggestions are intended to streamline workflow efficiency and do not replace the professional judgment of certified nutritionists or healthcare authorities.

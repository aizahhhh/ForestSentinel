# 🌲 ForestSentinel

> **Turning raw satellite fire alerts in the Amazon into easy-to-read hotspot maps, charts, downloadable reports, and wildlife-safety insights.**

🌐 **Live Web Dashboard:** [https://forest-sentinel-rho.vercel.app/](https://forest-sentinel-rho.vercel.app/)  
💻 **GitHub Repository:** [https://github.com/aizahhhh/ForestSentinel](https://github.com/aizahhhh/ForestSentinel)

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)
![Database](https://img.shields.io/badge/Database-Supabase%20Postgres-3ECF8E?logo=supabase)
![Fire Data](https://img.shields.io/badge/Fire%20Data-NASA%20FIRMS-red)
![Validation](https://img.shields.io/badge/Validation-Pydantic%20v2-E92063?logo=pydantic)
![Biodiversity](https://img.shields.io/badge/Wildlife%20Data-GBIF%20API-green)
![Dashboard](https://img.shields.io/badge/Web%20App-Flask%20%2B%20Vercel-blueviolet?logo=flask)
![Tests](https://img.shields.io/badge/Tests-113%20Passing-brightgreen?logo=pytest)

---

## 📖 What Is ForestSentinel? (In Simple Words)

Every day, NASA satellites fly over the Amazon rainforest and detect **hundreds of heat spots** (called *active-fire detections*). On their own, these are just thousands of raw spreadsheet rows with numbers like latitude, longitude, and temperature—very hard for a person to read or act on.

**ForestSentinel** solves this by doing four things automatically:
1. **Collects & Cleans Data (ETL):** Downloads real fire alerts from NASA, checks every single row for errors, removes duplicates, saves a raw CSV backup, and stores the clean data in a cloud database (**Supabase Postgres**).
2. **Finds Fire Hotspots & Patterns (EDA):** Groups the map into equal squares (**0.25° grid cells**, about 28 km × 28 km each) and ranks them as **High**, **Medium**, or **Low** fire priority based on how many fires happened, how recent they are, and how strong they are.
3. **Checks Nearby Wildlife Safely:** Looks up which animal species live in the **High** and **Medium** fire zones using the global **GBIF** wildlife database—**without ever saving exact animal locations** (to protect endangered animals from poachers).
4. **Shows Everything in a Web Dashboard:** Displays interactive maps, charts, and lets you **download PDF and CSV reports** in one click.

> **Important Note:** ForestSentinel studies **past and recent satellite detections** to show where fire activity is concentrated. It is **not** a future wildfire prediction model.

---

## 🏗️ How It Works (Step-by-Step)

![ForestSentinel Architecture](docs/assets/architecture.png)

```mermaid
flowchart LR
    A["1. NASA FIRMS API<br/>(Live Satellite Fires)"] --> B["2. Clean & Check<br/>(Pandas + Pydantic)"]
    B --> C["3. Save Safely<br/>(Supabase Postgres + Raw CSV)"]
    C --> D["4. Explore & Rank<br/>(Charts + 0.25° Grid Map)"]
    D --> E["5. Check Wildlife<br/>(GBIF + IUCN APIs)"]
    E --> F["6. Web Dashboard<br/>(Maps + PDF & CSV Downloads)"]
```

### The 4 Parts of the Project

| Part | Name | What It Does (Plain English) | Script |
|---|---|---|---|
| **Part 1** | **Data Collection (ETL)** | Downloads the last 5 days of Amazon fire data from NASA, cleans it with **Pandas**, checks every row with **Pydantic**, saves the raw data (`data/raw/`) and verified cleaned dataset (`data/processed/cleaned_fire_detections.csv` locally), and loads clean rows into **Supabase** (skipping duplicates). Bad rows are saved separately in `rejected_records`. | `run_pipeline.py` |
| **Part 2** | **Fire Analysis (EDA)** | Checks data quality, calculates fire intensity (**FRP**) and temperature (**Brightness**) with outlier detection, tracks fires by **day, hour, and day vs. night**, ranks **0.25° map squares** (High / Medium / Low), and creates charts + an interactive map. | `run_analysis.py` |
| **Part 3** | **Wildlife Exposure** | Takes the High and Medium fire squares and asks the **GBIF API** what animal species have been recorded there. Optionally checks **IUCN Red List** threat levels. Never stores exact animal coordinates. | `run_conservation_analysis.py` |
| **Part 4** | **Web Dashboard** | Opens an interactive website showing all KPIs, charts, maps, pipeline controls, and **PDF + CSV report downloads**. Runs locally or on **Vercel**. | `app.py` |

---

## 📊 What Our Latest Run Found

From the latest saved run in `reports/` (Amazon pilot area `-62, -10, -58, -6`, 5-day window, `VIIRS_NOAA21_NRT`):

| What We Measured | Result | Meaning |
|---|---:|---|
| **Raw fire alerts downloaded** | **171** | Real satellite detections pulled from NASA FIRMS |
| **Validation pass rate** | **100%** | All 171 rows passed Pandas cleaning & Pydantic checks (`0` rejected) |
| **New rows saved / duplicates skipped** | **164 / 7** | Unique SHA-256 hash keys prevented 7 duplicate rows from being added |
| **Map squares (0.25° grid cells) analyzed** | **40** | 3 High Priority, 3 Medium Priority, 34 Low Priority |
| **Day vs. Night fires** | **145 Day / 26 Night** | 84.8% detected during daytime, 15.2% at night |
| **Median / Max Fire Power (FRP)** | **7.41 MW / 59.5 MW** | 18 high-intensity outliers detected using Tukey's IQR rule |
| **GBIF wildlife records checked** | **540** | Across the 6 High/Medium fire squares |
| **Unique animal species found** | **315** | Deduplicated by species ID; `0` exact coordinates stored |
| **Automated tests** | **123 passing** | Verified offline with `pytest` |

---

## 🖼️ Visual Previews

### 1. Daily Fire Activity
![Daily fire activity](docs/assets/daily_fire_activity.png)
*Shows how many active fires were detected each day over the study window.*

### 2. Fire Power & Hotspot Priority
| Fire Radiative Power (MW) | Hotspot Grid Cell Priority |
|---|---|
| ![FRP distribution](docs/assets/frp_distribution.png) | ![Hotspot priority distribution](docs/assets/hotspot_priority_distribution.png) |
| *Shows typical fire strength vs. rare extreme-intensity outliers.* | *Shows how many map squares fall into Low, Medium, and High priority.* |

### 3. Interactive Fire & Wildlife Maps
| Fire Hotspot Map | Wildlife Exposure Map |
|---|---|
| ![Fire activity map preview](docs/assets/fire_activity_map_preview.png) | ![Conservation exposure preview](docs/assets/conservation_exposure_preview.png) |
| *0.25° grid squares colored by fire priority score.* | *High/Medium fire squares overlaid with GBIF animal species counts.* |

---

## 🧮 How Priority Scores Are Calculated (No Black Box!)

### Fire Activity Priority Score (0–100)
Each 0.25° map square gets a transparent score out of 100:
- **45%** — **How many fires** happened in that square
- **25%** — **How recent** they are (last 48 hours)
- **20%** — **How strong** the fires are (average Fire Radiative Power in MW)
- **10%** — **How confident** the satellite is about the detection

Squares are then labeled:
- **High Priority:** Score `70.0` or higher
- **Medium Priority:** Score `35.0` to `69.9`
- **Low Priority:** Score below `35.0`

---

## 🔒 Privacy & Scientific Rules

ForestSentinel follows strict rules so the data is never misused:
1. **No Exact Wildlife Locations:** Exact animal GPS coordinates from GBIF are **never** saved in the database, reports, or maps—only counts per 28 km × 28 km grid square. This protects rare animals from poaching.
2. **No Guessing Threat Status:** If an IUCN API token is not set, species are honestly marked as `Pending IUCN Verification`—never guessed.
3. **Past Data Only:** Thermal anomalies can come from agricultural burns or wildfires; this tool maps observed heat detections and does **not** predict future fires.

---

## 💻 How to Run It on Your Laptop

### Step 1: Download & Open the Project
```bash
git clone https://github.com/aizahhhh/ForestSentinel.git
cd ForestSentinel
```

### Step 2: Create a Virtual Environment & Install Packages
```bash
python -m venv .venv
```
- **Windows (PowerShell):**
  ```powershell
  .venv\Scripts\Activate.ps1
  ```
- **Mac / Linux:**
  ```bash
  source .venv/bin/activate
  ```
Then install the required libraries for running the local ETL/EDA pipelines, dashboard, and tests:
```bash
pip install -r requirements-dev.txt
```
*(For lightweight Vercel serverless deployment of the web dashboard only, `requirements.txt` is used automatically by Vercel.)*

### Step 3: Set Up Your `.env` Keys
Copy `.env.example` to `.env`:
- **Windows:** `copy .env.example .env`
- **Mac / Linux:** `cp .env.example .env`

Open `.env` and fill in your keys (loaded and validated via **Pydantic Settings** — `BaseSettings` + `SettingsConfigDict` — with OS environment variables taking precedence over `.env`):
- `NASA_FIRMS_MAP_KEY` — Free key from [NASA FIRMS](https://firms.modaps.eosdis.nasa.gov/api/map_key)
- `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` — From your Supabase project settings (run [`supabase/schema.sql`](supabase/schema.sql) once in Supabase SQL Editor to create the tables)
- `IUCN_API_TOKEN` — Optional; request a key from the [IUCN Red List API](https://api.iucnredlist.org) and replace the placeholder in your local `.env`

*The conservation runner reads `.env` from the project directory, even when launched from another working directory. It reports counts for live, cached, and unverified IUCN assessments without printing the token. `.env` is listed in `.gitignore`; never commit real tokens. In Vercel Production, `.env` is not required — configure `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` in Vercel Project Settings → Environment Variables.*

### Step 4: Run the Pipelines & Open the Web Dashboard
Run each stage in order (or just launch the dashboard to view existing reports & run stages from the UI):
```bash
python run_pipeline.py                # Part 1: Download, clean, validate & save fire data
python run_analysis.py                # Part 2: Run EDA, rank hotspots & build charts/map
python run_conservation_analysis.py   # Part 3: Fetch GBIF wildlife data & exposure map
python app.py                         # Part 4: Start the web dashboard
```
Then open **`http://localhost:8000`** in your browser.

From the **Reports** section on the dashboard, you can:
- **Download PDF** (formatted Project, ETL, Analysis, or Biodiversity report)
- **Download CSV** (spreadsheet-ready metrics, hotspot rankings, and wildlife grid summaries via `/reports/*.csv` on both localhost and Vercel)
- **Preview PDF** directly in your browser

> **Local Cleaned CSV vs. Vercel Production:** Running `python run_pipeline.py` locally generates `data/processed/cleaned_fire_detections.csv` using `DataFrame.to_csv(index=False)` and verifies it with `pd.read_csv()`. Because Vercel uses an ephemeral/read-only serverless filesystem, `cleaned_fire_detections.csv` is generated locally by `python run_pipeline.py` and is **not** persistently stored on Vercel. Persistent fire detection rows live in **Supabase Postgres**, and the web dashboard's `/reports/<kind>.csv` report downloads remain active in production.

### Step 5: Run Automated Tests
```bash
python -m pytest -v
```
All **123 tests** run completely offline (no internet or API keys needed).

---

## 📁 Project Folder Guide

```text
ForestSentinel/
├── app.py                        # Web dashboard server (Flask)
├── run_pipeline.py               # Runs Part 1 (NASA FIRMS ETL)
├── run_analysis.py               # Runs Part 2 (EDA, charts, Folium map)
├── run_conservation_analysis.py  # Runs Part 3 (GBIF wildlife exposure)
├── vercel.json                   # Vercel cloud deployment settings
├── requirements.txt              # Lightweight web-dashboard dependencies (Vercel)
├── requirements-dev.txt          # Full local dependencies (ETL, EDA, maps, tests)
├── .env.example                  # Template for API keys
├── api/index.py                  # Vercel entry point
├── supabase/schema.sql           # Database table setup SQL
├── templates/dashboard.html      # Web dashboard HTML page
├── static/                       # CSS, JS, favicon, and fallback maps/images
├── data/
│   ├── raw/                      # Raw CSV files downloaded from NASA FIRMS
│   └── processed/                # cleaned_fire_detections.csv (generated locally by run_pipeline.py; not stored on Vercel)
├── reports/                      # Generated JSON, Markdown, PDF, charts, and maps
├── src/forestsentinel/           # Core Python modules:
│   ├── config.py                 #   Pydantic Settings (.env & env vars) & directory paths
│   ├── extractor.py              #   Downloads NASA FIRMS CSV via requests
│   ├── transformer.py            #   Cleans data with pandas & creates SHA-256 keys
│   ├── schemas.py                #   Validates every row with Pydantic v2
│   ├── pipeline.py               #   Orchestrates ETL, local CSV verification & Supabase load
│   ├── supabase_client.py        #   Saves clean & rejected rows to Supabase
│   ├── analyzer.py               #   Runs EDA (distributions, outliers, day/night)
│   ├── priority_scoring.py       #   Ranks 0.25° grid squares (High/Medium/Low)
│   ├── visualizer.py             #   Creates Matplotlib/Seaborn charts & Folium map
│   ├── gbif_client.py            #   Fetches animal records from GBIF API
│   ├── iucn_client.py            #   Optional IUCN Red List API v4 check
│   ├── conservation_*.py         #   Part 3 analysis, scoring, charts & privacy rules
│   ├── pdf_report.py             #   Builds downloadable PDF reports (ReportLab)
│   └── csv_export.py             #   Builds production /reports/*.csv downloads & local cleaned CSV export/verification
└── tests/                        # 113 offline automated tests (pytest)
```

---

## 🛠️ Technologies Used

- **Data & Validation:** Python 3.10+, Requests, Pandas, Pydantic v2, Pydantic Settings, NumPy
- **Database:** Supabase (Postgres)
- **Charts & Maps:** Matplotlib, Seaborn, Folium (Leaflet.js)
- **Reports & Web App:** Flask, ReportLab (PDF), CSV, Vercel
- **Testing:** Pytest

---

## 🙏 Acknowledgments

- **NASA FIRMS** for near-real-time satellite active-fire data
- **GBIF** for global biodiversity occurrence records
- **IUCN Red List** for conservation status standards
- **Supabase** for Postgres database hosting

# clean-axi

Transparent Developer, App & AI Agent Storage Hygiene Tool.

`clean-axi` adalah tool baris perintah (CLI) yang dirancang khusus untuk alur kerja developer modern, *vibe coding*, dan pengguna AI agent. Tool ini memberikan transparansi penuh terhadap kapasitas disk, membedakan file yang aman dibersihkan (*rebuildable artifacts*) vs kode sumber penting, membersihkan cache runtime agent, melacak proyek kadaluarsa (*stale projects*), serta merapikan file yang salah penempatan di Downloads, Videos, dan Pictures.

---

## Prinsip Utama

1. **Transparansi Penuh (Zero Mystery)**
   - Setiap byte yang dipindai selalu menampilkan path absolut, ukuran riil, dan status keamanan.
   - Dilengkapi mode simulasi `--dry-run` untuk melihat apa yang akan disentuh sebelum eksekusi.
   - Menampilkan status kapasitas disk sebelum dan sesudah pembersihan.
2. **Rebuildable First**
   - Hanya menargetkan file/folder yang bisa dibuat ulang kapan saja (`target/`, `node_modules/`, cache), tanpa risiko merusak kode sumber Anda.
3. **Dual Output (Human & AI Agent)**
   - Output tabel visual yang rapi untuk manusia (`--format table`).
   - Output TOON (*Token-Dense Text*) super hemat token untuk AI agent (`--format toon`).
4. **Lifecycle Staging & Archive**
   - Mendeteksi proyek *stale* berbasis tanggal commit Git terakhir (>45 hari).
   - "Clean Archive": otomatis membersihkan folder `node_modules` dan `target` sebelum di-zip ke SSD Eksternal.

---

## Standar Aturan Penamaan (Unified Naming Standard)

Gunakan standar **`kebab-case`** untuk seluruh folder proyek dan file:

- **Format Folder Proyek:** `kategori-nama-proyek` (contoh: `web-ferrocut`, `app-chronocapture`).
- **Format Media / Rekaman / Backup:** `YYYYMMDD-nama-slug.ext` (contoh: `20261117-demo-kasir.mp4`).
- **Aturan Emas:**
  - Tanpa spasi.
  - Tanpa akhiran `- Copy` atau `_v2` (gunakan git branch).
  - Huruf kecil semua.

---

## Panduan Perintah Lengkap

### 1. Pindai & Bersihkan Penyimpanan (Scan & Clean)
- **Pindai semua target:**
  ```bash
  python -m clean_axi scan
  ```
- **Format TOON untuk AI Agent:**
  ```bash
  python -m clean_axi scan --format toon
  ```
- **Simulasi pembersihan (Dry Run):**
  ```bash
  python -m clean_axi clean --dry-run
  ```
- **Bersihkan per kategori (`apps`, `agents`, `projects`):**
  ```bash
  python -m clean_axi clean --category agents
  ```
- **Bersihkan satu target spesifik:**
  ```bash
  python -m clean_axi clean --target proj_ferrocut_target
  ```

---

### 2. Lacak Proyek Stale & Arsip ke SSD (Stale & Archive)
- **Cek umur dan keaktifan seluruh proyek (Git commit date):**
  ```bash
  python -m clean_axi stale
  ```
  Menampilkan tabel proyek yang berstatus `[ACTIVE]` (<14 hari), `[IDLE]` (14-45 hari), dan `[STALE]` (>45 hari).
- **Arsip proyek kadaluarsa ke SSD eksternal:**
  ```bash
  python -m clean_axi archive --project SMARA --dest D:\ARCHIVES
  ```
  Otomatis membersihkan `node_modules` / `target` terlebih dahulu, lalu membuat file zip bersih di SSD eksternal.

---

### 3. Smart Staging & Kompresi Database (Stage & Compress)
- **Pindai file berantakan di Downloads, Videos, Pictures, dan Projects:**
  ```bash
  python -m clean_axi stage
  ```
  Mendeteksi installer `.exe` lama, video OBS tanpa nama, dataset zip yang tercecer di Pictures, dan file `.sql` raksasa.
- **Kompresi otomatis file SQL mentah ke .sql.gz (hemat ~90% space):**
  ```bash
  python -m clean_axi compress-sql --all --delete-original
  ```

---

### 4. Manajemen Environment Variable Cache (Env)
- **Periksa status Environment Variable penyimpan cache berat:**
  ```bash
  python -m clean_axi env check
  ```
- **Pindahkan cache HuggingFace (Model AI 10 GB) ke SSD eksternal secara permanen:**
  ```bash
  python -m clean_axi env set --var HF_HOME --val D:\ai_cache
  ```

---

## Struktur Modul

```text
clean-axi/
├── clean-axi.bat         # Windows quick launcher
├── clean_axi/
│   ├── cli.py            # Command Line Interface & multi-command router
│   ├── core/
│   │   ├── utils.py      # Format byte, kalkulasi disk C:
│   │   ├── scanner.py    # Mesin pemindai multikategori
│   │   └── cleaner.py    # Mesin eksekusi transparan & safe wiper
│   └── modules/
│       ├── apps.py       # Cache Spotify, Discord, Windows Temp, ShaderCache
│       ├── agents.py     # Playwright browsers, NPX, Pip, HuggingFace
│       ├── projects.py   # Rust target, Node node_modules, .venv, .gradle
│       ├── stale.py      # Pelacak Git freshness & Clean Archiver
│       ├── stager.py     # Detektor file tercecer & kompresor SQL gzip
│       └── env_manager.py# Pengelola Environment Variable Windows
```

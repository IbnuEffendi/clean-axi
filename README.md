# clean-axi

Transparent Developer, App & AI Agent Storage Hygiene Tool.

`clean-axi` adalah tool baris perintah (CLI) yang dirancang khusus untuk alur kerja developer modern, *vibe coding*, dan pengguna AI agent. Tool ini memberikan transparansi penuh terhadap kapasitas disk, membedakan file yang aman dibersihkan (*rebuildable artifacts*) vs kode sumber penting, serta membersihkan sisa-sisa cache runtime agent.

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

## Panduan Penggunaan (Quick Start)

### 1. Pindai Penyimpanan (Scan)
Melihat seluruh item yang bisa dibersihkan secara transparan:
```bash
python -m clean_axi scan
```

Untuk AI Agent (Format TOON padat token):
```bash
python -m clean_axi scan --format toon
```

### 2. Mode Simulasi (Dry Run)
Melihat preview simulasi tanpa menghapus apa pun:
```bash
python -m clean_axi clean --dry-run
```

### 3. Eksekusi Pembersihan (Clean)
- **Bersihkan Kategori Tertentu:**
  ```bash
  python -m clean_axi clean --category apps
  python -m clean_axi clean --category agents
  python -m clean_axi clean --category projects
  ```
- **Bersihkan Satu Target Spesifik:**
  ```bash
  python -m clean_axi clean --target proj_ferrocut_target
  python -m clean_axi clean --target playwright_browsers
  ```
- **Bersihkan Seluruh Target Aman:**
  ```bash
  python -m clean_axi clean --all
  ```

---

## Struktur Modul

```text
clean-axi/
├── clean-axi.bat         # Windows quick launcher
├── clean_axi/
│   ├── cli.py            # Command Line Interface & formatter
│   ├── core/
│   │   ├── utils.py      # Format byte, kalkulasi disk C:
│   │   ├── scanner.py    # Mesin pemindai multikategori
│   │   └── cleaner.py    # Mesin eksekusi transparan & safe wiper
│   └── modules/
│       ├── apps.py       # Cache Spotify, Discord, Windows Temp, ShaderCache
│       ├── agents.py     # Playwright browsers, NPX, Pip, HuggingFace
│       └── projects.py   # Rust target, Node node_modules, .venv, .gradle
```

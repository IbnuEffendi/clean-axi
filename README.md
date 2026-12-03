# clean-axi

Transparent Windows PC Optimization CLI & AI Agent Skill (v0.6.0).

`clean-axi` adalah tool baris perintah (CLI) dan skill AI agent untuk mengoptimalkan **storage**, **RAM**, **startup apps**, dan **aplikasi/bloatware** di Windows secara aman dan transparan.
Tool ini menggantikan kebutuhan export manual WizTree lewat pemetaan disk multi-threaded bawaan, memindai cache dan artefak build berdasarkan tingkat risiko, mendeteksi proses background diam-diam, serta menonaktifkan startup apps secara reversibel.

---

## Jaminan Keamanan Utama (v0.6.0)

1. **Recycle Bin by Default:**
   Penghapusan file dan folder melalui `clean`, `backup --delete-source`, `archive`, dan `compress-sql --delete-original` otomatis dikirim ke Windows Recycle Bin kecuali flag `--permanent` diberikan secara eksplisit.
2. **Model Risiko 4 Tier:**
   - **Tier 1 (`tier1_safe`):** Windows Temp, CrashDumps, log aplikasi, cache media (Spotify, Discord, Steam, CapCut, Intel Shader), duplikat Electron lama yang tidak sedang berjalan, dan scratch agent yatim.
   - **Tier 2 (`tier2_confirm`):** Artefak build project (`node_modules`, `target`, `.venv`, `build`, `dist`), cache `pip`/`npm`, `Playwright` browsers, serta model AI `HuggingFace`.
     Perintah `clean-axi clean --all` hanya membersihkan Tier 1 kecuali `--include-tier2` diberikan.
   - **Tier 3 (Move / Compress / Archive):** Kompresi SDK in-place (`NTFS LZX`), migrasi folder ke drive kedua dengan NTFS Directory Junction (`--link`), kompresi `.sql` terverifikasi CRC32, dan relokasi environment variable.
   - **Tier 4 (Review Read-Only):** Audit aplikasi lama/bloatware, proses background RAM, dan Windows services opsional.
3. **Locklist Persisten & Guard Path Sistem:**
   Locklist di `~/.cleanaxirc` ditegakkan di seluruh perintah destruktif, disertai blokir path sistem Windows (`C:\Windows`, root drive, `UserProfile`), junction/symlink, dan path traversal.
4. **Audit RAM & Services 100% Read-Only:**
   `audit-apps` dan `audit-ram` tidak pernah melakukan auto-kill proses, auto-uninstall aplikasi, atau auto-disable service Windows.
   Kontrol startup (`startup disable/enable`) hanya mengubah entry `HKCU\...\Run` lewat `StartupApproved\Run` (reversibel via Task Manager) dan memblokir entry sistem/driver.
5. **Atomic Backup & Registry API Aman:**
   `backup --link` memverifikasi exit code `robocopy` (`< 8`) dan jumlah byte/file hasil salinan sebelum melakukan swap atomik dengan rollback otomatis jika junction gagal.
   `env set` menulis langsung ke `HKCU\Environment` via `winreg` tanpa interpolasi shell/PowerShell.

---

## Cara Install CLI & Skill

### Prasyarat
- Windows 10 atau Windows 11.
- Python 3.8+ dan `pip`.
- `git` (opsional, jika clone langsung dari GitHub).

### Opsi 1 - Instalasi Otomatis (`install.bat`)
Script `install.bat` akan memasang CLI `clean-axi` secara global dan otomatis menyalin `SKILL.md` ke folder skill **Antigravity / Gemini**, **Claude Code**, dan **`.agents`** jika folder konfigurasi tersebut terdeteksi:

```powershell
git clone https://github.com/IbnuEffendi/clean-axi.git
cd clean-axi
.\install.bat
```

### Opsi 2 - Instalasi Manual (CLI + Copy `SKILL.md`)

1. **Install CLI secara global:**
   ```powershell
   git clone https://github.com/IbnuEffendi/clean-axi.git
   cd clean-axi
   pip install -e .
   ```
   Atau langsung dari GitHub tanpa clone manual:
   ```powershell
   pip install git+https://github.com/IbnuEffendi/clean-axi.git
   ```

2. **Daftarkan `SKILL.md` ke AI agent pilihan Anda:**

   - **Antigravity / Gemini CLI:**
     ```powershell
     mkdir "$env:USERPROFILE\.gemini\config\skills\clean-axi" -Force
     Copy-Item ".\SKILL.md" "$env:USERPROFILE\.gemini\config\skills\clean-axi\SKILL.md" -Force
     ```
   - **Claude Code:**
     ```powershell
     mkdir "$env:USERPROFILE\.claude\skills\clean-axi" -Force
     Copy-Item ".\SKILL.md" "$env:USERPROFILE\.claude\skills\clean-axi\SKILL.md" -Force
     ```
   - **Agent lain yang memakai `.agents`:**
     ```powershell
     mkdir "$env:USERPROFILE\.agents\skills\clean-axi" -Force
     Copy-Item ".\SKILL.md" "$env:USERPROFILE\.agents\skills\clean-axi\SKILL.md" -Force
     ```

3. **Verifikasi instalasi:**
   ```powershell
   clean-axi status
   ```

---

## Cara Memakai Lewat AI Agent (Contoh Prompt)

Setelah `SKILL.md` terpasang, Anda tidak perlu menghafal perintah CLI.
Cukup ketik permintaan dengan bahasa natural kepada AI agent Anda:

- **Optimasi PC menyeluruh (Storage + RAM):**
  *"Bersihkan dan optimalkan laptop saya, cek storage sama RAM."*
- **Cek ruang disk tanpa WizTree:**
  *"Disk C saya penuh, cek apa yang paling banyak makan tempat tanpa WizTree."*
- **Cek RAM, startup diam-diam & bloatware:**
  *"Laptop terasa lemot, cek aplikasi yang jalan diam-diam di background, startup apps, dan bloatware yang bisa dimatikan."*
- **Audit aplikasi yang jarang dipakai:**
  *"Cek aplikasi yang sudah lama tidak saya pakai dan kandidat bloatware di Windows."*
- **Memicu skill secara eksplisit:**
  *"Pakai skill clean-axi untuk audit laptop saya."*

Agent akan otomatis menjalankan audit read-only terlebih dahulu, memandu Anda dengan pertanyaan singkat jika diperlukan, menampilkan preview `--dry-run`, dan meminta konfirmasi sebelum mengubah apa pun.

---

## Referensi Perintah CLI

### 1. Pemetaan Disk & Status Storage (Tanpa WizTree)
```sh
clean-axi status
clean-axi map --format table
clean-axi map --preset system --depth 3 --top 20
clean-axi map --format toon
```

### 2. Scan & Pembersihan Aman (Recycle Bin Default)
```sh
clean-axi scan --format table
clean-axi clean --all --dry-run
clean-axi clean --all
clean-axi clean --target spotify_cache --dry-run
clean-axi clean --all --include-tier2 --dry-run
```

### 3. Audit RAM, Background Apps, Startup & Services
```sh
clean-axi audit-ram
clean-axi audit-ram --format toon
clean-axi startup list
clean-axi startup disable "<nama-entry>" --dry-run
clean-axi startup enable "<nama-entry>"
```

### 4. Audit Aplikasi Lama & Bloatware
```sh
clean-axi audit-apps
clean-axi audit-apps --unused-days 90 --format toon
clean-axi audit-apps --bloatware-only
```

### 5. Kompresi SDK, Backup + Junction, Staging & Env Var
```sh
clean-axi compact --sdk flutter --dry-run
clean-axi backup "C:\path\to\dataset" "D:\DATASETS" --link --dry-run
clean-axi env check
clean-axi env set --var HF_HOME --val D:\ai_cache\hf
clean-axi lock list
clean-axi lock add "client_secret*"
clean-axi stale --days 45
clean-axi archive --project my-old-app --dest D:\ARCHIVES --dry-run
clean-axi stage
clean-axi triage
clean-axi compress-sql --all --dry-run
clean-axi audit-python
```

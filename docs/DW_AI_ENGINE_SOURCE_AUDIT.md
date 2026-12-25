# DW AI Engine Source Audit

Tanggal audit: 2026-12-25
Ref yang diperiksa: `feat/direct-runtime-messaging` (PR #121; hasil audit diperbarui setelah penyelarasan acceptance tests).

## Ringkasan keputusan

**Status: belum ada satu jalur produksi yang memenuhi batasan "hanya mesin AI DW".** Source saat ini memiliki beberapa jalur inferensi yang terpisah:

1. Pada baseline `main` sebelum PR #121, jalur DW Terminal mengirim pesan ke Cloudflare Worker, lalu GitHub Actions Terminal Runner memanggil Cloudflare Workers AI. Itu adalah AI eksternal. Perubahan pada PR #121 kini menghapus rute inferensi Worker dan callback tersebut dari branch kandidat.
2. Modul Python `llm_provider.py` pada HEAD audit awal menyediakan backend lokal loopback dan Inferway. Dalam pekerjaan lanjutan PR ini, dukungan Inferway sudah dihapus dari adapter Python dan tesnya; backend Python yang tersisa hanya loopback lokal.
3. Pada awal audit PR #121, file Kotlin/JNI `LocalInferenceEngine` dan native build source belum ada pada branch aktif. Penelusuran riwayat menemukan scaffold native pada branch lama `feat/android-llama-cpp-runtime`; scaffold tersebut kini telah dipulihkan ke PR #121: `LocalInferenceEngine`, `LlamaCppLocalInferenceEngine`, JNI bridge, CMake, dan pinned llama.cpp source. Ini membuktikan source scaffold tersedia, tetapi belum membuktikan native build berhasil, model dapat dimuat di perangkat, atau Terminal memanggilnya.
4. Tidak ditemukan bukti source bahwa DW memiliki bobot model generatif proprietary sendiri. DW saat ini adalah runtime/orchestrator, conversation, brain, memory, dan adapter inferensi yang mengandalkan model eksternal/lokal yang dipasang.

Kesimpulan: **Qwen dapat diganti tanpa membuang orkestrasi DW**, karena adapter inferensi dirancang untuk model lokal yang kompatibel. Namun, menghapus Qwen tidak berarti DW dapat menghasilkan bahasa tanpa model inferensi. Model lokal alternatif tetap diperlukan, kecuali DW kelak memiliki model generatif sendiri yang benar-benar dibangun dan diuji.

## 1. Jalur pesan Android saat ini

Source yang diperiksa:
- `android/app/src/main/java/id/dw/terminal/TerminalApi.kt`
- `android/app/src/main/java/id/dw/terminal/MainActivity.kt`
- `services/dw-memory-gateway/src/worker.ts`
- `services/dw-memory-gateway/src/terminal-hub.ts`
- `.github/workflows/dw-terminal-runner.yml`
- `dw_engine/terminal_runner.py`

Alur yang ditemukan:

1. Android memanggil `POST /v1/terminal/messages`.
2. Worker memvalidasi autentikasi, mengenkripsi pesan, dan menyimpan ke D1 dengan status `pending`.
3. Endpoint mengembalikan HTTP 202 (pesan diterima/diantrekan), bukan jawaban AI.
4. Durable Object dapat mencoba `workflow_dispatch` ke GitHub Actions jika token opsional tersedia. Jadwal workflow tetap berjalan setiap lima menit sebagai recovery.
5. Runner mengklaim pesan, mengambil history dari Worker, membangun `ConversationEngine`, lalu mengirim jawaban ke Worker untuk disimpan.
6. Android menerima notifikasi WebSocket dan membaca inbox/history; HTTP polling menjadi jalur pemulihan.

Konsekuensi: WebSocket hanya memberi notifikasi. WebSocket bukan koneksi inferensi. Pesan belum dibalas pada request yang sama; pengguna menerima status antrean terlebih dahulu.

## 2. Mesin inferensi yang benar-benar dipakai Terminal Runner

Pada baseline `main`, `dw_engine/terminal_runner.py` menginjeksi callback `_cloudflare_inference(...)` ke `ConversationEngine`, yang memanggil `POST /v1/terminal/inference`. PR #121 menghapus callback tersebut; Runner sekarang membangun `ConversationEngine()` dengan adapter lokal default.

Di `services/dw-memory-gateway/src/worker.ts`:
- Worker baseline mengunci model `@cf/zai-org/glm-4.7-flash` dan memanggil `env.AI.run(...)`;
- PR #121 menghapus binding `AI`, fungsi inferensi, route `/v1/terminal/inference`, dan test yang mengharapkan Workers AI;
- test baru memastikan route hosted AI tidak tersedia pada kandidat branch.

Jadi baseline produksi sebelum perubahan memakai Cloudflare Workers AI; kandidat PR tidak lagi memanggilnya. Runner kandidat memakai backend lokal loopback yang harus tersedia pada host Runner agar dapat menjawab.

## 3. Provider Python dan status Qwen

Di `llm_provider.py` setelah perubahan pada PR ini:
- backend `local` mengirim permintaan ke endpoint HTTP loopback yang wajib menunjuk ke localhost/127.0.0.1 dengan port eksplisit;
- dukungan Inferway, endpoint HTTPS, header API key, dan cabang streaming Inferway telah dihapus;
- provider selain `local` ditolak;
- nama model lokal diberikan melalui `DW_LOCAL_MODEL`; tidak ada ketergantungan kode pada nama Qwen.

Dokumen model:
- `docs/GGUF_LOCAL_INFERENCE.md` menyebut artefak Qwen2.5-Coder 0.5B GGUF dan bootstrap llama.cpp.
- `docs/LOW_MEMORY_LOCAL_INFERENCE.md` menyebut Qwen2.5-Coder 0.5B melalui Ollama.
- `docs/local-inference-runtime-options.md` memilih Qwen2.5-0.5B-Instruct Q3_K_M sebagai kandidat awal Android, tetapi secara eksplisit menyatakan model belum diimpor/dimuat dan inferensi perangkat belum terverifikasi.

Dengan demikian, Qwen adalah model kandidat/artefak pada jalur lokal yang terdokumentasi, bukan implementasi inti Brain atau ConversationEngine. Adapter lokal berpotensi menerima model GGUF lain yang kompatibel, tetapi belum ada model alternatif yang telah dipasang dan dibuktikan.

## 4. Android llama.cpp

Riwayat branch lama dan source yang kini dipulihkan pada PR #121 menyediakan implementasi scaffold berikut:
- integrasi native llama.cpp melalui NDK/CMake dan JNI telah ditulis;
- model dapat diimpor ke penyimpanan privat aplikasi dan dimuat secara eksplisit;
- jalur Android dan Python loopback masih terpisah;
- transport Android/Gateway/Runner belum menghubungkan inferensi lokal tersebut;
- inferensi pada perangkat dan performa aktual belum diverifikasi.

Ini kandidat paling jelas untuk inferensi tanpa layanan AI eksternal dan tanpa biaya API. Scaffold native kini ada di PR #121, tetapi masih belum terhubung ke UI Terminal, ConversationEngine, mailbox, atau jalur reply Worker. Scaffold Android dipertahankan sebagai kandidat terpisah, bukan target validasi workstream ini. Validasi emulator Android dibatalkan sesuai keputusan pengguna. Fokus saat ini adalah runtime Python lokal pada host GitHub/Codespaces dan bukti request → inferensi lokal → response. Tidak boleh mengasumsikan Qwen harus dipakai.

## 5. Memori, runtime, dan batas proses

- D1 Worker menyimpan mailbox pesan terenkripsi dan menjadi sumber history jarak jauh.
- Setiap eksekusi GitHub Runner membuat direktori runtime sementara di `RUNNER_TEMP`, termasuk SQLite runtime dan mailbox lokal. Ini bukan runtime DW yang selalu hidup.
- `dw_engine/runtime.py` menyediakan memory/knowledge dan task ledger SQLite lokal.
- `services/dw-memory-service` adalah layanan FastAPI/PostgreSQL legacy/reference untuk migrasi dan README-nya secara eksplisit melarang provisioning/deployment. Ini bukan server inferensi DW.
- Python adapter lokal hanya dapat mengakses loopback host tempat proses Python berjalan. Jika Python dijalankan di GitHub-hosted runner, `127.0.0.1` menunjuk ke runner itu, bukan ke Android.

Implikasi: memindahkan jadwal Runner ke host lain saja tidak menyelesaikan kebutuhan. Runtime harus memiliki akses langsung ke mesin inferensi lokal yang dipilih dan ke penyimpanan/memori dengan lifecycle yang benar.

## 6. Keamanan yang harus dipertahankan

Jalur Worker saat ini memiliki autentikasi installation/HMAC, nonce/timestamp, enkripsi AES-GCM dengan AAD terikat owner/installation/direction/message, rate limiting, dan audit/security tables. Android menandatangani request dan mengirim owner token. Audit ini hanya membaca source; tidak ada secret yang dibaca atau diubah.

Perubahan AI berikutnya harus mempertahankan kontrak autentikasi, otorisasi, enkripsi, rate limit, audit, serta privilege. Tidak ada rekomendasi untuk menonaktifkan Runner sebelum pengganti lolos end-to-end acceptance.

## 7. Hosting dan biaya

| Kandidat | Kecocokan yang terlihat di source | Status |
|---|---|---|
| Android + native llama.cpp | Inferensi lokal in-process; menghindari API AI eksternal; sudah ada interface native | Kandidat utama untuk diuji, tetapi model/inferensi perangkat dan integrasi chat belum terbukti |
| Python + loopback llama.cpp di host runtime | Cocok dengan `llm_provider.py` dan GGUF | Dapat berjalan bila proses model dan Python berada pada host yang sama; host gratis/always-on belum diverifikasi |
| Cloudflare Worker | Sudah berfungsi sebagai gateway, auth, D1, mailbox, notifikasi | Boleh dipertahankan sebagai infrastruktur; Workers AI tidak boleh menjadi mesin AI |
| GitHub Actions Runner | Menjalankan job terjadwal/dispatch, proses bersifat sementara | Bukan jalur komunikasi langsung atau host inference persisten yang telah dibuktikan |
| `dw-memory-service` Docker | Layanan data/migrasi PostgreSQL legacy | Bukan runtime inferensi; jangan deploy |
| Inferway | Dukungan di adapter Python sudah dihapus pada PR ini; konfigurasi environment lama tidak dibaca oleh adapter | Tidak lagi menjadi backend Python yang dapat dipilih |

Tidak ada layanan hosting gratis yang telah dibuktikan cocok untuk menjalankan proses model DW secara persisten. Tidak ada resource dibuat, deployment dilakukan, atau biaya ditimbulkan selama audit.

## 8. Inventaris perubahan yang diperlukan

1. Baseline `main` masih memakai Workers AI. Pada branch PR #121, route dan callback Workers AI sudah dihapus; Runner tetap dipertahankan tetapi hanya memakai inferensi lokal. Karena runtime lokal belum dibuktikan tersedia pada host Runner dan Android, PR belum boleh di-merge/deploy atau dianggap siap cutover.
2. Dukungan Inferway telah dihapus dari `llm_provider.py` dan tes terkait; konfigurasi/secret lama tidak dibaca atau diubah.
3. Interface `DWInferenceEngine` dan adapter `LocalLoopbackInferenceEngine` telah ditambahkan pada PR ini; `ConversationEngine` sekarang menerima engine melalui dependency injection. Backend lokal tetap hanya adapter Python loopback, belum terhubung ke Android.
4. Hubungkan Android `LocalInferenceEngine` (atau satu runtime lokal terverifikasi lain) ke `ConversationEngine`/Brain dan alur pesan Terminal.
5. Tentukan lifecycle untuk context/history/task ledger/memory agar tidak hilang saat Runner berakhir atau aplikasi Android berpindah ke background.
6. Implementasikan request-response langsung atau stream yang teruji; jangan mengembalikan HTTP 202 sebagai seolah-olah jawaban AI selesai.
7. Pertahankan Runner sebagai recovery/manual path sampai pengganti lolos tes autentikasi, inferensi lokal, memori, idempotensi, error/recovery, dan respons nyata ke client.
8. Setelah model alternatif dipilih, uji model tanpa mengikat arsitektur pada nama Qwen. Rekam lisensi, revision, checksum, ukuran, ABI, RAM, context, dan hasil inference.

## 9. Urutan pekerjaan yang direkomendasikan

**Tahap A — rapikan batas inferensi (berjalan):**
- kontrak `DWInferenceEngine` dan adapter `LocalLoopbackInferenceEngine` sudah ditambahkan;
- `ConversationEngine` sudah menerima engine melalui dependency injection;
- Inferway sudah dihapus dari adapter Python dan tesnya;
- branch kandidat PR #121 sudah menghapus rute Cloudflare Workers AI; baseline produksi belum berubah sampai PR di-merge/deploy. Jalur lokal kandidat masih membutuhkan runtime model pada host yang sama dan acceptance end-to-end.

**Tahap B — bukti mesin lokal:**
- jangan menjadikan emulator Android sebagai acceptance untuk pekerjaan ini;
- konfigurasi dan jalankan runtime Python + llama.cpp lokal pada host GitHub/Codespaces yang sama, dengan model GGUF yang kompatibel dan tanpa provider eksternal;
- buktikan satu request nyata menghasilkan jawaban melalui `ConversationEngine`;
- sambungkan bukti inferensi ke konteks percakapan, memory, dan task ledger DW. Scaffold Android tetap terpisah dan tidak menjadi blocker workstream ini.

**Tahap C — direct messaging:**
- ubah transport Android agar pesan dapat diproses oleh runtime lokal dan respons langsung tampil/tersimpan;
- pertahankan Worker untuk sinkronisasi/memory jika dibutuhkan, tanpa menjadikannya mesin AI;
- uji restart, background/foreground, retry, duplikasi, timeout, serta pemulihan.

**Tahap D — cutover:**
- acceptance end-to-end harus lulus terlebih dahulu;
- baru pertimbangkan penghapusan jalur lama/Runner dari jalur utama dengan keputusan cutover terpisah.

## Batas audit

Audit ini berbasis source dan dokumentasi pada branch PR #121. Perubahan kandidat menghapus Workers AI dan Inferway dari jalur aktif pada branch, tetapi baseline `main`/produksi belum berubah sebelum merge/deploy. Runner kandidat masih memakai adapter lokal loopback; belum ada bukti runtime model tersedia di GitHub-hosted Runner. Emulator Android tidak termasuk acceptance workstream ini. Ini bukan uji inferensi runtime, tidak mengukur performa model, tidak memeriksa nilai secret, tidak memeriksa konfigurasi rahasia/produksi, dan tidak membuktikan deployment aktif. Tidak ada autentikasi, secret, workflow, atau deployment produksi yang diubah.

# DW AI Engine and Runtime Audit

Tanggal audit: 2026-12-25
Ref: `feat/direct-runtime-messaging` (PR #121).

## Keputusan arsitektur yang wajib dipertahankan

**DW adalah otak dan mesin AI. Cloudflare hanya infrastruktur komunikasi dan penyimpanan.** Inferensi hanya boleh berlangsung pada model lokal yang dijalankan oleh runtime DW. Tidak ada Workers AI, Inferway, Gemini, OpenAI, provider eksternal, atau fallback AI eksternal.

Pembangunan Android/APK bukan bagian dari PR #121. Pekerjaan Android hanya boleh dimulai setelah PR #121 selesai, seluruh acceptance runtime lulus, dan pengguna memberi izin eksplisit secara terpisah. Kelulusan PR tidak otomatis memberi izin.

## 1. Pembagian tanggung jawab

### DW
- Menjalankan inferensi melalui model lokal pada host runtime yang sama.
- Mengelola Conversation Engine, Brain, konteks percakapan, memori, task ledger, eksekusi tugas, dan recovery.
- Menyusun balasan dan mengirimkannya kembali melalui gateway.

### Cloudflare
- Worker sebagai gateway pesan masuk/keluar.
- D1 untuk metadata pesan, status, dan antrean.
- Mailbox terenkripsi dan persistence agar pesan tidak hilang.
- Durable Object untuk notifikasi WebSocket dan dispatch workflow.
- Tidak menjalankan inferensi, memilih model, atau mengambil alih fungsi otak DW.

Alur target: pengguna → Worker/mailbox → runtime DW → inferensi lokal → conversation/memory/task orchestration → Worker menyimpan/meneruskan balasan → pengguna.

## 2. Jalur pesan yang ada pada branch

Source yang diperiksa:
- `services/dw-memory-gateway/src/worker.ts`
- `services/dw-memory-gateway/src/terminal-hub.ts`
- `dw_engine/terminal_runner.py`
- `.github/workflows/dw-terminal-runner.yml`

Temuan:
1. Worker menerima pesan melalui endpoint terminal, melakukan autentikasi installation/HMAC, mengenkripsi isi, lalu menyimpan pesan ke D1.
2. Worker mengirim notifikasi `message_available` ke Durable Object.
3. Durable Object dapat memicu `workflow_dispatch` ke `DW Terminal Runner` jika secret dispatch yang sudah dikonfigurasi tersedia. Dispatch dibatasi satu kali dalam jendela 10 detik.
4. Runner mengklaim pesan, mengambil history melalui API terautentikasi, menjalankan `ConversationEngine`, lalu mengirim balasan melalui Worker.
5. Jadwal lima menit masih tersedia sebagai jalur recovery jika dispatch tidak tersedia atau gagal.
6. WebSocket Durable Object saat ini adalah kanal notifikasi cursor, bukan mesin inferensi dan bukan runtime DW yang selalu hidup.

Konsekuensi: dispatch event dapat menjadi jalur utama setelah konfigurasi live terbukti; jadwal tetap hanya recovery. Jangan menyebut sistem real-time atau langsung sebelum event dispatch, inferensi lokal, dan pengiriman balasan terbukti secara end-to-end.

## 3. Mesin inferensi lokal pada branch

- `DWInferenceEngine` adalah kontrak mesin inferensi milik DW.
- `LocalLoopbackInferenceEngine` meneruskan permintaan ke backend lokal.
- `ConversationEngine` menerima engine melalui dependency injection.
- `llm_provider.py` hanya menerima backend `local` dan menolak endpoint selain HTTP loopback dengan port eksplisit.
- Dukungan Inferway sudah dihapus.
- Binding Workers AI, route `/v1/terminal/inference`, implementasi inference Worker, dan callback Runner ke Workers AI sudah dihapus.
- Binding `AI` yang tersisa di `services/dw-memory-gateway/cloudflare.config.ts` juga sudah dihapus.

Tidak ada bukti bahwa DW memiliki bobot model generatif proprietary sendiri. DW menyediakan runtime, orkestrasi, conversation, Brain, memory, dan task system; model lokal tetap diperlukan untuk menghasilkan bahasa.

## 4. Model lokal dan bootstrap Runner

Workflow `DW Terminal Runner` kini:
- Menyiapkan Ollama pada host GitHub Actions yang sama dengan proses Python DW.
- Menjalankan server Ollama hanya pada loopback `127.0.0.1:11434`.
- Menggunakan model `qwen2.5-coder:1.5b-instruct-q5_0` sebagai model awal untuk bootstrap, bukan sebagai ketergantungan arsitektur permanen.
- Menyimpan model weights dalam cache Actions agar tidak perlu mengunduh ulang setiap eksekusi.
- Mengatur `DW_LOCAL_MODEL_URL`, `DW_LOCAL_MODEL`, timeout, dan batas output sebelum Runner memproses pesan.
- Tidak menyediakan fallback AI eksternal.
- Memproses maksimal satu pesan per eksekusi Runner saat ini.

Model dapat diganti dengan model lokal lain yang kompatibel melalui konfigurasi dan acceptance terpisah. Qwen bukan bagian dari kontrak `DWInferenceEngine`.

**Status validasi pada branch:** Worker suite lulus 48/48 tes, termasuk 4 tes dispatch Durable Object; type-check, build Worker tanpa deploy, D1 schema/cursor checks, dan pemeriksaan health/readiness Worker live (read-only) juga lulus. **Status local inference: PASS pada commit `8b7d889`.** Workflow `DW Local Inference Acceptance` menjalankan model `qwen2.5-coder:1.5b-instruct-q5_0` pada GitHub-hosted Runner, memanggil `ConversationEngine` melalui Unified Brain, mencatat satu inferensi nyata, menyimpan request dan reply, serta lulus pemeriksaan memory hash-chain, task-ledger retry/completion/stale recovery, dan terminal duplicate-reply recovery. Tidak ada fallback eksternal. Model weights berhasil disimpan di Actions cache untuk pemakaian Runner berikutnya. Bukti ini memvalidasi jalur lokal terisolasi; belum membuktikan Worker dispatch atau pesan nyata pengguna melalui gateway.

## 5. Lifecycle dan persistence

- GitHub-hosted Runner bersifat ephemeral; proses dan direktori lokalnya berakhir setelah job selesai.
- Model weights dapat dipulihkan melalui Actions cache, tetapi itu tidak membuat proses DW selalu hidup.
- History percakapan saat ini direhidrasi dari Worker untuk setiap eksekusi.
- Runtime SQLite lokal yang dibuat oleh Runner berada di direktori sementara.
- Memory/task ledger/recovery telah memiliki acceptance terisolasi, tetapi kesinambungan state operasional antar-job masih harus dibuktikan dan diselaraskan dengan penyimpanan yang memang ditujukan untuk itu.

Jadi, event dispatch mengurangi waktu tunggu dibanding hanya polling lima menit, tetapi tidak sama dengan satu proses DW persisten. Local inference acceptance sudah lulus; yang masih harus dibuktikan adalah event-triggered Worker message → GitHub workflow dispatch produksi dengan secret yang sudah dikonfigurasi → claim mailbox → local model inference → reply melalui Worker, termasuk recovery bila dispatch/runtime gagal. Unit test DO tidak membuktikan secret produksi terpasang atau dispatch live berhasil.

### Brain dan self-modification

- Jalur pesan bebas pada `TerminalResponder.handle()` memanggil `runtime.brain.invoke("conversation", "reply_to_message", ...)`. Unified Brain mengikat handler percakapan, mengambil pengetahuan yang relevan, lalu memanggil `ConversationEngine` dengan adapter inferensi lokal.
- Jadi, inferensi dan orkestrasi percakapan sudah melalui Brain; Terminal Runner masih menjadi transport/trigger GitHub Actions, bukan otak dan bukan server DW yang selalu hidup.
- Self-modification belum tersambung sebagai operasi eksekusi dari jalur pesan/Brain. Brain kini menyediakan capability `native_engineering.inspect` yang read-only dan perintah `/self-modification status` untuk melaporkan apakah runtime benar-benar berada di checkout DW, grant roadmap tersedia, allowlist efektif, serta policy self-edit yang benar-benar aktif; runtime terisolasi harus melaporkan `blocked`. `Runtime.prepare_native_engineering()`/`native_pipeline` tetap proposal-only; `runner.run_external()` menolak DW sebagai target; `workflow.generate()` memiliki jalur self-edit terpisah yang membutuhkan roadmap owner grant dan path allowlist. Workflow messaging saat ini hanya menjalankan `dw_engine.terminal_runner`, bukan lifecycle self-edit.
- Jalur self-edit kini menggunakan full regression suite dan deterministic quality checks sebagai gate; independent reviewer tidak lagi menjadi syarat untuk self-modification. Gerbang transisi task dan release evidence juga sudah diselaraskan: `validation_passed` + required checks yang menentukan kesiapan, sedangkan referensi independent review bersifat opsional. Namun self-edit belum terhubung ke pesan percakapan/Brain dan belum dibuktikan melalui acceptance end-to-end.
- Sisa env pass-through Inferway pada `workflow.py` dan workflow Inferway lama telah ditemukan; cleanup branch ini menghapus pass-through dan workflow lama. `llm_provider.py` sendiri hanya menerima local loopback.

## 6. Android/APK — ditunda

Source Android dan scaffold llama.cpp yang sudah ada hanya artefak lama/terpisah. Tidak boleh:
- menambah fitur Android;
- memperbaiki atau mengembangkan integrasi APK;
- menjalankan build APK otomatis;
- menjalankan acceptance emulator;
- menjadikan Android sebagai target, dependency, atau blocker PR #121.

Workflow `DW Terminal Android` dan `DW Terminal Android Emulator Acceptance` sudah diarahkan menjadi manual-only agar perubahan runtime PR tidak memicu pekerjaan Android. Pekerjaan Android baru boleh dibuka setelah PR #121 selesai, acceptance runtime lulus, dan pengguna memberi izin eksplisit.

## 7. Keamanan dan biaya

Pertahankan kontrak Worker yang ada: installation authentication, HMAC, timestamp/nonce replay protection, AES-GCM encryption, rate limiting, audit, dan least-privilege permissions. Audit ini tidak membaca atau mengubah secrets.

Tidak boleh:
- menambahkan provider AI eksternal;
- mengubah autentikasi, otorisasi, enkripsi, rate limit, audit, atau privilege;
- membuat resource berbayar atau menimbulkan biaya tanpa izin eksplisit;
- menghapus Terminal Runner sebelum jalur pengganti lulus acceptance.

## 8. Acceptance PR #121

1. Pesan diterima melalui gateway dengan autentikasi yang sudah ada.
2. Pesan baru memicu event dispatch saat konfigurasi dispatch tersedia; schedule lima menit hanya recovery.
3. Runner menyiapkan model lokal pada host yang sama dan server hanya mendengarkan loopback.
4. `ConversationEngine` benar-benar melakukan inferensi lokal dan menghasilkan balasan.
5. Tidak ada panggilan AI eksternal atau fallback.
6. Balasan tersimpan di mailbox dan dapat dibaca kembali oleh klien.
7. Memory, task ledger, idempotensi, timeout, restart, dan recovery teruji.
8. Kegagalan model/dispatch tidak menghilangkan pesan dan dapat dipulihkan.
9. Buktikan bagaimana memory/task ledger yang diperlukan untuk kontinuitas lintas eksekusi Runner dipertahankan; SQLite di `RUNNER_TEMP` bersifat ephemeral dan tidak boleh diklaim sebagai penyimpanan lintas job.
10. Android tetap tidak disentuh sampai PR selesai, acceptance lulus, dan ada izin eksplisit pengguna.

## Batas audit

Audit ini berbasis source pada branch PR #121. Local inference acceptance terisolasi telah lulus, tetapi CI hijau tersebut belum membuktikan pesan pengguna melalui Worker sampai balasan diterima klien. Belum ada bukti live end-to-end pada saat audit diperbarui. Tidak ada deployment, cutover, secret read/write, atau perubahan keamanan dilakukan.

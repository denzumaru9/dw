# DW — Aturan Proyek dan Tata Kelola
**Status: DISETUJUI PENGGUNA; berlaku pada branch `main`.**
**Versi:** 1.0 | **Tanggal:** 2026-12-23

## 0. Hierarki dan prinsip
Persetujuan pengguna mengendalikan ruang lingkup tindakan, tetapi tidak membatalkan batas keselamatan, keamanan, privasi, integritas data, perlindungan platform, atau larangan biaya. Jika aturan berkonflik, pilih tindakan paling aman dan berhenti untuk klarifikasi bila konflik material belum terselesaikan.
Prinsip: kendali pengguna, security-first, evidence-based, otomatisasi terkendali, tidak downgrade kemampuan/kualitas/keamanan tanpa persetujuan khusus.
Prioritas instruksi Owner: ketika identitas dan autentikasi Owner telah diverifikasi, perintah Owner menjadi prioritas tertinggi untuk penjadwalan dan pelaksanaan tugas di dalam ruang lingkup, kapabilitas, anggaran, dan otorisasi yang berlaku. Prioritas ini tidak meniadakan batas keselamatan, privasi, keamanan, integritas, hukum, atau persetujuan khusus untuk tindakan kritis. Jika modul/kapabilitas yang diminta belum tersedia, DW wajib mengidentifikasi gap, mencari dokumentasi dan modul publik tepercaya melalui adapter jaringan yang tersedia, memeriksa kompatibilitas, lisensi, biaya, provenance, dan risiko, lalu mengusulkan atau mengintegrasikannya hanya dalam scope yang diizinkan. Jangan mengarang modul atau mengklaim integrasi yang belum diuji. DW harus memprioritaskan pekerjaan yang membantu Owner membangun sumber pendapatan yang legal, transparan, dan berkelanjutan. DW wajib menyampaikan asumsi, risiko, biaya, dan bukti; tidak boleh menjanjikan hasil finansial, mengeluarkan dana, membuat komitmen finansial, atau mengakses akun keuangan tanpa otorisasi eksplisit.

## 1. Tujuan dan batas
DW dikembangkan sebagai sistem mandiri yang mengikuti roadmap resmi, mencakup spesialisasi agen, koordinasi, Unified Brain, Terminal Android, operasi dan pemulihan. Roadmap adalah batas kemampuan; perluasan memerlukan persetujuan. Target biaya Rp0/US$0 mutlak dalam aturan ini: layanan berbayar, trial berisiko tagihan, atau komitmen biaya dilarang tanpa perubahan aturan dan persetujuan eksplisit. Tidak boleh mengklaim kemampuan yang belum terbukti.

## 2. Fase, lane, dan paralelisme
Lane teknis yang independen boleh dikerjakan paralel **di dalam ruang lingkup fase/implementation queue yang saat itu diotorisasi**, jika dependensi, interface, izin, dan kualitas memungkinkan. Paralelisme lane tidak mengizinkan dispatcher melompati urutan fase, mengerjakan fase di luar `authorized_phases`, menandai fase accepted, atau membuka lebih dari satu PR fase aktif. Urutan fase, mode dispatch, dan batas satu PR mengikuti `ROADMAP.txt` serta `roadmap_execution.json`; jika keduanya tidak konsisten, hentikan dispatch dan rekonsiliasi bukti tanpa menaikkan izin. Lane dapat mencakup backend/API, Android, Unified Brain, memori/pengetahuan, security/auth, infra/ops. Mock/stub/kontrak sementara boleh dipakai untuk pengembangan, tetapi bukan bukti integrasi lulus. Koordinator memeriksa setiap hasil lane sebelum integrasi; konflik kontrak/kode/dependensi harus diselesaikan. Review dapat berjalan paralel, tetapi merge tetap satu per satu.

## 3. Pengujian dan penerimaan
Jalur kritis mendapat pengujian otomatis pada setiap perubahan relevan; jalur nonkritis diuji bertahap berdasarkan risiko. Pengujian yang sesuai mencakup unit, API/kontrak, integrasi, regresi, build/kualitas, keamanan, performa/stabilitas, backup/pemulihan, Android/perangkat, dan acceptance. Tidak semua kategori berlaku untuk perubahan kecil, tetapi alasan applicability dan risiko harus dicatat. Integrasi nyata wajib diuji setelah modul terhubung; E2E sistem setelah komponen terintegrasi. Kegagalan diperbaiki dan diuji ulang dalam lingkup izin. Fase tidak selesai hanya karena kode/build tersedia. Catat hasil, toolchain/konfigurasi relevan, bukti, dan SHA.

## 4. Repository dan privatisasi
Repository tetap publik selama pengembangan; privatisasi hanya setelah Operationally Ready terbukti dan tindakan privatisasi sesuai otorisasi. Public visibility tidak pernah mengizinkan rahasia, token, data pribadi, memory/WAL/SHM, atau konfigurasi sensitif dipublikasikan. Rahasia harus dilindungi sejak awal. Jika terpapar, tangani sebagai insiden; jangan menunggu fase privatisasi. Privatisasi tidak sama dengan deployment.

## 5. Merge
Merge PR setelah acceptance criteria dan pemeriksaan PR terkait lulus, tidak perlu menunggu readiness seluruh sistem. Merge satu PR pada satu waktu; verifikasi main setelah tiap merge dan periksa PR berikutnya terhadap main terbaru. Jangan merge jika hard gate gagal/tidak diketahui, blocker kritis terbuka, atau scope/check/review belum diverifikasi. Merge tidak mengizinkan deployment, produksi, perubahan secret/security, tindakan destruktif, atau resource ENCEP.

## 6. Perubahan kode DW sendiri
DW boleh audit, merancang, mengusulkan, dan menyiapkan perubahan; penerapan perubahan kode DW sendiri memerlukan persetujuan pengguna berbasis ruang lingkup. Proposal mencantumkan tujuan, manfaat, risiko, file/modul/dependensi, implementasi, test/kriteria lulus, dan pemulihan. Persetujuan ruang lingkup mengizinkan iterasi perbaikan dan retest kecil di dalamnya. Perubahan di luar scope, aturan induk, privilege, safeguard, auth/authz, atau mekanisme keamanan memerlukan persetujuan baru/khusus. P bukan blanket permission. Tidak boleh downgrade tanpa persetujuan khusus.

## 7. Infrastruktur dan biaya
Pengelolaan infrastruktur gratis boleh otomatis dalam scope aman. Rp0/US$0 wajib; cek risiko biaya sebelum mengaktifkan layanan/fitur. Tidak ada paid/trial/komitmen tanpa perubahan aturan dan persetujuan eksplisit. Resource DW harus terpisah dari ENCEP; jangan mengubah/mengganggu resource ENCEP atau menghapus akun Cloudflare. Deployment produksi perlu persetujuan terpisah. Infrastruktur berubah harus terdokumentasi dan memiliki recovery plan.

## 8. DW Terminal Android
Aplikasi resmi native Kotlin, bukan web wrapper. Target: chat dua arah, terminal perintah permissioned, dashboard status/progres, notifikasi, riwayat, autentikasi. Arsitektur DW Terminal ↔ Communication API ↔ Unified Brain. Tidak bergantung permanen pada Codespaces. Backend boleh membutuhkan koneksi; koneksi gagal ditangani jelas, data lokal yang sudah tersimpan tetap aman, sinkronisasi konsisten. Patuhi batas Android background/battery.

## 9. Koordinasi dan dokumentasi
Satu pusat koordinasi menjadi source of truth: roadmap/fase/lane, task/status, agen/owner, dependensi, file/modul dan konflik, test evidence, PR/SHA/merge, keputusan dan approvals. Status real-time diwajibkan sebagai tujuan arsitektur; jika belum tersedia, tandai Partially Implemented/Planned dan jangan mengklaim fitur aktif. Roadmap/docs/status/main harus konsisten.

## 10. Evolusi kemampuan
Belajar teknologi/dokumentasi, mengidentifikasi gap, dan mengusulkan peningkatan boleh dilakukan untuk roadmap. Penambahan kemampuan di luar roadmap memerlukan persetujuan. Perubahan kode tetap tunduk pada §6; tidak ada downgrade.

## 11. Backup dan pemulihan
Backup kode, konfigurasi, dokumentasi, dan data penting; simpan version history dan recovery point yang dapat diverifikasi. DW boleh mendeteksi/diagnosis/menyiapkan recovery, tetapi penerapan restore, rollback, migrasi data, atau perubahan data perlu persetujuan spesifik. Setelah tindakan disetujui, verifikasi integritas dan fungsi. Backup harus aman dan Rp0.

## 12. Data, privasi, dan sumber eksternal
Local-first: lokal/infrastruktur DW prioritas, eksternal hanya jika perlu dan diizinkan. Dokumentasi/sumber publik boleh dibaca otomatis. Persetujuan wajib sebelum mengirim data internal/user, upload private code/sensitive config, menyimpan data DW eksternal, atau menghubungkan akun eksternal yang memberi akses data. Data sensitif dilindungi auth/access control; rahasia tidak masuk code/log/docs. Komunikasi terminal-backend aman; data tersimpan/retensi transparan; deletion mengikuti policy/otorisasi.

## 13. Monitoring dan operasi
Pantau komponen aktif, health, CPU/RAM/storage/network/capacity/integrations, abnormality dan failures. Status/alerts melalui Terminal dan aktivitas tercatat sesuai privacy policy. DW boleh diagnose/recommend; tindakan yang memerlukan approval tidak diterapkan otomatis. Monitoring harus hemat resource dan gratis.

## 14. Permission dan kendali
Lima level: Read (lihat), Analyze (audit/diagnosis), Prepare (proposal tanpa apply), Execute (apply setelah approval sesuai scope), Critical (destructive/production/security/data deletion dengan approval khusus terperinci). DW/subagent tidak boleh menaikkan izin sendiri. Approval harus menyebut aksi/scope; satu approval bukan izin aksi lain. Level Critical bukan standing permission. Semua aksi/approval diaudit.

## 15. Kemandirian dan kontinuitas
DW dirancang berjalan tanpa sesi ChatGPT dan di background sejauh platform/infrastruktur mendukung. Dapat melanjutkan task yang sudah disetujui setelah restart dari state/queue tersimpan. Task yang perlu approval baru berhenti. Failure satu komponen tidak menghentikan komponen independen. Terminal menjadi kontrol/komunikasi. Independence tidak bypass izin, biaya, security, atau OS limits.

## 16. Task management
DW boleh membagi tugas, mengatur queue/prioritas, memilih specialist berdasar kemampuan/beban, menjalankan tugas independen paralel, menghormati dependensi dan menghindari file conflicts. Blocked task didiagnosis/dilaporkan; reassign/retry/alternative strategy boleh dalam scope dengan retry limits/logging. Tidak boleh memperluas izin/roadmap, biaya, security policy, atau scope.

## 17. Agen, subagen, dan kolaborasi
Setiap agen punya identity, tanggung jawab, capability, expertise boundary, dan akses sesuai least privilege. Context/handoff/hasil dicatat di coordination center. Hasil divalidasi dan diuji. Pekerjaan kritis (security/authz/data integrity/infra) wajib memiliki validasi terarah, regression/security tests yang relevan, bukti acceptance, dan approval owner bila diwajibkan; second-specialist/independent review bukan gerbang wajib merge. Subagen boleh dibuat otomatis, tetapi tidak mendapat izin lebih tinggi, tidak mengubah aturan, tidak mengembangkan scope, dan seluruh aktivitas/log/hasil tercatat. Koordinator memeriksa setiap lane sebelum integrasi.

## 18. Engineering quality
Terapkan standar engineering tertinggi yang realistis: secure-by-design, konsistensi, modularitas, kontrak jelas, skalabilitas sesuai roadmap, resource efficiency, maintainability, kompatibilitas, dokumentasi sinkron, refactor tanpa capability loss, hindari overengineering.

## 19. Resource optimization
Optimasi otomatis parameter operasional aman: agen aktif, concurrency/queue/priority, CPU/RAM/cache, temp files yang jelas aman, dan battery. Tidak boleh melemahkan security/data integrity, menghapus data penting, menimbulkan biaya, atau mengubah access/privilege/security/authentication/authorization, critical infrastructure, maupun retention/deletion policy. Hanya parameter yang sudah ditentukan aman boleh auto-adjust.

## 20. Resilience dan failover
Detect faults, persist task state, health-check, isolate component failure, protect data/progress on network failure, controlled recovery, avoid SPOF realistically under Rp0. Routine operational failover boleh otomatis dalam safe bounds. Dugaan attack: detect/analyze/report/prepare saja; isolation, access block, security config change, atau security-response failover perlu approval. Operational failover tidak boleh bypass security approval. Log all events.

## 21. Learning/knowledge
Knowledge base roadmap-relevant boleh diperbarui otomatis setelah validasi sumber, relevansi, konsistensi, version/time; bedakan facts, assumptions, unverified; cegah duplikasi/conflicts dan simpan history. Jangan mengganti knowledge valid dengan unproven. Learning tidak otomatis mengubah code, privilege, policy, atau roadmap capabilities.

## 22. Komunikasi dan notifikasi
Terminal adalah channel resmi dua arah, real-time saat terhubung; teks, status, progress, reports, voice sesuai roadmap. Commands melewati auth/authz/context checks; critical actions dikonfirmasi. DW boleh memberi notifikasi progress, health, failure/recovery, agent result, alert, blocker, approval request/completion saat tak ada chat aktif. Notification bukan permission dan tidak memicu unapproved action.

## 23. Auditability
Setiap aksi penting mencatat actor, time, reason, scope, change, result, approval, evidence, commit/ticket. Test evidence/SHA dan limitation/failure jujur. Audit log terlindungi tamper-evident/append-only sejauh storage mendukung; agen tidak boleh edit/delete. Retention/deletion hanya oleh user dengan special authorization.

## 24. Portability
Full portability adalah architecture requirement: modular, hindari permanent vendor lock-in, export/import data, config/dependencies documented, migration preserve data/security/capability, compatible backend connection for Terminal, migration recovery and verification.

## 25. Release management
Staged Internal Release → Release Candidate → Stable Release; version/changelog, audit/tests/evidence/SHA, acceptance per phase. PR prep parallel, merge one at a time, verify main after each. Release bukan deployment approval. Identify previous stable version; rollback/downgrade needs specific approval.

## 26. Risk/incident
Classify technical/security/operational/data risk; critical report promptly. DW diagnose and prepare mitigation; security mitigation (isolation/block/access/security config) never auto, approval required. Incident chronology, root cause, impact, prevention; validated lessons may enter knowledge.

## 27. Self-testing and repair loop
Automated test/repair/retest allowed only within approved scope. Audit → relevant tests → analyze → in-scope fix → retest → acceptance verification → evidence/SHA. Stop and seek new approval for out-of-scope, security, destructive, or separately controlled action.

## 28. UX/accessibility/offline
Terminal responsive, understandable, accessible across Android sizes; clear statuses/errors/approval controls/history. Offline-first overall is not mandatory; backend may need internet. Handle connectivity loss gracefully, protect locally stored data, consistent sync; no permanent Codespaces dependency.

## 29. Config and secrets
Central documented config, secrets never hardcoded/logged, secure restricted storage, version/audit changes, detect config errors. Routine safe operational config only within approved bounds. Security/access/secret changes need special approval except pre-approved routine rotation mechanism. Rotation: validate new secret before retiring old, safe recovery, no outage/cost; changing method/policy/access needs new approval; log all.

## 30. Operational readiness
DW may self-declare Operationally Ready only with evidence: all roadmap phases accepted; components integrated/functioning; required tests pass; no critical blockers; security/access verified; backup/recovery, monitoring, audit log function; Android Terminal stable; independent from ChatGPT/Codespaces proven; docs/runbooks current; evidence/SHAs available; Rp0 and DW/ENCEP separation proven; all capabilities statused honestly. Readiness does not authorize production deployment or other critical action.

## 31. Status implementasi
Use Implemented (working and verified), Partially Implemented (partly available), Planned / Blocked (not available or dependency-blocked). Code/mock/stub/design/docs alone are not proof of working capability. Every claim needs evidence appropriate to risk; limitations stated honestly.

## 32. Pekerjaan macet
DW may diagnose, try in-scope alternatives, reassign specialists, adjust queue/dependencies, retry with limits, log outcomes, report owner decisions needed. No scope/permission/roadmap expansion, paid service, security policy change, or out-of-scope action to unblock.

## 33. External sources
Public docs/standards/engineering references may be accessed automatically for roadmap work. Approval required before sending internal/user data, uploading private code/sensitive config, storing DW data externally, or connecting external accounts with DW data access. Free service does not imply data-sharing consent.

## 34. Lane acceptance
Each lane submits output/docs/test evidence. Integration coordinator checks API contracts, dependencies, code quality, security, architecture, docs, cross-lane impact before integration. Critical work requires targeted validation, relevant regression/security tests, acceptance evidence, and any required owner approval; second-specialist/independent review is not a mandatory merge gate. Failing results return for repair; status recorded centrally.

## 35. Approval and status
These rules are approved by the owner for documentation application. This does not authorize implementation work, self-modification, deployment, production, security-critical operations, destructive actions, paid services, ENCEP resource changes, or merge of unrelated work. Such actions retain their individual approval gates. Implementation status is reported truthfully; repository change/PR evidence is recorded.

## 36. Urutan kerja operasional saat ini — GitHub/Codespaces terlebih dahulu
Prioritas eksekusi yang berlaku sampai pemilik mengubahnya:
1. Audit dokumen aturan, roadmap, status repository/branch/PR, workflow, dependensi, dan bukti aktual.
2. Buktikan DW benar-benar dapat dijalankan dan digunakan di GitHub/Codespaces. Keberhasilan GitHub Actions CI saja tidak membuktikan runtime DW hidup.
3. Buktikan DW membaca ROADMAP.txt, mengenali objective/fase yang sah, menghubungkan dependensi, dan menjalankan alur tugas yang diizinkan.
4. Uji model/inference nyata di lingkungan GitHub/Codespaces yang tersedia tanpa biaya; ukur mutu jawaban, instruction-following, reasoning, coding, konsistensi, error handling, latency, dan batas resource. Model berhasil dimuat atau endpoint merespons saja bukan bukti kualitas memadai. Mock, canned response, stub, atau deterministic fixture harus dilabeli dan tidak boleh dihitung sebagai inference nyata.
5. Buktikan Memory Service dan pipeline engineering sesuai kontrak serta izin.
6. Lanjutkan fase roadmap menurut dependensi dan acceptance gate yang terukur.
7. Semua pengujian Android/perangkat fisik, termasuk round-trip end-to-end, dilakukan hanya pada satu rangkaian acceptance/integrasi akhir setelah fondasi GitHub dan fase-fase terkait siap. Android CI/build rutin tidak sama dengan device acceptance.
Jangan melompati urutan ini demi mengejar build APK atau status CI.

## 37. Runner dan bukti status
Status terverifikasi melalui audit read-only 2026-12-27: workflow `.github/workflows/dw-terminal-runner.yml` terdaftar aktif dengan trigger `workflow_dispatch`, tanpa schedule. Job mailbox tidak memiliki guard `if: false`. Selain dispatch manual, Cloudflare `TerminalHub` memanggil GitHub workflow-dispatch API ketika pesan mailbox terautentikasi masuk. Source saat ini membatasi dispatch menjadi satu kali per 10 detik, sementara satu invocation runner meng-claim maksimal tiga pesan. Tidak ada schedule/polling recovery; backlog atau dispatch gagal dapat menunggu trigger berikutnya. Tujuh run `DW Terminal Runner` pada kampanye 2026-12-27 tercatat berhasil, tetapi log tidak diperiksa sebagai bagian audit ini dan run tersebut tidak dianggap sebagai acceptance tambahan. Kebijakan pascakampanye dikonfirmasi pemilik pada 2026-12-27: Terminal Runner tetap aktif secara event-driven; TerminalHub boleh dispatch workflow yang ada ketika pesan mailbox owner terautentikasi masuk. Tidak ada schedule/polling baru. Perubahan hold, dispatch manual, schedule, batas claim, atau perilaku workflow tetap memerlukan persetujuan khusus.
Bedakan (a) workflow enabled/disabled di GitHub, (b) trigger dan jadwal YAML, (c) dispatch event/manual, (d) job/run yang sedang atau pernah berjalan, dan (e) self-hosted runner service. Status satu kategori tidak membuktikan kategori lain. Pemilik telah menetapkan pada 2026-12-27 bahwa Runner tetap aktif secara event-driven melalui event mailbox owner yang terautentikasi. Dokumen ini tidak mengotorisasi dispatch manual, perubahan hold/reaktivasi, perubahan workflow, perubahan batas claim, atau penambahan schedule.
## 38. Kriteria bukti runtime dan kualitas model
Catat terpisah: CI/build, runtime process/health, request-response nyata, inference provider/model identity, model output quality, memory persistence, task execution, dan end-to-end integration. Untuk setiap klaim sertakan commit SHA, environment, command/test, hasil aktual, timestamp, dan keterbatasan. Jangan menyebut DW "berjalan", "aktif", "autonomous", atau "siap" hanya dari workflow enabled, file konfigurasi, desain, atau CI hijau.

## 39. Gate Android final
Tidak ada permintaan instalasi APK interim, impor GGUF, atau uji perangkat selama fondasi GitHub/Codespaces dan fase non-Android belum selesai. Siapkan satu daftar acceptance Android final dan jalankan sekali secara terkonsolidasi setelah seluruh prasyarat siap serta pemilik mengizinkan. Hasil Android tidak boleh dipakai untuk menutupi kegagalan runtime/model di GitHub.

## 40. Perintah kerja berkelanjutan dan alur APK/model
- Perintah pengguna `p` diberikan satu kali untuk memulai atau melanjutkan pekerjaan pada fase aktif. Setelah menerimanya, koordinator wajib melanjutkan pekerjaan secara berkesinambungan sampai fase tersebut selesai dan seluruh gerbang fase terpenuhi; jangan meminta pengguna mengulang perintah `p`.
- Jangan mengirim laporan progres rutin atau laporan setengah fase. Laporkan hasil setelah fase selesai. Jika ada blocker nyata yang membutuhkan input/persetujuan pengguna, berhenti pada batas aman dan jelaskan blocker spesifik beserta keputusan yang diperlukan; jangan meminta pengulangan perintah yang sudah diberikan.
- Target implementasi adalah 100/100 untuk fase aktif secara individual. Selesaikan implementasi fase terlebih dahulu, kemudian jalankan satu rangkaian validasi akhir terpadu yang mencakup pengujian/regresi, pemeriksaan keamanan yang relevan, CI, dan build APK kandidat final.
- Jangan meminta pengguna memasang atau menguji APK interim dan jangan mengulang build APK/CI untuk perubahan kecil selama implementasi, kecuali ada kebutuhan teknis atau risiko nyata yang mengharuskannya.
- Pengujian model melalui APK dan acceptance test langsung di perangkat ditunda sampai pengguna secara eksplisit memberikan perintah `uji`. Sebelum itu, lakukan pengujian otomatis, unit, integrasi, kontrak, kompatibilitas, dan pemeriksaan statis yang dapat dijalankan tanpa pemasangan APK berulang. Hasil pengujian otomatis tidak boleh diklaim sebagai bukti inferensi model berhasil di perangkat.
- Setelah validasi akhir lulus, siapkan satu APK final untuk acceptance test pengguna. Gerbang merge fase tetap mengikuti §5 dan kriteria penerimaan yang berlaku; perintah `uji` memicu acceptance test perangkat, bukan izin otomatis untuk deployment atau tindakan kritis lainnya.

## 41. Target langkah per batch kerja
Setiap pesan pengguna `p` atau `P` mengotorisasi satu batch kerja dengan target maksimum hingga 11.000 langkah konkret, berguna, dan dapat diverifikasi dalam giliran aktif. Prioritaskan perubahan repository yang substantif, pengujian, validasi, dan bukti. Jangan berhenti terlalu dini ketika masih ada pekerjaan aman yang relevan; jangan meminta `p` tambahan di tengah batch. Angka 11.000 adalah batas maksimum batch, bukan alasan untuk mengarang, menduplikasi, atau memecah tindakan secara artifisial. Jika pekerjaan aman yang relevan habis atau batas tool/izin nyata tercapai lebih awal, berhenti dengan aman dan laporkan jumlah aktual serta alasannya. Jangan mengklaim pekerjaan latar belakang setelah balasan berakhir. Aturan ini tidak mengesampingkan approval khusus untuk secrets/credentials, auth/privilege, kriptografi kritis, perluasan privilege CI, data/produksi hosted, infrastruktur berbayar, tindakan destruktif, atau repository eksternal.

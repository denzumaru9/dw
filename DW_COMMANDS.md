# DW — Referensi Perintah
**Status: Aturan disetujui; dokumentasi ini diterapkan melalui PR.**

## Prinsip
Perintah tidak dapat menaikkan kewenangan. Perintah umum tidak menggantikan approval scope untuk self-code change, security, destructive action, data deletion, recovery/rollback, production deployment, external data sharing, paid resources, atau ENCEP resource changes. Jika scope tidak jelas, berhenti pada analyze/prepare dan minta klarifikasi.

## P/p — Lanjutkan pekerjaan yang sudah diizinkan
1. Baca aturan dan worklog/catatan patokan terbaru.
2. Audit repository/progres aktual, SHA, PR, CI/check status dan blockers.
3. Petakan critical path, dependensi, integrasi, bug, dan acceptance gates.
4. Jalankan lane independen paralel jika scope/izin/dependensi memungkinkan.
5. Jalankan pengujian risk-based; critical paths setiap perubahan relevan.
6. Perbaiki dan retest hanya di approved scope.
7. Siapkan hasil, evidence, dokumentasi, dan PR.
8. Merge satu PR per waktu hanya setelah gerbang acceptance dan otorisasi merge yang berlaku; verifikasi main sesudahnya.
9. Lanjutkan pekerjaan aman yang masih tersisa, jangan berhenti hanya karena CI green.
10. Laporkan status, SHA/evidence, blockers, approval yang dibutuhkan, dan keterbatasan.

P bukan izin otomatis untuk self-modification, security/authz/privilege changes, destructive actions, restore/rollback, data deletion, paid service, external data transfer, ENCEP changes, merge tanpa gerbang/izin, atau production deployment.

## Status/blocker report
Laporkan task/lane dan status, penyebab dengan evidence, dampak/dependencies, alternatif dalam approved scope, serta keputusan/approval spesifik yang diperlukan. Jangan diam-diam memperluas izin.

## Command lain
Perintah lain belum ditetapkan di aturan ini. Tambahkan hanya setelah owner menyetujui nama, format, dan efeknya.

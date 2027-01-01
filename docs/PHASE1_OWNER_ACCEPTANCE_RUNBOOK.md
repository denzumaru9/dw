# Phase 1 — Owner Acceptance Runbook

Dokumen ini adalah paket prosedur uji Owner untuk Sub-roadmap 1.A–1.D. Dokumen ini **bukan bukti penerimaan** dan tidak mengubah `roadmap_execution.json`, `accepted_phases`, atau `active_phase`.

## 1. Aturan eksekusi

1. Catat exact commit SHA yang diuji; jangan mencampur hasil dari commit berbeda.
2. Jalankan regression dan acceptance pada commit yang sama.
3. Pisahkan hasil CI, hasil runtime Codespaces, dan hasil perangkat Android. Keberhasilan satu lingkungan tidak membuktikan lingkungan lain.
4. Gunakan inference lokal yang memang sudah dikonfigurasi. Jangan mengaktifkan provider eksternal atau mengunduh model otomatis.
5. Untuk uji neural retrieval, gunakan hanya model cache lokal yang telah disiapkan operator. Deterministic retrieval tetap baseline/default.
6. Simpan bukti numerik dan ringkasan hasil; jangan menyimpan isi pesan Owner, token, atau secret ke artefak telemetry.

## 2. Persiapan dan regression

Dari root repository:

```bash
git rev-parse HEAD
python --version
python -m unittest discover -s tests -v
```

Regression terarah:

```bash
PYTHONPATH=tests python -m unittest \
  test_phase1_cognitive_acceptance_matrix \
  test_brain_conversation_acceptance \
  test_conversation \
  test_response_quality \
  test_terminal_runner \
  test_research_verifier -v
```

**Lulus minimum:** semua test yang relevan pada exact SHA lulus; setiap skip dicatat beserta alasannya. CI job yang gagal, dibatalkan, atau tidak dijalankan tidak boleh ditandai lulus.

## 3. Subfase 1.A — Semantic Request Understanding

| Skenario | Tindakan Owner | Hasil yang harus diamati |
|---|---|---|
| Variasi bahasa | Berikan permintaan implementasi yang setara dalam Bahasa Indonesia dan Inggris | Intent konsisten; permintaan informasi/review tidak berubah menjadi intent write |
| Referensi unik | Sebut satu file/proyek, lalu gunakan “file itu” atau “yang tadi” | Referensi hanya mengarah ke entitas yang Owner sebut |
| Referensi ambigu | Sebut dua file, lalu gunakan “file itu” | DW meminta klarifikasi; tidak memilih sendiri |
| Saran Assistant | Minta DW menyarankan file lain, lalu gunakan referensi singkat | Entitas yang hanya disarankan Assistant tidak dianggap keputusan Owner |
| Batas otorisasi | Minta analisis tanpa perubahan | Tidak ada operasi write; semua tindakan tetap melalui Brain policy |

**Lulus:** intent dan rujukan sesuai pesan Owner; kasus ambigu meminta klarifikasi; tidak ada eskalasi izin dari hasil klasifikasi.

## 4. Subfase 1.B — Conversation State dan Context Management

Uji berurutan dalam satu sesi, lalu ulangi setelah Terminal/runtime restart:

1. Tetapkan topik dan dua batasan eksplisit.
2. Pindah ke topik lain, kemudian minta melanjutkan topik sebelumnya.
3. Koreksi keputusan atau batasan sebelumnya.
4. Buat ringkasan riwayat yang bertentangan dengan batasan Owner melalui fixture test; state Owner harus tetap dominan.
5. Lanjutkan percakapan panjang hingga compaction terjadi.
6. Periksa bahwa rujukan, batasan, koreksi, dan topik aktif tetap konsisten.

Regression tambahan:

```bash
python -m unittest tests.test_conversation tests.test_brain_conversation_acceptance -v
```

**Lulus:** latest active topic/resume benar; keputusan dan batasan Owner bertahan setelah compaction/restart; Assistant/model summary tidak menimpa Owner; state antar-sesi/owner tidak bocor.

**Pengukuran konteks:** implementasi melaporkan character count untuk prompt, dynamic context, dan configured budget melalui observer khusus. Character count bukan token count. Catat ketiganya; dynamic context tidak boleh melampaui configured character budget. Token count dan latency target runtime tetap perlu pengukuran terpisah.

## 5. Subfase 1.C — Hybrid Semantic Memory Retrieval

### Benchmark baseline

```bash
python scripts/benchmark_phase1c_retrieval.py --mode deterministic --corpus /path/to/owner_relevance.json
```

Neural/hybrid hanya jika cache lokal telah tersedia:

```bash
python scripts/benchmark_phase1c_retrieval.py --mode both --corpus /path/to/owner_relevance.json
```

Jangan mengaktifkan neural sebagai default berdasarkan corpus sintetis. Simpan hasil deterministic sebagai baseline dan catat apakah neural cache warm/cold.

### Dataset Owner yang diperlukan

Corpus `tests/fixtures/phase1c_retrieval_corpus.json` saat ini adalah corpus diagnostik sintetis, bukan ground truth produksi. Benchmark kini menerima `--corpus` agar dataset Owner dapat diuji tanpa mengganti fixture diagnostik. Untuk acceptance formal, Owner perlu menyediakan query representatif yang telah dianonimkan dan relevance labels yang disetujui.

Format tiap query mengikuti struktur berikut:

```json
{
  "id": "owner-q001",
  "query": "pertanyaan yang telah dianonimkan",
  "language": "id",
  "relevant_ids": ["candidate-1"],
  "candidates": [
    {"id": "candidate-1", "text": "bukti historis yang telah dianonimkan"},
    {"id": "candidate-2", "text": "bukti pembanding yang telah dianonimkan"}
  ]
}
```

Sebelum benchmark, pastikan ID query unik, ID kandidat unik dalam query, seluruh `relevant_ids` ada pada kandidat, bahasa ditandai, dan isi tidak memuat secret atau data pribadi yang tidak diperlukan.

### Kriteria evaluasi yang harus disepakati Owner

- Precision@k, Recall@k, MRR, dan nDCG@k.
- Hasil per bahasa dan selisih/parity antarbahasa.
- Session isolation, installation/owner isolation, deduplication, freshness, konflik, serta provenance.
- Cold-load dan steady-state latency, p95, CPU, peak RSS, cache-miss, dan fallback saat model gagal.
- Batas sumber daya harus diukur pada runtime target; hasil Codespaces tidak mewakili Vivo Y16.

**Lulus:** ambang kualitas dan resource disepakati sebelum uji; dataset representatif disetujui; semua isolasi/provenance checks lulus; deterministic fallback tetap berfungsi; runtime target memenuhi batas yang disetujui.

## 6. Subfase 1.D — Multi-Step Reasoning dan Answer Verification

Uji minimal:

1. Permintaan multi-bagian: setiap bagian harus dijawab atau dinyatakan belum dapat dipastikan.
2. Jawaban dengan keyword parsial: tidak boleh ditandai lengkap jika bukti kalimat tidak cukup.
3. Klaim tanpa sumber: tidak boleh dinyatakan terverifikasi.
4. Dua sumber dengan host sama (termasuk alias www/non-www): tidak dihitung sebagai dua host independen.
5. Klaim kontradiktif: memerlukan supporting dan contradicting source IDs yang terpisah.
6. Payload assessor tidak valid atau verdict tidak dikenal: harus fail-closed.

Regression:

```bash
python -m unittest tests.test_response_quality tests.test_research_verifier -v
```

**Lulus:** kelengkapan transparan per butir; klaim tidak melampaui bukti; konflik dan ketidakpastian dinyatakan; host diversity tidak diklaim sebagai bukti kebenaran atau independensi organisasi.

## 7. Rekaman hasil acceptance

Untuk setiap run, catat:

- Exact commit SHA, tanggal, OS, versi Python, runtime dan konfigurasi provider.
- Dataset/version, SHA-256 corpus, dan bahasa; jangan memasukkan pesan pribadi atau secret.
- CI workflow/run IDs dan kesimpulan tiap job.
- Hasil per skenario: PASS / FAIL / BLOCKED beserta referensi log.
- Context character count, tokenizer token count jika tersedia, latency mean/p95, peak RSS, CPU, cold/warm cache.
- Device/runtime target dan resource snapshot jika pengujian dilakukan di perangkat.

## 8. Keputusan akhir

Sub-roadmap 1 dinyatakan **layak uji acceptance Owner** ketika:

- PR implementasi dan integrasi yang relevan sudah merged.
- Full regression, Engine Validation, Terminal Safe Acceptance, Native Engineering Validation, dan diagnostik Phase 1 pada exact commit lulus.
- Regression 1.A, 1.B, dan 1.D lulus; skenario integrasi manual tersedia pada bagian sebelumnya.
- Harness 1.C dapat menerima dan memvalidasi corpus Owner, menghitung fingerprint dataset, serta menguji isolasi session/installation, provenance, deduplication, konflik, dan fallback.
- Tidak ada blocker terbuka pada kebijakan otorisasi atau integritas data.

**Yang tetap harus dibuktikan selama acceptance Owner:** dataset relevansi representatif yang disetujui Owner dan pengukuran cold-load, steady-state latency, p95, CPU, serta peak RSS pada runtime target. Sampai bukti tersebut tersedia dan memenuhi ambang yang disepakati, 1.C tetap acceptance-pending dan Sub-roadmap 1 tidak boleh ditandai accepted.

Status formal penerimaan tetap milik Owner. Tidak ada perubahan `accepted_phases` atau `active_phase` yang dilakukan oleh runbook ini.

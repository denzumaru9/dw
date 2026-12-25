# ADR: Verified local text-document processing

- Status: implementation in progress; validation NOT RUN.
- The media intake contract accepts only bounded allowlisted MIME types and requires explicit owner consent plus a declared SHA-256 digest.
- `process_local_media_bytes` consumes bytes supplied by a trusted local caller; it does not open filesystem paths, follow URLs, upload content, or persist media.
- Before extraction it verifies actual byte count and SHA-256 against the descriptor. UTF-8 plain-text and Markdown documents are decoded strictly, reject NUL bytes/empty text, and return at most 100,000 characters.
- PDF, image, and audio descriptors may be validated, but their bytes return PROCESSOR_UNAVAILABLE until separately reviewed zero-cost local processors are implemented. Video remains unsupported.
- Extracted text is caller-owned ephemeral output; this module does not place it into knowledge memory automatically. Owner consent and provenance must be handled by the caller before any retention.
- This is local deterministic text extraction, not multimodal model understanding or OCR.
- No tests, fuzzing, security review, or runtime file/media processing were performed.

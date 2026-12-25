-- Align the hosted PostgreSQL allowlist with the Python and Worker event contracts.
-- This is a forward-only schema change; it is applied only by an explicitly run
-- Memory Service migration workflow/operator, never by repository acceptance tests.
ALTER TABLE dw_memory_events
    DROP CONSTRAINT IF EXISTS dw_memory_events_event_type_check;

ALTER TABLE dw_memory_events
    ADD CONSTRAINT dw_memory_events_event_type_check
    CHECK (event_type IN (
        'engineering_task',
        'validation_result',
        'phase_acceptance',
        'decision',
        'verified_repair_pattern'
    ));

-- Remove legacy session rows that never received a message.
-- New sessions are now persisted atomically with their first accepted message.
DELETE FROM dw_terminal_sessions
WHERE NOT EXISTS (
  SELECT 1
  FROM dw_terminal_messages
  WHERE dw_terminal_messages.session_id = dw_terminal_sessions.session_id
    AND dw_terminal_messages.owner_id = dw_terminal_sessions.owner_id
    AND dw_terminal_messages.installation_id = dw_terminal_sessions.installation_id
);

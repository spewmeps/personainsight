CREATE TABLE IF NOT EXISTS spark_persona_core_audit_request_context (
    request_id uuid PRIMARY KEY, trace_id text NOT NULL, subject text,
    business_user_id text, dataset text, request_type text NOT NULL,
    task_id text, created_at timestamptz DEFAULT current_timestamp
);
CREATE INDEX IF NOT EXISTS spark_persona_core_audit_request_context_subject_idx ON spark_persona_core_audit_request_context(subject,created_at);
CREATE INDEX IF NOT EXISTS spark_persona_core_audit_request_context_task_idx ON spark_persona_core_audit_request_context(task_id);
CREATE TABLE IF NOT EXISTS spark_persona_core_audit_request_payload (
    request_id uuid PRIMARY KEY REFERENCES spark_persona_core_audit_request_context(request_id) ON DELETE CASCADE,
    tenant_id text NOT NULL, request_input text NOT NULL, response_output text NOT NULL
);
CREATE TABLE IF NOT EXISTS spark_persona_core_audit_request_log (
    id uuid PRIMARY KEY, method varchar(16) NOT NULL, path varchar(512) NOT NULL,
    status_code integer NOT NULL, latency_ms double precision NOT NULL,
    auth_type varchar(32) NOT NULL, created_at timestamptz NOT NULL
);
CREATE INDEX IF NOT EXISTS spark_persona_core_audit_request_log_time_idx ON spark_persona_core_audit_request_log(created_at,id);

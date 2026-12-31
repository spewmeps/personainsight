CREATE TABLE IF NOT EXISTS spark_persona_core_mcp_call_log (
    id uuid PRIMARY KEY, tenant_id text NOT NULL, called_at timestamptz NOT NULL,
    uid text NOT NULL, w3id text, client_id text NOT NULL, tool_name text NOT NULL,
    status text NOT NULL, duration_ms integer NOT NULL, result_count integer,
    requested_fields integer, returned_fields integer, error_code text, request_id text NOT NULL
);
CREATE INDEX IF NOT EXISTS mcp_calls_time ON spark_persona_core_mcp_call_log(tenant_id,called_at DESC,id DESC);
CREATE INDEX IF NOT EXISTS mcp_calls_user ON spark_persona_core_mcp_call_log(tenant_id,uid,called_at DESC);
CREATE TABLE IF NOT EXISTS spark_persona_core_mcp_hourly (
    tenant_id text NOT NULL, hour_at timestamptz NOT NULL, uid text NOT NULL, w3id text NOT NULL,
    client_id text NOT NULL, tool_name text NOT NULL, status text NOT NULL,
    bucket_ms integer NOT NULL, calls bigint NOT NULL, total_ms bigint NOT NULL,
    PRIMARY KEY(tenant_id,hour_at,uid,w3id,client_id,tool_name,status,bucket_ms)
);

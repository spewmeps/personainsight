export interface Memory {
  id: string;
  memory: string;
  metadata?: {
    write_key?: string;
    kind?: string;
    direction?: string;
    knowledge_level?: string;
    profile_type?: string;
    version?: number;
    status?: string;
    evidence_count?: number;
    topic?: string;
    source?: string;
    evidence_ref?: string;
    updated_time?: string;
  };
  user_id?: string;
  agent_id?: string;
  created_at?: string;
  updated_at?: string;
}

export interface ApiKey {
  id: string;
  label: string;
  key_prefix: string;
  created_at: string;
  last_used_at: string | null;
}

export interface ApiKeyCreateResponse {
  id: string;
  label: string;
  key: string;
  key_prefix: string;
  created_at: string;
}

export interface ApiRequestLog {
  id: string;
  created_at: string;
  method: string;
  path: string;
  status_code: number;
  latency_ms: number;
  auth_type: string;
}

export type EntityType = "user" | "agent" | "run";

export interface Entity {
  id: string;
  type: EntityType;
  total_memories: number;
  created_at: string | null;
  updated_at: string | null;
}

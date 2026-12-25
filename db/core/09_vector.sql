-- gsql 变量由 db/init.sql 设置。应用使用配置中的模型标识与向量维度。
CREATE TABLE :collection (
    id varchar(128) PRIMARY KEY, subject text, day_key integer,
    event_ms bigint NOT NULL, payload jsonb NOT NULL,
    embedding vector(:dimensions) NOT NULL, body text NOT NULL
) WITH (storage_type=astore);
CREATE INDEX :scope_index ON :collection(subject,day_key);
CREATE INDEX :bm_index ON :collection USING bm25(body);

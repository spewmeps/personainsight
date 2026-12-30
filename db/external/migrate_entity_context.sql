-- 存量来源表升级。自定义来源模式请将 spark. 替换为实际模式名。
BEGIN;
LOCK TABLE spark.spark_ai_assistant_user_portrait_feed IN ACCESS EXCLUSIVE MODE;
DO $migration$
DECLARE
    trigger_sql text;
    trigger_mode char;
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = 'spark.spark_ai_assistant_user_portrait_feed'::regclass
          AND attname = 'entity_context' AND atttypid = 'varchar'::regtype AND atttypmod > 0
    ) THEN
        -- UPDATE OF 依赖此列，须先移除触发器，再按原定义恢复。
        SELECT pg_get_triggerdef(oid), tgenabled INTO trigger_sql, trigger_mode FROM pg_trigger
        WHERE tgrelid = 'spark.spark_ai_assistant_user_portrait_feed'::regclass
          AND tgname = 'feed_changed';
        IF trigger_sql IS NOT NULL THEN
            DROP TRIGGER feed_changed ON spark.spark_ai_assistant_user_portrait_feed;
        END IF;
        ALTER TABLE spark.spark_ai_assistant_user_portrait_feed
            ALTER COLUMN entity_context TYPE text USING entity_context::text;
        IF trigger_sql IS NOT NULL THEN
            EXECUTE trigger_sql;
            IF trigger_mode = 'D' THEN
                ALTER TABLE spark.spark_ai_assistant_user_portrait_feed DISABLE TRIGGER feed_changed;
            ELSIF trigger_mode = 'A' THEN
                ALTER TABLE spark.spark_ai_assistant_user_portrait_feed ENABLE ALWAYS TRIGGER feed_changed;
            ELSIF trigger_mode = 'R' THEN
                ALTER TABLE spark.spark_ai_assistant_user_portrait_feed ENABLE REPLICA TRIGGER feed_changed;
            END IF;
        END IF;
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.entity_context
            IS '行为上下文（标题、摘要、栏目、技术要素等，不含文章正文）';
    END IF;
END;
$migration$;
COMMIT;

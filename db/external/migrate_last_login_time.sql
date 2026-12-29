-- 存量来源表升级。自定义来源模式请将 spark. 替换为实际模式名。
BEGIN;
LOCK TABLE spark.spark_ai_assistant_user_portrait IN ACCESS EXCLUSIVE MODE;
DO $migration$
DECLARE
    trigger_sql text;
    trigger_mode char;
BEGIN
    IF EXISTS (
        SELECT 1 FROM pg_attribute
        WHERE attrelid = 'spark.spark_ai_assistant_user_portrait'::regclass
          AND attname = 'last_login_time' AND atttypid = 'bigint'::regtype
    ) THEN
        -- UPDATE OF 依赖此列，须先移除触发器，再按原定义恢复。
        SELECT pg_get_triggerdef(oid), tgenabled INTO trigger_sql, trigger_mode FROM pg_trigger
        WHERE tgrelid = 'spark.spark_ai_assistant_user_portrait'::regclass
          AND tgname = 'portrait_changed';
        IF trigger_sql IS NOT NULL THEN
            DROP TRIGGER portrait_changed ON spark.spark_ai_assistant_user_portrait;
        END IF;
        ALTER TABLE spark.spark_ai_assistant_user_portrait
            ALTER COLUMN last_login_time TYPE varchar(255) USING last_login_time::varchar(255);
        IF trigger_sql IS NOT NULL THEN
            EXECUTE trigger_sql;
            IF trigger_mode = 'D' THEN
                ALTER TABLE spark.spark_ai_assistant_user_portrait DISABLE TRIGGER portrait_changed;
            ELSIF trigger_mode = 'A' THEN
                ALTER TABLE spark.spark_ai_assistant_user_portrait ENABLE ALWAYS TRIGGER portrait_changed;
            ELSIF trigger_mode = 'R' THEN
                ALTER TABLE spark.spark_ai_assistant_user_portrait ENABLE REPLICA TRIGGER portrait_changed;
            END IF;
        END IF;
        COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait.last_login_time
            IS '上游最近登录时间，支持 Unix 秒、毫秒或 ISO 8601 日期时间字符串';
    END IF;
END;
$migration$;
COMMIT;

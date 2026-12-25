BEGIN;
CREATE SCHEMA IF NOT EXISTS spark2012 AUTHORIZATION spark;
CREATE TABLE IF NOT EXISTS spark2012.spark_ai_assistant_user_portrait (
 uid bigint PRIMARY KEY, w3id varchar NOT NULL, name varchar NOT NULL,
 portrait_data jsonb, is_flash smallint DEFAULT 0 CHECK (is_flash IN (0,1)),
 del_flag smallint DEFAULT 0 CHECK (del_flag IN (0,1)),
 update_time varchar(255) DEFAULT CURRENT_TIMESTAMP::varchar, last_login_time bigint
);
CREATE TABLE IF NOT EXISTS spark2012.spark_ai_assistant_user_portrait_feed (
 id bigint PRIMARY KEY, uid bigint NOT NULL,
 update_time varchar(255) DEFAULT CURRENT_TIMESTAMP::varchar,
 is_flash smallint DEFAULT 0 CHECK (is_flash IN (0,1)),
 del_flag smallint DEFAULT 0 CHECK (del_flag IN (0,1)),
 type smallint CHECK (type BETWEEN 1 AND 11),
 uni_entity_id varchar(255), source_id varchar(255), feed_data jsonb, entity_context varchar(255)
);
ALTER TABLE spark2012.spark_ai_assistant_user_portrait OWNER TO spark;
ALTER TABLE spark2012.spark_ai_assistant_user_portrait_feed OWNER TO spark;
CREATE INDEX IF NOT EXISTS portrait_feed_uid ON spark2012.spark_ai_assistant_user_portrait_feed(uid,id);
CREATE INDEX IF NOT EXISTS portrait_feed_pending ON spark2012.spark_ai_assistant_user_portrait_feed(is_flash,uid);
CREATE INDEX IF NOT EXISTS portrait_pending ON spark2012.spark_ai_assistant_user_portrait(is_flash,uid);
COMMENT ON TABLE spark2012.spark_ai_assistant_user_portrait IS 'AI助手用户画像数据';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.uid IS '主键，用户uid';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.portrait_data IS '画像数据json';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.is_flash IS '0待同步，1已同步';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.del_flag IS '0未删除，1删除';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait.update_time IS '修改时间';
COMMENT ON TABLE spark2012.spark_ai_assistant_user_portrait_feed IS 'AI助手用户行为';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.id IS '主键';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.uid IS '用户uid';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.update_time IS '修改时间';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.is_flash IS '0待同步，1已同步';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.del_flag IS '0未删除，1删除';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.type IS '1浏览，2评论，3收藏，4点赞，5发布，6分享，7火花奖，8难题揭榜，9根技术领军成员，10技术货架负责人，11创新先锋';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.uni_entity_id IS 'entity表的id';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.source_id IS '源id';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.entity_context IS '行为上下文（标题、摘要、评论或职责等，不含文章正文）';
COMMENT ON COLUMN spark2012.spark_ai_assistant_user_portrait_feed.feed_data IS '行为及关联实体内容快照';
CREATE OR REPLACE FUNCTION spark2012.mark_dirty() RETURNS trigger AS $$
BEGIN
 IF NEW.uid <> OLD.uid THEN RAISE EXCEPTION 'uid cannot change'; END IF;
 IF TG_ARGV[0]='feed' THEN
   IF NEW.id <> OLD.id THEN RAISE EXCEPTION 'id cannot change'; END IF;
 END IF;
 NEW.is_flash := 0;
 IF NEW.update_time IS NOT DISTINCT FROM OLD.update_time THEN
   NEW.update_time := clock_timestamp()::varchar;
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS portrait_changed ON spark2012.spark_ai_assistant_user_portrait;
CREATE TRIGGER portrait_changed BEFORE UPDATE OF uid,w3id,name,portrait_data,del_flag,update_time,last_login_time
ON spark2012.spark_ai_assistant_user_portrait FOR EACH ROW EXECUTE PROCEDURE spark2012.mark_dirty('profile');
DROP TRIGGER IF EXISTS feed_changed ON spark2012.spark_ai_assistant_user_portrait_feed;
CREATE TRIGGER feed_changed BEFORE UPDATE OF id,uid,type,uni_entity_id,source_id,feed_data,entity_context,del_flag,update_time
ON spark2012.spark_ai_assistant_user_portrait_feed FOR EACH ROW EXECUTE PROCEDURE spark2012.mark_dirty('feed');
GRANT USAGE ON SCHEMA spark2012 TO mem0app;
GRANT SELECT,INSERT,UPDATE ON spark2012.spark_ai_assistant_user_portrait,spark2012.spark_ai_assistant_user_portrait_feed TO mem0app;
COMMIT;

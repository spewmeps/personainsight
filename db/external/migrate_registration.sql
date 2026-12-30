BEGIN;
ALTER TABLE spark.spark_ai_assistant_user_portrait_feed
 DROP CONSTRAINT IF EXISTS spark_ai_assistant_user_portrait_feed_type_check;
ALTER TABLE spark.spark_ai_assistant_user_portrait_feed
 ADD CONSTRAINT spark_ai_assistant_user_portrait_feed_type_check
 CHECK (type BETWEEN 1 AND 12);
COMMENT ON COLUMN spark.spark_ai_assistant_user_portrait_feed.type IS '1浏览，2评论，3收藏，4点赞，5发布，6分享，7火花奖，8难题揭榜，9根技术领军成员，10技术货架负责人，11创新先锋，12报名';
COMMIT;

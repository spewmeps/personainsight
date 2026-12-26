-- GaussDB 8.218.0 能力初筛。用计划接入 Mem0 的账号在目标库逐段执行。
-- 只读，不创建对象、不安装扩展、不访问业务表。请勿对外分享完整版本输出。
SELECT version();

-- 1. 原生或扩展向量类型。tsvector 是全文检索类型，不能作为稠密向量依据。
SELECT n.nspname AS schema_name, t.typname
FROM pg_catalog.pg_type t
JOIN pg_catalog.pg_namespace n ON n.oid = t.typnamespace
WHERE lower(t.typname) IN ('floatvector','vector','halfvec','boolvector','tsvector')
ORDER BY 1,2;

-- 2. 有向量参数的操作符。结合实现函数核对距离定义，不能只看符号。
SELECT o.oprname, l.typname AS left_type, r.typname AS right_type,
       p.proname AS implementation
FROM pg_catalog.pg_operator o
JOIN pg_catalog.pg_type l ON l.oid = o.oprleft
JOIN pg_catalog.pg_type r ON r.oid = o.oprright
JOIN pg_catalog.pg_proc p ON p.oid = o.oprcode
WHERE lower(l.typname) IN ('floatvector','vector','halfvec')
   OR lower(r.typname) IN ('floatvector','vector','halfvec')
ORDER BY 2,3,1;

-- 3. 函数与索引访问方法。存在同名对象不代表账号有权使用或特性已启用。
SELECT n.nspname AS schema_name, p.proname
FROM pg_catalog.pg_proc p JOIN pg_catalog.pg_namespace n ON n.oid=p.pronamespace
WHERE lower(p.proname) LIKE '%cosine%' OR lower(p.proname) LIKE '%bm25%'
ORDER BY 1,2;
SELECT amname FROM pg_catalog.pg_am ORDER BY amname;

-- 4. 仅在确认存在对应类型后，单独取消下面匹配行的注释。
-- 按类型分别验证余弦距离或维度声明。仍需另测实际写入、检索和过滤效果。
-- floatvector 不接受 NULL，下面用三维非空样本验证余弦距离，预期结果为 1。
-- SELECT cosine_distance('[1,0,0]'::floatvector(3), '[0,1,0]'::floatvector(3));
-- SELECT CAST(NULL AS vector(1024));

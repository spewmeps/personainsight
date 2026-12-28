import { useEffect, useState } from "react";
import { CheckCircle2, ChevronDown, Clock3 } from "lucide-react";
import { api } from "@/utils/api";
import { kinds, levelName, stamp, states } from "../jobs/history";
import styles from "./site-console.module.css";

type Section = "summary" | "pending" | "processed";
type Pending = {
  source_kind: string;
  state: string;
  priority_level?: number;
  priority?: number;
  first_seen_at: number;
  ready_at?: number;
  due_at?: number;
  retry_at?: number;
  failure_count?: number;
  batch_id?: string;
};
type Change = {
  event_no: number;
  operation: string;
  source_id: string;
  source_version: number;
  created: number;
};
type Run = {
  id: number;
  source_kind: string;
  state: string;
  priority_level: number;
  started_at: number;
  finished_at: number;
  model_call_count: number;
  attempt_count: number;
  batch_id?: string;
  error_message?: string;
};
type Snapshot = {
  pending: Pending | null;
  change_count: number;
  processed: number;
  items: (Change | Run)[];
};
const operations: Record<string, string> = {
  INSERT: "新增",
  UPDATE: "更新",
  DELETE: "删除",
};
const size = 10;

function pendingState(task: Pending) {
  if (task.state === "unscanned") return "待调度扫描";
  if (task.state === "failed") return "失败 · 需处理";
  if (task.state === "queued" && task.failure_count) return "待重试";
  return states[task.state] ?? task.state;
}

function PendingDetails({ task }: { task: Pending }) {
  return (
    <div className={styles.taskDetails}>
      <strong>
        {pendingState(task)} · {kinds[task.source_kind] ?? task.source_kind}
      </strong>
      {task.priority_level != null && (
        <span>{levelName(task.priority_level)}</span>
      )}
      {task.priority === 0 && <span>撤回或权限变更</span>}
      <span>首次发现 {stamp(task.first_seen_at)}</span>
      {!!task.ready_at && <span>可调度时间 {stamp(task.ready_at)}</span>}
      {!!task.due_at && <span>目标完成 {stamp(task.due_at)}</span>}
      {!!task.failure_count && <span>失败 {task.failure_count} 次</span>}
      {!!task.retry_at && task.state === "queued" && (
        <span>可重试时间 {stamp(task.retry_at)}</span>
      )}
      {task.batch_id && <span>批次 {task.batch_id}</span>}
    </div>
  );
}

export default function GenerationTasks({
  uid,
  tick,
}: {
  uid: string;
  tick: number;
}) {
  const [section, setSection] = useState<Section>("summary");
  const [page, setPage] = useState(0);
  const [snapshot, setSnapshot] = useState<Snapshot>();
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    const controller = new AbortController();
    setFailed(false);
    setLoading(true);
    api
      .get<Snapshot>("/site/console/generation-tasks", {
        params: { uid, section, offset: page * size, limit: size },
        signal: controller.signal,
      })
      .then(({ data }) => {
        if (controller.signal.aborted) return;
        const count =
          section === "processed" ? data.processed : data.change_count;
        if (page && page * size >= count) {
          setPage(0);
          return;
        }
        setSnapshot(data);
        setLoading(false);
      })
      .catch(() => {
        if (!controller.signal.aborted) setFailed(true);
      });
    return () => controller.abort();
  }, [uid, tick, section, page]);

  function toggle(next: Section) {
    setLoading(true);
    setPage(0);
    setSection(section === next ? "summary" : next);
  }
  if (failed) return <p role="alert">任务状态读取失败，请刷新重试。</p>;
  if (!snapshot) return <p role="status">正在读取生成任务…</p>;
  const { pending, processed, change_count: changes, items } = snapshot;
  const waiting = pending && ["queued", "unscanned"].includes(pending.state);
  const count = section === "processed" ? processed : changes;
  return (
    <section className={styles.tasks} aria-label="生成任务" aria-busy={loading}>
      <div className={styles.row}>
        <strong>生成任务</strong>
        <button
          aria-expanded={section === "pending"}
          onClick={() => toggle("pending")}
        >
          <Clock3 /> 待处理 {waiting ? 1 : 0}
          {pending && (
            <>
              {" "}
              · {pendingState(pending)}
              {!waiting && " 1"}
            </>
          )}
          <ChevronDown />
        </button>
        <button
          aria-expanded={section === "processed"}
          onClick={() => toggle("processed")}
        >
          <CheckCircle2 /> 已处理 {processed.toLocaleString()} <ChevronDown />
        </button>
        <span>未确认变更 {changes.toLocaleString()} 条</span>
        <small>当前用户全部批次 · 三个模块共用 · 不受记录筛选影响</small>
      </div>
      {section !== "summary" &&
        (loading ? (
          <p role="status">读取中…</p>
        ) : (
          <>
            {section === "pending" ? (
              <>
                {pending ? (
                  <PendingDetails task={pending} />
                ) : (
                  <p>暂无待处理批次。</p>
                )}
                <small>
                  同一用户的变更会合并处理，是否调用模型由同步时的有效证据和缓存决定。以下仅列出已入库的未确认变更。
                </small>
              </>
            ) : (
              <p>
                按完成的调度执行统计，含部分成功。模型调用次数为整个批次的实际次数。
              </p>
            )}
            {items.length > 0 ? (
              <div className={styles.table}>
                <table>
                  <thead>
                    <tr>
                      {(section === "pending"
                        ? [
                            "变更编号",
                            "操作",
                            "来源记录 ID",
                            "来源版本",
                            "变更时间",
                          ]
                        : [
                            "执行编号",
                            "触发来源",
                            "结果",
                            "模型调用",
                            "开始时间",
                            "完成时间",
                          ]
                      ).map((name) => (
                        <th key={name}>{name}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {items.map((item) =>
                      "event_no" in item ? (
                        <tr key={item.event_no}>
                          <td>#{item.event_no}</td>
                          <td>
                            {operations[item.operation] ?? item.operation}
                          </td>
                          <td>{item.source_id}</td>
                          <td>v{item.source_version}</td>
                          <td>{stamp(item.created)}</td>
                        </tr>
                      ) : (
                        <tr key={item.id}>
                          <td>
                            <details>
                              <summary>#{item.id}</summary>
                              {levelName(item.priority_level)}
                              <br />第 {item.attempt_count} 次尝试
                              {item.batch_id && <div>批次 {item.batch_id}</div>}
                            </details>
                          </td>
                          <td>{kinds[item.source_kind] ?? item.source_kind}</td>
                          <td>
                            {states[item.state] ?? item.state}
                            {item.error_message && (
                              <details>
                                <summary>详情</summary>
                                {item.error_message}
                              </details>
                            )}
                          </td>
                          <td>{item.model_call_count} 次</td>
                          <td>{stamp(item.started_at)}</td>
                          <td>{stamp(item.finished_at)}</td>
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            ) : (
              <small>
                {section === "pending"
                  ? "暂无未确认变更。"
                  : "暂无已处理任务。"}
              </small>
            )}
            {count > size && (
              <div className={styles.row}>
                <button disabled={!page} onClick={() => setPage(page - 1)}>
                  上一页
                </button>
                <span>
                  {page + 1} / {Math.ceil(count / size)}
                </span>
                <button
                  disabled={(page + 1) * size >= count}
                  onClick={() => setPage(page + 1)}
                >
                  下一页
                </button>
              </div>
            )}
          </>
        ))}
    </section>
  );
}

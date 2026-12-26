import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/utils/api";
import s from "./monitor.module.css";

export const states: Record<string, string> = {
  queued: "等待中",
  running: "执行中",
  succeeded: "成功",
  partial: "部分成功",
  retry_wait: "待重试",
  failed: "失败",
  deferred: "延期",
  interrupted: "中断",
  busy: "忙碌",
  superseded: "已取代",
  error: "异常",
};
export const kinds: Record<string, string> = {
  bootstrap: "首次初始化",
  spark: "来源增量",
  manual_spark: "手动同步",
  local: "本地变更",
  agent: "Agent 检索",
  safety: "权限与撤回",
  reconcile: "对账",
  scan: "增量扫描",
  forecast: "容量预测",
  checkpoint: "定时核对",
  dispatch: "任务调度",
};
export const levelName = (level: number) =>
  level < 0
    ? "治理任务"
    : "P" +
      level +
      " · " +
      ([
        "首次检索缺画像",
        "检索有变化",
        "近期活跃",
        "重要互动",
        "普通浏览",
        "活跃用户初始化",
        "历史补齐",
      ][level] || "其他");
const dateFormatter = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});
export const stamp = (seconds: number | null) =>
  seconds == null ? "—" : dateFormatter.format(seconds * 1000);
type Run = {
  id: number;
  uid: string | null;
  dataset: string | null;
  source_kind: string;
  state: string;
  started: number;
  finished: number | null;
  first_seen: number | null;
  duration_ms: number | null;
  due: number | null;
  overdue: boolean;
  attempt: number | null;
  calls: number;
  version: string | null;
  level_no: number | null;
  error: string | null;
  batch: string | null;
  details: Record<string, unknown>;
};
export type Snapshot = {
  latest_scan?:
    | (Pick<Run, "state" | "finished" | "details" | "error"> & {
        stale: boolean;
      })
    | null;
  items: Run[];
  next_before: number | null;
  queue: {
    state: string;
    level: number;
    count: number;
    oldest: number;
    overdue: number;
  }[];
  batches: {
    batch: string;
    started: number;
    total: number;
    remaining: number;
    failed: number;
  }[];
};
const labels: Record<string, string> = {
  ready: "已到执行时间",
  waiting: "等待执行时间或重试",
  running: "执行中",
  failed: "失败",
  source_pending: "待同步用户",
  interval_seconds: "扫描间隔（秒）",
  changes: "变更",
  fields: "发布字段",
  memories: "记忆总数",
  inserted: "新增",
  updated: "修改",
  deleted: "删除",
  kept: "保留",
  oldest: "最早待办",
  calls_last_hour: "近一小时调用",
  overdue: "逾期",
  pending: "待处理",
  p0_due_15m: "15 分钟内到期 P0",
  p0_estimated_capacity: "预计 P0 容量",
};
function describe(fields: Record<string, unknown>): string {
  return Object.entries(fields)
    .map(([key, value]): string => {
      const label = labels[key] || key.replace(/^due_(\d+)m$/, "$1 分钟内到期");
      const val = Array.isArray(value)
        ? value.join("、")
        : value && typeof value === "object"
          ? describe(value as Record<string, unknown>)
          : key === "oldest" && typeof value === "number"
            ? stamp(value)
            : String(value ?? "—");
      return label + " " + (val || "无");
    })
    .join(" · ");
}
function scanResult(details: Run["details"]) {
  if (typeof details.source_pending === "number")
    return details.source_pending === 0
      ? "暂无待同步用户"
      : `${details.source_pending} 位用户待同步`;
  if (typeof details.ready !== "number") return "扫描完成";
  if (details.ready > 0) return `${details.ready} 项任务已到执行时间`;
  if (details.running) return `${details.running} 项执行中，暂无新增可执行任务`;
  if (details.waiting) return `${details.waiting} 项等待执行时间或重试`;
  if (details.failed) return `${details.failed} 项失败，暂无可执行任务`;
  return "本轮暂无可执行任务";
}

function ScanStatus({ scan }: { scan: Snapshot["latest_scan"] }) {
  const failed = scan && scan.state !== "succeeded";
  const interval = scan?.details.interval_seconds;
  return (
    <div
      role="status"
      className={s.scan}
      data-tone={!scan ? "unknown" : failed || scan.stale ? "warn" : "ok"}
    >
      <strong>
        {!scan
          ? "尚未收到定时扫描记录"
          : failed
            ? "最近一次定时扫描失败"
            : scan.stale
              ? "定时扫描未按期更新"
              : "定时任务已执行"}
      </strong>
      {scan ? (
        <>
          <span>
            {failed
              ? scan.error || states[scan.state]
              : scanResult(scan.details)}
          </span>
          <small>
            最近扫描 {stamp(scan.finished)}
            {typeof interval === "number" &&
              ` · 每 ${interval % 60 === 0 ? interval / 60 + " 分钟" : interval + " 秒"}扫描`}
          </small>
        </>
      ) : (
        <span>请确认调度器已启动，首次扫描结束后会显示结果。</span>
      )}
    </div>
  );
}

export function History({
  kind,
  day,
  batch,
  since,
  tick,
}: {
  kind: string;
  day: string;
  batch: string;
  since?: string;
  tick: number;
}) {
  const [pages, setPages] = useState<number[]>([]),
    [state, setState] = useState(""),
    [uid, setUid] = useState(""),
    [input, setInput] = useState("");
  const [data, setData] = useState<Snapshot>(),
    [error, setError] = useState(false),
    [loading, setLoading] = useState(true);
  const before = pages[pages.length - 1];
  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    setError(false);
    api
      .get<Snapshot>("/site/console/profile-executions", {
        signal: ctrl.signal,
        timeout: 25000,
        params: {
          limit: 20,
          before,
          uid: uid || undefined,
          kind: kind || undefined,
          state: state || undefined,
          batch: batch || undefined,
          day: day || undefined,
          since,
        },
      })
      .then((r) => {
        if (!ctrl.signal.aborted) setData(r.data);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setError(true);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [tick, before, uid, kind, state, batch, day, since]);
  return (
    <section className={s.history}>
      <div className={s.row}>
        <h2>调度执行记录 {day || batch}</h2>
        <form
          className={s.tools}
          onSubmit={(e) => {
            e.preventDefault();
            setUid(input);
            setPages([]);
          }}
        >
          {kind !== "timer" && (
            <>
              <input
                value={input}
                onChange={(e) => setInput(e.target.value)}
                aria-label="用户 ID"
                placeholder="用户 ID"
                pattern="[0-9]{1,20}"
                maxLength={20}
              />
              <button>查询</button>
            </>
          )}
          <select
            aria-label="执行状态"
            value={state}
            onChange={(e) => {
              setState(e.target.value);
              setPages([]);
            }}
          >
            <option value="">全部状态</option>
            {Object.entries(states)
              .filter(([k]) => k !== "queued")
              .map(([key, v]) => (
                <option key={key} value={key}>
                  {v}
                </option>
              ))}
          </select>
        </form>
      </div>
      <small>
        下方列表按执行开始时间筛选。最近扫描显示当前租户的结果，不受列表筛选影响。
      </small>
      {!error && data && kind !== "user" && (
        <ScanStatus scan={data.latest_scan} />
      )}
      {error ? (
        <p role="alert">执行记录加载失败，请刷新重试。</p>
      ) : loading && !data ? (
        <p>加载中…</p>
      ) : !data?.items.length ? (
        uid || day || batch || state || before || kind === "user" || since ? (
          <p>当前筛选条件下没有匹配的执行记录</p>
        ) : null
      ) : (
        data.items.map((run) => (
          <details key={run.id} className={s.item}>
            <summary>
              <span>{stamp(run.started)}</span>
              <b>
                {kinds[run.source_kind] || run.source_kind} {run.uid}
              </b>
              <span className={run.overdue || run.error ? s.warn : ""}>
                {run.source_kind === "scan" && run.state === "succeeded"
                  ? scanResult(run.details)
                  : states[run.state] || run.state}
                {run.error && " · 查看原因"}
                {run.overdue ? " · 逾期" : ""}
              </span>
              <small>
                {run.duration_ms === null ? "—" : run.duration_ms + " ms"}
              </small>
            </summary>
            <div className={s.detail}>
              <b>
                执行 #{run.id}　
                {run.level_no !== null && levelName(run.level_no)}　
                {run.dataset} {run.batch}
              </b>
              <p>
                结束 {stamp(run.finished)}　截止 {stamp(run.due)}　模型调用{" "}
                {run.calls} 次{" "}
                {run.attempt !== null && " · 第 " + run.attempt + " 次尝试"}
              </p>
              <p>{describe(run.details || {}) || "本次未记录变更明细"}</p>
              {run.error && (
                <section
                  className={s.warn}
                  style={{ overflowWrap: "anywhere" }}
                >
                  <strong>错误详情</strong>
                  <p>{run.error}</p>
                  {Array.isArray(run.details?.issues) && (
                    <>
                      <p>
                        跳过 {String(run.details.skipped)} 条，最多展示 10
                        条。请修复来源后重新同步。
                      </p>
                      <ol>
                        {run.details.issues.map((issue, index) => (
                          <li key={index}>{String(issue)}</li>
                        ))}
                      </ol>
                    </>
                  )}
                </section>
              )}
              {run.version && <small>版本 {run.version}</small>}
              {run.uid && (
                <p>
                  <Link
                    href={"/dashboard/jobs?uid=" + encodeURIComponent(run.uid)}
                  >
                    查看单用户任务 ›
                  </Link>
                </p>
              )}
            </div>
          </details>
        ))
      )}
      <div className={s.tools}>
        <button
          disabled={loading || !pages.length}
          onClick={() => setPages(pages.slice(0, -1))}
        >
          上一页
        </button>
        第 {pages.length + 1} 页
        <button
          disabled={loading || error || !data?.next_before}
          onClick={() =>
            data?.next_before && setPages([...pages, data.next_before])
          }
        >
          下一页
        </button>
      </div>
    </section>
  );
}

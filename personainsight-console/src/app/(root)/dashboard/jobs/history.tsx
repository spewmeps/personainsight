import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/utils/api";
import { userLabel, type UserIdentity } from "../components/user-label";
import UserPicker from "../components/user-picker";
import { tabs } from "../components/knowledge-tabs";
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
  bootstrap: "首次批量生成",
  source_sync: "原始数据同步",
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
export type Account = UserIdentity & { uid: string; dataset: string };
type UserTask = {
  uid: string | null;
  dataset: string | null;
  source_kind: string;
};

const syncTasks: Record<string, string> = {
  bootstrap: "首次批量生成",
  source_sync: "原始数据同步",
  spark: "增量更新（来源增量）",
  manual_spark: "用户画像手动同步",
  local: "增量更新（本地变更）",
  agent: "增量更新（Agent 检索）",
  safety: "增量更新（权限与撤回）",
  reconcile: "用户画像对账",
};

export function taskName(run: UserTask, identities: Map<string, Account>) {
  const kind = kinds[run.source_kind] || run.source_kind;
  if (!run.uid) return kind;
  const identity =
    run.dataset === "extended" ? identities.get(run.uid) : undefined;
  return [
    identity?.name?.trim() || "未命名用户",
    identity?.w3id?.trim() || "缺少W3ID",
    syncTasks[run.source_kind] || kind,
  ].join("_");
}

export function groupUsers<T extends UserTask>(items: T[]) {
  const groups = new Map<string, T[]>();
  for (const item of items) {
    if (!item.uid) continue;
    const group = groups.get(item.uid);
    if (group) group.push(item);
    else groups.set(item.uid, [item]);
  }
  return Array.from(groups);
}

export function TaskGroup({
  uid,
  name,
  runs,
  children,
}: {
  uid: string;
  name?: string;
  runs: UserTask[];
  children: React.ReactNode;
}) {
  const extended = runs.every((run) => run.dataset === "extended");
  return (
    <article className={s.group}>
      <div className={s.groupTitle}>
        <div className={s.tools}>
          <strong>{(extended && name) || "未命名用户"}</strong>
          <small>本页 {runs.length} 条</small>
        </div>
        {extended && (
          <div className={s.modules}>
            {tabs.map(({ path, label, icon: Icon }) => (
              <Link
                key={path}
                className={path === "profiles" ? s.target : undefined}
                prefetch={false}
                href={
                  "/dashboard/" +
                  path +
                  "?" +
                  new URLSearchParams({ uid, analysis: "1" })
                }
              >
                <Icon size={15} />
                {label}
              </Link>
            ))}
          </div>
        )}
      </div>
      {children}
    </article>
  );
}

export const purposes: Record<string, string> = {
  forecast: "统计积压和逾期任务，估算紧急任务能否按时完成。",
  checkpoint: "核对未确认的变更，把遗漏的同步任务补入队列。",
  scan: "找出有数据变更的用户，把需要同步的任务加入队列。",
  dispatch: "按优先级分配用户同步任务，并保存执行结果。",
};

export function Failure({
  error,
  latest = false,
}: {
  error?: string | null;
  latest?: boolean;
}) {
  const legacy = error && /^[A-Za-z]+(?:Error|Exception)$/.test(error);
  const parts = error?.split(" · ") ?? [];
  const location = parts.at(-1)?.includes(".py:") ? parts.pop() : null;
  return (
    <div className={s.failure}>
      <strong>{latest ? "最近一次异常原因" : "异常原因"}</strong>
      <div>
        {legacy || !error
          ? (error === "TypeError"
              ? "数据类型不匹配（TypeError）。"
              : error
                ? "仅记录了异常类型 " + error + "。"
                : "未记录具体原因。") +
            "错误信息中没有具体步骤和来源记录编号，无法确定涉及哪条数据。请按执行时间核对调度服务日志。"
          : parts.join(" · ")}
      </div>
      {location && <small>代码位置　{location}</small>}
    </div>
  );
}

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
        "活跃用户首次生成",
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
  calls_last_hour: "近一小时模型调用次数",
  skipped: "跳过的来源数",
  recovered: "补入队列的任务数",
  overdue: "逾期",
  pending: "队列总数",
  p0_due_15m: "15 分钟内到期的紧急任务（含逾期）",
  p0_estimated_capacity: "15 分钟内预计最多可处理的紧急任务",
};
function describe(fields: Record<string, unknown>): string {
  return Object.entries(fields)
    .filter(([key]) => key !== "issues")
    .map(([key, value]): string => {
      const label =
        labels[key] || key.replace(/^due_(\d+)m$/, "$1 分钟内到期（含逾期）");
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

function resultText(run: Run) {
  const { source_kind: kind, state, details: d } = run;
  const status = states[state] || state;
  if (state !== "succeeded") return status;
  if (kind === "scan") return scanResult(d);
  if (kind === "checkpoint" && typeof d.recovered === "number")
    return d.recovered ? "已补入 " + d.recovered + " 项任务" : "未发现遗漏任务";
  if (
    (kind === "forecast" || kind === "checkpoint") &&
    typeof d.pending === "number"
  ) {
    if (!d.pending) return "队列为空";
    return "队列 " + d.pending + " 项 · 逾期 " + (d.overdue ?? "未知") + " 项";
  }
  return status;
}

function ScanStatus({ scan }: { scan: Snapshot["latest_scan"] }) {
  const failed = scan && scan.state !== "succeeded";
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
              : "最近一次扫描成功"}
      </strong>
      {scan ? (
        <>
          <span>
            {failed
              ? scan.error || states[scan.state]
              : scanResult(scan.details)}
          </span>
          <small>最近扫描 {stamp(scan.finished)}</small>
        </>
      ) : (
        <span>请确认调度器已启动，首次扫描结束后会显示结果。</span>
      )}
    </div>
  );
}

export function History({
  accounts,
  identities,
  grouped = false,
  kind,
  day,
  batch,
  since,
  tick,
}: {
  accounts: Account[];
  identities: Map<string, Account>;
  grouped?: boolean;
  kind: string;
  day: string;
  batch: string;
  since?: string;
  tick: number;
}) {
  const [pages, setPages] = useState<number[]>([]),
    [source, setSource] = useState(""),
    [state, setState] = useState(""),
    [uid, setUid] = useState("");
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
          source_kind: source || undefined,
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
  }, [tick, before, uid, kind, source, state, batch, day, since]);
  const renderRun = (run: Run) => (
    <details key={run.id} className={s.item}>
      <summary className={kind === "timer" ? s.timerRow : undefined}>
        <span>{stamp(run.started)}</span>
        <b>{taskName(run, identities)}</b>
        {kind === "timer" && (
          <span className={s.purpose}>{purposes[run.source_kind] || "—"}</span>
        )}
        <span
          className={
            run.overdue ||
            run.error ||
            Number(run.details?.overdue) > 0 ||
            ["failed", "error", "interrupted"].includes(run.state)
              ? s.warn
              : ""
          }
        >
          {resultText(run)}
          {run.error && " · 查看原因"}
          {run.overdue ? " · 逾期" : ""}
        </span>
        <small>
          {run.duration_ms === null ? "—" : run.duration_ms + " ms"}
        </small>
      </summary>
      <div className={s.detail}>
        <b>
          执行 #{run.id}　{run.level_no !== null && levelName(run.level_no)}　
          {run.dataset} {run.batch}
        </b>
        {kind !== "timer" && !run.uid && purposes[run.source_kind] && (
          <p>{purposes[run.source_kind]}</p>
        )}
        {!run.uid ? (
          <p>结束 {stamp(run.finished)}</p>
        ) : (
          <p>
            结束 {stamp(run.finished)}　截止 {stamp(run.due)}　模型调用{" "}
            {run.calls} 次{" "}
            {run.attempt !== null && " · 第 " + run.attempt + " 次尝试"}
          </p>
        )}
        {Object.keys(run.details || {}).length > 0 && (
          <p>{describe(run.details)}</p>
        )}
        {typeof run.details?.p0_due_15m === "number" &&
          run.details.p0_due_15m > 0 && (
            <p>
              紧急任务指首次检索时缺少画像的用户任务。
              {typeof run.details.p0_estimated_capacity === "number"
                ? (run.details.p0_due_15m > run.details.p0_estimated_capacity
                    ? "预计部分任务可能逾期。"
                    : "") +
                  "估算依据为过去 24 小时的平均耗时和未来 15 分钟的并发额度。"
                : "本次未得到处理量估算。"}
            </p>
          )}
        {(run.error ||
          ["failed", "error", "interrupted"].includes(run.state)) && (
          <section>
            <Failure error={run.error} />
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
            <Link href={"/dashboard/jobs?uid=" + encodeURIComponent(run.uid)}>
              查看单用户任务 ›
            </Link>
          </p>
        )}
      </div>
    </details>
  );
  const selectUser = (id: string) => {
    setUid(id);
    setPages([]);
  };
  return (
    <section className={s.history}>
      <div className={s.row}>
        <h2>
          {grouped ? "最近同步任务" : "调度执行记录"} {day || batch}
        </h2>
        <div className={s.tools}>
          {kind !== "timer" && (
            <>
              {accounts.length > 0 && (
                <UserPicker
                  accounts={accounts}
                  uid={uid}
                  onSelect={selectUser}
                />
              )}
              {uid && (
                <button type="button" onClick={() => selectUser("")}>
                  全部用户
                </button>
              )}
            </>
          )}
          {kind === "timer" && (
            <select
              aria-label="任务类型"
              value={source}
              onChange={(e) => {
                setSource(e.target.value);
                setPages([]);
              }}
            >
              <option value="">全部任务类型</option>
              {Object.keys(purposes).map((k) => (
                <option key={k} value={k}>
                  {kinds[k]}
                </option>
              ))}
            </select>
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
              .filter(([k]) =>
                kind === "timer"
                  ? ["succeeded", "failed", "error", "interrupted"].includes(k)
                  : k !== "queued",
              )
              .map(([key, v]) => (
                <option key={key} value={key}>
                  {v}
                </option>
              ))}
          </select>
        </div>
      </div>
      <small>
        {kind === "user"
          ? grouped
            ? "每页按用户分组。点击任务查看执行详情，点击右侧模块查看该用户的当前数据。"
            : "按执行开始时间筛选。"
          : "下方列表按执行开始时间筛选。最近扫描显示当前租户的结果，不受列表筛选影响。"}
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
        <>
          {kind === "timer" && (
            <div className={s.timerHeader}>
              <span>开始时间</span>
              <span>任务名称</span>
              <span>任务说明</span>
              <span>执行结果</span>
              <span>耗时</span>
            </div>
          )}
          {grouped
            ? groupUsers(data.items).map(([id, runs]) => (
                <TaskGroup
                  key={id}
                  uid={id}
                  name={userLabel(identities.get(id))}
                  runs={runs}
                >
                  {runs.map(renderRun)}
                </TaskGroup>
              ))
            : data.items.map(renderRun)}
        </>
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

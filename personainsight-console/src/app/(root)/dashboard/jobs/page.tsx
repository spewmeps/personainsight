"use client";
import { Suspense, useState, useEffect } from "react";
import { useSearchParams } from "next/navigation";
import Link from "next/link";
import { ChevronRight, RefreshCw, ArrowLeft, Clock3 } from "lucide-react";
import { api } from "@/utils/api";
import { userLabel } from "../components/user-label";
import Console from "../components/site-console";
import {
  History,
  Failure,
  purposes,
  type Snapshot,
  kinds,
  TaskGroup,
  groupUsers,
  taskName,
  type Account,
  states,
  stamp,
  levelName,
} from "./history";
import s from "./monitor.module.css";

type ActiveRun = {
  id: number;
  uid: string;
  dataset: string;
  source_kind: string;
  started: number;
};

function ActiveUsers({
  tick,
  identities,
}: {
  tick: number;
  identities: Map<string, Account>;
}) {
  const [runs, setRuns] = useState<ActiveRun[]>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    async function load() {
      if (document.hidden) return;
      try {
        const result = await api.get<ActiveRun[]>(
          "/site/console/profile-active",
          {
            signal: ctrl.signal,
            timeout: 4500,
          },
        );
        if (!ctrl.signal.aborted) {
          setRuns(result.data);
          setFailed(false);
        }
      } catch {
        if (!ctrl.signal.aborted) setFailed(true);
      }
    }
    void load();
    const timer = setInterval(load, 5000);
    return () => {
      ctrl.abort();
      clearInterval(timer);
    };
  }, [tick]);
  return (
    <section>
      <div className={s.row}>
        <b>正在同步的用户</b>
        <small>每 5 秒刷新</small>
      </div>
      {failed ? (
        <p role="alert" className={s.warn}>
          无法读取当前同步任务
        </p>
      ) : !runs ? (
        <p>正在查询…</p>
      ) : !runs.length ? (
        <p>当前没有正在同步的用户</p>
      ) : (
        groupUsers(runs).map(([uid, items]) => (
          <TaskGroup
            key={uid}
            uid={uid}
            name={userLabel(identities.get(uid))}
            runs={items}
          >
            {items.map((run) => (
              <div className={s.row} key={run.id}>
                <b>{taskName(run, identities)}</b>
                <small>开始于 {stamp(run.started)}</small>
              </div>
            ))}
          </TaskGroup>
        ))
      )}
    </section>
  );
}

type Day = {
  day: string;
  timer_ok: number;
  timer_errors: number;
  changes: number;
  confirmed: number;
  published: number;
  users: number;
  failures: number;
};
type Summary = {
  as_of: number;
  daily: Day[];
  timers: {
    kind: string;
    state: string;
    count: number;
    last: number;
    error?: string | null;
  }[];
  deadlines: {
    level: number;
    total: number;
    timely: number;
    pending: number;
  }[];
};
type View =
  | "tasks"
  | "home"
  | "timer"
  | "user"
  | "sla"
  | "queue"
  | "batch"
  | "daily"
  | "all";
const number = (n: number) => n.toLocaleString("zh-CN");
const percent = (n: number, d: number) =>
  d ? ((100 * n) / d).toFixed(1) + "%" : "—";
const sum = <T,>(rows: T[], get: (t: T) => number) =>
  rows.reduce((a, b) => a + get(b), 0);
function Gauge({
  title,
  value,
  total,
  caption,
  onClick,
}: {
  title: string;
  value: number;
  total: number;
  caption: string;
  onClick: () => void;
}) {
  const rate = total ? value / total : 0;
  return (
    <button className={s.gauge} onClick={onClick}>
      <span className={s.row}>
        <b>{title}</b>
        <ChevronRight size={17} />
      </span>
      <div className={s.dial}>
        <svg viewBox="0 0 200 108" aria-hidden>
          <path
            d="M12 98 A88 88 0 0 1 188 98"
            stroke="var(--track)"
            strokeWidth="13"
            strokeLinecap="round"
            fill="none"
          />
          {rate > 0 && (
            <path
              d="M12 98 A88 88 0 0 1 188 98"
              stroke="var(--green)"
              strokeWidth="13"
              strokeLinecap="round"
              fill="none"
              pathLength="100"
              strokeDasharray={rate * 100 + " 100"}
            />
          )}
        </svg>
        <strong>{percent(value, total)}</strong>
      </div>
      <small>
        {total ? number(value) + " / " + number(total) : "暂无样本"}
      </small>
      <span className={total > value ? s.warn : s.note}>{caption}</span>
    </button>
  );
}

function Trends({
  daily,
  open,
}: {
  daily: Day[];
  open: (day: string) => void;
}) {
  const [focus, setFocus] = useState("");
  const chosen = daily.find((d) => d.day === focus) || daily[daily.length - 1];
  const metrics = [
    {
      label: "数据更新成功率",
      get: (d: Day) => (d.changes ? d.confirmed / d.changes : null),
      display: (d: Day) => percent(d.confirmed, d.changes),
    },
    {
      label: "数据变更量",
      get: (d: Day) => d.changes,
      display: (d: Day) => number(d.changes) + " 条",
    },
    {
      label: "画像发布人数",
      get: (d: Day) => d.users,
      display: (d: Day) => number(d.users) + " 人",
    },
  ];
  return (
    <>
      <div className={s.row}>
        <h2>每日更新趋势</h2>
        <small>按北京时间统计 · 今日尚未结束</small>
      </div>
      <div className={s.three}>
        {metrics.map((m, i) => {
          const max =
            i === 0 ? 1 : Math.max(1, ...daily.map((d) => m.get(d) ?? 0));
          return (
            <section key={m.label}>
              <b>{m.label}</b>
              <h3>{m.display(chosen)}</h3>
              <div className={s.bars}>
                {daily.map((d) => {
                  const v = m.get(d);
                  const title = d.day + " " + m.label + " " + m.display(d);
                  return (
                    <button
                      key={d.day}
                      aria-label={title}
                      title={title}
                      aria-pressed={d === chosen}
                      onClick={() => setFocus(d.day)}
                      onFocus={() => setFocus(d.day)}
                      onMouseEnter={() => setFocus(d.day)}
                    >
                      <i
                        style={{
                          height:
                            v === null
                              ? "0"
                              : Math.max(0.8, (100 * v) / max) + "%",
                        }}
                      />
                    </button>
                  );
                })}
              </div>
              <div className={s.row}>
                <small>{daily[0].day.slice(5)}</small>
                <small>{daily[daily.length - 1].day.slice(5)}</small>
              </div>
            </section>
          );
        })}
      </div>
      <div className={s.strip}>
        <div>
          <b>{chosen.day}</b>　已确认 {number(chosen.confirmed)} 条 · 未确认{" "}
          {number(chosen.changes - chosen.confirmed)} 条 · 发布{" "}
          {number(chosen.published)} 次
        </div>
        <button onClick={() => open(chosen.day)}>
          每日明细 <ChevronRight size={15} />
        </button>
      </div>
      <small>
        成功率按当日登记的变更中已确认同步的比例计算，含新增、修改和删除。画像按发布审计成功的用户
        ID 每日去重。
      </small>
    </>
  );
}

function Monitor() {
  const [days, setDays] = useState(7),
    [tick, refresh] = useState(0),
    [view, setView] = useState<View>("tasks");
  const [accounts, setAccounts] = useState<Account[]>([]);
  useEffect(() => {
    const ctrl = new AbortController();
    api
      .get<{ accounts: Account[] }>("/site/console/options", {
        signal: ctrl.signal,
      })
      .then(({ data }) => {
        if (!ctrl.signal.aborted)
          setAccounts(data.accounts.filter((a) => a.dataset === "extended"));
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setAccounts([]);
      });
    return () => ctrl.abort();
  }, [tick]);
  const identities = new Map(accounts.map((a) => [a.uid, a]));
  const tasks = view === "tasks";
  const [data, setData] = useState<{
      report: Summary;
      snapshot: Snapshot;
      days: number;
    }>(),
    [problem, setProblem] = useState(false),
    [busy, setBusy] = useState(false);
  const [day, setDay] = useState(""),
    [batch, setBatch] = useState("");
  useEffect(() => {
    const id = setInterval(() => {
      if (!document.hidden) refresh((n) => n + 1);
    }, 60000);
    return () => clearInterval(id);
  }, []);
  useEffect(() => {
    const ctrl = new AbortController();
    if (tasks) {
      setBusy(false);
      return;
    }
    const options = { signal: ctrl.signal, timeout: 25000 };
    setBusy(true);
    Promise.all([
      api.get<Summary>("/site/console/profile-summary", {
        ...options,
        params: { days },
      }),
      api.get<Snapshot>("/site/console/profile-executions", {
        ...options,
        params: { limit: 1 },
      }),
    ])
      .then(([report, snapshot]) => {
        if (!ctrl.signal.aborted) {
          setData({ report: report.data, snapshot: snapshot.data, days });
          setProblem(false);
        }
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setProblem(true);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setBusy(false);
      });
    return () => ctrl.abort();
  }, [days, tick, tasks]);
  const go = (next: View, d = "", b = "") => {
    setDay(d);
    setBatch(b);
    setView(next);
  };
  const report = data?.days === days ? data.report : undefined;
  const { daily = [], timers = [], deadlines = [] } = report || {};
  const { queue = [], batches = [] } = data?.snapshot || {};
  const pending = sum(queue, (q) => q.count),
    late = sum(queue, (q) => q.overdue);
  const published = sum(daily, (d) => d.published),
    failed = sum(daily, (d) => d.failures);
  const ok = sum(timers, (t) => (t.state === "succeeded" ? t.count : 0)),
    errors = sum(timers, (t) =>
      ["failed", "error", "interrupted"].includes(t.state) ? t.count : 0,
    );
  const due = sum(deadlines, (d) => d.total),
    timely = sum(deadlines, (d) => d.timely);
  const latest = batches[0];
  const today = daily[daily.length - 1];
  const title = {
    tasks: "用户任务",
    home: "运行概览",
    timer: "定时任务执行",
    user: "画像发布",
    sla: "更新时效",
    queue: "待更新分类",
    batch: "首次生成批次",
    daily: "每日更新明细",
    all: "执行记录",
  }[view];
  return (
    <main className={s.root}>
      <small className={s.crumb}>2012 网站　 /　 同步与治理</small>
      <div className={s.row}>
        <h1>同步任务</h1>
        <div className={s.tools}>
          <Link href="/dashboard/jobs/policy">调度策略</Link>
          <Link href="/dashboard/jobs?legacy=1">单用户历史</Link>

          <button disabled={busy} onClick={() => refresh((n) => n + 1)}>
            <RefreshCw size={15} />
            {busy ? "刷新中" : "刷新"}
          </button>
        </div>
      </div>
      <div className={s.row}>
        <div className={s.tools}>
          <nav className={s.switcher} aria-label="同步任务视图">
            {(["tasks", "home", "all"] as const).map((v) => (
              <button key={v} aria-pressed={view === v} onClick={() => go(v)}>
                {{ tasks: "用户任务", home: "运行概览", all: "执行记录" }[v]}
              </button>
            ))}
          </nav>
          {!["tasks", "home", "all"].includes(view) && (
            <button onClick={() => go("home")}>
              <ArrowLeft size={15} />
              概览
            </button>
          )}
          {!["tasks", "home", "all"].includes(view) && <h2>{title}</h2>}
        </div>
        <div className={s.tools}>
          <small>
            <Clock3 size={13} />{" "}
            {!tasks && report ? stamp(report.as_of) : "北京时间"} · 每分钟刷新
          </small>
          {!["tasks", "all", "queue", "batch"].includes(view) && (
            <select
              aria-label="统计时段"
              value={days}
              onChange={(e) => {
                setDays(+e.target.value);
                setDay("");
              }}
            >
              {[1, 7, 30, 90].map((n) => (
                <option key={n} value={n}>
                  {n === 1 ? "今天" : "近 " + n + " 天"}
                </option>
              ))}
            </select>
          )}
        </div>
      </div>
      {!tasks && problem && (
        <p role="alert" className={s.warn}>
          统计加载失败，请检查管理接口并重试。
          {report && "当前保留上次成功数据。"}
        </p>
      )}
      {(tasks || view === "home") && (
        <ActiveUsers tick={tick} identities={identities} />
      )}
      {tasks && (
        <History
          kind="user"
          day=""
          batch=""
          tick={tick}
          accounts={accounts}
          identities={identities}
          grouped
        />
      )}
      {!tasks && !report && busy && <p role="status">正在读取同步统计…</p>}
      {!tasks && report && (
        <>
          {view === "home" && (
            <>
              <div className={s.three}>
                <Gauge
                  title="定时任务执行成功率"
                  value={ok}
                  total={ok + errors}
                  caption={
                    ok + errors ? errors + " 次异常" : "暂无定时执行记录"
                  }
                  onClick={() => go("timer")}
                />
                <Gauge
                  title="画像发布成功率"
                  value={published}
                  total={published + failed}
                  caption={failed + " 次失败或待重试"}
                  onClick={() => go("user")}
                />
                <Gauge
                  title="按时完成率"
                  value={timely}
                  total={due}
                  caption={
                    due ? due - timely + " 项未按时完成" : "暂无到期任务"
                  }
                  onClick={() => go("sla")}
                />
              </div>
              {(errors > 0 || late > 0 || failed > 0) && (
                <div className={s.strip}>
                  {errors > 0 && (
                    <button onClick={() => go("timer")}>
                      定时任务异常 {errors} 次 ›
                    </button>
                  )}
                  {failed > 0 && (
                    <button onClick={() => go("user")}>
                      发布失败或重试 {failed} 次 ›
                    </button>
                  )}
                  {late > 0 && (
                    <button onClick={() => go("queue")}>
                      当前逾期 {late} 项 ›
                    </button>
                  )}
                </div>
              )}
              <Trends daily={daily} open={(d) => go("daily", d)} />
              <h2>同步进度 · 当前</h2>
              <div className={s.two}>
                <button onClick={() => go("batch")}>
                  <span className={s.row}>
                    <b>首次批量生成</b>批次详情 ›
                  </span>
                  {latest ? <Progress {...latest} /> : <p>暂无首次生成批次</p>}
                </button>
                <button onClick={() => go("daily", today.day)}>
                  <span className={s.row}>
                    <b>今日数据同步</b>变更明细 ›
                  </span>
                  <h3>{percent(today.confirmed, today.changes)}</h3>
                  <progress max={today.changes || 1} value={today.confirmed} />
                  <small>
                    已确认 {number(today.confirmed)} / {number(today.changes)}{" "}
                    条 · 待确认 {number(today.changes - today.confirmed)} 条
                  </small>
                </button>
                <button onClick={() => go("queue")}>
                  <span className={s.row}>
                    <b>待更新总量</b>优先级分类 ›
                  </span>
                  <h3>{number(pending)} 项</h3>
                  <small>
                    执行中{" "}
                    {sum(queue, (q) => (q.state === "running" ? q.count : 0))} ·
                    失败{" "}
                    {sum(queue, (q) => (q.state === "failed" ? q.count : 0))} ·
                    已超时 {late}
                  </small>
                </button>
              </div>
            </>
          )}
          {view === "sla" && (
            <section>
              <p>
                按所选时段内到期的任务统计，包含逾期未完成项。重试不重复计数。
              </p>
              {deadlines.length === 0 && <p>暂无到期任务</p>}
              {deadlines.map((d) => (
                <div key={d.level} className={s.item}>
                  <div className={s.row}>
                    <b>{levelName(d.level)}</b>
                    <b>{percent(d.timely, d.total)}</b>
                  </div>
                  <progress value={d.timely} max={d.total} />
                  <small>
                    按时 {d.timely} · 逾期完成 {d.total - d.timely - d.pending}{" "}
                    · 仍未完成 {d.pending}
                  </small>
                </div>
              ))}
              <button onClick={() => go("queue")}>查看当前待更新分类 ›</button>
            </section>
          )}
          {view === "queue" && (
            <section>
              <h2>
                共 {pending} 项 · 已超时 {late} 项
              </h2>
              <small>按用户与数据集统计，超时项包含在总量内。</small>
              {[...queue]
                .sort((a, b) => a.level - b.level)
                .map((q) => (
                  <div className={s.item} key={q.level + q.state}>
                    <div className={s.row}>
                      <b>
                        {levelName(q.level)} · {states[q.state] || q.state}
                      </b>
                      <span>
                        {q.count} 项 · 逾期 {q.overdue}
                      </span>
                    </div>
                    <progress value={q.count} max={pending} />
                    <small>最早待办 {stamp(q.oldest)}</small>
                  </div>
                ))}
              {!pending && <p>当前调度队列为空</p>}
            </section>
          )}
          {view === "batch" && (
            <section>
              {!batches.length && <p>暂无首次生成批次</p>}
              {batches.map((b) => (
                <div className={s.item} key={b.batch}>
                  <div className={s.row}>
                    <b>
                      {b.batch} · {stamp(b.started)}
                    </b>
                    <button onClick={() => go("all", "", b.batch)}>
                      批次记录 ›
                    </button>
                  </div>
                  <Progress {...b} />
                </div>
              ))}
            </section>
          )}
          {view === "timer" && (
            <section>
              <p>
                这里统计系统检查和调度的执行次数。同一个用户可能涉及多次检查。要确认画像是否发布，请查看「画像发布」。
              </p>
              {timers.length > 0 && (
                <>
                  <h2>每日执行情况</h2>
                  <small>
                    点击日期筛选下方执行记录 · ✓ 成功次数 · ! 异常次数 · —
                    无记录
                  </small>
                  <div className={s.timeline}>
                    {daily.map((d) => (
                      <button
                        key={d.day}
                        aria-pressed={day === d.day}
                        data-error={d.timer_errors > 0}
                        onClick={() => setDay(day === d.day ? "" : d.day)}
                      >
                        {d.day.slice(5)}{" "}
                        {d.timer_errors
                          ? "! " + d.timer_errors + " 次"
                          : d.timer_ok
                            ? "✓ " + d.timer_ok
                            : "—"}
                      </button>
                    ))}
                  </div>
                </>
              )}
              {!timers.length && (
                <p>新调度器暂无记录，请确认调度服务是否启用。</p>
              )}
              {timers.length > 0 && (
                <h2>任务汇总 · {days === 1 ? "今天" : "近 " + days + " 天"}</h2>
              )}
              {[...timers]
                .sort(
                  (a, b) =>
                    Number(a.state === "succeeded") -
                    Number(b.state === "succeeded"),
                )
                .map((t) => (
                  <div className={s.item} key={t.kind + t.state}>
                    <div className={s.row}>
                      <b>
                        {kinds[t.kind] || t.kind}　
                        <span className={t.state === "succeeded" ? "" : s.warn}>
                          {states[t.state] || t.state} {number(t.count)} 次
                        </span>
                      </b>
                      <small>最近 {stamp(t.last)}</small>
                    </div>
                    <small>{purposes[t.kind]}</small>
                    {(t.error ||
                      ["failed", "error", "interrupted"].includes(t.state)) && (
                      <Failure latest error={t.error} />
                    )}
                  </div>
                ))}
            </section>
          )}
          {(view === "daily" || view === "user") && (
            <section>
              <p>
                发布审计按尝试计数，排除仅校验和已取代的记录。点击日期查看当天启动的调度任务。
              </p>
              <div className={s.scroll}>
                <table>
                  <thead>
                    <tr>
                      {[
                        "日期",
                        "变更数",
                        "已确认",
                        "成功率",
                        "发布人数",
                        "发布次数",
                        "失败或重试",
                      ].map((h) => (
                        <th key={h}>{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {[...daily].reverse().map((d) => (
                      <tr
                        key={d.day}
                        className={day === d.day ? s.selected : ""}
                      >
                        <td>
                          <button
                            aria-pressed={day === d.day}
                            onClick={() => setDay(day === d.day ? "" : d.day)}
                          >
                            {d.day}
                          </button>
                        </td>
                        <td>{d.changes}</td>
                        <td>{d.confirmed}</td>
                        <td>{percent(d.confirmed, d.changes)}</td>
                        <td>{d.users}</td>
                        <td>{d.published}</td>
                        <td>{d.failures}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </section>
          )}
          {["timer", "all", "daily", "user"].includes(view) && (
            <History
              identities={identities}
              accounts={accounts}
              key={view + day + batch + days}
              kind={view === "timer" ? "timer" : view === "all" ? "" : "user"}
              day={day}
              batch={batch}
              since={view === "all" ? undefined : daily[0].day}
              tick={tick}
            />
          )}
        </>
      )}
    </main>
  );
}
function Progress({ total, remaining, failed }: Snapshot["batches"][number]) {
  return (
    <>
      <h3>{percent(total - remaining, total)}</h3>
      <progress max={total || 1} value={Math.max(0, total - remaining)} />
      <small>
        完成 {number(total - remaining)} / {number(total)} · 剩余 {remaining}
        （含失败 {failed}）
      </small>
    </>
  );
}
function Jobs() {
  const query = useSearchParams();
  return query.has("uid") || query.has("legacy") ? (
    <>
      <Link href="/dashboard/jobs">← 返回用户任务</Link>
      <Console view="jobs" />
    </>
  ) : (
    <Monitor />
  );
}
export default function Page() {
  return (
    <Suspense>
      <Jobs />
    </Suspense>
  );
}

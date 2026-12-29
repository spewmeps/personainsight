"use client";
import { userLabel, type UserIdentity } from "./user-label";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
  UserPlus,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api } from "@/utils/api";
import styles from "./site-console.module.css";
import css from "./user-overview.module.css";

const states = { synced: "已同步", pending: "待更新", failed: "同步异常" };
type Status = keyof typeof states;
const filters = {
  all: "全部用户",
  active: "今日活跃",
  added: "今日新增",
  ...states,
};
type Filter = keyof typeof filters;
type Summary = {
  invalid?: number;
  as_of: string;
  total: number;
  filtered_total: number;
  page: number;
  counts: Record<Status, number>;
  daily: { day: string; active: number; added: number }[];
  users: (UserIdentity & {
    uid: string;
    department: string | null;
    last_active: string | null;
    active: boolean;
    joined: string | null;
    sync: Status;
  })[];
};
type Loading = {
  ready: number;
  total: number;
  preview: Summary | null;
};
const analysisUrl = (uid: string) =>
  "/dashboard/sources?" + new URLSearchParams({ uid, analysis: "1" });
const pageSize = 10;
const statuses = Object.keys(states) as Status[];
const number = (n: number) => n.toLocaleString("zh-CN");
const time = (date: string) => date.slice(0, 16).replace("T", " ");
const percent = (n: number, total: number) =>
  total ? ((100 * n) / total).toFixed(1) + "%" : "—";

export default function UserOverview() {
  const [summary, setSummary] = useState<Summary>();
  const [error, setError] = useState(false);
  const [tick, refresh] = useState(0);
  const [progress, setProgress] = useState("");
  const [busy, setBusy] = useState(true);
  const [days, setDays] = useState(7);
  const [filter, setFilter] = useState<Filter>("all");
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(0);
  useEffect(() => {
    const ctrl = new AbortController();
    setBusy(true);
    setError(false);
    setProgress("");
    let retry: ReturnType<typeof setTimeout>;
    let failures = 0;
    async function load() {
      try {
        const { data, status } = await api.get<Summary | Loading>(
          "/site/console/users",
          {
            signal: ctrl.signal,
            params: {
              page: page + 1,
              page_size: pageSize,
              scope: filter,
              q: query,
            },
          },
        );
        if (ctrl.signal.aborted) return;
        if (status === 202) {
          failures = 0;
          if ("ready" in data) {
            setProgress(`${number(data.ready)} / ${number(data.total)}`);
            setSummary(data.preview ?? undefined);
            setBusy(!data.preview);
          }
          retry = setTimeout(load, 3000);
          return;
        }
        if (!("users" in data)) throw new Error("用户统计响应无效");
        setProgress("");
        setSummary(data);
        if (data.page !== page + 1) setPage(data.page - 1);
      } catch {
        if (ctrl.signal.aborted) return;
        if (failures < 2) {
          failures += 1;
          retry = setTimeout(load, failures * 1500);
          return;
        }
        setProgress("");
        setError(true);
        setSummary(undefined);
      }
      setBusy(false);
    }
    void load();
    return () => {
      ctrl.abort();
      clearTimeout(retry);
    };
  }, [tick, page, filter, query]);
  function choose(key: Filter) {
    setPage(0);
    setFilter(key);
    setText("");
    setQuery("");
  }
  const total = summary?.total ?? 0;
  const daily = summary?.daily ?? [];
  const today = daily[daily.length - 1];
  const counts = summary?.counts;
  const rows = summary?.users ?? [];
  const matches = summary?.filtered_total ?? 0;
  const cards =
    summary && counts
      ? ([
          {
            id: "all",
            label: "用户总数",
            value: total,
            icon: Users,
            note: "当前租户",
            extra: "全部用户",
          },
          {
            id: "active",
            label: "今日活跃用户",
            value: today.active,
            icon: Activity,
            note: "日活跃率",
            extra: percent(today.active, total),
          },
          {
            id: "added",
            label: "今日新增用户",
            value: today.added,
            icon: UserPlus,
            note: "昨日新增",
            extra: number(daily[daily.length - 2].added),
          },
          {
            id: "pending",
            label: "待更新用户",
            value: counts.pending,
            icon: RefreshCw,
            note: "待更新占比",
            extra: percent(counts.pending, total),
          },
        ] as const)
      : [];
  const end = (n: number) => (total ? (n * 100) / total : 0);
  return (
    <main className={styles.console}>
      <header className={styles.head}>
        <div>
          <small>2012 网站　/　用户中心</small>
          <h1>用户总览</h1>
        </div>
        <div className={styles.row}>
          {summary && <span>更新于 {time(summary.as_of)}</span>}
          <button disabled={busy} onClick={() => refresh(tick + 1)}>
            <RefreshCw />
            {busy ? "加载中…" : "刷新"}
          </button>
        </div>
      </header>
      {((busy && !summary) || progress) && (
        <p role="status">
          正在统计用户数据… {progress}
          {progress && summary && "，以下仅展示已完成统计的用户。"}
        </p>
      )}
      {!!summary?.invalid && (
        <p role="alert">
          {number(summary.invalid)}{" "}
          位用户的数据异常，暂未计入统计，后台将自动重试。
        </p>
      )}
      {error && <p role="alert">读取用户统计失败，请刷新重试。</p>}
      {summary && counts && (
        <div className={css.dashboard}>
          <div className={css.cards}>
            {cards.map(({ id, label, value, icon: Icon, note, extra }) => (
              <button
                key={id}
                className={css[id]}
                aria-pressed={filter === id}
                onClick={() => choose(id)}
              >
                <span>
                  <i>
                    <Icon />
                  </i>
                  {label}
                </span>
                <strong>{number(value)}</strong>
                <small>
                  {note} <b>{extra}</b>
                </small>
              </button>
            ))}
          </div>
          <div className={css.panels}>
            <section>
              <div className={css.line}>
                <h2>用户活跃趋势</h2>
                <select
                  aria-label="趋势时间范围"
                  value={days}
                  onChange={(e) => setDays(Number(e.target.value))}
                >
                  <option value={7}>近 7 天</option>
                  <option value={30}>近 30 天</option>
                </select>
              </div>
              <div className={css.legend}>
                <span className={css.synced}>日活跃用户</span>
                <span className={css.active}>日新增用户</span>
              </div>
              <ResponsiveContainer width="100%" height={194}>
                <AreaChart
                  data={daily.slice(-days)}
                  margin={{ top: 10, right: 16, left: 0, bottom: 0 }}
                >
                  <defs>
                    <linearGradient id="activeFill" x1="0" y1="0" x2="0" y2="1">
                      <stop
                        offset="0%"
                        stopColor="var(--accent)"
                        stopOpacity={0.19}
                      />
                      <stop
                        offset="100%"
                        stopColor="var(--accent)"
                        stopOpacity={0.01}
                      />
                    </linearGradient>
                  </defs>
                  <CartesianGrid
                    vertical={false}
                    stroke="var(--border)"
                    strokeDasharray="4 4"
                  />
                  <XAxis
                    dataKey="day"
                    tickFormatter={(s) => s.slice(5).replace("-", "/")}
                    minTickGap={15}
                    tickLine={false}
                    axisLine={false}
                    fontSize={12}
                    stroke="var(--muted)"
                  />
                  <YAxis
                    allowDecimals={false}
                    width={42}
                    tickLine={false}
                    axisLine={false}
                    fontSize={12}
                    stroke="var(--muted)"
                    domain={[0, (max: number) => Math.max(1, max)]}
                  />
                  <Tooltip
                    contentStyle={{
                      background: "var(--paper)",
                      borderColor: "var(--border)",
                      borderRadius: 8,
                    }}
                  />
                  <Area
                    type="monotone"
                    dataKey="active"
                    name="日活跃用户"
                    stroke="var(--accent)"
                    strokeWidth={2.5}
                    fill="url(#activeFill)"
                    dot={days === 7}
                    isAnimationActive={false}
                  />
                  <Area
                    type="monotone"
                    dataKey="added"
                    name="日新增用户"
                    stroke="var(--blueLine)"
                    strokeWidth={2}
                    fill="none"
                    dot={days === 7}
                    isAnimationActive={false}
                  />
                </AreaChart>
              </ResponsiveContainer>
            </section>
            <section>
              <h2>用户数据同步状态</h2>
              <div
                className={css.ring}
                style={{
                  background: total
                    ? `conic-gradient(var(--accent) ${end(counts.synced)}%,var(--gold) 0 ${end(counts.synced + counts.pending)}%,var(--redLine) 0)`
                    : "var(--border)",
                }}
              >
                <div>
                  <strong>{percent(counts.synced, total)}</strong>
                  <small>已同步</small>
                </div>
              </div>
              {statuses.map((k) => (
                <button
                  className={css.status}
                  key={k}
                  onClick={() => choose(k)}
                >
                  <span className={css[k]}>{states[k]}</span>
                  <b>{number(counts[k])}</b>
                  <small>{percent(counts[k], total)}</small>
                </button>
              ))}
            </section>
          </div>
          <small>
            按北京时间统计。活跃指当天有可见的内容互动、搜索或 AI
            提问，新增按首次接入时间计算。待更新包含排队和同步中的用户。
          </small>
          <section className={css.list} aria-busy={busy}>
            <div className={css.line}>
              <h2>
                用户列表{" "}
                <small aria-live="polite">共 {number(matches)} 人</small>
              </h2>
              <form
                className={styles.row}
                onSubmit={(e) => {
                  e.preventDefault();
                  setPage(0);
                  setQuery(text.trim());
                }}
              >
                <select
                  aria-label="用户范围"
                  value={filter}
                  onChange={(e) => choose(e.target.value as Filter)}
                >
                  {Object.entries(filters).map(([k, v]) => (
                    <option value={k} key={k}>
                      {v}
                    </option>
                  ))}
                </select>
                <input
                  type="search"
                  maxLength={256}
                  aria-label="姓名或 W3ID"
                  placeholder="输入姓名或 W3ID"
                  value={text}
                  onChange={(e) => {
                    setText(e.target.value);
                    if (!e.target.value) {
                      setQuery("");
                      setPage(0);
                    }
                  }}
                />
                <button className={styles.primary}>
                  <Search />
                  查询
                </button>
              </form>
            </div>
            <div className={css.scroll}>
              <table>
                <thead>
                  <tr>
                    {[
                      "用户",
                      "所属部门",
                      "最近活跃时间",
                      "同步状态",
                      "操作",
                    ].map((s) => (
                      <th key={s}>{s}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((u) => (
                    <tr key={u.uid}>
                      <td>
                        <span className={css.avatar}>{u.name?.[0] || "—"}</span>
                        <Link
                          href={analysisUrl(u.uid)}
                          title="查看分类与证据分析"
                        >
                          {userLabel(u)}
                        </Link>
                      </td>
                      <td>{u.department || "—"}</td>
                      <td>{u.last_active ? time(u.last_active) : "—"}</td>
                      <td>
                        <span className={css[u.sync]}>{states[u.sync]}</span>
                      </td>
                      <td>
                        <Link href={analysisUrl(u.uid)} className="mr-4">
                          分类与证据分析
                        </Link>
                        <Link
                          href={
                            "/dashboard/overview?uid=" +
                            encodeURIComponent(u.uid)
                          }
                        >
                          查看详情
                          <ChevronRight />
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {!rows.length && (
              <div className={css.empty}>
                {total ? "没有匹配的用户" : "当前租户暂无用户"}
                {total > 0 && (
                  <button onClick={() => choose("all")}>查看全部</button>
                )}
              </div>
            )}
            {matches > pageSize && (
              <div className={css.pager}>
                <button
                  disabled={busy || !page}
                  aria-label="上一页"
                  onClick={() => setPage(page - 1)}
                >
                  <ChevronLeft />
                </button>
                {summary.page} / {Math.ceil(matches / pageSize)}
                <button
                  disabled={busy || (page + 1) * pageSize >= matches}
                  aria-label="下一页"
                  onClick={() => setPage(page + 1)}
                >
                  <ChevronRight />
                </button>
              </div>
            )}
          </section>
        </div>
      )}
    </main>
  );
}

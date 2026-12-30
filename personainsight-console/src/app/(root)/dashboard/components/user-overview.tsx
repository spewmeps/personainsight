"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import {
  ArrowUpRight,
  CalendarDays,
  Loader2,
  RefreshCw,
  Search,
  UserPlus,
  Users,
} from "lucide-react";
import { api } from "@/utils/api";
import styles from "./site-console.module.css";
import css from "./user-overview.module.css";

const states = { synced: "已同步", pending: "待更新", failed: "同步异常" };
type Status = keyof typeof states;
type Summary = {
  taxonomy?: {
    sources: number;
    groups: number;
    directions: number;
    profiles: number;
  };
  as_of: string;
  total: number;
  counts: Record<Status, number>;
  added: number;
  yesterday: number;
  indexes?: { total?: number; today?: number } | null;
};
const statuses = Object.keys(states) as Status[];
const number = (n?: number | null) => n?.toLocaleString("zh-CN") ?? "—";
const time = (date: string) => date.slice(0, 16).replace("T", " ");
const percent = (n: number, total: number) =>
  total ? ((100 * n) / total).toFixed(1) + "%" : "—";

export default function UserOverview() {
  const [summary, setSummary] = useState<Summary>();
  const [error, setError] = useState(false);
  const [tick, refresh] = useState(0);
  const [busy, setBusy] = useState(true);

  useEffect(() => {
    const ctrl = new AbortController();
    setBusy(true);
    setError(false);
    api
      .get<Summary>("/site/console/user-totals", { signal: ctrl.signal })
      .then(({ data }) => {
        if (!ctrl.signal.aborted) setSummary(data);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setError(true);
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setBusy(false);
      });
    return () => ctrl.abort();
  }, [tick]);

  const total = summary?.total ?? 0;
  const counts = summary?.counts;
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
            id: "added",
            label: "今日新增用户",
            value: summary.added,
            icon: UserPlus,
            note: "昨日新增",
            extra: number(summary.yesterday),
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
  const today = summary?.as_of.slice(0, 10) ?? "";
  const yesterday = today
    ? new Date(Date.parse(today) - 86400000).toISOString().slice(0, 10)
    : "";
  const users = (scope: string) => "/dashboard/users?scope=" + scope;
  const joined = (day: string) => `/dashboard/users?start=${day}&end=${day}`;
  return (
    <main className={styles.console}>
      <header className={styles.head}>
        <div>
          <small>2012 网站　/　用户中心</small>
          <h1>用户总览</h1>
          {summary?.taxonomy && (
            <small>
              {summary.taxonomy.sources} 类来源 · 2 类记忆 ·{" "}
              {summary.taxonomy.groups} 组{summary.taxonomy.directions}{" "}
              个观察方向 · {summary.taxonomy.profiles} 份心智模型
            </small>
          )}
        </div>
        <div className={styles.row}>
          {summary && <span>更新于 {time(summary.as_of)}</span>}
          <button disabled={busy} onClick={() => refresh(tick + 1)}>
            <RefreshCw className={busy ? "animate-spin" : undefined} />
            {busy ? "加载中…" : "刷新"}
          </button>
        </div>
      </header>
      {busy && !summary && (
        <p role="status" className="flex items-center gap-2">
          <Loader2 className="animate-spin" aria-hidden="true" />
          正在统计用户数据…
        </p>
      )}
      {error && <p role="alert">读取用户统计失败，请刷新重试。</p>}
      {summary && counts && (
        <div className={css.dashboard}>
          <div className={css.cards}>
            {cards.map(({ id, label, value, icon: Icon, note, extra }) => (
              <section key={id} className={css[id]}>
                <span>
                  <i>
                    <Icon />
                  </i>
                  <Link href={id === "added" ? joined(today) : users(id)}>
                    {label}
                    <ArrowUpRight aria-hidden />
                  </Link>
                </span>
                <strong>{number(value)}</strong>
                <small>
                  {id === "added" ? (
                    <Link className={css.yesterday} href={joined(yesterday)}>
                      {note} <b>{extra}</b>
                    </Link>
                  ) : (
                    <>
                      {note} <b>{extra}</b>
                    </>
                  )}
                </small>
              </section>
            ))}
          </div>
          <section>
            <h2>用户数据同步状态</h2>
            <div className={css.breakdown}>
              <div className={css.ring}>
                <svg viewBox="0 0 132 132" aria-label="按同步状态查看用户">
                  <circle
                    cx="66"
                    cy="66"
                    r="59"
                    fill="none"
                    stroke="var(--border)"
                    strokeWidth="14"
                  />
                  {statuses.map((k, i) => {
                    if (!counts[k]) return null;
                    const start =
                      (100 *
                        statuses
                          .slice(0, i)
                          .reduce((n, key) => n + counts[key], 0)) /
                      total;
                    const length = (100 * counts[k]) / total;
                    return (
                      <a
                        href={users(k)}
                        key={k}
                        aria-label={states[k] + " " + counts[k] + " 人"}
                        className={css[k]}
                      >
                        <circle
                          cx="66"
                          cy="66"
                          r="59"
                          pathLength="100"
                          transform="rotate(-90 66 66)"
                          fill="none"
                          stroke="var(--tone)"
                          strokeWidth="14"
                          strokeDasharray={length + " 100"}
                          strokeDashoffset={-start}
                        >
                          <title>
                            {states[k]} {number(counts[k])} 人
                          </title>
                        </circle>
                      </a>
                    );
                  })}
                </svg>
                <Link href={users("synced")}>
                  <strong>{percent(counts.synced, total)}</strong>
                  <small>已同步</small>
                </Link>
              </div>
              <div>
                {statuses.map((k) => (
                  <Link className={css.status} key={k} href={users(k)}>
                    <span className={css[k]}>{states[k]}</span>
                    <b>{number(counts[k])}</b>
                    <small>{percent(counts[k], total)}</small>
                  </Link>
                ))}
              </div>
            </div>
          </section>
          <div className={`${css.cards} ${css.indexes}`}>
            <section className={css.all}>
              <span>
                <i>
                  <Search />
                </i>
                <Link href="/dashboard/memories?scope=all">
                  累计记忆索引数 <ArrowUpRight aria-hidden />
                </Link>
              </span>
              <strong>{number(summary.indexes?.total)}</strong>
            </section>
            <section className={css.added}>
              <span>
                <i>
                  <CalendarDays />
                </i>
                <Link
                  href={`/dashboard/memories?scope=all&date=${summary.as_of.slice(0, 10)}`}
                >
                  今日新增记忆索引数 <ArrowUpRight aria-hidden />
                </Link>
              </span>
              <strong>{number(summary.indexes?.today)}</strong>
            </section>
          </div>
          <small>
            新增按北京时间首次接入日期计算。同步状态按最近更新的同步任务和待处理记录统计。记忆索引统计当前租户所有用户已发布的事实、记忆、观察和画像，今日新增按北京时间的录入日期计算。
          </small>
        </div>
      )}
    </main>
  );
}

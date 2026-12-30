"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  ChevronLeft,
  ChevronRight,
  RefreshCw,
  Search,
} from "lucide-react";
import { api } from "@/utils/api";
import s from "../components/site-console.module.css";
import css from "./users.module.css";

const labels = {
  all: "全部用户",
  synced: "已同步",
  pending: "待更新",
  failed: "同步异常",
};
type Scope = keyof typeof labels;
type Sync = Exclude<Scope, "all">;
type User = {
  uid: string;
  name?: string;
  w3id?: string;
  department?: string;
  joined: string | null;
  sync: Sync;
  error?: string;
  task?: string;
};
type Result = {
  counts: Record<Sync, number>;
  total: number;
  filtered_total: number;
  users: User[];
};
const size = 20;
function Directory() {
  const search = useSearchParams(),
    router = useRouter();
  const scope =
    (Object.keys(labels) as Scope[]).find((k) => k === search.get("scope")) ??
    "all";
  const page = Math.max(1, parseInt(search.get("page") || "1", 10) || 1);
  const q = search.get("q") || "",
    start = search.get("start") || "",
    end = search.get("end") || "";
  const [data, setData] = useState<Result>(),
    [error, setError] = useState(""),
    [tick, refresh] = useState(0);
  function change(changes: Record<string, string>) {
    const params = new URLSearchParams(search.toString());
    params.delete("page");
    for (const [k, v] of Object.entries(changes))
      if (v) params.set(k, v);
      else params.delete(k);
    router.push("/dashboard/users?" + params, { scroll: false });
  }
  useEffect(() => {
    const ctrl = new AbortController();
    setData(undefined);
    setError("");
    api
      .get<Result>("/site/console/user-list", {
        params: {
          scope,
          page,
          page_size: size,
          q,
          start: start || undefined,
          end: end || undefined,
        },
        signal: ctrl.signal,
      })
      .then(({ data }) => {
        if (!ctrl.signal.aborted) setData(data);
      })
      .catch(() => {
        if (!ctrl.signal.aborted)
          setError("读取用户列表失败，请检查筛选条件或刷新重试。");
      });
    return () => ctrl.abort();
  }, [scope, page, q, start, end, tick]);
  const pages = Math.max(1, Math.ceil((data?.filtered_total ?? 0) / size));
  return (
    <main className={s.console}>
      <header className={s.head}>
        <div>
          <small>2012 网站　/　用户中心</small>
          <h1>用户列表</h1>
        </div>
        <div className={s.row}>
          <Link href="/dashboard/overview">
            <ArrowLeft />
            用户总览
          </Link>
          <button onClick={() => refresh((t) => t + 1)}>
            <RefreshCw />
            刷新
          </button>
        </div>
      </header>
      <form
        key={search.toString()}
        className={s.filters}
        onSubmit={(e) => {
          e.preventDefault();
          const form = new FormData(e.currentTarget);
          const start = String(form.get("start")),
            end = String(form.get("end"));
          if (start && end && start > end) {
            setError("开始日期不能晚于结束日期");
            return;
          }
          setError("");
          change({ q: String(form.get("q")).trim(), start, end });
        }}
      >
        <label className={css.query}>
          用户或部门
          <input
            name="q"
            maxLength={256}
            defaultValue={q}
            placeholder="姓名、UID、W3ID 或部门"
          />
        </label>
        <label>
          首次接入起始日
          <input name="start" type="date" defaultValue={start} />
        </label>
        <label>
          首次接入截止日
          <input name="end" type="date" defaultValue={end} />
        </label>
        <button type="submit" className={s.primary}>
          <Search />
          查询
        </button>
        <button
          type="reset"
          onClick={() => {
            setError("");
            router.push("/dashboard/users");
          }}
        >
          重置条件
        </button>
        <small>北京时间 · 含起止日</small>
      </form>
      <nav className={s.tabs} aria-label="同步状态">
        {(Object.keys(labels) as Scope[]).map((k) => (
          <button
            key={k}
            aria-current={scope === k}
            onClick={() => change({ scope: k })}
          >
            {labels[k]}{" "}
            {data &&
              (k === "all" ? data.total : data.counts[k]).toLocaleString(
                "zh-CN",
              )}
          </button>
        ))}
      </nav>
      {error && <p role="alert">{error}</p>}
      {!error && !data && <p role="status">正在读取用户列表…</p>}
      {data && (
        <>
          <div className={s.heading}>
            <h2>
              {labels[scope]}{" "}
              <span>共 {data.filtered_total.toLocaleString("zh-CN")} 人</span>
            </h2>
            <small>按首次接入时间倒序排列</small>
          </div>
          <div className={s.table}>
            <table className={css.users}>
              <thead>
                <tr>
                  {[
                    "用户",
                    "UID",
                    "部门",
                    "首次接入时间",
                    "同步状态",
                    "异常原因",
                    "操作",
                  ].map((h) => (
                    <th key={h}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.users.map((u) => {
                  const profile =
                    "/dashboard/insights?" +
                    new URLSearchParams({ uid: u.uid });
                  const jobs =
                    "/dashboard/jobs?" +
                    new URLSearchParams({
                      uid: u.uid,
                      from: "users",
                      ...(u.task ? { item: u.task } : {}),
                    });
                  return (
                    <tr key={u.uid}>
                      <td>
                        <Link href={profile}>
                          {u.name || u.w3id || "未命名用户"}
                        </Link>
                        {u.name && u.w3id && <small>{u.w3id}</small>}
                      </td>
                      <td>{u.uid}</td>
                      <td>{u.department || "—"}</td>
                      <td>{u.joined?.slice(0, 16).replace("T", " ") || "—"}</td>
                      <td>
                        <span className={s.badge} data-state={u.sync}>
                          {labels[u.sync]}
                        </span>
                      </td>
                      <td>
                        {u.sync === "failed" ? (
                          <p title={u.error}>{u.error || "请查看同步任务"}</p>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <div className={s.row}>
                          <Link href={profile}>个人全景</Link>
                          <Link href={jobs}>同步任务</Link>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            {!data.users.length && (
              <div className={s.empty}>当前条件下没有用户</div>
            )}
          </div>
          <footer className={s.row}>
            <button
              disabled={page <= 1}
              onClick={() =>
                change({ page: String(Math.min(page - 1, pages)) })
              }
            >
              <ChevronLeft />
              上一页
            </button>
            <span>
              第 {page} / {pages} 页
            </span>
            <button
              disabled={page >= pages}
              onClick={() => change({ page: String(page + 1) })}
            >
              下一页
              <ChevronRight />
            </button>
          </footer>
        </>
      )}
    </main>
  );
}
export default function Page() {
  return (
    <Suspense fallback={<p>正在读取用户列表…</p>}>
      <Directory />
    </Suspense>
  );
}

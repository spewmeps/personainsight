"use client";

import Link from "next/link";
import { useState, useEffect } from "react";
import { RefreshCw, Search, ArrowUpRight } from "lucide-react";
import {
  BarChart,
  Bar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
  CartesianGrid,
} from "recharts";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import { api } from "@/utils/api";
import s from "../components/site-console.module.css";
import css from "./monitor.module.css";

const states = {
  ok: "成功",
  failed: "执行失败",
  invalid: "请求无效",
  denied: "无权限",
  cancelled: "已取消",
};
const tools = [
  "search_memories",
  "query_user_data",
  "get_profile",
  "get_agent_state",
  "unknown",
];
type Call = {
  id: string;
  uid: string;
  display_name: string | null;
  w3id: string | null;
  account_w3id: string | null;
  tool_name: string;
  status: keyof typeof states;
  called_at: string;
  duration_ms: number;
  client_id: string;
  request_id: string;
  error_code: string | null;
  result_count: number | null;
  requested_fields: number | null;
  returned_fields: number | null;
};
type Report = {
  items: Call[];
  more: boolean;
  total: number;
  ok: number;
  users: number;
  avg: number | null;
  p95: number | null;
  trend: Record<string, number>;
  tools: Record<string, number>;
  days: number;
  history: number;
  monitor: {
    enabled: boolean;
    queued: number;
    errors: number;
    dropped: number;
    lag: number;
  };
};
const day = (offset = 0) =>
  new Date(Date.now() + 8 * 3600000 - offset * 86400000)
    .toISOString()
    .slice(0, 10);
const initial = () => ({
  start: day(),
  end: day(),
  q: "",
  client: "",
  tool: "",
  status: "",
});
const time = (v: string) =>
  new Date(v).toLocaleString("sv-SE", { timeZone: "Asia/Shanghai" });
type Cursor = { before: string; key: string };
function periods(start: string, end: string, trend: Report["trend"]) {
  const hourly = start === end;
  return Array.from(
    {
      length: hourly
        ? 24
        : Math.round((Date.parse(end) - Date.parse(start)) / 86400000) + 1,
    },
    (_, i) => {
      const key = hourly
        ? String(i).padStart(2, "0")
        : new Date(Date.parse(start) + i * 86400000).toISOString().slice(0, 10);
      return {
        label: hourly ? key + ":00" : key.slice(5),
        count: trend[key] ?? 0,
      };
    },
  );
}

export default function Monitor() {
  const [draft, setDraft] = useState(initial);
  const [query, setQuery] = useState(initial);
  const [pages, setPages] = useState<Cursor[]>([]);
  const [data, setData] = useState<Report>();
  const [selected, select] = useState<Call>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  function apply(next = draft) {
    setDraft(next);
    setQuery({ ...next });
    setPages([]);
  }
  useEffect(() => {
    const ctrl = new AbortController();
    setLoading(true);
    setError("");
    api
      .get<Report>("/site/console/mcp-calls", {
        params: { ...query, ...pages.at(-1) },
        signal: ctrl.signal,
      })
      .then(({ data }) => {
        if (!ctrl.signal.aborted)
          setData((old) => (pages.length && old ? { ...old, ...data } : data));
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) {
          const message = e.response?.data?.detail;
          setError(
            typeof message === "string"
              ? message
              : "查询失败，请检查服务连接及监控表是否已升级。",
          );
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) setLoading(false);
      });
    return () => ctrl.abort();
  }, [query, pages]);
  const last = data?.items.at(-1);
  const m = data?.monitor;
  return (
    <main className={s.console}>
      <header className={s.head}>
        <div>
          <small>2012 网站　 /　 系统管理</small>
          <h1>MCP 调用监控</h1>
        </div>
        <div className={s.row}>
          <Link href="/dashboard/memories?scope=all">
            记忆索引 <ArrowUpRight />
          </Link>
          <button disabled={loading} onClick={() => apply(query)}>
            <RefreshCw />
            刷新
          </button>
        </div>
      </header>
      <form
        className={s.filters}
        onSubmit={(e) => {
          e.preventDefault();
          apply();
        }}
      >
        <label>
          用户
          <input
            maxLength={96}
            placeholder="UID / W3ID / 姓名"
            value={draft.q}
            onChange={(e) => setDraft({ ...draft, q: e.target.value })}
          />
        </label>
        <label>
          工具
          <select
            value={draft.tool}
            onChange={(e) => setDraft({ ...draft, tool: e.target.value })}
          >
            <option value="">全部工具</option>
            {tools.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
        <label>
          调用方
          <input
            placeholder="调用方标识"
            maxLength={64}
            value={draft.client}
            onChange={(e) => setDraft({ ...draft, client: e.target.value })}
          />
        </label>
        <label>
          状态
          <select
            value={draft.status}
            onChange={(e) => setDraft({ ...draft, status: e.target.value })}
          >
            <option value="">全部状态</option>
            {Object.entries(states).map(([id, t]) => (
              <option key={id} value={id}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label>
          开始日期
          <input
            type="date"
            required
            max={draft.end || day()}
            value={draft.start}
            onChange={(e) => setDraft({ ...draft, start: e.target.value })}
          />
        </label>
        <label>
          结束日期
          <input
            type="date"
            required
            min={draft.start}
            max={day()}
            value={draft.end}
            onChange={(e) => setDraft({ ...draft, end: e.target.value })}
          />
        </label>
        <button className={s.primary} disabled={loading}>
          <Search />
          查询
        </button>
        <button type="button" onClick={() => apply(initial())}>
          重置
        </button>
        <div className={s.quick + " w-full"}>
          {[1, 7, 30, 90, 365].map((n) => (
            <button
              type="button"
              key={n}
              onClick={() => apply({ ...draft, start: day(n - 1), end: day() })}
            >
              {n === 1 ? "今天" : "近 " + n + " 天"}
            </button>
          ))}
          <span>北京时间 · 含起止日</span>
        </div>
      </form>
      {error ? (
        <p role="alert">{error}</p>
      ) : loading ? (
        <p role="status">正在查询调用记录…</p>
      ) : (
        data &&
        m && (
          <>
            {!m.enabled && (
              <p role="alert">当前进程未开启明细采集，仅展示历史记录。</p>
            )}
            {(m.dropped > 0 || m.errors > 0) && (
              <p role="alert">
                本进程累计采集异常 {m.errors} 次，丢弃 {m.dropped}{" "}
                条。统计可能不完整。
              </p>
            )}
            <div className={css.cards}>
              {Object.entries({
                调用次数: data.total.toLocaleString(),
                调用用户: data.users.toLocaleString(),
                成功率: data.total
                  ? ((data.ok / data.total) * 100).toFixed(2) + "%"
                  : "—",
                未成功: data.total - data.ok,
                平均耗时: data.avg === null ? "—" : data.avg + " ms",
                "P95 耗时":
                  data.p95 === null
                    ? "—"
                    : data.p95 > 60000
                      ? "> 60 s"
                      : "≤ " + data.p95 + " ms",
              }).map(([label, v]) => (
                <div key={label}>
                  <small>{label}</small>
                  <strong>{v}</strong>
                </div>
              ))}
            </div>
            <div className={css.charts}>
              <section>
                <h2>调用趋势</h2>
                <ResponsiveContainer width="100%" height={176}>
                  <BarChart data={periods(query.start, query.end, data.trend)}>
                    <CartesianGrid vertical={false} stroke="var(--border)" />
                    <XAxis
                      dataKey="label"
                      minTickGap={22}
                      fontSize={11}
                      tickLine={false}
                    />
                    <YAxis
                      width={44}
                      allowDecimals={false}
                      fontSize={11}
                      axisLine={false}
                      tickLine={false}
                    />
                    <Tooltip
                      cursor={{ fill: "var(--soft)" }}
                      contentStyle={{ background: "var(--paper)" }}
                    />
                    <Bar
                      dataKey="count"
                      name="调用次数"
                      fill="var(--accent)"
                      radius={[3, 3, 0, 0]}
                      maxBarSize={28}
                      isAnimationActive={false}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </section>
              <section>
                <h2>工具调用分布</h2>
                {!data.total && <small>所选范围内暂无调用</small>}
                {Object.entries(data.tools)
                  .sort((a, b) => b[1] - a[1])
                  .map(([name, n]) => (
                    <div key={name} className={css.tool}>
                      {name}
                      <b>
                        {n.toLocaleString()} ·{" "}
                        {((n / data.total) * 100).toFixed(1)}%
                      </b>
                      <div>
                        <div style={{ width: (n / data.total) * 100 + "%" }} />
                      </div>
                    </div>
                  ))}
              </section>
            </div>
            <div className={s.heading}>
              <h2>调用明细</h2>
              <span>
                明细保留 {data.days} 天 · 小时统计保留 {data.history} 天 ·
                本进程待写入 {m.queued} 条
              </span>
            </div>
            <div className={s.table}>
              <table>
                <thead>
                  <tr>
                    {[
                      "调用时间",
                      "用户 / UID",
                      "W3ID",
                      "工具",
                      "调用方",
                      "结果",
                      "耗时",
                      "返回数",
                      "操作",
                    ].map((t) => (
                      <th key={t}>{t}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {data.items.map((r) => (
                    <tr key={r.id} onClick={() => select(r)}>
                      <td>{time(r.called_at)}</td>
                      <td>
                        {r.display_name && <>{r.display_name} · </>}
                        {r.uid}
                      </td>
                      <td>{r.account_w3id || r.w3id || "—"}</td>
                      <td>{r.tool_name}</td>
                      <td>{r.client_id}</td>
                      <td>
                        <span className={r.status === "ok" ? css.ok : css.bad}>
                          {states[r.status]}
                        </span>
                      </td>
                      <td>{r.duration_ms} ms</td>
                      <td>{r.result_count ?? "—"}</td>
                      <td>
                        <button>详情</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              {!data.items.length && (
                <div className="p-10 text-center">
                  当前条件下没有可查看的调用明细。
                </div>
              )}
            </div>
            <div className={s.heading}>
              <small>
                按工具执行次数统计，未包含工具列表请求和普通 HTTP 接口。
              </small>
              <div className={s.row}>
                <button
                  disabled={!pages.length}
                  onClick={() => setPages(pages.slice(0, -1))}
                >
                  上一页
                </button>
                第 {pages.length + 1} 页
                <button
                  disabled={!data.more || !last}
                  onClick={() =>
                    last &&
                    setPages([
                      ...pages,
                      { before: last.called_at, key: last.id },
                    ])
                  }
                >
                  下一页
                </button>
              </div>
            </div>
          </>
        )
      )}
      <Dialog open={!!selected} onOpenChange={() => select(undefined)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>调用详情</DialogTitle>
            <DialogDescription>
              {selected?.tool_name} · {selected && time(selected.called_at)}
              （北京时间）
            </DialogDescription>
          </DialogHeader>
          {selected && (
            <dl className="grid grid-cols-[8rem_1fr] gap-2 text-sm">
              {Object.entries({
                "调用 ID": selected.id,
                "请求 ID": selected.request_id,
                "用户 UID": selected.uid,
                "关联 W3ID": selected.account_w3id,
                "请求 W3ID": selected.w3id,
                调用方: selected.client_id,
                执行结果: states[selected.status],
                耗时: selected.duration_ms + " ms",
                返回数量: selected.result_count,
                请求字段数: selected.requested_fields,
                首条返回字段数: selected.returned_fields,
                错误代码: selected.error_code,
              }).map(([k, v]) => (
                <div className="contents" key={k}>
                  <dt className="opacity-70">{k}</dt>
                  <dd className="break-all">{v ?? "—"}</dd>
                </div>
              ))}
            </dl>
          )}
        </DialogContent>
      </Dialog>
    </main>
  );
}

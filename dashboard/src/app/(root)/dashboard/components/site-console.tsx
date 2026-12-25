"use client";
import { Suspense, useEffect, useState, useRef } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowUpRight,
  RefreshCw,
  Search,
  Download,
  ChevronRight,
  ChevronLeft,
  Database,
  FileText,
  Brain,
  ScanEye,
  BookOpen,
  SlidersHorizontal,
} from "lucide-react";
import {
  Sheet,
  SheetContent,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import { api } from "@/utils/api";
import UserOverview from "./user-overview";
import Native from "./original-memories";
import { Identity, UserArchive } from "./user-archive";
import KnowledgeView from "./knowledge-view";
import styles from "./site-console.module.css";

const titles: Record<string, string> = {
  overview: "用户总览",
  archive: "基本信息",
  timeline: "行为时间线",
  sources: "原始数据",
  facts: "事实记录",
  notes: "用户记忆",
  observations: "行为观察",
  profiles: "用户画像",
  messages: "AI 助手会话",
  jobs: "同步任务",
  pending: "待处理队列",
  changes: "数据变更",
  deletions: "删除与补偿",
  audits: "同步审计",
  memories: "记忆索引",
  requests: "请求日志",
};
const labels: Record<string, string> = {
  fact: "事实记录",
  memory: "用户记忆",
  observation: "行为观察",
  profile: "用户画像",
  identity_expertise: "身份与专业能力",
  interests: "技术兴趣",
  current_focus: "当前工作与任务",
  preferences: "交互与内容偏好",
  active: "有效",
  expired: "已过期",
  superseded: "已替代",
  review: "待复核",
  future: "尚未生效",
  ended: "已结束",
  assistant: "助手",
  user: "用户",
  queued: "待处理",
  running: "处理中",
  failed: "失败",
  succeeded: "已同步",
  retry_wait: "等待重试",
  verified: "对账通过",
  published: "已发布",
  INSERT: "新增",
  UPDATE: "修改",
  DELETE: "删除",
  created_at: "录入时间",
  updated_at: "更新时间",
  event_at: "发生时间",
  state: "状态",
  kind: "类型",
  id: "记录 ID",
  direction: "归纳方向",
  source_version: "来源版本",
  synced_version: "已同步版本",
  sync_state: "同步状态",
  source_id: "来源 ID",
  watermark: "变更序号",
  version: "任务版本",
  error: "错误",
  attempt: "尝试次数",
  next_retry: "下次重试",
  priority: "优先级",
  task_id: "关联任务",
  trace_id: "请求追踪 ID",
  business_user_id: "用户 ID",
  latency_ms: "耗时 (ms)",
  auth_type: "认证方式",
  deadline: "有效期至",
  subject: "内部主体 ID",
  department: "部门",
  role: "岗位",
  verified_role: "已认证角色",
  name: "姓名",
  employee_id: "工号",
  confirmed_at: "确认时间",
  event: "操作",
  backfilled: "历史回填",
  body: "原始记录",
  metadata: "索引元数据",
  changes: "变更历史",
  history: "记忆历史",
  content: "内容",
};
const label = (s: string) => labels[s] || s;
const analysis: Record<string, "source" | "observation" | "profile"> = {
  sources: "source",
  observations: "observation",
  profiles: "profile",
};
const cards = [
  ["sources", "sources", Database],
  ["facts", "fact", FileText],
  ["notes", "memory", Brain],
  ["observations", "observation", ScanEye],
  ["profiles", "profile", BookOpen],
] as const;
const day = (d: Date) =>
  new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Shanghai" }).format(d);
const time = (s?: string) =>
  s
    ? new Intl.DateTimeFormat("sv-SE", {
        timeZone: "Asia/Shanghai",
        dateStyle: "short",
        timeStyle: "medium",
      }).format(new Date(s))
    : "—";
type Filters = {
  uid: string;
  clock: string;
  start: string;
  end: string;
  keyword: string;
  semantic: boolean;
  threshold: string;
  source: string[];
  level: string;
  state: string;
  sync_state: string;
};
const initial: Filters = {
  uid: "100001",
  clock: "created_at",
  start: "",
  end: "",
  semantic: false,
  threshold: "0.3",
  source: [],
  keyword: "",
  level: "",
  state: "",
  sync_state: "",
};
export type Info = {
  uid: string;
  sources: number;
  counts: Record<string, number>;
  current: boolean;
  sync: { state: string; unconfirmed: number; priority: number | null };
  identity: Record<string, string>;
  profiles: { type: string; text: string; refs: number; id: string }[];
  as_of: string;
};
type Account = { uid: string; dataset: string };
type Turn = {
  source_id: string;
  content: string;
  topic?: string;
  project?: string;
  task_id?: string;
  source_article?: string;
  event_at: string;
  created_at?: string;
};
type Row = {
  request_input?: string;
  response_output?: string;
  turns?: Turn[];
  topic?: string;
  questions?: number;
  started_at?: string;
  id: string;
  kind: string;
  state: string;
  content?: string;
  direction?: string;
  body?: Record<string, unknown>;
  created_at?: string;
  event_at?: string;
  updated_at?: string;
  sync_state?: string;
  backfilled?: boolean;
  similarity?: number;
  dataset?: string;
  latency_ms?: number;
  business_user_id?: string;
  trace_id?: string;
  task_id?: string;
  source_id?: string;
  related?: Row[];
  evidence?: Row[];
  version?: string;
  priority?: number;
  attempt?: number;
  error?: string;
};
type Results = {
  question_count?: number;
  results: Row[];
  count: number;
  metrics: number[];
};
type Target = { view: string; id: string };
const size = 20;
const format = (n: number) => n.toLocaleString("zh-CN");
function summary(row: Row) {
  const b = row.body;
  if (b)
    return String(
      b.title_at_event ||
        b.content ||
        b.query ||
        b.title ||
        b.subject ||
        b.challenge ||
        b.skill ||
        b.work ||
        b.request ||
        b.topic ||
        b.brand ||
        b.subfield ||
        b.target ||
        b.role ||
        b.department ||
        b.project ||
        row.id,
    );
  if (row.attempt !== undefined)
    return "尝试 " + row.attempt + " 次 · " + (row.error || row.id);
  return row.content || row.id;
}
function describe(key: string, value: unknown) {
  if (value == null || value === "") return "—";
  if (key === "next_retry")
    return value ? time(new Date(Number(value) * 1000).toISOString()) : "—";
  if (key.endsWith("_at") || key === "deadline") return time(String(value));
  if (typeof value === "boolean") return value ? "是" : "否";
  if (typeof value === "object")
    return <pre>{JSON.stringify(value, null, 2)}</pre>;
  return label(String(value));
}
function params(view: string, f: Filters, offset: number, limit: number) {
  const raw = ["timeline", "sources"].includes(view);
  const indexed = [
    "facts",
    "notes",
    "profiles",
    "observations",
    "memories",
  ].includes(view);
  const p = new URLSearchParams({
    view,
    uid: f.uid,
    clock: f.clock,
    offset: String(offset),
    limit: String(limit),
    keyword: f.keyword,
    state: f.state,
  });
  if (indexed && f.semantic && f.keyword.trim()) {
    p.set("semantic", "true");
    p.set("threshold", f.threshold || "0");
  }
  if (f.start) p.set("start", f.start);
  if (f.end) p.set("end", f.end);
  if (view === "memories") p.set("level", f.level);
  if (raw) p.set("sync_state", f.sync_state);
  if (indexed || raw) f.source.forEach((s) => p.append("source", s));
  return p;
}
const endpoint = "/site/console/";
const message = (e: unknown) => {
  const detail = (e as { response?: { data?: { detail?: unknown } } }).response
    ?.data?.detail;
  return typeof detail === "string"
    ? detail
    : "读取失败，请检查查询条件或刷新页面。";
};
function Workspace({ view }: { view: string }) {
  const search = useSearchParams();
  const appliedUrl = useRef<string | null>(null);
  const [options, setOptions] = useState<{
    accounts: Account[];
    sources: string[];
  }>({ accounts: [], sources: [] });
  const [f, setF] = useState(initial),
    [draft, setDraft] = useState(initial);
  const [ready, setReady] = useState(false),
    [tick, setTick] = useState(0),
    [page, setPage] = useState(0);
  const [info, setInfo] = useState<Info>(),
    [data, setData] = useState<Results>(),
    [error, setError] = useState("");
  const [tab, setTab] = useState("sources"),
    [stack, setStack] = useState<Target[]>([]),
    [detail, setDetail] = useState<Row>(),
    [problem, setProblem] = useState("");
  const [exporting, setExporting] = useState(false);
  const target = stack[stack.length - 1];
  const home = view === "overview",
    current = home ? tab : view;
  const raw = ["sources", "timeline"].includes(current),
    logs = current === "requests",
    op = ["jobs", "audits", "deletions", "changes", "pending"].includes(
      current,
    );
  const sessions = current === "messages";
  const dataView = !op && !logs && !sessions;
  const scope = { uid: f.uid };
  const href = (path: string, extra: Record<string, string> = {}) =>
    "/dashboard/" + path + "?" + new URLSearchParams({ ...scope, ...extra });
  const open = (view: string, id: string) => {
    setDetail(undefined);
    setProblem("");
    setStack((old) => [...old, { view, id }]);
  };
  useEffect(() => {
    if (appliedUrl.current === search.toString()) {
      appliedUrl.current = null;
      return;
    }
    const ctrl = new AbortController();
    api
      .get(endpoint + "options", { signal: ctrl.signal })
      .then(({ data }) => {
        const accounts: Account[] = data.accounts.filter(
          (a: Account) => a.dataset === "extended",
        );
        setOptions({ ...data, accounts });
        const stored = JSON.parse(
          sessionStorage.getItem("site-filters") || "{}",
        );
        const uid =
          search.get("uid") ||
          (search.get("user") === "yi"
            ? "100002"
            : stored.uid || accounts[0]?.uid || initial.uid);
        const next = {
          ...initial,
          uid,
          ...(stored.dataset === "baseline"
            ? {}
            : {
                start: stored.start || "",
                end: stored.end || "",
                source: stored.source || [],
                clock: stored.clock || initial.clock,
              }),
        };
        if (
          (view === "timeline" || view === "messages") &&
          !next.start &&
          !next.end
        )
          next.clock = "event_at";
        if (search.get("task"))
          Object.assign(next, {
            keyword: search.get("task"),
            start: "",
            end: "",
          });
        if (search.get("item")) setStack([{ view, id: search.get("item")! }]);
        setF(next);
        setDraft(next);
        setReady(true);
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(message(e));
      });
    return () => ctrl.abort();
  }, [view, search]);
  useEffect(() => {
    if (!ready) return;
    const ctrl = new AbortController();
    setInfo(undefined);
    if (home)
      api
        .get(endpoint + "overview", {
          params: { uid: f.uid },
          signal: ctrl.signal,
        })
        .then(({ data }) => setInfo(data))
        .catch((e) => {
          if (!ctrl.signal.aborted) setError(message(e));
        });
    return () => ctrl.abort();
  }, [home, f.uid, ready, tick]);
  useEffect(() => {
    if (!ready) return;
    const ctrl = new AbortController();
    setData(undefined);
    setError("");
    api
      .get(endpoint + "records", {
        params: params(current, f, page * size, size),
        signal: ctrl.signal,
      })
      .then(({ data }) => setData(data))
      .catch((e) => {
        if (!ctrl.signal.aborted) setError(message(e));
      });
    return () => ctrl.abort();
  }, [ready, f, current, tick, page]);
  useEffect(() => {
    if (!target || !ready) return;
    const ctrl = new AbortController();
    setDetail(undefined);
    setProblem("");
    api
      .get(endpoint + "records", {
        params: {
          uid: f.uid,
          view: target.view,
          item: target.id,
          limit: 1,
        },
        signal: ctrl.signal,
      })
      .then(({ data }) => {
        if (data.results[0]) setDetail(data.results[0]);
        else setProblem("该记录不可见或已被撤回。");
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) setProblem(message(e));
      });
    return () => ctrl.abort();
  }, [target, f, ready]);
  function apply(next: Filters) {
    if (next.start && next.end && next.start > next.end) {
      setError("开始日期不能晚于结束日期");
      return;
    }
    if (next.uid && !options.accounts.some((a) => a.uid === next.uid)) {
      setError("当前租户没有该用户，未切换查询范围。");
      return;
    }
    if (!next.uid && !logs) {
      setError("请输入用户 ID");
      return;
    }
    setF({ ...next });
    setDraft(next);
    setPage(0);
    setStack([]);
    setTick((t) => t + 1);
    const { uid, start, end, source, clock } = next;
    sessionStorage.setItem(
      "site-filters",
      JSON.stringify({ uid: uid || f.uid, start, end, source, clock }),
    );
    const url = new URL(location.href);
    url.search = "";
    url.searchParams.set("uid", uid);
    appliedUrl.current = url.searchParams.toString();
    window.history.replaceState(null, "", url);
  }
  function quick(n: number) {
    const now = new Date();
    const d = new Date(day(now) + "T00:00:00+08:00");
    if (n === 0) {
      const [year, month, date] = day(now).split("-").map(Number);
      const target = Date.UTC(year, month - 4, 1);
      const last = new Date(Date.UTC(year, month - 3, 0)).getUTCDate();
      d.setTime(target + (Math.min(date, last) - 1) * 86400000);
    } else d.setUTCDate(d.getUTCDate() - n + 1);
    apply({ ...draft, start: day(d), end: day(now) });
  }
  async function download() {
    setExporting(true);
    try {
      const lines = [
        sessions
          ? [
              "用户 ID",
              "会话 ID",
              "最近话题",
              "最近提问",
              "提问次数",
              "首次提问时间",
              "最近提问时间",
            ]
          : [
              "用户ID",
              "记录ID",
              "类型",
              "状态",
              "内容",
              "录入时间",
              "发生时间",
              "更新时间",
              "是否回填",
              "请求追踪 ID",
              "任务版本",
              "耗时 (ms)",
            ],
      ];
      for (let i = 0; i < (data?.count || 0); i += 250) {
        const result = (
          await api.get<Results>(endpoint + "records", {
            params: params(current, f, i, 250),
          })
        ).data;
        for (const r of result.results)
          lines.push(
            sessions
              ? [
                  f.uid,
                  r.id,
                  r.topic || "",
                  r.content || "",
                  String(r.questions),
                  time(r.started_at),
                  time(r.event_at),
                ]
              : [
                  logs ? r.business_user_id || "未知" : f.uid,
                  r.id,
                  label(r.kind),
                  label(r.state),
                  r.body ? JSON.stringify(r.body) : r.content || "",
                  time(r.created_at),
                  time(r.event_at),
                  time(r.updated_at),
                  r.backfilled ? "是" : "否",
                  r.trace_id || "",
                  r.task_id || r.version || "",
                  String(r.latency_ms ?? ""),
                ],
          );
      }
      const csv = lines
        .map((line) =>
          line
            .map(
              (x) =>
                '"' +
                (/^[=+@\-\t\r]/.test(x) ? "'" : "") +
                x.replaceAll('"', '""') +
                '"',
            )
            .join(","),
        )
        .join("\r\n");
      const a = document.createElement("a");
      a.href = URL.createObjectURL(
        new Blob(["\uFEFF" + csv], { type: "text/csv;charset=utf-8" }),
      );
      a.download = titles[current] + "-" + (f.uid || "all") + ".csv";
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (e) {
      setError(message(e));
    } finally {
      setExporting(false);
    }
  }
  if (search.get("native") === "1" && view === "memories")
    return (
      <>
        <Link href="/dashboard/memories">← 返回站点记忆索引</Link>
        <Native />
      </>
    );
  if (search.get("analysis") === "1" && analysis[view])
    return (
      <>
        <Link href={"/dashboard/" + view}>← 返回明细</Link>
        <KnowledgeView level={analysis[view]} />
      </>
    );
  const picker = (
    <>
      <label>
        用户 ID
        <input
          list="account-ids"
          value={draft.uid}
          onChange={(e) => setDraft({ ...draft, uid: e.target.value.trim() })}
          placeholder={logs ? "全部用户" : "输入用户 ID"}
        />
      </label>
      <datalist id="account-ids">
        {Array.from(new Set(options.accounts.map((a) => a.uid))).map((uid) => (
          <option key={uid} value={uid} />
        ))}
      </datalist>
    </>
  );
  const actions = (
    <>
      <button className={styles.primary} type="submit">
        <Search />
        查询
      </button>
      <button
        type="button"
        onClick={() => apply({ ...initial, uid: f.uid || initial.uid })}
      >
        重置条件
      </button>
    </>
  );
  const dateOptions = [
    "created_at",
    ...(!["pending", "requests", "audits", "messages"].includes(current)
      ? ["updated_at"]
      : []),
    ...(dataView || sessions ? ["event_at"] : []),
  ];
  const clock = dateOptions.includes(draft.clock) ? draft.clock : "created_at";
  const states = op
    ? [
        "queued",
        "running",
        "succeeded",
        "verified",
        "published",
        "retry_wait",
        "failed",
        "superseded",
      ]
    : ["active", "expired", "ended", "review", "superseded", "future"];
  return (
    <main className={styles.console}>
      <header className={styles.head}>
        <div>
          <small>
            2012 网站　/　
            {op
              ? "同步与治理"
              : logs || view === "memories"
                ? "系统管理"
                : home || view === "timeline" || view === "messages"
                  ? "用户中心"
                  : "记忆管理"}
          </small>
          <h1>{home ? "用户详情" : titles[view]}</h1>
        </div>
        <div className={styles.row}>
          {home && (
            <Link href="/dashboard/overview">
              <ChevronLeft />
              返回用户总览
            </Link>
          )}
          {view === "memories" && (
            <Link href={href(view, { native: "1" })}>
              其他 Mem0 记忆 <ArrowUpRight />
            </Link>
          )}
          {analysis[view] && (
            <Link
              href={href(view, {
                analysis: "1",
                user: f.uid === "100002" ? "yi" : "zhang",
              })}
            >
              分类与证据分析 <ArrowUpRight />
            </Link>
          )}
          <button onClick={() => setTick((t) => t + 1)}>
            <RefreshCw />
            刷新
          </button>
        </div>
      </header>
      {home && (
        <form
          className={styles.filters}
          onSubmit={(e) => {
            e.preventDefault();
            apply(draft);
          }}
        >
          {picker}
          {actions}
          {info && (
            <Link href={href("jobs")} className={styles.status}>
              {label(info.sync.state)} · 未确认 {info.sync.unconfirmed} 条{" "}
              <ChevronRight />
            </Link>
          )}
        </form>
      )}
      {home && info && (
        <>
          <Identity info={info} open={open} />
          <section className={styles.heading}>
            <h2>数据统计</h2>
            <span>下方筛选条件仅影响明细</span>
          </section>
          <div className={styles.cards}>
            {cards.map(([path, key, Icon]) => (
              <Link key={path} href={href(path)}>
                <div>
                  <Icon />
                  {titles[path]}
                  <ArrowUpRight />
                </div>
                <strong>
                  {key === "sources"
                    ? format(info.sources)
                    : info.current
                      ? format(info.counts[key])
                      : "—"}
                </strong>
                <small>
                  {key === "sources"
                    ? "基本资料单列"
                    : key === "fact"
                      ? "含基本资料"
                      : key === "memory"
                        ? "明确表达的关注"
                        : key === "observation"
                          ? "行为归纳"
                          : "服务所需的画像"}
                </small>
              </Link>
            ))}
          </div>
          <UserArchive key={info.uid} info={info} open={open} />
          <section className={styles.heading}>
            <h2>用户画像</h2>
            <span>根据来源记录归纳，点击查看支撑证据</span>
          </section>
          {!info.current && <p>当前版本尚未发布，暂不展示画像。</p>}
          {info.current && !info.profiles.length && <p>暂无已发布画像。</p>}
          <div className={styles.profiles}>
            {info.profiles.map((p) => (
              <button key={p.id} onClick={() => open("profiles", p.id)}>
                <div>
                  <strong>{label(p.type)}</strong>
                  <span>
                    {p.refs} 条证据 <ChevronRight />
                  </span>
                </div>
                <p>{p.text}</p>
              </button>
            ))}
          </div>
          <nav className={styles.tabs}>
            {[
              "sources",
              "facts",
              "notes",
              "observations",
              "profiles",
              "jobs",
            ].map((t) => (
              <button
                key={t}
                aria-current={current === t}
                onClick={() => {
                  setTab(t);
                  setPage(0);
                  setF({ ...f, state: "", level: "", sync_state: "" });
                  setDraft({
                    ...draft,
                    state: "",
                    level: "",
                    sync_state: "",
                  });
                }}
              >
                {titles[t]}
              </button>
            ))}
          </nav>
        </>
      )}
      {view === "messages" && (
        <p>
          按会话汇总已授权的用户提问。列表统计符合条件的提问，详情展示该会话的全部已授权提问。
        </p>
      )}
      {view === "jobs" && (
        <p>
          历史任务缺少创建时间时显示为「—」。可在同步审计中查看实际执行时间。
        </p>
      )}
      {view === "memories" && (
        <p>
          当前发布的全部 Mem0
          索引，包含事实、记忆、观察和画像。点击记录可追溯来源。
        </p>
      )}
      <form
        className={styles.filters}
        onSubmit={(e) => {
          e.preventDefault();
          apply(draft);
        }}
      >
        {!home && picker}
        <label>
          时间类型
          <select
            value={clock}
            onChange={(e) => setDraft({ ...draft, clock: e.target.value })}
          >
            {dateOptions.map((k) => (
              <option value={k} key={k}>
                {sessions && k === "event_at" ? "提问时间" : label(k)}
              </option>
            ))}
          </select>
        </label>
        <label>
          开始日期
          <input
            type="date"
            value={draft.start}
            onChange={(e) => setDraft({ ...draft, start: e.target.value })}
          />
        </label>
        <label>
          结束日期
          <input
            type="date"
            value={draft.end}
            onChange={(e) => setDraft({ ...draft, end: e.target.value })}
          />
        </label>
        {dataView && (
          <details className={styles.sources}>
            <summary>
              <SlidersHorizontal />
              {draft.source.length
                ? "已选 " + draft.source.length + " 类"
                : "全部来源"}
            </summary>
            <div>
              {options.sources.map((k) => (
                <label key={k}>
                  <input
                    type="checkbox"
                    checked={draft.source.includes(k)}
                    onChange={(e) =>
                      setDraft({
                        ...draft,
                        source: e.target.checked
                          ? [...draft.source, k]
                          : draft.source.filter((x) => x !== k),
                      })
                    }
                  />
                  {k}
                </label>
              ))}
              <button
                type="button"
                onClick={() => setDraft({ ...draft, source: [] })}
              >
                清空
              </button>
              <button
                type="button"
                onClick={(e) =>
                  e.currentTarget.closest("details")?.removeAttribute("open")
                }
              >
                完成
              </button>
            </div>
          </details>
        )}
        {current === "memories" && (
          <label>
            记忆类型
            <select
              value={draft.level}
              onChange={(e) => setDraft({ ...draft, level: e.target.value })}
            >
              <option value="">全部类型</option>
              {["fact", "memory", "observation", "profile"].map((k) => (
                <option value={k} key={k}>
                  {label(k)}
                </option>
              ))}
            </select>
          </label>
        )}
        {sessions ? null : logs ? (
          <label>
            响应状态
            <input
              placeholder="如 200"
              value={draft.state}
              onChange={(e) => setDraft({ ...draft, state: e.target.value })}
            />
          </label>
        ) : (
          <label>
            数据状态
            <select
              value={draft.state}
              onChange={(e) => setDraft({ ...draft, state: e.target.value })}
            >
              <option value="">全部状态</option>
              {states.map((k) => (
                <option key={k} value={k}>
                  {label(k)}
                </option>
              ))}
            </select>
          </label>
        )}
        {raw && (
          <label>
            同步状态
            <select
              value={draft.sync_state}
              onChange={(e) =>
                setDraft({ ...draft, sync_state: e.target.value })
              }
            >
              <option value="">全部</option>
              <option value="succeeded">已同步</option>
              <option value="queued">待处理</option>
            </select>
          </label>
        )}
        <label>
          {draft.semantic && dataView && !raw ? "语义查询" : "关键字"}
          <input
            type="search"
            placeholder={
              sessions
                ? "会话 ID / 提问 / 项目"
                : logs
                  ? "路径 / Trace ID / 任务"
                  : "内容或记录 ID"
            }
            value={draft.keyword}
            onChange={(e) => setDraft({ ...draft, keyword: e.target.value })}
          />
        </label>
        {dataView && !raw && (
          <>
            <label>
              匹配方式
              <select
                value={draft.semantic ? "semantic" : "text"}
                onChange={(e) =>
                  setDraft({
                    ...draft,
                    semantic: e.target.value === "semantic",
                  })
                }
              >
                <option value="text">文本匹配</option>
                <option value="semantic">语义检索</option>
              </select>
            </label>
            {draft.semantic && (
              <label>
                最低相似度
                <input
                  type="number"
                  min="0"
                  max="1"
                  step="0.01"
                  value={draft.threshold}
                  onChange={(e) =>
                    setDraft({ ...draft, threshold: e.target.value })
                  }
                />
              </label>
            )}
          </>
        )}
        {actions}
        <div className={styles.quick}>
          {[1, 7, 30, 0].map((n) => (
            <button type="button" key={n} onClick={() => quick(n)}>
              {n === 1 ? "今天" : n ? "最近 " + n + " 天" : "最近 3 个月"}
            </button>
          ))}
          {logs && (
            <button type="button" onClick={() => apply({ ...draft, uid: "" })}>
              全部用户及未知请求
            </button>
          )}
          <span>北京时间 · 含起止日</span>
        </div>
      </form>
      {error && <p role="alert">{error}</p>}
      {data && logs && (
        <div className={styles.metrics}>
          <span>
            筛选范围内请求 <b>{format(data.count)}</b>
          </span>
          <span>
            成功率{" "}
            <b>
              {data.count
                ? ((100 * data.metrics[0]) / data.count).toFixed(1) + "%"
                : "—"}
            </b>
          </span>
          <span>
            平均耗时{" "}
            <b>
              {data.count ? Number(data.metrics[1]).toFixed(1) + " ms" : "—"}
            </b>
          </span>
        </div>
      )}
      {data && (
        <>
          <div className={styles.heading}>
            <h2>
              {sessions ? (
                <>
                  会话列表{" "}
                  <span>
                    共 {format(data.count)} 个会话 ·{" "}
                    {format(data.question_count ?? 0)} 条提问
                  </span>
                </>
              ) : (
                <>
                  {titles[current]} <span>共 {format(data.count)} 条</span>
                </>
              )}
            </h2>
            <button onClick={download} disabled={!data.count || exporting}>
              <Download />
              {exporting ? "导出中…" : "导出 CSV"}
            </button>
          </div>
          <div className={styles.table}>
            {sessions ? (
              <table>
                <thead>
                  <tr>
                    <th>会话 ID</th>
                    <th>最近话题与提问</th>
                    <th>提问次数</th>
                    <th>最近提问时间</th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((r) => (
                    <tr key={r.id} onClick={() => open("messages", r.id)}>
                      <td>{r.id}</td>
                      <td className={styles.preview}>
                        {r.topic && <strong>{r.topic}</strong>}
                        <p>{r.content}</p>
                      </td>
                      <td>{r.questions}</td>
                      <td>{time(r.event_at)}</td>
                      <td>
                        <button>
                          详情 <ChevronRight />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            ) : (
              <table>
                <thead>
                  <tr>
                    <th>用户 ID</th>
                    <th>类型</th>
                    <th>{logs ? "请求路径" : "内容摘要"}</th>
                    <th>状态</th>
                    {raw && <th>同步</th>}
                    {logs && <th>耗时</th>}
                    <th>
                      {current === "timeline"
                        ? "发生时间"
                        : label(
                            dateOptions.includes(f.clock)
                              ? f.clock
                              : "created_at",
                          )}
                    </th>
                    <th>操作</th>
                  </tr>
                </thead>
                <tbody>
                  {data.results.map((r) => (
                    <tr key={r.id} onClick={() => open(current, r.id)}>
                      <td>{logs ? r.business_user_id || "未知" : f.uid}</td>
                      <td>
                        {label(
                          r.direction && current !== "memories"
                            ? r.direction
                            : r.kind,
                        )}
                      </td>
                      <td>
                        <p>{summary(r)}</p>
                        {r.similarity !== undefined && (
                          <small>余弦相似度 {r.similarity.toFixed(3)}</small>
                        )}
                      </td>
                      <td>
                        <span className={styles.badge} data-state={r.state}>
                          {label(r.state)}
                        </span>
                      </td>
                      {raw && <td>{label(r.sync_state || "")}</td>}
                      {logs && <td>{r.latency_ms} ms</td>}
                      <td>
                        {time(
                          current === "timeline" ||
                            (f.clock === "event_at" && dataView)
                            ? r.event_at
                            : f.clock === "updated_at" &&
                                dateOptions.includes("updated_at")
                              ? r.updated_at
                              : r.created_at,
                        )}
                        {r.backfilled &&
                          f.clock === "created_at" &&
                          current !== "timeline" && <small> 回填</small>}
                      </td>
                      <td>
                        <button>
                          详情 <ChevronRight />
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
            {!data.count && (
              <div className={styles.empty}>当前条件下没有记录</div>
            )}
          </div>
          <footer className={styles.row}>
            <button disabled={!page} onClick={() => setPage(page - 1)}>
              <ChevronLeft />
              上一页
            </button>
            <span>
              {page + 1} / {Math.max(1, Math.ceil(data.count / size))}
            </span>
            <button
              disabled={(page + 1) * size >= data.count}
              onClick={() => setPage(page + 1)}
            >
              下一页
              <ChevronRight />
            </button>
          </footer>
        </>
      )}
      {!data && !error && <p role="status">正在读取数据…</p>}
      <Sheet
        open={!!target}
        onOpenChange={(o) => {
          if (!o) setStack([]);
        }}
      >
        <SheetContent className="w-full sm:max-w-2xl overflow-y-auto">
          <SheetTitle>{target ? titles[target.view] : "记录"}详情</SheetTitle>
          <SheetDescription>
            {detail?.business_user_id || f.uid || "未知用户"} · 北京时间
          </SheetDescription>
          <section className={styles.drawer}>
            {stack.length > 1 && (
              <button
                onClick={() => {
                  setDetail(undefined);
                  setStack(stack.slice(0, -1));
                }}
              >
                ← 返回上一条
              </button>
            )}
            {problem && <p role="alert">{problem}</p>}
            {detail?.turns ? (
              <>
                <h2>会话 {detail.id}</h2>
                <p>
                  共 {detail.turns.length}{" "}
                  条提问，按提问时间从早到晚排列。站点未保存 AI 回复。
                </p>
                <ol className={styles.turns}>
                  {detail.turns.map((turn, index) => (
                    <li key={turn.source_id}>
                      <header>
                        <strong>提问 {index + 1}</strong>
                        <time>{time(turn.event_at)}</time>
                      </header>
                      <p>{turn.content}</p>
                      <div>
                        {[
                          turn.topic,
                          turn.project,
                          turn.task_id && "任务 " + turn.task_id,
                          turn.source_article && "文章 " + turn.source_article,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </div>
                      <button onClick={() => open("sources", turn.source_id)}>
                        查看原文与关联记忆 <ChevronRight />
                      </button>
                    </li>
                  ))}
                </ol>
              </>
            ) : detail ? (
              <>
                <h2>{label(detail.direction || detail.kind)}</h2>
                <p>{detail.content}</p>
                {target?.view === "requests" && (
                  <>
                    <h3>请求输入</h3>
                    <pre>{detail.request_input ?? "未采集"}</pre>
                    <h3>响应输出</h3>
                    <pre>{detail.response_output ?? "未采集"}</pre>
                  </>
                )}
                {detail.body && (
                  <pre>{JSON.stringify(detail.body, null, 2)}</pre>
                )}
                {detail.evidence && (
                  <>
                    <h3>支撑证据 · {detail.evidence.length}</h3>
                    {detail.evidence.map((e) => (
                      <button
                        key={e.id}
                        onClick={() =>
                          open(
                            e.id === "profile:P01:v1" ? "archive" : "sources",
                            e.id,
                          )
                        }
                      >
                        {e.kind} · {summary(e)} <ChevronRight />
                      </button>
                    ))}
                  </>
                )}
                {!!detail.related?.length && (
                  <>
                    <h3>共享来源的记忆 · {detail.related.length}</h3>
                    {detail.related.map((e) => (
                      <button key={e.id} onClick={() => open("memories", e.id)}>
                        {label(e.kind)} · {summary(e)} <ChevronRight />
                      </button>
                    ))}
                  </>
                )}
                {target?.view === "changes" &&
                  detail.source_id &&
                  detail.kind !== "DELETE" && (
                    <button
                      onClick={() =>
                        open(
                          detail.source_id === "profile:P01:v1"
                            ? "archive"
                            : "sources",
                          detail.source_id!,
                        )
                      }
                    >
                      查看当前来源
                    </button>
                  )}
                {(target?.view === "jobs" || target?.view === "audits") && (
                  <Link
                    href={href("requests", {
                      task: detail.version || detail.id,
                    })}
                  >
                    查看关联请求 →
                  </Link>
                )}
                {detail.task_id && detail.dataset === "extended" && (
                  <Link
                    href={href("jobs", {
                      uid: detail.business_user_id || f.uid,
                      item: detail.task_id,
                    })}
                  >
                    查看同步任务 →
                  </Link>
                )}
                <dl>
                  {Object.entries(detail)
                    .filter(
                      ([k]) =>
                        ![
                          "content",
                          "request_input",
                          "response_output",
                          "body",
                          "related",
                          "evidence",
                          "subject",
                          "dataset",
                        ].includes(k),
                    )
                    .map(([k, v]) => (
                      <div key={k}>
                        <dt>{label(k)}</dt>
                        <dd>{describe(k, v)}</dd>
                      </div>
                    ))}
                </dl>
              </>
            ) : (
              !problem && "读取中…"
            )}
          </section>
        </SheetContent>
      </Sheet>
    </main>
  );
}
function ConsoleRoute({ view }: { view: string }) {
  const search = useSearchParams();
  if (
    view === "overview" &&
    !search.get("uid") &&
    !search.get("user") &&
    !search.get("item")
  )
    return <UserOverview />;
  return <Workspace view={view} />;
}
export default function Console({ view }: { view: string }) {
  return (
    <Suspense fallback={<p>加载中…</p>}>
      <ConsoleRoute view={view} />
    </Suspense>
  );
}

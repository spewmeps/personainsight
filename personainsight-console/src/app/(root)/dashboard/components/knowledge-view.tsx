"use client";

import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import {
  ArrowRight,
  BriefcaseBusiness,
  ChevronDown,
  ChevronRight,
  Compass,
  Fingerprint,
  RefreshCw,
  Clock3,
  MessageSquareText,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import { api } from "@/utils/api";
import { useAuth } from "@/hooks/use-auth";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { tabs } from "./knowledge-tabs";
import { profileText } from "./user-label";
import AccountSearch, { findAccounts, type Account } from "./account-search";
import {
  Sheet,
  SheetContent,
  SheetTitle,
  SheetHeader,
  SheetDescription,
} from "@/components/ui/sheet";
import styles from "./knowledge.module.css";

type Level = "source" | "memory" | "observation" | "profile";
type Source = {
  id: number;
  name: string;
  groups: string[];
  memory?: string;
  directions?: string[];
  ttl: string;
  count: number;
  active: number;
};
type Group = { name: string; key: string; directions: string[]; rule: string };
type Model = { inputs?: string[]; name: string; key: string; rule: string };
type RecordItem = {
  id: string;
  body: Record<string, unknown>;
  state?: string;
  deadline?: string;
};
const syncStates: Record<string, string> = {
  queued: "等待同步",
  running: "同步中",
  retry_wait: "等待重试",
  failed: "同步失败",
  succeeded: "已同步",
  superseded: "版本已过期",
};
type Catalog = {
  focus_samples?: Record<string, string[]>;
  sync?: {
    state: string;
    priority: number | null;
    unconfirmed: number;
    completed_at?: string | null;
    partial?: boolean;
    attempt: number;
    next_retry: number;
    error: string | null;
  };
  subject: string;
  version: string;
  as_of: string;
  updated_at?: Partial<Record<Level, string | null>>;
  published_counts?: Record<Exclude<Level, "source">, number> | null;
  count: number;
  active: number;
  groups: Group[];
  models: Model[];
  sources: Source[];
  records: RecordItem[];
  total: number;
};
type Claim = {
  text: string;
  field: string;
  refs: string[];
  metadata: {
    evidence_ref: string;
    version: number;
    updated_time: string;
    cross_article?: boolean;
    article_count?: number;
    observation_group?: string;
    memory_sources?: string;
    extraction?: string;
  };
};
type Publication = {
  subject: string;
  version: string;
  memories: Record<string, Claim>;
  documents: Record<string, Record<string, unknown>>;
};
const updateFormat = new Intl.DateTimeFormat("zh-CN", {
  timeZone: "Asia/Shanghai",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hourCycle: "h23",
});

function LastUpdate({
  label,
  value,
}: {
  label: string;
  value?: string | null;
}) {
  const date = value ? new Date(value) : null;
  return (
    <small>
      {label}{" "}
      {date && Number.isFinite(date.getTime()) ? (
        <time dateTime={value ?? undefined} className="whitespace-nowrap">
          {updateFormat.format(date).replaceAll("/", "-")}
        </time>
      ) : (
        "暂无记录"
      )}
    </small>
  );
}

const memoryLabels: Record<string, string> = {
  interests: "明确关注",
  preferences: "长期偏好",
};
const icons = [Fingerprint, Compass, BriefcaseBusiness, SlidersHorizontal];
const states: Record<string, string> = {
  active: "有效",
  ended: "已结束",
  expired: "已过期",
  review: "待复核",
  future: "尚未生效",
  superseded: "已被替代",
  blocked: "已纠正",
};
const number = (n: number) => n.toLocaleString("zh-CN");
function recordsTitle(r: RecordItem) {
  const b = r.body;
  return String(
    (b.activity_type === "报名" && b.activity) ||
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
      r.id,
  );
}
function Records({ items }: { items: RecordItem[] }) {
  return (
    <div className={styles.records}>
      {items.map((r) => (
        <details key={r.id}>
          <summary>
            <span className={styles.meta}>
              {String(r.body.occurred_at || "")
                .replace("T", " ")
                .slice(0, 16)}
              　{String(r.body.activity_type || r.body.action || "")}　
              {r.state && states[r.state]}
            </span>
            <div>{recordsTitle(r)}</div>
            <code>{r.id}</code>
          </summary>
          {r.deadline && <p>有效期至 {r.deadline.slice(0, 10)} 零时</p>}
          <pre>{JSON.stringify(r.body, null, 2)}</pre>
        </details>
      ))}
    </div>
  );
}

export default function KnowledgeView({
  level: initialLevel,
  overview = false,
}: {
  level: Level;
  overview?: boolean;
}) {
  const params = useSearchParams();
  const dimension =
    tabs.find(
      (t) => t.level === (overview ? params.get("level") : initialLevel),
    ) ?? tabs[0];
  const level = dimension.level;
  const pathname = usePathname();
  const router = useRouter();
  const { user } = useAuth();
  const storageKey =
    overview && user?.id ? `insights:last-uid:${user.id}` : null;
  const [selected, setSelected] = useState<Account>();
  const [lookup, setLookup] = useState<{
    key: string;
    account?: Account;
    failed?: boolean;
  }>();
  const key = (params.get("uid") ?? params.get("user") ?? "").trim();
  const [retry, setRetry] = useState(0);
  const chosen = selected?.uid === key ? selected : undefined;
  const current = lookup?.key === key ? lookup : undefined;
  const account = chosen ?? current?.account;
  const analysisUrl = useCallback(
    (uid: string) => {
      const next = new URLSearchParams(params.toString());
      next.delete("user");
      next.set("uid", uid);
      return pathname + "?" + next;
    },
    [params, pathname],
  );
  useEffect(() => {
    if (!storageKey) return;
    try {
      if (account) {
        localStorage.setItem(storageKey, account.uid);
      } else if (!key) {
        const uid = localStorage.getItem(storageKey);
        if (!uid) return;
        router.replace(analysisUrl(uid), { scroll: false });
      } else if (
        current &&
        !current.failed &&
        localStorage.getItem(storageKey) === key
      ) {
        localStorage.removeItem(storageKey);
      }
    } catch {
      // 用户禁用本地存储时仍可通过链接或搜索选择用户。
    }
  }, [storageKey, account, key, current, analysisUrl, router]);
  useEffect(() => {
    if (!key || chosen) return;
    const controller = new AbortController();
    findAccounts({ uid: key }, controller.signal)
      .then(([account]) => {
        if (!controller.signal.aborted) setLookup({ key, account });
      })
      .catch(() => {
        if (!controller.signal.aborted) setLookup({ key, failed: true });
      });
    return () => controller.abort();
  }, [key, chosen, retry]);
  const canonical =
    account && params.has("user") ? analysisUrl(account.uid) : null;
  useEffect(() => {
    if (canonical) router.replace(canonical, { scroll: false });
  }, [canonical, router]);
  useEffect(() => {
    if (!account) return;
    try {
      const previous = JSON.parse(
        sessionStorage.getItem("site-filters") || "{}",
      );
      if (previous.uid !== account.uid)
        sessionStorage.setItem(
          "site-filters",
          JSON.stringify({ ...previous, uid: account.uid }),
        );
    } catch {
      /* The URL still identifies the current user. */
    }
  }, [account, overview]);
  function select(person: Account) {
    setSelected(person);
    router.push(analysisUrl(person.uid), { scroll: false });
  }
  const loading = !!key && !current && !account;
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-4 text-sm">
        {!overview && account && (
          <Link
            href={
              "/dashboard/insights?" + new URLSearchParams({ uid: account.uid })
            }
          >
            ← 个人全景
          </Link>
        )}
        <Link href="/dashboard/overview">← 用户总览</Link>
        {account ? (
          <Link
            href={
              "/dashboard/" +
              dimension.path +
              "?" +
              new URLSearchParams({ uid: account.uid })
            }
          >
            {!overview && level === "memory"
              ? "查看记忆明细"
              : "查看当前维度明细"}
          </Link>
        ) : (
          <span className={styles.meta} aria-disabled="true">
            查看当前维度明细
          </span>
        )}
      </div>
      <section
        className={styles.workspace}
        data-level={level}
        data-overview={overview || undefined}
      >
        <header className={styles.row + " " + styles.personHeader}>
          <div>
            <div className={styles.eyebrow}>
              {overview ? "个人全景" : dimension.label}
            </div>
            <AccountSearch
              account={account}
              loading={loading}
              onSelect={select}
            />
          </div>
        </header>
        {account ? (
          <Panel
            key={[account.subject, level, params.get("group")].join(":")}
            overview={overview}
            account={account}
            level={level}
            initial={params.get("group") || ""}
          />
        ) : (
          <>
            <DimensionCards
              level={level}
              link={insightsUrl}
              loading={loading}
            />
            {current ? (
              <div role="alert" className={styles.lookupNotice}>
                {current.failed ? (
                  <>
                    暂时无法读取该用户。
                    <button
                      onClick={() => {
                        setLookup(undefined);
                        setRetry((n) => n + 1);
                      }}
                    >
                      重新加载
                    </button>
                  </>
                ) : (
                  "未找到该用户，请重新选择。"
                )}
              </div>
            ) : null}
          </>
        )}
      </section>
    </>
  );
}

function insightsUrl(path: string, uid?: string, group?: string) {
  const params = new URLSearchParams();
  if (uid) params.set("uid", uid);
  params.set("level", tabs.find((t) => t.path === path)?.level ?? "source");
  if (group) params.set("group", group);
  return "/dashboard/insights?" + params;
}

function DimensionCards({
  level,
  cat,
  link,
  refresh,
  loading,
}: {
  level: Level;
  cat?: Catalog;
  link: (path: string) => string;
  refresh?: () => void;
  loading?: boolean;
}) {
  const counts = cat
    ? {
        source: cat.sources.length,
        memory: Object.keys(memoryLabels).length,
        observation: cat.groups.flatMap((g) => g.directions).length,
        profile: cat.models.length,
      }
    : null;
  return (
    <>
      <div className={styles.row}>
        <small>
          {cat
            ? "北京时间 · 每 15 秒检查同步状态，内容未变化时保留原更新时间"
            : "北京时间 · 选择用户后显示同步状态和更新时间"}
        </small>
        <Button
          variant="outline"
          size="sm"
          disabled={!refresh}
          onClick={refresh}
        >
          刷新
        </Button>
      </div>
      <nav className={styles.steps}>
        {tabs.map((t) => (
          <Link
            key={t.path}
            aria-current={level === t.level ? "page" : undefined}
            href={link(t.path)}
          >
            <t.icon size={18} />
            <div>
              <strong>{t.label}</strong>
              <small>
                {counts && cat ? (
                  <>
                    {counts[t.level]} {t.unit}
                    {t.level === "source"
                      ? ` · ${number(cat.count)} 条记录`
                      : cat.published_counts &&
                        ` · 已发布 ${number(cat.published_counts[t.level])} 条`}
                  </>
                ) : loading ? (
                  "读取中…"
                ) : (
                  "暂无数据"
                )}
              </small>
              <small>{t.desc}</small>
              <LastUpdate
                label={cat?.sync?.partial ? "部分同步" : "最近同步"}
                value={cat?.sync?.completed_at}
              />
              <LastUpdate label="内容更新" value={cat?.updated_at?.[t.level]} />
            </div>
            <ArrowRight size={16} />
          </Link>
        ))}
      </nav>
      <p className={styles.explanation}>
        网站记录经校验后可作为事实检索。用户记忆来自明确表达，行为观察来自分析推断。两者都可与基本资料一起用于生成画像。
      </p>
    </>
  );
}

function Panel({
  overview,
  account,
  level,
  initial,
}: {
  overview: boolean;
  account: Account;
  level: Level;
  initial: string;
}) {
  const { user, uid, subject } = account;
  const dataset = "extended";
  const [cat, setCat] = useState<Catalog>();
  const [refresh, setRefresh] = useState(0);
  const [pub, setPub] = useState<Publication>();
  const [group, setGroup] = useState(initial);
  const [table, setTable] = useState(false);
  const [source, setSource] = useState<Source>();
  const [mid, setMid] = useState("");
  const [offset, setOffset] = useState(0);
  const [page, setPage] = useState<Catalog>();
  const [error, setError] = useState("");
  const [recordError, setRecordError] = useState("");
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<string[]>();
  const [busy, setBusy] = useState(false);
  const [searchError, setSearchError] = useState("");
  useEffect(() => {
    const controller = new AbortController();
    const opts = { params: { user, dataset }, signal: controller.signal };
    let loading = false;
    let last = "";
    const signature = (data: Pick<Catalog, "version" | "sync">) =>
      JSON.stringify([data.version, data.sync]);
    async function load() {
      if (loading || document.hidden) return;
      loading = true;
      try {
        if (last) {
          const { data } = await api.get<
            Pick<Catalog, "subject" | "version" | "sync">
          >("/site/sources", {
            ...opts,
            params: { ...opts.params, status_only: true },
          });
          if (data.subject !== subject) throw Error();
          if (signature(data) === last) {
            setError("");
            return;
          }
        }
        const { data } = await api.get<Catalog>("/site/sources", {
          ...opts,
          params: {
            user,
            dataset,
            preview_focus: level === "memory",
          },
        });
        if (controller.signal.aborted) return;
        if (data.subject !== subject) throw Error();
        setCat(data);
        setMatches(undefined);
        setMid("");
        setPub(undefined);
        if (
          level !== "source" &&
          data.sync?.state !== "running" &&
          !(level === "memory" && data.published_counts === null)
        ) {
          const response = await api.get<Publication>("/site/profile", {
            ...opts,
            params: { user, dataset, knowledge_level: level },
          });
          if (
            response.data.version !== data.version ||
            response.data.subject !== subject
          )
            throw Error();
          if (controller.signal.aborted) return;
          setPub(response.data);
        }
        last = signature(data);
        setError("");
      } catch (e) {
        if (!controller.signal.aborted) {
          last = "";
          setError(
            (e as { response?: { data?: { detail?: string } } }).response?.data
              ?.detail || "读取失败或版本已变更，请刷新页面。",
          );
        }
      } finally {
        loading = false;
      }
    }
    void load();
    const timer = setInterval(load, 15000);
    document.addEventListener("visibilitychange", load);
    window.addEventListener("focus", load);
    return () => {
      controller.abort();
      clearInterval(timer);
      document.removeEventListener("visibilitychange", load);
      window.removeEventListener("focus", load);
    };
  }, [dataset, user, level, subject, refresh]);
  useEffect(() => {
    if (!source || !cat) return;
    const controller = new AbortController();
    setRecordError("");
    setPage(undefined);
    api
      .get<Catalog>("/site/sources", {
        params: { user, dataset, source: source.name, offset },
        signal: controller.signal,
      })
      .then(({ data }) => {
        if (data.subject !== cat.subject || data.version !== cat.version)
          throw Error();
        setPage(data);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          setRecordError("来源已变化或暂时不可用，请刷新。");
      });
    return () => controller.abort();
  }, [source, offset, user, dataset, cat]);
  if (!cat)
    return (
      <>
        {overview && (
          <DimensionCards
            level={level}
            loading={!error}
            link={(path) => insightsUrl(path, uid)}
          />
        )}
        <p role="status">
          {error || "正在读取来源…"}
          {error && (
            <Button variant="outline" onClick={() => setRefresh((n) => n + 1)}>
              重试
            </Button>
          )}
        </p>
      </>
    );
  const pendingMemory =
    level === "memory" &&
    (cat.published_counts === null || cat.sync?.state === "running");
  const selectedGroup = cat.groups.find((g) => g.key === group);
  const groupNames = Object.fromEntries(cat.groups.map((g) => [g.key, g.name]));
  const filter = selectedGroup?.key || "";
  const groups = cat.groups.filter((g) => !filter || g.key === filter);
  const sources = cat.sources.filter(
    (s) => !filter || s.groups.includes(filter),
  );
  const link = (path: string, key = "") =>
    overview
      ? insightsUrl(path, uid, key)
      : "/dashboard/" +
        path +
        "?" +
        new URLSearchParams({
          uid,
          analysis: "1",
          ...(path === "notes" ? { section: "memory" } : {}),
          ...(key ? { group: key } : {}),
        });
  const items = pub?.memories || {};
  const ids = (matches ?? Object.keys(items))
    .filter((id) => items[id])
    .filter(
      (id) =>
        !filter ||
        level !== "observation" ||
        items[id]?.metadata.observation_group === filter,
    );
  const current = items[mid];
  const directionCount = new Set(ids.map((id) => items[id].field)).size;
  const selector = (
    <label className={styles.meta}>
      归纳范围　
      <select
        value={filter}
        onChange={(e) => setGroup(e.target.value)}
        aria-label="归纳范围"
      >
        <option value="">全部范围</option>
        {cat.groups.map((g) => (
          <option value={g.key} key={g.key}>
            {g.name}
          </option>
        ))}
      </select>
    </label>
  );
  async function search() {
    if (!pub) return;
    setSearchError("");
    if (!query.trim()) {
      setMatches(undefined);
      return;
    }
    setBusy(true);
    try {
      const { data } = await api.post<{ results: { id: string }[] }>(
        "/search",
        {
          query: query.trim(),
          filters: {
            user_id: pub.subject,
            knowledge_level: level,
            status: "active",
          },
          top_k: 50,
          threshold: 0,
        },
      );
      setMatches(data.results.map((x) => x.id).filter((id) => items[id]));
    } catch {
      setSearchError("检索失败，请检查 PersonaInsight API。");
    } finally {
      setBusy(false);
    }
  }
  function evidenceRow(id: string) {
    const c = items[id];
    return (
      <button
        key={id}
        className={styles.observation}
        onClick={() => setMid(id)}
      >
        <span>
          {profileText(c.text, uid)}
          {c.metadata.memory_sources && (
            <small className="block">
              {c.metadata.memory_sources} · {c.metadata.extraction}
            </small>
          )}
        </span>
        <span className={styles.meta}>
          {c.metadata.cross_article && <i>跨文章归纳</i>} {c.refs.length} 条
          {level === "memory" ? "证据" : "来源"} <ChevronRight size={14} />
        </span>
      </button>
    );
  }
  return (
    <>
      {!overview && level === "memory" ? (
        <>
          <div className={styles.memoryNav}>
            <nav aria-label="分析维度">
              {tabs.map((t) => (
                <Link
                  key={t.path}
                  href={link(t.path)}
                  aria-current={level === t.level ? "page" : undefined}
                >
                  <t.icon size={16} />
                  {t.label}
                </Link>
              ))}
            </nav>
            <Button
              size="sm"
              variant="outline"
              onClick={() => setRefresh((n) => n + 1)}
            >
              <RefreshCw size={14} />
              刷新
            </Button>
          </div>
          {pub && (
            <div className={styles.memoryStatus}>
              <span>截至 {cat.as_of.slice(0, 10)} · 已发布</span>
              <LastUpdate
                label="内容更新（北京时间）"
                value={cat.updated_at?.memory}
              />
            </div>
          )}
        </>
      ) : (
        <>
          <DimensionCards
            level={level}
            cat={cat}
            link={link}
            refresh={() => setRefresh((n) => n + 1)}
          />
          <div className={styles.context}>
            截至 {cat.as_of.slice(0, 10)}　·　{number(cat.count)}{" "}
            条网站记录　·　
            {number(cat.active)} 条有效　·　基本资料单列
          </div>
          {cat.sync && (
            <div className={styles.context} role="status">
              {cat.sync.state === "succeeded" && cat.sync.partial
                ? "部分同步，存在未处理的来源"
                : (syncStates[cat.sync.state] ?? cat.sync.state)}
              {cat.sync.priority != null &&
                cat.sync.priority >= 0 &&
                cat.sync.priority < 3 &&
                ` · ${["优先处理", "常规同步", "维护对账"][cat.sync.priority]}`}
              {" · 未确认变更 "}
              {number(cat.sync.unconfirmed)} 条
              {cat.sync.state === "retry_wait" &&
                ` · 第 ${cat.sync.attempt} 次失败，最早于 ${new Date(cat.sync.next_retry * 1000).toLocaleString()} 重试`}
              {cat.sync.error && ` · ${cat.sync.error}`}
            </div>
          )}
        </>
      )}
      {pendingMemory && !pub && (
        <>
          <div className={styles.pending} role="status">
            <Clock3 size={18} />
            <div>
              <strong>
                {cat.sync?.state === "running"
                  ? "正在同步用户记忆"
                  : "当前版本的记忆尚未发布"}
              </strong>
              <p>
                下方展示网站原始记录。发布后，这里会显示明确关注、长期偏好及对应证据。
              </p>
            </div>
            <Link href={"/dashboard/jobs?" + new URLSearchParams({ uid })}>
              查看同步任务 <ArrowRight size={14} />
            </Link>
          </div>
          <div className={styles.row}>
            <h2>
              记忆来源<small>截至 {cat.as_of.slice(0, 10)}</small>
            </h2>
            <Link className={styles.sourceLink} href={link("sources")}>
              查看全部来源 <ChevronRight size={14} />
            </Link>
          </div>
          <div className={styles.sourceList}>
            {cat.sources
              .filter((s) => s.memory)
              .map((s) => {
                const samples = cat.focus_samples?.[s.name] ?? [];
                return (
                  <button
                    key={s.id}
                    disabled={!s.count}
                    onClick={() => {
                      setSource(s);
                      setOffset(0);
                    }}
                  >
                    <strong>{s.name}</strong>
                    <span>
                      {samples.length
                        ? samples.map((v) => <span key={v}>{v}</span>)
                        : !s.active
                          ? "暂无有效记录"
                          : s.id === 18
                            ? "仅从获授权的本人消息中提取明确关注和长期偏好"
                            : "查看有效记录"}
                    </span>
                    <small>
                      {number(s.active)} 条有效 / 共 {number(s.count)} 条{" "}
                      <ChevronRight size={15} />
                    </small>
                  </button>
                );
              })}
          </div>
        </>
      )}
      {error && <p role="alert">{error}</p>}
      {level === "source" ? (
        <>
          <div className={styles.row}>
            <h2>
              来源清单与有效期 <small>{sources.length} 类</small>
            </h2>
            {selector}
          </div>
          <div className={styles.scroll}>
            <table>
              <thead>
                <tr>
                  <th>数据来源</th>
                  <th>可支持的归纳范围</th>
                  <th>有效期规则</th>
                  <th>有效 / 全部</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {sources.map((s) => (
                  <tr key={s.id}>
                    <td>
                      <button
                        disabled={!s.count}
                        onClick={() => {
                          setOffset(0);
                          setSource(s);
                        }}
                      >
                        <code>{String(s.id).padStart(2, "0")}</code>　{s.name}
                      </button>
                    </td>
                    <td>
                      {s.groups.map((k) => (
                        <Link
                          className={styles.chip}
                          key={k}
                          href={link("observations", k)}
                        >
                          {groupNames[k]}
                        </Link>
                      ))}
                      {s.memory && (
                        <small className="block">记忆 · {s.memory}</small>
                      )}
                      {s.directions?.length ? (
                        <small className="block whitespace-normal">
                          观察 · {s.directions.join("、")}
                        </small>
                      ) : null}
                    </td>
                    <td>{s.ttl}</td>
                    <td>
                      {s.active} / {s.count}
                    </td>
                    <td>
                      <button
                        aria-label={"查看" + s.name}
                        disabled={!s.count}
                        onClick={() => {
                          setOffset(0);
                          setSource(s);
                        }}
                      >
                        <ChevronRight size={16} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className={styles.meta}>
            按状态的来源只在关系存续时生效。AI
            助手提问仅包含获授权的站内用户消息。明确标记的长期偏好按单独规则处理。
          </p>
        </>
      ) : pub ? (
        <>
          <div className={styles.row}>
            <h2>
              {level === "profile"
                ? "心智模型"
                : level === "memory"
                  ? "记忆内容"
                  : "认知与观察"}{" "}
              <small>
                {matches ? "检索命中 " : ""}
                {level === "profile"
                  ? ids.length + " 份"
                  : level === "memory"
                    ? ids.length + " 条"
                    : ids.length + " 条 · 覆盖 " + directionCount + " 个方向"}
              </small>
            </h2>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                void search();
              }}
            >
              <Input
                placeholder={
                  level === "memory"
                    ? "搜索关注主题或偏好"
                    : "按语义检索当前层级"
                }
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
              <Button disabled={busy} type="submit">
                <Search size={14} />
                {busy ? "检索中" : "检索"}
              </Button>
              {matches && (
                <Button
                  type="button"
                  variant="outline"
                  onClick={() => {
                    setMatches(undefined);
                    setQuery("");
                  }}
                >
                  全部
                </Button>
              )}
            </form>
          </div>
          {searchError && <p role="alert">{searchError}</p>}
          {matches && !ids.length && <p>没有匹配结果</p>}
          {level === "memory" ? (
            <div className={styles.memoryGrid}>
              {Object.entries(memoryLabels).map(([field, label]) => {
                const keys = ids.filter((id) => items[id].field === field);
                const Icon =
                  field === "interests" ? Compass : MessageSquareText;
                if (matches && !keys.length) return null;
                return (
                  <section key={field}>
                    <h3>
                      <Icon size={18} />
                      {label}
                      <small>{keys.length} 条</small>
                    </h3>
                    {!keys.length && (
                      <p>
                        {field === "interests"
                          ? "暂无明确关注。可从关注、订阅和授权消息中提取。"
                          : "暂无长期偏好。用户可在授权对话中明确说明希望长期采用的回答方式。"}
                      </p>
                    )}
                    {keys.map(evidenceRow)}
                  </section>
                );
              })}
            </div>
          ) : level === "profile" ? (
            <div className={styles.models}>
              {cat.models.map((model, i) => {
                const id = ids.find((key) => items[key].field === model.key);
                const c = id ? items[id] : undefined;
                const Icon = icons[i];
                if (matches && !c) return null;
                return (
                  <article key={model.key}>
                    <div className={styles.row}>
                      <h3>
                        <Icon size={18} />
                        {model.name}
                      </h3>
                      <code>{model.key}</code>
                    </div>
                    {model.inputs && (
                      <small>可用依据 · {model.inputs.join("、")}</small>
                    )}
                    <p>{c?.text ? profileText(c.text, uid) : "暂无足够证据"}</p>
                    <footer>
                      {c && id ? (
                        <>
                          <span>
                            v{c.metadata.version} ·{" "}
                            {new Date(
                              c.metadata.updated_time,
                            ).toLocaleDateString("zh-CN")}
                          </span>
                          <button onClick={() => setMid(id)}>
                            {c.refs.length} 条证据 <ArrowRight size={14} />
                          </button>
                        </>
                      ) : (
                        model.rule
                      )}
                    </footer>
                  </article>
                );
              })}
            </div>
          ) : (
            <>
              <div className={styles.row}>
                {selector}
                <div className={styles.toggle}>
                  {["分组", "表格"].map((name, i) => (
                    <button
                      aria-pressed={table === !!i}
                      key={name}
                      onClick={() => setTable(!!i)}
                    >
                      {name}
                    </button>
                  ))}
                </div>
              </div>
              {table ? (
                <div className={styles.scroll}>
                  <table>
                    <thead>
                      <tr>
                        <th>观察方向</th>
                        <th>结论与来源</th>
                      </tr>
                    </thead>
                    <tbody>
                      {groups.map((g) =>
                        g.directions.map((dir) => {
                          const keys = ids.filter(
                            (id) => items[id].field === dir,
                          );
                          return (
                            <tr key={dir}>
                              <td>
                                {dir}
                                <small>{g.name}</small>
                              </td>
                              <td>
                                {keys.length ? (
                                  keys.map(evidenceRow)
                                ) : (
                                  <small>
                                    {matches ? "未命中" : "证据不足"}
                                  </small>
                                )}
                              </td>
                            </tr>
                          );
                        }),
                      )}
                    </tbody>
                  </table>
                </div>
              ) : (
                groups.map((g, i) => {
                  const keys = ids.filter(
                    (id) => items[id].metadata.observation_group === g.key,
                  );
                  return (
                    <details
                      className={styles.group}
                      key={g.key + String(!!matches)}
                      open={matches ? !!keys.length : i === 0}
                    >
                      <summary>
                        <ChevronDown size={16} />
                        <strong>{g.name}</strong>
                        <span>{g.directions.join(" · ")}</span>
                        <small>
                          {g.directions.length} 个方向 · {keys.length} 条
                        </small>
                      </summary>
                      <div className={styles.inset}>
                        <p>{g.rule}</p>
                        {g.directions.map((dir) => (
                          <div className={styles.direction} key={dir}>
                            <strong>{dir}</strong>
                            <div>
                              {keys.some((id) => items[id].field === dir) ? (
                                keys
                                  .filter((id) => items[id].field === dir)
                                  .map(evidenceRow)
                              ) : (
                                <small>
                                  {matches ? "未命中" : "证据不足，暂未归纳"}
                                </small>
                              )}
                            </div>
                          </div>
                        ))}
                        <Link
                          className={styles.back}
                          href={link("sources", g.key)}
                        >
                          查看支持这组观察的数据 <ArrowRight size={14} />
                        </Link>
                      </div>
                    </details>
                  );
                })
              )}
            </>
          )}
        </>
      ) : (
        !error && !pendingMemory && <p>正在核验已发布记忆…</p>
      )}
      {!overview && level === "memory" && (
        <details className={styles.syncDetails}>
          <summary>
            同步详情 ·{" "}
            {cat.sync?.partial
              ? "部分同步"
              : (syncStates[cat.sync?.state ?? ""] ?? "暂无状态")}{" "}
            · {number(cat.sync?.unconfirmed ?? 0)} 条未确认变更
          </summary>
          <LastUpdate
            label="最近同步（北京时间）"
            value={cat.sync?.completed_at}
          />
          <p>
            {number(cat.count)} 条网站记录，其中 {number(cat.active)} 条有效。每
            15 秒检查同步状态。
          </p>
          {cat.sync?.error && <p>{cat.sync.error}</p>}
          <Link href={"/dashboard/jobs?" + new URLSearchParams({ uid })}>
            查看同步任务
          </Link>
        </details>
      )}
      <Sheet
        open={!!source || !!current}
        onOpenChange={(open) => {
          if (!open) {
            setMid("");
            setSource(undefined);
            setPage(undefined);
          }
        }}
      >
        <SheetContent className="overflow-y-auto sm:max-w-xl">
          <SheetHeader>
            <SheetTitle>
              {source?.name ||
                (level === "memory" &&
                  current &&
                  memoryLabels[current.field]) ||
                cat.models.find((m) => m.key === current?.field)?.name ||
                current?.field}
            </SheetTitle>
            <SheetDescription>
              {source
                ? source.count + " 条记录 · " + source.ttl
                : current?.refs.length + " 条证据 · 当前发布版本"}
            </SheetDescription>
          </SheetHeader>
          {source && (
            <>
              {recordError ||
                (!page ? (
                  "读取中…"
                ) : (
                  <>
                    <Records items={page.records} />
                    <div className={styles.row}>
                      <Button
                        variant="outline"
                        disabled={!offset}
                        onClick={() => setOffset(offset - 20)}
                      >
                        上一页
                      </Button>
                      {offset + 1}–{offset + page.records.length} / {page.total}
                      <Button
                        variant="outline"
                        disabled={offset + 20 >= page.total}
                        onClick={() => setOffset(offset + 20)}
                      >
                        下一页
                      </Button>
                    </div>
                  </>
                ))}
            </>
          )}
          {current && pub && (
            <>
              <p className="my-4 text-sm leading-6">
                {profileText(current.text, uid)}
              </p>
              <Records
                items={current.refs.map((id) => ({
                  id,
                  body: pub.documents[id],
                }))}
              />
              <code className="text-xs break-all text-muted-foreground">
                Mem0 ID · {mid}
                <br />
                证据集 · {current.metadata.evidence_ref}
              </code>
            </>
          )}
        </SheetContent>
      </Sheet>
    </>
  );
}

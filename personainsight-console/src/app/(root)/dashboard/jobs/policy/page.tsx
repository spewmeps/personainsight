"use client";
import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Copy,
  History,
  PenLine,
  Plus,
  RefreshCw,
  Trash2,
} from "lucide-react";
import { api } from "@/utils/api";
import { stamp } from "../history";
import s from "../monitor.module.css";
import p from "./policy.module.css";
import {
  Config,
  Mode,
  Plan,
  Slot,
  Snapshot,
  clock,
  diff,
  names,
  schedule,
  sections,
  slots,
  validate,
  week,
} from "./schedule";

const url = "/site/console/profile-policy";
type Tab = keyof typeof sections;
const plans = ["initialization", "daily"] as const;
const scenes = {
  bootstrap: "上线预热，集中补齐近期活跃用户",
  fast: "资源充足，缩短普通浏览的等待时间",
  balanced: "常规生产运行，兼顾在线请求与更新速度",
  offpeak: "高峰期仅处理紧急与补偿任务",
  custom: "按星期、时段和并发数自行编排",
};
function Timeline({ c }: { c: Config }) {
  const [day, select] = useState(() => {
    const t = new Date().toLocaleDateString("en-US", {
      timeZone: c.timezone,
      weekday: "short",
    });
    return ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].indexOf(t) + 1;
  });
  const [hit, setHit] = useState<{ k: (typeof plans)[number]; minute: number }>(
    { k: "daily", minute: 540 },
  );
  const total = week.reduce(
    (n, _, i) =>
      n +
      schedule(c, c.initialization, i + 1).reduce(
        (a, r) => a + (r.cap ? r.b - r.a : 0),
        0,
      ),
    0,
  );
  const detail = schedule(c, c[hit.k], day).find(
    (r) => hit.minute >= r.a && hit.minute < r.b,
  );
  return (
    <section>
      <div className={s.row}>
        <h2>每周执行计划</h2>
        <div className={s.tools}>
          {week.map((n, i) => (
            <button
              key={n}
              onClick={() => select(i + 1)}
              aria-pressed={i + 1 === day}
            >
              {n}
            </button>
          ))}
        </div>
      </div>
      <div className={p.lane}>
        <small>执行时间</small>
        <div className={s.row}>
          {[0, 6, 12, 18, 24].map((t) => (
            <small key={t}>{t} 时</small>
          ))}
        </div>
      </div>
      {plans.map((k) => (
        <div className={p.lane} key={k}>
          <b>{sections[k]}</b>
          <div className={p.track}>
            {schedule(c, c[k], day).map((r) => (
              <button
                key={r.a}
                aria-label={
                  sections[k] +
                  clock(r.a) +
                  " 至 " +
                  clock(r.b) +
                  " 并发 " +
                  r.cap
                }
                aria-pressed={hit.k === k && r.a === detail?.a}
                style={{
                  width: (r.b - r.a) / 14.4 + "%",
                  background: r.cap
                    ? "color-mix(in srgb,var(--green) " +
                      (10 + (78 * r.cap) / c.model.max_concurrency) +
                      "%,var(--soft))"
                    : "var(--soft)",
                  color:
                    r.cap / c.model.max_concurrency > 0.6
                      ? "var(--paper)"
                      : "var(--ink)",
                }}
                onClick={() => setHit({ k, minute: r.a })}
              >
                {r.b - r.a >= 60 ? r.cap || "停" : ""}
              </button>
            ))}
          </div>
        </div>
      ))}
      <div className={s.strip}>
        {detail && (
          <b>
            {sections[hit.k]}　{week[day - 1]} {clock(detail.a)}–
            {clock(detail.b)}　{detail.cap ? "并发 " + detail.cap : "暂停"}
            {detail.urgent ? " · 仅紧急与补偿" : ""}
          </b>
        )}
        <small>初始化每周开放 {+(total / 60).toFixed(2)} 小时</small>
      </div>
      <small>
        {c.timezone} ·
        点击色块查看时段。数字为计划并发上限，两类任务共享全局额度。紧急扩容另受全局上限约束。
      </small>
    </section>
  );
}

function Windows({
  rows,
  update,
}: {
  rows: Slot[];
  update: (r: Slot[]) => void;
}) {
  function edit(i: number, patch: Partial<Slot>) {
    update(rows.map((w, j) => (i === j ? { ...w, ...patch } : w)));
  }
  return (
    <div>
      {rows.map((w, i) => (
        <div key={i} className={p.slot}>
          <label>
            <input
              type="checkbox"
              checked={w.enabled}
              onChange={(e) => edit(i, { enabled: e.target.checked })}
            />{" "}
            启用
          </label>
          <div className={p.days}>
            {week.map((d, j) => (
              <button
                key={d}
                aria-label={"第 " + (i + 1) + " 行 " + d}
                aria-pressed={w.days.includes(j + 1)}
                onClick={() =>
                  edit(i, {
                    days: w.days.includes(j + 1)
                      ? w.days.filter((v) => v !== j + 1)
                      : [...w.days, j + 1].sort(),
                  })
                }
              >
                {d.slice(1)}
              </button>
            ))}
          </div>
          {(["start", "end"] as const).map((k) => (
            <label key={k}>
              {k === "start" ? "开始" : "结束"}
              <input
                maxLength={5}
                value={w[k]}
                onChange={(e) => edit(i, { [k]: e.target.value })}
              />
            </label>
          ))}
          <label>
            并发
            <input
              type="number"
              min={0}
              max={64}
              value={Number.isNaN(w.concurrency) ? "" : w.concurrency}
              onChange={(e) => edit(i, { concurrency: e.target.valueAsNumber })}
            />
          </label>
          <button
            aria-label={"删除时段 " + (i + 1)}
            onClick={() => update(rows.filter((_, j) => i !== j))}
          >
            <Trash2 size={15} />
          </button>
        </div>
      ))}
      <div className={s.tools}>
        <button
          onClick={() =>
            update([
              ...rows,
              {
                days: [1, 2, 3, 4, 5],
                start: "00:00",
                end: "07:00",
                concurrency: 5,
                enabled: true,
              },
            ])
          }
        >
          <Plus size={14} />
          添加时段
        </button>
        <small>
          未覆盖或并发为 0 的时段暂停。跨午夜请拆分，结束可填 24:00。
        </small>
      </div>
    </div>
  );
}
function Num({
  name,
  value,
  set,
}: {
  name: string;
  value: number;
  set: (v: number) => void;
}) {
  return (
    <label>
      {name}
      <input
        type="number"
        value={Number.isNaN(value) ? "" : value}
        onChange={(e) => set(e.target.valueAsNumber)}
      />
    </label>
  );
}
function Editor({ c, set }: { c: Config; set: (c: Config) => void }) {
  const [tab, setTab] = useState<Tab>("daily");
  const { daily: d, initialization: i, model: m } = c;
  const plan = tab === "model" ? null : c[tab];
  function change(patch: Partial<Plan>) {
    set({ ...c, [tab]: { ...plan, ...patch } });
  }
  function copy() {
    if (!plan) return;
    const custom = slots(c, plan);
    if (tab === "daily")
      set({
        ...c,
        daily: {
          ...d,
          mode: "custom",
          custom,
          custom_merge_minutes: c.presets[d.mode].merge_minutes,
        },
      });
    else change({ mode: "custom", custom });
  }
  return (
    <section>
      <div className={s.tools}>
        {(Object.keys(sections) as Tab[]).map((t) => (
          <button key={t} aria-pressed={t === tab} onClick={() => setTab(t)}>
            {sections[t]}
          </button>
        ))}
      </div>
      {plan && (
        <>
          <div className={s.row}>
            <h2>{sections[tab]}</h2>
            <label>
              <input
                type="checkbox"
                checked={plan.enabled}
                onChange={(e) => change({ enabled: e.target.checked })}
              />{" "}
              启用此计划
            </label>
          </div>
          <div className={p.options}>
            {(
              (tab === "daily"
                ? ["fast", "balanced", "offpeak", "custom"]
                : ["bootstrap", "custom"]) as Mode[]
            ).map((mode) => (
              <button
                key={mode}
                aria-pressed={plan.mode === mode}
                onClick={() => change({ mode })}
              >
                <b>{names[mode]}</b>
                <small>{scenes[mode]}</small>
              </button>
            ))}
          </div>
          {plan.mode === "custom" ? (
            <Windows
              rows={plan.custom}
              update={(custom) => change({ custom })}
            />
          ) : (
            <div className={s.strip}>
              <small>
                内置时段只读
                {tab === "daily"
                  ? " · 浏览合并 " +
                    Math.min(
                      c.presets[plan.mode].merge_minutes,
                      d.max_merge_minutes,
                    ) +
                    " 分钟"
                  : ""}
                {plan.mode === "offpeak"
                  ? " · 复制只保留时段与并发，不继承高峰限流规则"
                  : ""}
              </small>
              <button onClick={copy}>
                <Copy size={15} />
                复制为自定义
              </button>
            </div>
          )}
        </>
      )}
      <div className={p.fields}>
        {tab === "model" ? (
          <>
            <Num
              name="全局最大并发（1–64）"
              value={m.max_concurrency}
              set={(v) => set({ ...c, model: { ...m, max_concurrency: v } })}
            />
            <Num
              name="每 10 分钟 UID 上限（初始化与日常共用）"
              value={m.uid_limit_10m}
              set={(v) => set({ ...c, model: { ...m, uid_limit_10m: v } })}
            />
            <Num
              name="每分钟调用上限"
              value={m.minute_limit}
              set={(v) => set({ ...c, model: { ...m, minute_limit: v } })}
            />
            <Num
              name="每分钟 Token 预算（估算）"
              value={m.token_budget_per_minute}
              set={(v) =>
                set({ ...c, model: { ...m, token_budget_per_minute: v } })
              }
            />
            {m.hourly_limit !== null && (
              <Num
                name="每小时调用上限"
                value={m.hourly_limit}
                set={(v) => set({ ...c, model: { ...m, hourly_limit: v } })}
              />
            )}
            <Num
              name="紧急并发上限（0 关闭）"
              value={m.peak_emergency_cap}
              set={(v) => set({ ...c, model: { ...m, peak_emergency_cap: v } })}
            />
            <Num
              name="P0 等待触发（分钟）"
              value={m.p0_wait_trigger_minutes}
              set={(v) =>
                set({ ...c, model: { ...m, p0_wait_trigger_minutes: v } })
              }
            />
            <label>
              <input
                type="checkbox"
                checked={m.hourly_limit === null}
                onChange={(e) =>
                  set({
                    ...c,
                    model: {
                      ...m,
                      hourly_limit: e.target.checked ? null : 240,
                    },
                  })
                }
              />{" "}
              不限制小时调用量
            </label>
          </>
        ) : tab === "daily" ? (
          <>
            <Num
              name="行为扫描间隔（分钟）"
              value={d.scan_minutes}
              set={(v) => set({ ...c, daily: { ...d, scan_minutes: v } })}
            />
            <Num
              name="近期 Agent 活跃（小时）"
              value={d.recent_agent_hours}
              set={(v) => set({ ...c, daily: { ...d, recent_agent_hours: v } })}
            />
            {d.mode === "custom" && (
              <Num
                name="浏览合并（分钟）"
                value={d.custom_merge_minutes}
                set={(v) =>
                  set({ ...c, daily: { ...d, custom_merge_minutes: v } })
                }
              />
            )}
            <Num
              name="最长合并（分钟）"
              value={d.max_merge_minutes}
              set={(v) => set({ ...c, daily: { ...d, max_merge_minutes: v } })}
            />
            <label>
              <input
                type="checkbox"
                checked={d.agent_boost}
                onChange={(e) =>
                  set({ ...c, daily: { ...d, agent_boost: e.target.checked } })
                }
              />{" "}
              Agent 检索即时提权
            </label>
          </>
        ) : (
          <>
            <label>
              初始化批次标识
              <input
                value={i.batch_id}
                onChange={(e) =>
                  set({
                    ...c,
                    initialization: { ...i, batch_id: e.target.value },
                  })
                }
              />
            </label>
            <Num
              name="回溯天数"
              value={i.lookback_days}
              set={(v) =>
                set({ ...c, initialization: { ...i, lookback_days: v } })
              }
            />
            <label>
              <input
                type="checkbox"
                checked={i.include_other_employees}
                onChange={(e) =>
                  set({
                    ...c,
                    initialization: {
                      ...i,
                      include_other_employees: e.target.checked,
                    },
                  })
                }
              />{" "}
              补齐其他在职员工
            </label>
          </>
        )}
      </div>
      {tab === "initialization" && (
        <small>
          回溯范围只用于新批次。更换批次标识可能触发新的批量初始化。
        </small>
      )}
    </section>
  );
}

function Rules({ c }: { c: Config }) {
  const d = c.daily,
    init = c.initialization;
  const rows = [
    [
      "首次初始化",
      init.batch_id +
        " · 近 " +
        init.lookback_days +
        " 天 · " +
        (init.include_other_employees ? "补齐其他员工" : "仅活跃用户"),
    ],
    [
      "日常增量",
      "每 " +
        d.scan_minutes +
        " 分钟扫描 · 浏览合并 " +
        Math.min(
          d.max_merge_minutes,
          c.presets[d.mode]?.merge_minutes ?? d.custom_merge_minutes,
        ) +
        " 分钟，最长 " +
        d.max_merge_minutes +
        " 分钟",
    ],
    [
      "Agent 检索提权",
      d.agent_boost
        ? "开启 · 近期活跃 " + d.recent_agent_hours + " 小时"
        : "关闭",
    ],
    [
      "紧急扩容",
      c.model.peak_emergency_cap
        ? "P0 等待 " +
          c.model.p0_wait_trigger_minutes +
          " 分钟 · 紧急并发 " +
          c.model.peak_emergency_cap
        : "关闭",
    ],
    [
      "队列份额 · 实时 / 常规 / 补偿 / 初始化",
      "初始化期间 " + share("bootstrap") + "　日常 " + share("daily"),
    ],
    [
      "时效目标",
      Object.entries(c.scheduler.deadlines_minutes)
        .map(
          ([k, v]) =>
            k +
            " " +
            (v === null
              ? "按需"
              : v % 1440 === 0
                ? v / 1440 + "天"
                : v % 60 === 0
                  ? v / 60 + "小时"
                  : v + "分钟"),
        )
        .join("　"),
    ],
  ];
  function share(k: string) {
    return ["realtime", "normal", "compensation", "initialization"]
      .map((t) => c.scheduler.share_percent[k][t] + "%")
      .join(" / ");
  }
  return (
    <section>
      <h2>运行规则</h2>
      {rows.map(([k, v]) => (
        <div className={s.row + " " + s.item} key={k}>
          <small>{k}</small>
          <b>{v}</b>
        </div>
      ))}
    </section>
  );
}
export default function PolicyPage() {
  const [snap, setSnap] = useState<Snapshot>(),
    [draft, setDraft] = useState<Config>(),
    [review, setReview] = useState(false),
    [restore, setRestore] = useState<number>(),
    [showRuntime, setRuntime] = useState(false),
    [problem, setProblem] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false),
    [tick, setTick] = useState(0);
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (draft || busy) return;
    const controller = new AbortController();
    async function load() {
      try {
        const { data } = await api.get<Snapshot>(url, {
          signal: controller.signal,
          timeout: 12000,
        });
        if (!controller.signal.aborted) {
          setSnap(data);
          setProblem("");
        }
      } catch {
        if (!controller.signal.aborted)
          setProblem("策略加载失败，请检查服务后重试。");
      }
    }
    void load();
    const timer = setInterval(() => {
      if (!document.hidden) void load();
    }, 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [draft, busy, tick]);
  if (!snap)
    return (
      <main className={s.root}>
        <Link href="/dashboard/jobs">← 同步任务</Link>
        <p>{problem || "正在读取调度策略…"}</p>
        {problem && <button onClick={() => setTick(tick + 1)}>重试</button>}
      </main>
    );
  const { runtime: r, config: stored, revision } = snap;
  const c = draft ?? (showRuntime && r ? r.config : stored);
  const changes = draft ? diff(stored, c) : [];
  if (draft && !revision) changes.unshift("配置来源　本地文件 → 租户数据库");
  const error = validate(c);
  const overrides = Array.from(
    new Set([...snap.overrides, ...(r?.overrides || [])]),
  );
  const status = !r
    ? "尚无调度器加载回执"
    : !r.fresh
      ? "调度器心跳已过期"
      : r.error
        ? r.error
        : r.revision !== revision
          ? "等待调度器加载"
          : diff(stored, r.config).length
            ? "已加载，运行值与保存值不同"
            : "已生效";
  function begin(cfg?: Config, version?: number) {
    setDraft(cfg);
    setReview(version !== undefined);
    setRestore(version);
    setRuntime(false);
    setNotice("");
    setProblem("");
    top.current?.scrollIntoView({ block: "start" });
  }
  async function save() {
    if (!draft || !snap || busy || error || !changes.length) return;
    setBusy(true);
    setProblem("");
    try {
      const { data } = await api.put<{ revision: number }>(
        url,
        {
          revision,
          fingerprint: snap.fingerprint,
          ...(restore === undefined ? { config: draft } : { restore }),
        },
        { timeout: 15000 },
      );
      begin();
      setNotice("已保存为 v" + data.revision + "，请查看下方调度器加载状态。");
      setTick((t) => t + 1);
    } catch (e) {
      const info = (e as { response?: { data?: { detail?: unknown } } })
        .response?.data?.detail;
      setProblem(
        typeof info === "string"
          ? info
          : "未能确认保存结果，请重新加载核对版本。",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <main className={s.root + " " + p.page} ref={top}>
      <Link href="/dashboard/jobs">
        <ArrowLeft size={14} style={{ display: "inline" }} /> 同步任务
      </Link>
      <div className={s.row}>
        <h1>调度策略</h1>
        <div className={s.tools}>
          {!draft ? (
            <>
              <button onClick={() => setTick(tick + 1)}>
                <RefreshCw size={15} />
                刷新
              </button>
              <button className={p.primary} onClick={() => begin(stored)}>
                <PenLine size={15} />
                编辑策略
              </button>
            </>
          ) : (
            <button disabled={busy} onClick={() => begin()}>
              放弃修改
            </button>
          )}
        </div>
      </div>
      {notice && (
        <p role="status" className={s.strip}>
          {notice}
        </p>
      )}
      <div className={s.strip}>
        <div>
          <b>
            {revision ? "数据库 v" + revision : "配置文件 · 尚未发布"}　·　
            {status}
          </b>
          <br />
          <small>
            {r
              ? "上次加载 v" + r.revision + " · " + stamp(r.at)
              : "当前显示保存值，无法确认已生效。"}
            　配置检查周期 {c.scheduler.reload_seconds} 秒
          </small>
        </div>
        {!revision && !draft && (
          <button
            onClick={() => {
              begin(stored);
              setReview(true);
            }}
          >
            将当前配置发布至数据库
          </button>
        )}
        {r && !draft && (
          <button onClick={() => setRuntime(!showRuntime)}>
            {showRuntime ? "查看保存值" : "查看上次运行值"}
          </button>
        )}
      </div>
      {overrides.length > 0 && (
        <p className={s.warn}>
          环境变量优先，以下字段可能被覆盖：{overrides.join("、")}
        </p>
      )}
      <h2>
        {draft
          ? review
            ? "核对变更"
            : "编辑草稿"
          : showRuntime
            ? "上次运行值"
            : "已配置策略"}
      </h2>
      <div className={p.stats}>
        {[
          ...plans.map((k) => [
            sections[k],
            c[k].enabled ? names[c[k].mode] : "暂停",
          ]),
          ["滚动 10 分钟上限", c.model.uid_limit_10m + " 个不同 UID"],
          ["全局并发上限", c.model.max_concurrency + " 个主体"],
          [
            "模型调用额度",
            c.model.hourly_limit == null
              ? "不限"
              : c.model.hourly_limit + " 次 / 小时",
          ],
        ].map(([label, value]) => (
          <div key={label}>
            <small>{label}</small>
            <b>{value}</b>
          </div>
        ))}
      </div>
      {draft && !review && (
        <>
          <section>
            <h2>内置运行场景</h2>
            <small>
              一键填入计划开关和模式，保留自定义时段与模型额度。预览并确认后才会保存。
            </small>
            <div className={p.options}>
              {(
                [
                  [
                    "首次上线",
                    "凌晨与周末初始化，日常均衡更新",
                    true,
                    "balanced",
                  ],
                  [
                    "稳定运行",
                    "暂停历史初始化，日常均衡更新",
                    false,
                    "balanced",
                  ],
                  [
                    "优先时效",
                    "暂停历史初始化，缩短浏览合并窗口",
                    false,
                    "fast",
                  ],
                  [
                    "资源紧张",
                    "暂停历史初始化，高峰仅紧急与补偿",
                    false,
                    "offpeak",
                  ],
                ] as const
              ).map(([title, description, init, mode]) => (
                <button
                  key={title}
                  aria-pressed={
                    c.initialization.enabled === init &&
                    (!init || c.initialization.mode === "bootstrap") &&
                    c.daily.enabled &&
                    c.daily.mode === mode
                  }
                  onClick={() =>
                    setDraft({
                      ...c,
                      initialization: {
                        ...c.initialization,
                        enabled: init,
                        mode: init ? "bootstrap" : c.initialization.mode,
                      },
                      daily: { ...c.daily, enabled: true, mode },
                    })
                  }
                >
                  <b>{title}</b>
                  <small>{description}</small>
                </button>
              ))}
            </div>
          </section>
          <Editor c={c} set={setDraft} />
        </>
      )}
      {review && (
        <section>
          <h2>
            {restore === undefined
              ? "变更清单"
              : "回滚至 v" + restore + " 的配置，生成新版本"}
          </h2>
          {changes.map((line, i) => (
            <div key={i} className={s.item}>
              {line}
            </div>
          ))}
          {!changes.length && <p>与已保存配置相同。</p>}
          <p className={s.warn}>
            {!revision &&
              "首次发布将采用数据库统一管理，后续不再读取本地 YAML。"}
            保存不会启动调度器，已在执行的任务不会被取消。
          </p>
          {c.initialization.batch_id !== stored.initialization.batch_id && (
            <b className={s.warn}>注意，更换批次可能重新生成候选名单。</b>
          )}
        </section>
      )}
      {error ? (
        <p className={s.warn} role="alert">
          {error}
        </p>
      ) : (
        <Timeline c={c} />
      )}
      {!draft && (
        <>
          <Rules c={c} />
          <section>
            <h2>
              <History size={16} style={{ display: "inline" }} /> 版本历史
            </h2>
            {!snap.history.length && <p>首次发布时将自动保留原始文件配置。</p>}
            {snap.history.map((v) => (
              <div className={s.item} key={v.revision}>
                <div className={s.row}>
                  <b>
                    v{v.revision}　{stamp(v.at)}　{v.actor}
                    {v.restored_from !== null &&
                      " · 回滚自 v" + v.restored_from}
                  </b>
                  {v.revision === revision ? (
                    <small>当前版本</small>
                  ) : (
                    <button onClick={() => begin(v.config, v.revision)}>
                      比较并回滚
                    </button>
                  )}
                </div>
              </div>
            ))}
          </section>
        </>
      )}
      {problem && (
        <p role="alert" className={s.warn}>
          {problem}
        </p>
      )}
      {draft && (
        <div className={s.row + " " + p.footer}>
          <small>{changes.length} 项变更 · 尚未保存</small>
          <div className={s.tools}>
            {review ? (
              <>
                {restore === undefined && (
                  <button disabled={busy} onClick={() => setReview(false)}>
                    继续编辑
                  </button>
                )}
                <button
                  className={p.primary}
                  disabled={busy || !!error || !changes.length}
                  onClick={save}
                >
                  {busy
                    ? "保存中…"
                    : restore === undefined
                      ? "确认保存"
                      : "确认回滚"}
                </button>
              </>
            ) : (
              <>
                <button onClick={() => setDraft(stored)}>重置草稿</button>
                <button
                  className={p.primary}
                  disabled={!!error || !changes.length}
                  onClick={() => {
                    setReview(true);
                    top.current?.scrollIntoView();
                  }}
                >
                  预览变更
                </button>
              </>
            )}
          </div>
        </div>
      )}
    </main>
  );
}

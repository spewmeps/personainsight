"use client";
import { useState, useEffect, useRef } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  Save,
  AlertCircle,
  Pencil,
  X,
  Copy,
  History,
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
  RunMode,
  currentMode,
  modeNames,
  settings,
  selectMode,
  launchDefaults,
  minutes,
  Slot,
  Snapshot,
  withSourceDefaults,
  sourceDefaults,
  clock,
  diff,
  names,
  schedule,
  modelPlanKey,
  slots,
  validate,
  week,
} from "./schedule";

const url = "/site/console/profile-policy";

const modes = {
  initialization: ["bootstrap", "custom"],
  daily: ["fast", "balanced", "offpeak", "custom"],
} as const;
const scenes = {
  bootstrap: "按工作日和周末分别安排",
  fast: "资源充足，缩短普通浏览的等待时间",
  balanced: "常规生产运行，兼顾在线请求与更新速度",
  offpeak: "高峰期仅处理紧急与补偿任务",
  custom: "按时段设置 Worker 数和单个 Worker 的并发数",
};
function Timeline({
  c,
  inline = false,
  update,
}: {
  c: Config;
  inline?: boolean;
  update?: (rows: Slot[]) => void;
}) {
  const plan = c[modelPlanKey(c)];
  const [day, select] = useState(1);
  const [minute, setMinute] = useState(540);
  const selected = plan.custom.find(
    (w) =>
      w.enabled &&
      w.days.includes(day) &&
      minutes(w.start) <= minute &&
      minute < minutes(w.end),
  );
  const valid = !validate(c);
  const windows = valid ? schedule(c, plan, day) : [];
  const detail = windows.find((r) => minute >= r.a && minute < r.b);
  const dayName = week[day - 1];
  const limited = windows.filter((r) => r.requested > r.cap).length;
  return (
    <div className={p.planPreview}>
      <div className={s.row}>
        <b>{inline ? "模型调用执行计划" : "模型调用策略"}</b>
        <div className={p.chartDays}>
          {week.map((name, index) => (
            <button
              type="button"
              key={name}
              onClick={() => select(index + 1)}
              aria-pressed={name === dayName}
            >
              {name}
            </button>
          ))}
        </div>
      </div>
      {!inline && (
        <div className={p.summary}>
          <span>全局并发上限 {c.model.max_concurrency} 条</span>
          <span>模型每分钟最多 {c.model.minute_limit} 次</span>
          <span>
            {c.model.hourly_limit === null
              ? "每小时不限次数"
              : `每小时最多 ${c.model.hourly_limit} 次`}
          </span>
        </div>
      )}
      <small className={p.legend}>
        色块显示 Worker 数 × 单个 Worker 并发数，“停”表示暂停派发。点击色块
        {update ? "修改" : "查看"}配置。{!inline && "时区 " + c.timezone}
      </small>
      {limited > 0 && (
        <div className={p.limitNote}>
          {dayName}有 {limited} 个时段受全局上限限制，斜纹时段最多同时处理{" "}
          {c.model.max_concurrency} 条更新。
        </div>
      )}
      {detail ? (
        <>
          {" "}
          <div className={p.scheduleRow}>
            <small>执行时间</small>
            <div className={p.axis}>
              {[0, 6, 12, 18, 24].map((t) => (
                <small key={t}>{t} 时</small>
              ))}
            </div>
            <b>模型调用</b>
            <div
              className={p.track}
              role="group"
              aria-label={dayName + "各时段模型并发"}
            >
              {windows.map((r) => {
                const label =
                  `${dayName} ${clock(r.a)}–${clock(r.b)}` +
                  (r.cap
                    ? `，${r.workers} 个 Worker × 每个并发 ${r.concurrency}，最多同时处理 ${r.cap} 条`
                    : "，暂停派发");
                return (
                  <button
                    key={r.a}
                    type="button"
                    aria-label={label}
                    title={label}
                    aria-pressed={r.a === detail.a}
                    onClick={() => setMinute(r.a)}
                    style={{ width: (r.b - r.a) / 14.4 + "%" }}
                    data-limited={r.requested > r.cap}
                    data-paused={!r.cap}
                  >
                    <span>
                      {r.cap ? (
                        <>
                          {r.workers}
                          <span className={p.prefix}> Worker</span> ×{" "}
                          {r.concurrency}
                        </>
                      ) : (
                        "停"
                      )}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
          <div className={p.chartDetail} aria-live="polite">
            <b>
              {dayName} {clock(detail.a)}–{clock(detail.b)}
            </b>
            {detail.cap ? (
              <>
                <span>
                  {detail.workers} 个 Worker × 每个并发 {detail.concurrency} ={" "}
                  {detail.requested} 条
                </span>
                <strong>
                  最多同时处理 {detail.cap} 条
                  {detail.urgent && " · 仅紧急与补偿"}
                </strong>
              </>
            ) : (
              <span>暂停派发</span>
            )}
          </div>
        </>
      ) : (
        <small>请先修正参数，时间条会自动更新。</small>
      )}
      {update && selected && (
        <div className={p.quickEdit}>
          <b>
            {selected.days.length === 5 &&
            [1, 2, 3, 4, 5].every((d) => selected.days.includes(d))
              ? "周一至周五"
              : selected.days.map((d) => week[d - 1]).join("、")}{" "}
            {selected.start}–{selected.end} 同步修改
          </b>
          {(["workers", "concurrency"] as const).map((key) => (
            <label key={key}>
              {key === "workers" ? "Worker 数" : "单个 Worker 并发"}
              <input
                type="number"
                min={key === "workers" ? 1 : 0}
                max={64}
                value={Number.isNaN(selected[key]) ? "" : selected[key]}
                onChange={(e) =>
                  update(
                    plan.custom.map((w) =>
                      w === selected
                        ? { ...w, [key]: e.target.valueAsNumber }
                        : w,
                    ),
                  )
                }
                onBlur={(e) => {
                  if (!e.target.value)
                    update(
                      plan.custom.map((w) =>
                        w === selected ? { ...w, [key]: 1 } : w,
                      ),
                    );
                }}
              />
            </label>
          ))}
        </div>
      )}
    </div>
  );
}
function ModePreview({ c, editing }: { c: Config; editing: boolean }) {
  const stopped = currentMode(c) === "stop";
  const error = validate(c);
  return (
    <div className={p.preview} aria-label="模式预览" role="region">
      <h3>
        {runModeName(c)} · {editing ? "编辑预览" : "参数预览"}
      </h3>
      <div className={p.sourcePreview}>
        <b>原始数据同步</b>
        {stopped ? (
          <span>暂停常规读取</span>
        ) : (
          <>
            <strong>{capacity(c)}</strong>
            {Number.isInteger(c.daily.source_workers) &&
              Number.isInteger(c.daily.users_per_worker) && (
                <small>
                  {c.daily.source_workers} 个 Worker × 每个最多{" "}
                  {c.daily.users_per_worker} 人
                </small>
              )}
          </>
        )}
      </div>
      {stopped ? (
        <>
          <div className={p.sourcePreview}>
            <b>模型调用策略</b>
            <span>暂停定时模型调用</span>
          </div>
          <small>
            保留队列和已有数据。已发出的请求与权限撤回处理不受影响。
          </small>
        </>
      ) : error ? (
        <p role="alert" className={s.warn}>
          {error}
        </p>
      ) : (
        <Timeline c={c} />
      )}
    </div>
  );
}

function Windows({
  limit,
  rows,
  update,
}: {
  limit: number;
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
          {(["workers", "concurrency"] as const).map((key) => (
            <label key={key}>
              {key === "workers" ? "Worker 数" : "单个 Worker 并发"}
              <input
                type="number"
                min={key === "workers" ? 1 : 0}
                max={64}
                value={Number.isNaN(w[key]) ? "" : w[key]}
                onChange={(e) => edit(i, { [key]: e.target.valueAsNumber })}
                onBlur={(e) => {
                  if (!e.target.value) edit(i, { [key]: 1 });
                }}
              />
            </label>
          ))}
          <output className={p.slotTotal}>
            {!w.enabled || w.concurrency === 0 ? (
              "暂停派发"
            ) : Number.isInteger(w.workers * w.concurrency) &&
              w.workers > 0 &&
              w.concurrency > 0 &&
              w.workers * w.concurrency <= 64 &&
              limit > 0 ? (
              <>
                {w.workers} × {w.concurrency} = {w.workers * w.concurrency} 条
                {w.workers * w.concurrency > limit && (
                  <small>全局限至 {limit} 条</small>
                )}
              </>
            ) : (
              "请检查参数"
            )}
          </output>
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
                workers: 1,
                concurrency: Math.min(5, limit) || 1,
                enabled: true,
              },
            ])
          }
        >
          <Plus size={14} />
          添加时段
        </button>
        <small>
          未覆盖或单个 Worker 并发为 0 的时段暂停，跨午夜请拆分，结束可填
          24:00。
        </small>
      </div>
    </div>
  );
}
const runModes = [
  ["launch", "为已有用户补齐画像和记忆，并持续同步"],
  ["stable", "持续同步新增和变化的数据"],
  ["stop", "暂停两项常规同步，保留待处理任务"],
  ["custom", "自定执行日期、时间和并发数"],
] as const;
function runModeName(c: Config) {
  return modeNames[currentMode(c)];
}
function capacity(c: Config) {
  const { scan_minutes, source_workers, users_per_worker } = c.daily;
  return [scan_minutes, source_workers, users_per_worker].every(
    (v) => Number.isInteger(v) && v > 0,
  )
    ? `每 ${scan_minutes} 分钟最多 ${(source_workers * users_per_worker).toLocaleString("zh-CN")} 人`
    : "请填写有效的同步参数";
}
type Drawer = { id: RunMode; initial: Config; value: Config };
function ModeDrawer({
  id,
  initial,
  config,
  edit,
  active,
  switching,
  readOnly,
  busy,
  problem,
  first,
  close,
  submit,
}: {
  id: RunMode;
  initial: Config;
  config: Config;
  edit: (c: Config) => void;
  active: boolean;
  switching: boolean;
  readOnly: boolean;
  busy: boolean;
  problem: string;
  first: boolean;
  close: () => void;
  submit: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const lastLimit = useRef<number | undefined>(undefined);
  const changed = diff(initial, config).length > 0;
  const [confirm, setConfirm] = useState(false);
  const error = validate(config);
  const stopping = id === "stop";
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    const prior = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      el.close();
      document.body.style.overflow = prior;
    };
  }, []);
  function dismiss() {
    if (busy) return;
    if (changed) setConfirm(true);
    else close();
  }
  return (
    <dialog
      ref={ref}
      className={p.drawer}
      aria-labelledby="mode-title"
      onCancel={(e) => {
        e.preventDefault();
        dismiss();
      }}
      onClick={(e) => {
        if (
          e.target === ref.current &&
          e.clientX < e.currentTarget.getBoundingClientRect().left
        )
          dismiss();
      }}
    >
      <header className={s.row}>
        <div>
          <h2 id="mode-title">
            {modeNames[id]} · {readOnly ? "查看参数" : "修改参数"}
          </h2>
          <small>
            {id === "launch" && initial.daily.mode !== "custom" && !readOnly
              ? "已预填新的默认计划和全局上限 50，保存后生效。"
              : stopping
                ? "停止范围"
                : active
                  ? "当前选中的模式"
                  : "单独编辑此模式，其他模式保持不变"}
          </small>
        </div>
        <button disabled={busy} onClick={dismiss} aria-label="关闭">
          <X size={18} />
        </button>
      </header>
      <div className={p.drawerBody}>
        {stopping ? (
          <>
            <h2>1　原始数据同步</h2>
            <p>暂停定时扫描和后续常规读取，保留已同步的数据。</p>
            <h2>2　模型调用策略</h2>
            <p>
              暂停定时模型调用，保留排队任务。已发出的请求不会被强制中断，权限撤回仍会执行。
            </p>
            <small>
              选择其他运行模式并保存即可恢复。停止模式没有需要设置的频率或时段。
            </small>
          </>
        ) : (
          <>
            <Parameters
              c={config}
              edit={edit}
              locked={readOnly || busy}
              lastLimit={lastLimit}
            />
          </>
        )}
      </div>
      <footer className={changed || switching ? p.pending : undefined}>
        {first && !readOnly && (
          <small>
            首次保存后将改由数据库管理，后续修改本地配置文件不会生效。
          </small>
        )}
        <div className={s.row}>
          <b role="status" className={error || problem ? s.warn : undefined}>
            {problem ||
              error ||
              (confirm
                ? "修改尚未保存，要放弃吗？"
                : readOnly
                  ? "只读"
                  : stopping
                    ? active && !switching
                      ? "已选择停止模式"
                      : "保存后等待调度器加载"
                    : changed
                      ? "有未保存的修改"
                      : "参数未修改")}
          </b>
          <div className={s.tools}>
            {confirm ? (
              <>
                <button onClick={close}>放弃修改</button>
                <button onClick={() => setConfirm(false)}>继续编辑</button>
              </>
            ) : (
              <button disabled={busy} onClick={dismiss}>
                {readOnly ? "关闭" : "取消"}
              </button>
            )}
            {!readOnly && (
              <button
                className={p.primary}
                disabled={
                  busy ||
                  !!error ||
                  (!switching && (stopping ? active : !changed))
                }
                onClick={submit}
              >
                <Save size={18} aria-hidden="true" />
                {busy
                  ? "保存中…"
                  : stopping
                    ? "保存并停止"
                    : switching
                      ? "保存并启用"
                      : "保存修改"}
              </button>
            )}
          </div>
        </div>
      </footer>
    </dialog>
  );
}
function Parameters({
  c,
  edit,
  locked,
  lastLimit,
}: {
  c: Config;
  edit: (next: Config) => void;
  locked: boolean;
  lastLimit: React.RefObject<number | undefined>;
}) {
  const { daily: d, model: m } = c;
  const launch = currentMode(c) === "launch";
  const daily = (patch: Partial<Config["daily"]>) =>
    edit({ ...c, daily: { ...d, ...patch } });
  const model = (patch: Partial<Config["model"]>) =>
    edit({ ...c, model: { ...m, ...patch } });
  function number(
    name: string,
    v: number,
    set: (n: number) => void,
    hint: string,
    fallback?: number,
  ) {
    return (
      <div className={p.rule}>
        <span>{name}</span>
        <input
          aria-label={name}
          type="number"
          value={Number.isNaN(v) ? "" : v}
          onChange={(e) => set(e.target.valueAsNumber)}
          onBlur={(e) => {
            if (fallback !== undefined && e.currentTarget.value === "")
              set(fallback);
          }}
        />
        <small>{hint}</small>
      </div>
    );
  }
  function toggle(
    name: string,
    v: boolean,
    set: (b: boolean) => void,
    hint: string,
  ) {
    return (
      <div className={p.rule}>
        <span>{name}</span>
        <label>
          <input
            type="checkbox"
            aria-label={name}
            checked={v}
            onChange={(e) => set(e.target.checked)}
          />{" "}
          {v ? "已开启" : "已关闭"}
        </label>
        <small>{hint}</small>
      </div>
    );
  }
  function planFields() {
    const k = modelPlanKey(c);
    const plan = c[k];
    return (
      <div className={p.plan}>
        {!launch && (
          <fieldset disabled={locked}>
            <div className={p.rule}>
              <span>调用时段</span>
              <select
                aria-label="调用时段"
                value={plan.mode}
                onChange={(e) =>
                  edit({ ...c, [k]: { ...plan, mode: e.target.value } })
                }
              >
                {modes[k].map((mode) => (
                  <option key={mode} value={mode}>
                    {mode === "bootstrap" ? "默认时段" : names[mode]}
                  </option>
                ))}
              </select>
              <small>
                {scenes[plan.mode]}
                {plan.mode !== "custom" && (
                  <button
                    className={p.copy}
                    onClick={() => {
                      const custom = slots(c, plan);
                      if (k === "daily")
                        daily({
                          custom,
                          mode: "custom",
                          custom_merge_minutes: c.presets[d.mode].merge_minutes,
                        });
                      else
                        edit({
                          ...c,
                          initialization: {
                            ...c.initialization,
                            custom,
                            mode: "custom",
                          },
                        });
                    }}
                  >
                    <Copy size={13} />
                    调整时段和 Worker
                  </button>
                )}
              </small>
            </div>
          </fieldset>
        )}
        {launch && !locked && (
          <div className={s.row}>
            <small>
              默认工作日 09:00–18:00 并发 10，其余时间 30，周末全天 50。
            </small>
            <button onClick={() => edit(launchDefaults(c))}>
              恢复默认计划
            </button>
          </div>
        )}
        {(launch || !validate(c)) && (
          <Timeline
            c={c}
            inline
            update={
              launch && !locked && plan.mode === "custom"
                ? (custom) => daily({ custom })
                : undefined
            }
          />
        )}
        {launch && plan.mode === "custom" && (
          <details className={p.fold}>
            <summary>编辑全部时段与星期</summary>
            <fieldset disabled={locked}>
              <Windows
                limit={m.max_concurrency}
                rows={plan.custom}
                update={(custom) => daily({ custom })}
              />
            </fieldset>
          </details>
        )}
        <fieldset disabled={locked}>
          {!launch && plan.mode !== "custom" && (
            <small className={p.times}>
              点击“调整时段和 Worker”会用当前时段覆盖已保存的自定义时段。
              {plan.mode === "offpeak" ? "复制后不保留高峰限流规则。" : ""}
            </small>
          )}
          {!launch && plan.mode === "custom" && (
            <Windows
              limit={m.max_concurrency}
              rows={plan.custom}
              update={(custom) => edit({ ...c, [k]: { ...plan, custom } })}
            />
          )}
          {d.enabled && (
            <>
              {d.mode === "custom" ? (
                number(
                  "浏览合并（分钟）",
                  d.custom_merge_minutes,
                  (custom_merge_minutes) => daily({ custom_merge_minutes }),
                  "将同一用户的多次浏览合成一次更新，受最长合并时间限制。",
                )
              ) : (
                <div className={p.rule}>
                  <span>浏览合并</span>
                  <b>
                    {Math.min(
                      c.presets[d.mode].merge_minutes,
                      d.max_merge_minutes,
                    ) || "—"}{" "}
                    分钟
                  </b>
                  <small>
                    同一用户的多次浏览可合成一次更新。
                    {!launch && "此值随策略变化，选“自定义”可调整。"}
                  </small>
                </div>
              )}
              {number(
                "最长合并（分钟）",
                d.max_merge_minutes,
                (max_merge_minutes) => daily({ max_merge_minutes }),
                "从首次变化算起，限制普通浏览可延后的时间，避免新浏览不断推迟更新。",
              )}
              {toggle(
                "Agent 检索提权",
                d.agent_boost,
                (agent_boost) => daily({ agent_boost }),
                "用户通过 Agent 查询自己的画像时，优先更新缺失或已变化的画像。浏览控制台不会提权。",
              )}
              {number(
                "近期 Agent 活跃（小时）",
                d.recent_agent_hours,
                (recent_agent_hours) => daily({ recent_agent_hours }),
                "开启提权后，在这段时间内用 Agent 查询过画像的用户，后续变化可提升至 P2。",
              )}
            </>
          )}
        </fieldset>
      </div>
    );
  }
  return (
    <>
      <h2>1　原始数据同步</h2>
      <small>
        按轮次读取待处理用户的资料和行为记录，不调用模型。Agent
        即时请求和权限撤回单独处理。
      </small>
      <fieldset disabled={locked}>
        <div className={p.capacity}>
          {number(
            "同步间隔（分钟）",
            d.scan_minutes,
            (scan_minutes) => daily({ scan_minutes }),
            "间隔越短，越快发现新数据。",
            sourceDefaults.scan_minutes,
          )}
          {number(
            "并行 Worker 数",
            d.source_workers,
            (source_workers) => daily({ source_workers }),
            "同时读取数据的工作线程数，越多越占用数据库连接。",
            sourceDefaults.source_workers,
          )}
          {number(
            "每个 Worker 用户上限",
            d.users_per_worker,
            (users_per_worker) => daily({ users_per_worker }),
            "限制单个线程每轮处理的人数，避免单轮耗时过长。",
            sourceDefaults.users_per_worker,
          )}
        </div>
      </fieldset>
      <div className={s.strip}>
        <b>{capacity(c)}</b>
        <small>
          每轮上限 = Worker 数 × 每个 Worker
          用户上限。实际人数取决于待处理用户数。
        </small>
      </div>
      <h2>2　模型调用策略</h2>
      <small>
        按 {c.timezone} 时区更新用户画像、记忆和行为观察。
        {launch
          ? "选择星期和色块即可修改对应时段的并发配置。"
          : "每个时段可单独设置 Worker 数和每个 Worker 同时处理的更新条数。"}
      </small>
      <div className={s.strip}>
        <b>时段并发上限 = Worker 数 × 单个 Worker 并发数</b>
        <small>
          所有时段共用全局上限，同时最多处理 {m.max_concurrency || "—"} 条更新。
        </small>
      </div>

      {planFields()}
      <details className={p.fold}>
        <summary>
          全局资源限制{" "}
          <small>
            全局并发 {Number.isNaN(m.max_concurrency) ? "—" : m.max_concurrency}{" "}
            个任务
          </small>
        </summary>
        <fieldset disabled={locked}>
          {number(
            "全局并发上限",
            m.max_concurrency,
            (max_concurrency) => model({ max_concurrency }),
            "最多同时运行的任务总数（1–64）。同一用户在不同数据集的任务分别占用名额。",
          )}
          {number(
            "每 10 分钟模型任务用户上限",
            m.uid_limit_10m,
            (uid_limit_10m) => model({ uid_limit_10m }),
            "限制过去 10 分钟启动画像与记忆任务的不同用户数，避免模型过载。原始数据读取单独计数。",
          )}
          {number(
            "每分钟调用上限",
            m.minute_limit,
            (minute_limit) => model({ minute_limit }),
            "每分钟允许的模型请求次数。一次任务可能发起多次请求，重试也计入额度。",
          )}
          <div className={p.rule}>
            <span>每小时模型调用上限</span>
            <div>
              <input
                aria-label="每小时模型调用上限"
                type="number"
                placeholder="不限"
                disabled={m.hourly_limit === null}
                value={
                  m.hourly_limit === null || Number.isNaN(m.hourly_limit)
                    ? ""
                    : m.hourly_limit
                }
                onChange={(e) =>
                  model({ hourly_limit: e.target.valueAsNumber })
                }
              />
              <label>
                <input
                  type="checkbox"
                  checked={m.hourly_limit === null}
                  onChange={(e) => {
                    if (e.target.checked && m.hourly_limit)
                      lastLimit.current = m.hourly_limit;
                    model({
                      hourly_limit: e.target.checked
                        ? null
                        : (lastLimit.current ?? 240),
                    });
                  }}
                />{" "}
                不限次数
              </label>
            </div>
            <small>
              每小时可发起的模型请求总数。取消此限制后，每分钟的限制仍然生效。
            </small>
          </div>
          {number(
            "每分钟 Token 预算",
            m.token_budget_per_minute,
            (token_budget_per_minute) => model({ token_budget_per_minute }),
            "按估算的文本用量控制请求。Token 是模型处理文本时使用的计量单位。",
          )}
          {number(
            "P0 等待触发（分钟）",
            m.p0_wait_trigger_minutes,
            (p0_wait_trigger_minutes) => model({ p0_wait_trigger_minutes }),
            "最高优先级任务等待达到此时长时，可在开放时段内临时提高并发上限。",
          )}
          {number(
            "紧急并发上限",
            m.peak_emergency_cap,
            (peak_emergency_cap) => model({ peak_emergency_cap }),
            "仅内置策略可紧急扩容，仍受全局上限限制。设为 0 可关闭，自定义时段始终按 Worker 配置执行。",
          )}
        </fieldset>
      </details>
      <details className={p.fold}>
        <summary>
          优先级规则 <small>各优先级的时效目标</small>
        </summary>
        <Rules c={c} />
      </details>
    </>
  );
}

const priorities: Record<string, string> = {
  P0: "Agent 查询时，用户还没有画像。",
  P1: "Agent 查询时，已有画像对应的数据发生了变化。",
  P2: "近期使用过 Agent 的用户有新变化。",
  P3: "用户有重要行为或其他常规数据变更。",
  P4: "用户产生了可合并处理的浏览行为。",
  P5: "为回溯期内活跃的用户首次生成画像。",
  P6: "为回溯期内没有活跃记录的其他员工补齐画像。",
};
function Rules({ c }: { c: Config }) {
  const { scheduler } = c;
  const rows = Object.entries(scheduler.deadlines_minutes)
    .sort(([a], [b]) => a.localeCompare(b))
    .map(
      ([k, v]) =>
        [
          k,
          v === null
            ? "按需处理"
            : v % 1440 === 0
              ? v / 1440 + " 天"
              : v % 60 === 0
                ? v / 60 + " 小时"
                : v + " 分钟",
          priorities[k],
        ] as const,
    );
  return (
    <div className={p.group}>
      <small>
        以下规则由系统配置，仅供查看。时效目标从任务首次待处理或触发查询时算起。实际耗时受时段和可用额度影响。“按需处理”没有固定期限。
      </small>
      <dl>
        {rows.map(([label, value, hint]) => (
          <div key={label} className={p.rule}>
            <dt>{label}</dt>
            <dd>{value}</dd>
            <dd>
              <small>{hint}</small>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export default function PolicyPage() {
  const [snap, setSnap] = useState<Snapshot>(),
    [draft, setDraft] = useState<Config>(),
    [restore, setRestore] = useState<number>(),
    [showRuntime, setRuntime] = useState(false),
    [problem, setProblem] = useState(""),
    [notice, setNotice] = useState(""),
    [busy, setBusy] = useState(false),
    [tick, setTick] = useState(0);
  const [drawer, setDrawer] = useState<Drawer>();
  const top = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (draft || busy || drawer) return;
    const controller = new AbortController();
    async function load() {
      try {
        const { data } = await api.get<Snapshot>(url, {
          signal: controller.signal,
          timeout: 12000,
        });
        if (!controller.signal.aborted) {
          setSnap(withSourceDefaults(data));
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
  }, [draft, busy, tick, drawer]);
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
  const restoring = restore !== undefined;
  const readOnly = showRuntime || restoring;
  function edit(next: Config) {
    setNotice("");
    setProblem("");
    setDraft(next);
  }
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
    setDrawer(undefined);
    setRestore(version);
    setRuntime(false);
    setNotice("");
    setProblem("");
    top.current?.scrollIntoView({ block: "start" });
  }
  const stopped = currentMode(c) === "stop";
  function openDrawer(id: RunMode) {
    const initial = { ...selectMode(c, id), active_mode: id };
    setProblem("");
    const applyDefaults =
      id === "launch" && !readOnly && initial.daily.mode !== "custom";
    setDrawer({
      id,
      initial,
      value: applyDefaults ? launchDefaults(initial) : initial,
    });
  }
  function submitDrawer() {
    if (!drawer) return;
    const { id, value } = drawer;
    const next =
      id === "stop" || id === currentMode(c)
        ? value
        : {
            ...c,
            mode_settings: { ...c.mode_settings, [id]: settings(value) },
          };
    if (draft && id !== "stop" && id !== currentMode(c)) {
      edit(next);
      setDrawer(undefined);
      setNotice("参数已加入草稿，请保存当前模式及修改。");
    } else void save(next);
  }
  async function save(next = draft) {
    if (
      !next ||
      !snap ||
      busy ||
      validate(next) ||
      (!diff(stored, next).length && !!revision)
    )
      return;
    setBusy(true);
    setProblem("");
    try {
      const { data } = await api.put<{ revision: number }>(
        url,
        {
          revision,
          fingerprint: snap.fingerprint,
          ...(restore === undefined ? { config: next } : { restore }),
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
        {!draft && (
          <button onClick={() => setTick(tick + 1)}>
            <RefreshCw size={15} />
            刷新
          </button>
        )}
      </div>
      {draft && (
        <section className={p.save} aria-label="保存调度策略">
          <div className={s.row}>
            <h2 role="status">
              <AlertCircle size={21} aria-hidden="true" />
              {restoring
                ? "恢复后将生成新版本"
                : changes.length
                  ? `有 ${changes.length} 项修改尚未保存`
                  : revision
                    ? "设置与已保存版本相同"
                    : "首次发布 · 保留当前参数"}
            </h2>
            <div className={p.saveActions}>
              <button disabled={busy} onClick={() => begin()}>
                {restoring ? "取消恢复" : "取消修改"}
              </button>
              <button
                className={p.primary}
                disabled={busy || !!error || (!changes.length && !!revision)}
                onClick={() => void save()}
              >
                <Save size={18} aria-hidden="true" />
                {busy
                  ? "保存中…"
                  : restoring
                    ? "确认恢复"
                    : revision
                      ? stopped
                        ? "保存并停止"
                        : "保存设置"
                      : "确认发布到数据库"}
              </button>
            </div>
          </div>
          {error && (
            <p role="alert" className={s.warn}>
              {error}
            </p>
          )}
          {notice && <small>{notice}</small>}
          {problem && (
            <p role="alert" className={s.warn}>
              {problem}
            </p>
          )}
          {!revision && (
            <p className={s.warn}>
              首次发布后，调度器将从数据库读取策略，后续修改本地配置文件将不再生效。
            </p>
          )}
          {!error && changes.length > 0 && (
            <details open={restoring || undefined}>
              <summary>查看修改前后的值</summary>
              <small>
                保存后需等待调度器加载。已发出的请求不会被强制中断。
              </small>
              {changes.map((line, i) => (
                <div key={i} className={s.item}>
                  {line}
                </div>
              ))}
            </details>
          )}
          {c.initialization.batch_id !== stored.initialization.batch_id && (
            <p className={s.warn}>恢复此版本可能重新筛选尚未生成画像的用户。</p>
          )}
        </section>
      )}
      {notice && !draft && (
        <p role="status" className={s.strip}>
          {notice}
        </p>
      )}
      <section>
        <div className={s.row}>
          <h2>当前运行状态</h2>
          {r && !draft && (
            <button
              onClick={() => {
                setRuntime(!showRuntime);
              }}
            >
              {showRuntime ? "返回配置" : "查看上次运行值"}
            </button>
          )}
        </div>
        <div className={p.stats}>
          <div>
            <small>调度器</small>
            <b className={!r?.fresh || r.error ? s.warn : undefined}>
              {!r
                ? "暂无心跳记录"
                : !r.fresh
                  ? "心跳已过期"
                  : r.error
                    ? "加载出错"
                    : "心跳正常"}
            </b>
          </div>
          <div>
            <small>上次加载的运行模式</small>
            <b>{r ? runModeName(r.config) : "暂无记录"}</b>
          </div>
          <div>
            <small>上次加载版本</small>
            <b>
              {r ? (r.revision ? "v" + r.revision : "本地文件") : "暂无记录"}
            </b>
          </div>
          <div>
            <small>上次加载时间</small>
            <b>{r ? stamp(r.at) : "暂无记录"}</b>
          </div>
        </div>
        <small>
          {revision ? "已保存 v" + revision : "本地配置尚未发布到数据库"} ·{" "}
          {r?.fresh
            ? status
            : "暂时无法确认当前生效的策略，请检查调度器是否运行。"}
        </small>
        {overrides.length > 0 && (
          <p className={s.warn}>
            环境变量优先，以下字段可能被覆盖：{overrides.join("、")}
          </p>
        )}
      </section>
      <section>
        <div className={s.row}>
          <h2>运行模式与参数</h2>
          <b className={p.badge}>
            {restoring
              ? `准备恢复 v${restore} · 只读`
              : showRuntime
                ? "上次运行值 · 只读"
                : draft
                  ? "预览"
                  : "当前配置"}{" "}
            · {runModeName(c)}
          </b>
        </div>
        <small>
          {readOnly
            ? "只读视图，可查看各模式的参数。"
            : "点击卡片预览，保存后切换模式。点击“修改”可在右侧调整参数。"}
        </small>
        <div className={p.options}>
          {runModes.map(([id, description]) => {
            const selected = currentMode(c) === id;
            return (
              <div
                key={id}
                className={p.modeCard}
                data-selected={selected}
                data-mode={id}
              >
                <button
                  className={p.choose}
                  disabled={readOnly || busy}
                  aria-pressed={selected}
                  onClick={() => {
                    if (!selected) edit(selectMode(c, id));
                  }}
                >
                  <b>{modeNames[id]}</b>
                  <small>{description}</small>
                </button>
                <button
                  className={p.modify}
                  disabled={busy}
                  aria-label={(readOnly ? "查看" : "修改") + modeNames[id]}
                  onClick={() => openDrawer(id)}
                >
                  <Pencil size={13} />
                  {readOnly ? "查看" : "修改"}
                </button>
              </div>
            );
          })}
        </div>
        <ModePreview c={drawer?.value ?? c} editing={!!drawer && !readOnly} />
      </section>
      {drawer && (
        <ModeDrawer
          key={drawer.id}
          id={drawer.id}
          initial={drawer.initial}
          config={drawer.value}
          edit={(value) => setDrawer({ ...drawer, value })}
          active={currentMode(c) === drawer.id}
          switching={
            currentMode(c) === drawer.id && currentMode(stored) !== drawer.id
          }
          readOnly={readOnly}
          busy={busy}
          problem={problem}
          first={!revision}
          close={() => setDrawer(undefined)}
          submit={submitDrawer}
        />
      )}
      <section>
        <h2>版本与发布管理</h2>
        <details className={p.fold}>
          <summary>配置来源与加载详情</summary>
          <p>
            {revision ? "数据库 v" + revision : "本地配置文件"} · 调度器每{" "}
            {stored.scheduler.reload_seconds} 秒检查一次配置。{status}
          </p>
          {r?.error && !r.fresh && <p className={s.warn}>{r.error}</p>}
          {!revision && !draft && !showRuntime && (
            <button onClick={() => begin(stored)}>准备发布当前设置</button>
          )}
        </details>
        <details className={p.fold}>
          <summary>
            <History size={15} style={{ display: "inline" }} /> 版本历史（
            {snap.history.length}）
          </summary>
          {!snap.history.length && <p>首次发布时将自动保留原始文件配置。</p>}
          {snap.history.map((v) => (
            <div className={s.item} key={v.revision}>
              <div className={s.row}>
                <b>
                  v{v.revision}　{stamp(v.at)}　{v.actor}
                  {v.restored_from !== null && " · 回滚自 v" + v.restored_from}
                </b>
                {v.revision === revision ? (
                  <small>当前版本</small>
                ) : (
                  <button
                    disabled={!!draft || busy}
                    onClick={() => begin(v.config, v.revision)}
                  >
                    比较并回滚
                  </button>
                )}
              </div>
            </div>
          ))}
        </details>
      </section>
      {problem && !draft && (
        <p role="alert" className={s.warn}>
          {problem}
        </p>
      )}
    </main>
  );
}

export const names = {
  bootstrap: "默认时段",
  fast: "及时更新",
  balanced: "均衡更新",
  offpeak: "错峰更新",
  custom: "自定义",
};
export type Mode = keyof typeof names;
export type Slot = {
  days: number[];
  start: string;
  end: string;
  workers: number;
  concurrency: number;
  enabled: boolean;
};
export type Plan = { mode: Mode; enabled: boolean; custom: Slot[] };
export type Config = {
  active_mode?: RunMode | null;
  mode_settings?: Partial<Record<RunMode, Settings>>;
  timezone: string;
  boundaries: number[];
  presets: Record<
    string,
    {
      caps: number[];
      weekend: number;
      merge_minutes: number;
      weekday_urgent_only: string[];
    }
  >;
  model: {
    max_concurrency: number;
    uid_limit_10m: number;
    hourly_limit: number | null;
    minute_limit: number;
    token_budget_per_minute: number;
    peak_emergency_cap: number;
    p0_wait_trigger_minutes: number;
  };
  initialization: Plan & {
    batch_id: string;
    lookback_days: number;
    include_other_employees: boolean;
  };
  daily: Plan & {
    scan_minutes: number;
    source_workers: number;
    users_per_worker: number;
    recent_agent_hours: number;
    agent_boost: boolean;
    custom_merge_minutes: number;
    max_merge_minutes: number;
  };
  scheduler: {
    reload_seconds: number;
    share_percent: Record<string, Record<string, number>>;
    deadlines_minutes: Record<string, number | null>;
  };
};
export type Version = {
  config: Config;
  revision: number;
  at: number;
  actor: string;
  restored_from: number | null;
};
export type Snapshot = {
  revision: number;
  fingerprint: string;
  config: Config;
  effective: Config;
  history: Version[];
  overrides: string[];
  runtime: null | {
    revision: number;
    at: number;
    config: Config;
    error: string | null;
    fresh: boolean;
    overrides: string[];
  };
};
export const sourceDefaults = {
  scan_minutes: 10,
  source_workers: 5,
  users_per_worker: 100,
} as const;

// Older snapshots predate the per-worker limits. Normalize before comparison
// so opening a saved or historical mode never creates a spurious draft.
export function withSourceDefaults(snapshot: Snapshot): Snapshot {
  function fill({ daily, initialization }: Settings) {
    for (const plan of [daily, initialization]) {
      for (const slot of plan.custom) slot.workers ??= 1;
    }
    for (const key of Object.keys(
      sourceDefaults,
    ) as (keyof typeof sourceDefaults)[]) {
      daily[key] ??= sourceDefaults[key];
    }
  }
  function normalize(config: Config) {
    fill(config);
    for (const mode of Object.values(config.mode_settings ?? {})) fill(mode);
  }
  normalize(snapshot.config);
  if (snapshot.effective) normalize(snapshot.effective);
  if (snapshot.runtime) normalize(snapshot.runtime.config);
  for (const version of snapshot.history) normalize(version.config);
  return snapshot;
}

export const week = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
export const sections = {
  initialization: "用户范围",
  daily: "同步设置",
  model: "全局资源",
};
export const minutes = (t: string) =>
  /^([01]\d|2[0-3]):[0-5]\d$|^24:00$/.test(t)
    ? Number(t.slice(0, 2)) * 60 + Number(t.slice(3))
    : NaN;
export const clock = (m: number) =>
  String(Math.floor(m / 60)).padStart(2, "0") +
  ":" +
  String(m % 60).padStart(2, "0");
// A legacy policy may have only the initialization queue enabled.
export function modelPlanKey(c: Config) {
  return c.daily.enabled ? "daily" : "initialization";
}
export function slots(c: Config, p: Plan): Slot[] {
  if (p.mode === "custom") return p.custom;
  const preset = c.presets[p.mode];
  const rows: Slot[] = [];
  preset.caps.forEach((concurrency, i) => {
    const last = rows[rows.length - 1];
    if (last && last.concurrency === concurrency)
      last.end = clock(c.boundaries[i + 1]);
    else
      rows.push({
        days: [1, 2, 3, 4, 5],
        start: clock(c.boundaries[i]),
        end: clock(c.boundaries[i + 1]),
        workers: 1,
        concurrency,
        enabled: true,
      });
  });
  return [
    ...rows,
    {
      days: [6, 7],
      start: "00:00",
      end: "24:00",
      workers: 1,
      concurrency: preset.weekend,
      enabled: true,
    },
  ];
}
export function schedule(c: Config, p: Plan, day: number) {
  const out: {
    a: number;
    b: number;
    cap: number;
    workers: number;
    concurrency: number;
    requested: number;
    urgent: boolean;
  }[] = [];
  let tail = 0;
  const urgent = c.presets[p.mode]?.weekday_urgent_only || [];
  if (p.enabled)
    for (const w of slots(c, p)
      .filter((w) => w.enabled && w.days.includes(day))
      .sort((a, b) => a.start.localeCompare(b.start))) {
      const a = minutes(w.start),
        b = minutes(w.end);
      if (a > tail)
        out.push({
          a: tail,
          b: a,
          cap: 0,
          workers: 0,
          concurrency: 0,
          requested: 0,
          urgent: false,
        });
      out.push({
        a,
        b,
        workers: w.workers,
        concurrency: w.concurrency,
        requested: w.workers * w.concurrency,
        cap: Math.min(w.workers * w.concurrency, c.model.max_concurrency),
        urgent:
          day <= 5 &&
          urgent.some((range) => {
            const [lo, hi] = range.split("-").map(minutes);
            return lo <= a && a < hi;
          }),
      });
      tail = b;
    }
  if (tail < 1440)
    out.push({
      a: tail,
      b: 1440,
      cap: 0,
      workers: 0,
      concurrency: 0,
      requested: 0,
      urgent: false,
    });
  return out;
}
export function validate(c: Config) {
  if (
    c.active_mode === "custom" &&
    !c.initialization.enabled &&
    !c.daily.enabled
  )
    return "请至少启用一项计划。如需全部暂停，请选择一键停止。";
  const int = (v: number, min = 1, max = Number.MAX_SAFE_INTEGER) =>
    Number.isInteger(v) && v >= min && v <= max;
  if (
    !int(c.daily.source_workers, 1, 64) ||
    !int(c.daily.users_per_worker, 1, 10000) ||
    !int(c.daily.scan_minutes)
  )
    return "同步间隔须为正整数，Worker 数为 1–64，每个 Worker 处理 1–10000 人。";
  if (
    !int(c.model.max_concurrency, 1, 64) ||
    !int(c.model.peak_emergency_cap, 0, 64)
  )
    return "全局并发应为 1–64，紧急并发应为 0–64。";
  if (
    !c.initialization.batch_id.trim() ||
    c.initialization.batch_id.length > 100
  )
    return "批次标识应为 1–100 个字符。";
  if (
    [
      c.initialization.lookback_days,
      c.daily.scan_minutes,
      c.daily.recent_agent_hours,
      c.daily.custom_merge_minutes,
      c.daily.max_merge_minutes,
      c.model.p0_wait_trigger_minutes,
      c.model.hourly_limit ?? 1,
      c.model.minute_limit,
      c.model.token_budget_per_minute,
      c.model.uid_limit_10m,
    ].some((v) => !int(v))
  )
    return "时间和调用额度须为正整数。";
  for (const k of ["initialization", "daily"] as const) {
    const rows = c[k].custom;
    if (rows.length > 100) return "每个计划最多 100 个时段。";
    for (const [i, w] of rows.entries()) {
      const label = sections[k] + "第 " + (i + 1) + " 行";
      if (!w.days.length) return label + "至少选择一天。";
      if (!(minutes(w.start) < minutes(w.end)))
        return label + "时间须为 HH:mm，结束晚于开始，跨午夜请分两段。";
      if (!int(w.workers, 1, 64)) return label + "Worker 数须为 1–64 的整数。";
      if (!int(w.concurrency, 0, 64))
        return label + "每个 Worker 的并发数须为 0–64 的整数。";
      if (w.workers * w.concurrency > 64)
        return label + "Worker 数 × 单个 Worker 并发数不能超过 64。";
      for (const z of rows.slice(0, i))
        if (
          w.enabled &&
          z.enabled &&
          z.days.some((d) => w.days.includes(d)) &&
          w.start < z.end &&
          w.end > z.start
        )
          return label + "与前面的时段重叠。";
    }
  }
  return "";
}
const labels: Record<string, string> = {
  mode: "模式",
  enabled: "启用",
  batch_id: "批次标识",
  lookback_days: "回溯天数",
  include_other_employees: "其他员工",
  scan_minutes: "原始数据同步间隔（分钟）",
  source_workers: "原始数据 Worker 数",
  users_per_worker: "每个 Worker 的用户上限",
  agent_boost: "Agent 提权",
  custom_merge_minutes: "自定义合并（分钟）",
  max_merge_minutes: "最长合并（分钟）",
  recent_agent_hours: "近期活跃（小时）",
  max_concurrency: "全局并发",
  uid_limit_10m: "每 10 分钟 UID 上限",
  hourly_limit: "每小时调用",
  minute_limit: "每分钟调用",
  token_budget_per_minute: "每分钟 Token 预算",
  peak_emergency_cap: "紧急并发",
  p0_wait_trigger_minutes: "P0 触发时间（分钟）",
};
const show = (v: unknown) =>
  v === null
    ? "不限"
    : typeof v === "boolean"
      ? v
        ? "是"
        : "否"
      : names[v as Mode] || String(v);
export function diff(old: Config, c: Config) {
  const lines: string[] = [];
  if (currentMode(old) !== currentMode(c))
    lines.push(
      "运行模式　" +
        modeNames[currentMode(old)] +
        " → " +
        modeNames[currentMode(c)],
    );
  for (const key of Object.keys(modeNames) as RunMode[]) {
    if (
      key !== currentMode(c) &&
      key !== currentMode(old) &&
      JSON.stringify(old.mode_settings?.[key]) !==
        JSON.stringify(c.mode_settings?.[key])
    )
      lines.push(modeNames[key] + " · 已修改模式参数");
  }
  for (const key of Object.keys(sections) as (keyof typeof sections)[]) {
    const prev: Record<string, unknown> = old[key];
    for (const [k, v] of Object.entries(c[key])) {
      if (
        key === "initialization" &&
        c.daily.enabled &&
        (k === "mode" || k === "custom")
      )
        continue;
      if (k === "custom") {
        const describe = (r: Slot) =>
          r.days.map((n) => week[n - 1]).join("、") +
          " " +
          r.start +
          "–" +
          r.end +
          " " +
          r.workers +
          " 个 Worker × 每个并发 " +
          r.concurrency +
          (r.enabled ? "" : "（停用）");
        const a = (prev.custom as Slot[]).map(describe),
          b = (v as Slot[]).map(describe);
        for (const r of a)
          if (!b.includes(r)) lines.push(sections[key] + " · 移除 " + r);
        for (const r of b)
          if (!a.includes(r)) lines.push(sections[key] + " · 添加 " + r);
      } else if (prev[k] !== v)
        lines.push(
          sections[key] +
            " · " +
            labels[k] +
            "　" +
            show(prev[k]) +
            " → " +
            show(v),
        );
    }
  }
  return lines;
}
export const modeNames = {
  launch: "首次上线",
  stable: "稳定运行",
  stop: "一键停止",
  custom: "自定义",
} as const;
export type RunMode = keyof typeof modeNames;
type Settings = Pick<Config, "daily" | "initialization" | "model">;
export function currentMode(c: Config): RunMode {
  if (!c.daily.enabled && !c.initialization.enabled) return "stop";
  if (c.active_mode) return c.active_mode;
  if (!c.daily.enabled || c.daily.mode === "custom") return "custom";
  if (!c.initialization.enabled) return "stable";
  return c.initialization.mode === "bootstrap" ? "launch" : "custom";
}
export function settings(c: Config): Settings {
  return { daily: c.daily, initialization: c.initialization, model: c.model };
}
export function launchDefaults(c: Config): Config {
  const weekdays = [1, 2, 3, 4, 5];
  const slot = (
    start: string,
    end: string,
    concurrency: number,
    days = weekdays,
  ): Slot => ({ days, start, end, workers: 5, concurrency, enabled: true });
  return {
    ...c,
    model: { ...c.model, max_concurrency: 50 },
    daily: {
      ...c.daily,
      mode: "custom",
      custom_merge_minutes:
        c.presets[c.daily.mode]?.merge_minutes ?? c.daily.custom_merge_minutes,
      custom: [
        slot("00:00", "09:00", 6),
        slot("09:00", "18:00", 2),
        slot("18:00", "24:00", 6),
        slot("00:00", "24:00", 10, [6, 7]),
      ],
    },
  };
}
export function selectMode(c: Config, mode: RunMode): Config {
  const from = currentMode(c);
  if (from === mode) return c;
  const bank = { ...c.mode_settings };
  if (from !== "stop") bank[from] = settings(c);
  const saved = bank[mode];
  delete bank[mode];
  const next = { ...c, active_mode: mode, mode_settings: bank };
  if (saved && mode !== "stop") return { ...next, ...saved };
  const result: Config = {
    ...next,
    initialization: {
      ...c.initialization,
      enabled:
        mode === "launch" || (mode === "custom" && c.initialization.enabled),
      mode: mode === "launch" ? "bootstrap" : c.initialization.mode,
    },
    daily: {
      ...c.daily,
      enabled: mode !== "stop",
      mode:
        mode === "custom"
          ? "custom"
          : mode === "stop"
            ? c.daily.mode
            : mode === "launch" || c.daily.mode === "custom"
              ? "balanced"
              : c.daily.mode,
    },
  };
  if (mode === "launch") return launchDefaults(result);
  if (
    mode === "stable" &&
    (from === "launch" || (from === "stop" && bank.launch))
  ) {
    result.model = { ...result.model, max_concurrency: 2 };
  }
  return result;
}

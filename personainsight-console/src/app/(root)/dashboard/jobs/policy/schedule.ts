export const names = {
  bootstrap: "首次初始化",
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
  concurrency: number;
  enabled: boolean;
};
export type Plan = { mode: Mode; enabled: boolean; custom: Slot[] };
export type Config = {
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
export const week = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"];
export const sections = {
  initialization: "首次初始化",
  daily: "日常更新",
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
      concurrency: preset.weekend,
      enabled: true,
    },
  ];
}
export function schedule(c: Config, p: Plan, day: number) {
  const out: { a: number; b: number; cap: number; urgent: boolean }[] = [];
  let tail = 0;
  const urgent = c.presets[p.mode]?.weekday_urgent_only || [];
  if (p.enabled)
    for (const w of slots(c, p)
      .filter((w) => w.enabled && w.days.includes(day))
      .sort((a, b) => a.start.localeCompare(b.start))) {
      const a = minutes(w.start),
        b = minutes(w.end);
      if (a > tail) out.push({ a: tail, b: a, cap: 0, urgent: false });
      out.push({
        a,
        b,
        cap: Math.min(w.concurrency, c.model.max_concurrency),
        urgent:
          day <= 5 &&
          urgent.some((range) => {
            const [lo, hi] = range.split("-").map(minutes);
            return lo <= a && a < hi;
          }),
      });
      tail = b;
    }
  if (tail < 1440) out.push({ a: tail, b: 1440, cap: 0, urgent: false });
  return out;
}
export function validate(c: Config) {
  const int = (v: number, min = 1, max = Number.MAX_SAFE_INTEGER) =>
    Number.isInteger(v) && v >= min && v <= max;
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
      if (!int(w.concurrency, 0, 64)) return label + "并发须为 0–64 的整数。";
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
  scan_minutes: "扫描间隔（分钟）",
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
  for (const key of Object.keys(sections) as (keyof typeof sections)[]) {
    const prev: Record<string, unknown> = old[key];
    for (const [k, v] of Object.entries(c[key])) {
      if (k === "custom") {
        const describe = (r: Slot) =>
          r.days.map((n) => week[n - 1]).join("、") +
          " " +
          r.start +
          "–" +
          r.end +
          " 并发 " +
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

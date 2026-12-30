"use client";
import { userLabel } from "./user-label";

import { useEffect, useState } from "react";
import {
  Award,
  BriefcaseBusiness,
  CalendarCheck,
  ChevronDown,
  ChevronRight,
  Compass,
  GraduationCap,
  UserRound,
} from "lucide-react";
import { api } from "@/utils/api";
import type { Info } from "./site-console";
import styles from "./user-archive.module.css";

const groups = [
  {
    title: "专业能力",
    icon: GraduationCap,
    sources: ["擅长领域", "接口专家领域"],
  },
  {
    title: "技术关注",
    icon: Compass,
    sources: ["关注的技术要素", "关注的学术领域", "订阅品牌/技术方向"],
  },
  { title: "活动报名", icon: CalendarCheck, sources: ["报名"] },
  {
    title: "参与项目",
    icon: BriefcaseBusiness,
    sources: [
      "加入的会战/突击队",
      "难题揭榜",
      "根技术领军/成员",
      "技术要素Owner",
      "技术货架负责人",
    ],
  },
  { title: "荣誉与成果", icon: Award, sources: ["火花奖", "创新先锋"] },
];
type Open = (view: string, id: string) => void;
type RecordItem = { id: string; kind: string; body: Record<string, string> };
const pageSize = 5;

function Records({
  uid,
  sources,
  open,
}: {
  uid: string;
  sources: string[];
  open: Open;
}) {
  const [offset, setOffset] = useState(0);
  const [data, setData] = useState<{ count: number; results: RecordItem[] }>();
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    const ctrl = new AbortController();
    const params = new URLSearchParams({
      view: "sources",
      uid,
      state: "active",
      clock: "event_at",
      offset: String(offset),
      limit: String(pageSize),
    });
    sources.forEach((s) => params.append("source", s));
    setFailed(false);
    setData(undefined);
    api
      .get("/site/console/records", { params, signal: ctrl.signal })
      .then(({ data }) => setData(data))
      .catch(() => {
        if (!ctrl.signal.aborted) setFailed(true);
      });
    return () => ctrl.abort();
  }, [uid, sources, offset]);
  if (failed) return <p role="alert">读取失败，请刷新后重试。</p>;
  if (!data) return <p role="status">正在读取记录…</p>;
  if (!data.count) return <p>暂无有效记录。</p>;
  return (
    <>
      {data.results.map(({ id, kind, body: b }) => {
        const title =
          (kind === "报名" && b.activity) ||
          b.brand ||
          b.skill ||
          b.domain ||
          b.subfield ||
          b.subject ||
          b.challenge ||
          b.root ||
          b.element ||
          b.shelf ||
          b.team ||
          b.topic ||
          kind;
        const summary = [
          b.project,
          b.level,
          b.role,
          b.stage,
          b.outcome,
          b.participation,
          b.status,
          b.evidence ||
            b.detail ||
            b.focus ||
            b.reason ||
            b.contribution ||
            b.request ||
            b.deliverable ||
            (kind !== "报名" && b.activity) ||
            b.asset,
        ]
          .filter(Boolean)
          .join(" · ");
        return (
          <button
            className={styles.record}
            key={id}
            onClick={() => open("sources", id)}
          >
            <div>
              <strong>{title}</strong>
              <small>
                {kind} · {b.date_source ? "快照日期 " : ""}
                {b.occurred_at?.slice(0, 10)}
              </small>
              {summary && <p>{summary}</p>}
            </div>
            <ChevronRight />
          </button>
        );
      })}
      <footer>
        共 {data.count} 条有效记录
        {data.count > pageSize && (
          <>
            <button
              disabled={!offset}
              onClick={() => setOffset(offset - pageSize)}
            >
              上一页
            </button>
            <span>
              {offset / pageSize + 1} / {Math.ceil(data.count / pageSize)}
            </span>
            <button
              disabled={offset + pageSize >= data.count}
              onClick={() => setOffset(offset + pageSize)}
            >
              下一页
            </button>
          </>
        )}
      </footer>
    </>
  );
}

export function Identity({ info, open }: { info: Info; open: Open }) {
  const identity = info.identity;
  const fields = [
    ["用户", userLabel(identity)],
    ...(identity.employee_id &&
    identity.employee_id !== info.uid &&
    identity.employee_id !== identity.w3id
      ? [["工号", identity.employee_id]]
      : []),
    ["所属部门", identity.department],
    ["岗位", identity.role],
    ["认证角色", identity.verified_role],
  ];
  return (
    <section className={styles.archive}>
      <div className={styles.identity}>
        <header>
          <span>
            <UserRound />
          </span>
          <h2>基本信息</h2>
          {Object.keys(identity).length > 0 && (
            <button onClick={() => open("archive", "profile:P01:v1")}>
              查看原始记录 <ChevronRight />
            </button>
          )}
        </header>
        {Object.keys(identity).length ? (
          <dl>
            {fields.map(([k, v]) => (
              <div key={k}>
                <dt>{k}</dt>
                <dd>{v || "未提供"}</dd>
              </div>
            ))}
          </dl>
        ) : (
          <p>该用户暂无可见的基本信息。</p>
        )}
      </div>
    </section>
  );
}

export function UserArchive({ info, open }: { info: Info; open: Open }) {
  const [expanded, setExpanded] = useState("");
  return (
    <section className={styles.archive}>
      <div className={styles.heading}>
        <h2>用户档案</h2>
        <small>截至 {info.as_of.slice(0, 10)}</small>
      </div>
      <div className={styles.groups}>
        {groups.map(({ title, icon: Icon, sources }) => {
          const active = expanded === title;
          return (
            <section key={title}>
              <button
                className={styles.toggle}
                aria-expanded={active}
                onClick={() => setExpanded(active ? "" : title)}
              >
                <Icon />
                <strong>{title}</strong>
                <small>{sources.join("、")}</small>
                <span>
                  {active ? "收起" : "查看详情"}
                  <ChevronDown />
                </span>
              </button>
              {active && (
                <div className={styles.detail}>
                  <Records uid={info.uid} sources={sources} open={open} />
                </div>
              )}
            </section>
          );
        })}
      </div>
    </section>
  );
}

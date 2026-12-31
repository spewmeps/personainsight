"use client";

import Image from "next/image";
import { usePathname } from "next/navigation";
import { useState } from "react";
import { BookOpenCheck, ZoomIn } from "lucide-react";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
} from "@/components/ui/dialog";
import { groups } from "./main-nav";
import { articles } from "./guide-content";

function GuideArticle({ current }: { current: string }) {
  const [selected, setSelected] = useState(current);
  const topics = groups.flatMap(([, items]) =>
    items.map(([label, path]) => ({ label, path })),
  );
  const { label, path } =
    selected === "memories"
      ? { label: "记忆索引", path: "memories" as const }
      : (topics.find((t) => t.path === selected) ?? topics[0]);
  const { purpose, steps, fields } = articles[path];
  const src = "/images/guide/" + path.replace("/", "-") + ".png";
  return (
    <>
      <header className="flex flex-wrap items-center gap-4 border-b border-memBorder-primary py-4 pl-6 pr-12">
        <DialogTitle className="flex items-center gap-2 text-lg font-semibold">
          <BookOpenCheck className="size-5 text-teal-600" />
          使用指导
        </DialogTitle>
        <select
          aria-label="选择指导栏目"
          value={path}
          onChange={(e) => setSelected(e.target.value)}
          className="rounded-md border border-memBorder-primary bg-surface-default-primary px-3 py-2 text-sm"
        >
          {groups.map(([name, items]) => (
            <optgroup key={name} label={name}>
              {items.map(([title, id]) => (
                <option key={id} value={id}>
                  {title}
                </option>
              ))}
              {name === "系统管理" && (
                <option value="memories">记忆索引</option>
              )}
            </optgroup>
          ))}
        </select>
      </header>
      <div key={path} className="overflow-y-auto p-6 text-sm leading-6">
        <h2 className="text-2xl font-bold">{label}</h2>
        <DialogDescription className="mt-2 text-sm text-onSurface-default-secondary">
          {purpose}
        </DialogDescription>
        <div className="mt-5 grid items-start gap-6 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
          <Dialog>
            <DialogTrigger
              className="group overflow-hidden rounded-xl border border-memBorder-primary hover:border-teal-600"
              aria-label={"放大" + label + "截图"}
            >
              <Image
                unoptimized
                src={src}
                width={1540}
                height={700}
                className="h-auto w-full cursor-zoom-in"
                alt={label + "页面示例"}
              />
              <span className="flex items-center justify-between border-t border-memBorder-primary px-3 py-2 text-xs text-onSurface-default-secondary">
                页面截图 · 示例数据
                <span className="flex items-center gap-1 text-teal-700 dark:text-teal-400">
                  <ZoomIn className="size-4" />
                  放大查看
                </span>
              </span>
            </DialogTrigger>
            <DialogContent
              className="max-h-[94dvh] max-w-[96vw] grid-rows-[auto_minmax(0,1fr)] p-3"
              aria-describedby={undefined}
            >
              <DialogTitle className="pl-2 text-base">
                {label} · 页面截图
              </DialogTitle>
              <div className="overflow-auto">
                <Image
                  unoptimized
                  src={src}
                  width={1540}
                  height={700}
                  className="h-auto w-full min-w-[960px]"
                  alt={label + "页面示例"}
                />
              </div>
            </DialogContent>
          </Dialog>
          <section>
            <h3 className="mb-3 text-base font-semibold">操作步骤</h3>
            <ol className="space-y-3">
              {steps.map((step, i) => (
                <li className="flex gap-3" key={step}>
                  <span className="size-6 shrink-0 rounded-full bg-teal-50 text-center font-semibold text-teal-800">
                    {i + 1}
                  </span>
                  {step}
                </li>
              ))}
            </ol>
          </section>
        </div>
        <h3 className="mb-3 mt-6 text-base font-semibold">字段说明</h3>
        <dl className="divide-y divide-memBorder-primary overflow-hidden rounded-xl border border-memBorder-primary">
          {Object.entries(fields).map(([name, detail]) => (
            <div key={name} className="grid sm:grid-cols-[28%_1fr]">
              <dt className="bg-teal-50/60 px-4 py-3 font-semibold dark:bg-teal-900/20">
                {name}
              </dt>
              <dd className="px-4 py-3">{detail}</dd>
            </div>
          ))}
        </dl>
      </div>
    </>
  );
}

export default function UsageGuide({ collapsed }: { collapsed: boolean }) {
  const path = usePathname().replace(/^\/dashboard\//, "");
  return (
    <Dialog>
      <div className="mx-3 shrink-0 border-t border-memBorder-primary py-2">
        <DialogTrigger
          aria-label="使用指导"
          title="使用指导"
          className={
            "flex w-full items-center gap-2 rounded-md py-2 text-xs font-semibold hover:bg-surface-default-secondary-hover " +
            (collapsed ? "justify-center" : "px-2")
          }
        >
          <BookOpenCheck className="size-4 shrink-0" />
          {!collapsed && "使用指导"}
        </DialogTrigger>
      </div>
      <DialogContent className="max-h-[90dvh] w-[94vw] max-w-5xl grid-rows-[auto_minmax(0,1fr)] gap-0 overflow-hidden p-0">
        <GuideArticle current={path} />
      </DialogContent>
    </Dialog>
  );
}

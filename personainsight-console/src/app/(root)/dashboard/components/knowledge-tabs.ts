import { Database, Brain, Layers, BookOpen } from "lucide-react";

export const tabs = [
  {
    level: "source",
    path: "sources",
    label: "实时记录",
    unit: "类来源",
    desc: "网站记录了什么？",
    icon: Database,
  },
  {
    level: "memory",
    path: "notes",
    label: "用户记忆",
    unit: "类记忆",
    desc: "用户明确表达了什么？",
    icon: Brain,
  },
  {
    level: "observation",
    path: "observations",
    label: "行为观察",
    unit: "个观察方向",
    desc: "从行为中能推断出什么？",
    icon: Layers,
  },
  {
    level: "profile",
    path: "profiles",
    label: "用户画像",
    unit: "份心智模型",
    desc: "综合证据，如何理解用户？",
    icon: BookOpen,
  },
] as const;

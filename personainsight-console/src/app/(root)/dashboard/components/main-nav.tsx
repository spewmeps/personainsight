"use client";

import * as React from "react";
import Link from "next/link";
import {
  Activity,
  LayoutDashboard,
  History,
  FileText,
  Brain,
  ListChecks,
  CalendarClock,
  GitCompare,
  Trash2,
  ClipboardList,
  Timer,
  BookOpen,
  ScanEye,
  Database,
  GalleryVerticalEnd,
  KeyRound,
  Settings,
  Users,
  Wrench,
} from "lucide-react";
import { useSelector } from "react-redux";
import { RootState } from "@/store/store";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarRail,
  SidebarGroupLabel,
} from "@/components/ui/sidebar";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";

const groups = [
  [
    "用户中心",
    [
      ["用户总览", "overview", LayoutDashboard],
      ["行为时间线", "timeline", History],
    ],
  ],
  [
    "记忆管理",
    [
      ["原始数据", "sources", Database],
      ["事实记录", "facts", FileText],
      ["用户记忆", "notes", Brain],
      ["行为观察", "observations", ScanEye],
      ["用户画像", "profiles", BookOpen],
    ],
  ],
  [
    "同步与治理",
    [
      ["同步任务", "jobs", ListChecks],
      ["调度策略", "jobs/policy", CalendarClock],
      ["待处理队列", "pending", Timer],
      ["数据变更", "changes", GitCompare],
      ["删除与补偿", "deletions", Trash2],
      ["同步审计", "audits", ClipboardList],
    ],
  ],
  [
    "系统管理",
    [
      ["记忆索引", "memories", GalleryVerticalEnd],
      ["实体管理", "entities", Users],
      ["请求日志", "requests", Activity],
      ["API 密钥", "api-keys", KeyRound],
      ["MCP 工具调试", "tools", Wrench],
      ["模型配置", "configuration", Wrench],
      ["系统设置", "settings", Settings],
    ],
  ],
] as const;

export function MainNav({
  className,
  ...props
}: React.HTMLAttributes<HTMLElement>) {
  const pathname = usePathname();
  const isSidebarCollapsed = useSelector(
    (state: RootState) => state.layout.isSidebarCollapsed,
  );

  return (
    <Sidebar
      collapsible={isSidebarCollapsed ? "icon" : undefined}
      className={cn(className, "border-r-0 w-full mb-0 bg-transparent")}
      {...props}
    >
      <SidebarContent>
        {groups.map(([name, items]) => (
          <SidebarGroup key={name} className="py-1">
            {!isSidebarCollapsed && (
              <SidebarGroupLabel className="text-xs tracking-widest">
                {name}
              </SidebarGroupLabel>
            )}
            <SidebarMenu className="gap-0">
              {items.map(([label, path, Icon]) => {
                const href = "/dashboard/" + path;
                return (
                  <SidebarMenuItem key={path}>
                    <SidebarMenuButton
                      asChild
                      collapsed={isSidebarCollapsed}
                      active={pathname === href}
                      tooltip={isSidebarCollapsed ? label : undefined}
                    >
                      <Link
                        href={href}
                        aria-current={pathname === href ? "page" : undefined}
                        className={cn(
                          "flex items-center w-full",
                          isSidebarCollapsed
                            ? "justify-center mx-auto"
                            : "gap-2",
                          pathname === href && "text-teal-700",
                        )}
                      >
                        <Icon className="size-4 shrink-0" />
                        {!isSidebarCollapsed && <span>{label}</span>}
                      </Link>
                    </SidebarMenuButton>
                  </SidebarMenuItem>
                );
              })}
            </SidebarMenu>
          </SidebarGroup>
        ))}
      </SidebarContent>
      <SidebarRail />
    </Sidebar>
  );
}

"use client";
import { userLabel, type UserIdentity } from "./user-label";

import { useState } from "react";
import { Check, ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import {
  Command,
  CommandEmpty,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";

export default function UserPicker({
  accounts,
  uid,
  onSelect,
  className,
  align = "end",
  allowAll = false,
}: {
  accounts?: (UserIdentity & { uid: string })[];
  uid?: string | null;
  onSelect: (uid: string) => void;
  className?: string;
  allowAll?: boolean;
  align?: "start" | "end";
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const users = new Map(accounts?.map((a) => [a.uid, userLabel(a)]));
  const term = query.trim().toLowerCase();
  const matches = Array.from(users).filter(
    ([id, name]) => id.includes(term) || name.toLowerCase().includes(term),
  );
  if (term) matches.sort(([a], [b]) => Number(b === term) - Number(a === term));

  return (
    <Popover
      open={open}
      onOpenChange={(next) => {
        setOpen(next);
        setQuery("");
      }}
    >
      <PopoverTrigger asChild>
        <Button
          variant="outline"
          type="button"
          className={className}
          aria-label="选择用户"
          disabled={!accounts || (!allowAll && !accounts.length)}
        >
          <span className="truncate">
            {allowAll && uid === ""
              ? "全部用户"
              : accounts?.length === 0
                ? "暂无可选用户"
                : uid
                  ? users.get(uid) || (accounts ? "未命名用户" : "加载中…")
                  : "选择用户"}
          </span>
          <ChevronDown size={16} />
        </Button>
      </PopoverTrigger>
      <PopoverContent align={align} className="p-0">
        <Command shouldFilter={false}>
          <CommandInput
            placeholder="输入姓名或 W3ID"
            aria-label="搜索姓名或 W3ID"
            value={query}
            onValueChange={setQuery}
          />
          <div
            className="px-3 py-2 text-xs text-muted-foreground"
            role="status"
          >
            {term
              ? `找到 ${matches.length} 位用户，共 ${users.size} 位`
              : `共 ${users.size} 位可选用户`}
          </div>
          <CommandList>
            <CommandEmpty>没有匹配的用户，请尝试其他姓名或 W3ID</CommandEmpty>
            {allowAll && !term && (
              <CommandItem
                value="all"
                onSelect={() => {
                  setOpen(false);
                  setQuery("");
                  onSelect("");
                }}
              >
                全部用户
                {uid === "" && (
                  <Check size={16} className="ml-auto" aria-label="已选" />
                )}
              </CommandItem>
            )}
            {matches.map(([id, name]) => (
              <CommandItem
                key={id}
                value={id}
                className="gap-2 cursor-pointer"
                onSelect={() => {
                  setOpen(false);
                  setQuery("");
                  onSelect(id);
                }}
              >
                <span className="truncate">{name}</span>
                {id === uid && (
                  <Check
                    size={16}
                    className="ml-auto shrink-0"
                    aria-label="已选"
                  />
                )}
              </CommandItem>
            ))}
          </CommandList>
        </Command>
      </PopoverContent>
    </Popover>
  );
}

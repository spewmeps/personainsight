"use client";

import { useEffect, useRef, useState } from "react";
import { Search, ChevronRight, X } from "lucide-react";
import { api } from "@/utils/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Dialog,
  DialogTrigger,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";
import type { UserIdentity } from "./user-label";
import styles from "./knowledge.module.css";

export type Account = UserIdentity & {
  uid: string;
  user: string;
  dataset: string;
  subject: string;
};

export async function findAccounts(
  params: { uid: string } | { q: string },
  signal: AbortSignal,
) {
  const { data } = await api.get<{ accounts: Account[] }>(
    "/site/console/account-search",
    { params, signal },
  );
  return data.accounts;
}

export default function AccountSearch({
  account,
  loading,
  onSelect,
}: {
  account?: Account;
  loading?: boolean;
  onSelect: (person: Account) => void;
}) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Account[]>();
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const request = useRef<AbortController | null>(null);
  useEffect(() => () => request.current?.abort(), []);
  function reset(value: string) {
    request.current?.abort();
    setQuery(value);
    setResults(undefined);
    setFailed(false);
    setBusy(false);
  }
  async function search() {
    const q = query.trim();
    if (!q || busy) return;
    const controller = new AbortController();
    request.current = controller;
    setBusy(true);
    setFailed(false);
    setResults(undefined);
    try {
      const people = await findAccounts({ q }, controller.signal);
      if (!controller.signal.aborted) setResults(people);
    } catch {
      if (!controller.signal.aborted) setFailed(true);
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  const input = useRef<HTMLInputElement>(null);
  const form = (
    <div className={styles.accountForm}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void search();
        }}
      >
        <label>
          <Search size={18} aria-hidden />
          <Input
            ref={input}
            autoFocus
            autoComplete="off"
            aria-label="用户名、W3ID 或完整 UID"
            placeholder="请输入用户名、W3ID 或完整 UID"
            maxLength={128}
            value={query}
            onChange={(e) => reset(e.target.value)}
          />
          {query && (
            <button
              type="button"
              aria-label="清空搜索"
              onClick={() => {
                reset("");
                input.current?.focus();
              }}
            >
              <X size={16} />
            </button>
          )}
        </label>
        <Button type="submit" disabled={!query.trim() || busy}>
          {busy ? "查询中…" : "查询"}
        </Button>
      </form>
      {failed && <p role="alert">查询失败，请检查连接后重新查询。</p>}
      {results && (
        <div className={styles.searchResults}>
          <p role="status">
            {!results.length
              ? "没有找到匹配的用户，请换个关键词再试。"
              : results.length === 10
                ? "显示前 10 位用户，可输入更完整的关键词。"
                : "找到 " + results.length + " 位用户，请选择"}
          </p>
          {results.map((person) => (
            <button
              key={person.uid}
              type="button"
              onClick={() => {
                reset("");
                setOpen(false);
                onSelect(person);
              }}
            >
              <strong>{person.name || "未命名用户"}</strong>
              <span>{person.w3id}</span>
              <small>UID {person.uid}</small>
              <ChevronRight size={16} />
            </button>
          ))}
        </div>
      )}
    </div>
  );
  const empty = !account && !loading;
  const action = account ? "切换用户" : "选择用户";
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        reset("");
        setOpen(v);
      }}
    >
      <div className={styles.pickerRow}>
        <DialogTrigger asChild>
          <button
            type="button"
            className={styles.personPicker}
            aria-label={action}
          >
            {!empty && (
              <strong>
                {account
                  ? account.name || account.w3id || account.uid
                  : "正在读取用户…"}
              </strong>
            )}
            <span className={empty ? styles.selectUser : undefined}>
              <Search size={empty ? 20 : 15} />
              {action}
            </span>
          </button>
        </DialogTrigger>
        {empty && <span className={styles.emptyUser}>未选中用户</span>}
      </div>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{action}</DialogTitle>
          <DialogDescription>
            输入用户名、W3ID 或完整 UID，按回车或点击查询。
          </DialogDescription>
        </DialogHeader>
        {form}
      </DialogContent>
    </Dialog>
  );
}

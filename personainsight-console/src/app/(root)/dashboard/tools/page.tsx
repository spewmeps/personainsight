"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";

type Tool = { name: string; description: string; inputSchema: object };

export default function ToolsPage() {
  const [token, setToken] = useState("");
  const [tools, setTools] = useState<Tool[]>([]);
  const [selected, setSelected] = useState("");
  const [args, setArgs] = useState("{}");
  const [output, setOutput] = useState("");
  const [busy, setBusy] = useState(false);
  const tool = tools.find((item) => item.name === selected);

  function select(name: string) {
    setSelected(name);
    setArgs(
      name === "query_user_data"
        ? '{"filters":{"knowledge_level":"fact"},"limit":5}'
        : "{}",
    );
    setOutput("");
  }

  async function request(list: boolean) {
    if (
      !list &&
      !window.confirm(
        "将在令牌绑定的真实数据上调用 " +
          selected +
          "，写操作会修改数据。确认执行？",
      )
    )
      return;
    setBusy(true);
    setOutput("");
    try {
      const response = await fetch(
        "/mem0-api/api/v1/tools" +
          (list ? "" : "/" + encodeURIComponent(selected)),
        {
          method: list ? "GET" : "POST",
          headers: {
            Authorization: "Bearer " + token.trim(),
            "Content-Type": "application/json",
          },
          cache: "no-store",
          body: list ? undefined : JSON.stringify(JSON.parse(args)),
        },
      );
      const result = await response.json();
      if (response.ok && list) {
        setTools(result.tools);
        select(result.tools[0]?.name ?? "");
        if (!result.tools.length) setOutput("此令牌没有可用工具。");
      } else
        setOutput(response.status + "\n" + JSON.stringify(result, null, 2));
    } catch {
      setOutput("请检查 JSON 参数、网络和后端服务。");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto w-full max-w-5xl space-y-6 p-6">
      <h1 className="text-2xl font-semibold">MCP 工具调试</h1>
      <p className="text-sm text-muted-foreground">
        通过 HTTP 调用 MCP
        共用的工具。令牌仅在当前页面内存中使用。请优先使用只读令牌。
      </p>
      <div className="flex gap-3">
        <Input
          type="password"
          aria-label="MCP 令牌"
          placeholder="输入 MCP 客户端令牌"
          autoComplete="off"
          disabled={busy}
          value={token}
          onChange={(e) => {
            setToken(e.target.value);
            setTools([]);
            select("");
          }}
        />
        <Button disabled={busy || !token.trim()} onClick={() => request(true)}>
          获取工具
        </Button>
      </div>
      {tool && (
        <section className="space-y-4 rounded-lg border p-5">
          <select
            aria-label="工具"
            disabled={busy}
            className="w-full rounded-md border bg-background p-2"
            value={selected}
            onChange={(e) => select(e.target.value)}
          >
            {tools.map((entry) => (
              <option key={entry.name}>{entry.name}</option>
            ))}
          </select>
          <p className="text-sm">{tool.description}</p>
          <details>
            <summary className="cursor-pointer text-sm">查看参数定义</summary>
            <pre className="max-h-72 overflow-auto p-3 text-xs">
              {JSON.stringify(tool.inputSchema, null, 2)}
            </pre>
          </details>
          <textarea
            aria-label="JSON 参数"
            disabled={busy}
            className="w-full rounded-md border bg-background p-3 font-mono text-sm"
            rows={7}
            value={args}
            onChange={(e) => setArgs(e.target.value)}
          />
          <Button disabled={busy} onClick={() => request(false)}>
            执行工具
          </Button>
        </section>
      )}
      <pre
        aria-live="polite"
        className="overflow-auto whitespace-pre-wrap break-all rounded-md bg-muted p-4 text-sm"
      >
        {busy ? "请求中…" : output || "调用结果将在这里显示。"}
      </pre>
    </main>
  );
}

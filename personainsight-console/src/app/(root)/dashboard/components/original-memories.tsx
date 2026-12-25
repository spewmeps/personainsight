"use client";

import { useEffect, useState } from "react";
import { Trash2 } from "lucide-react";
import { format } from "date-fns";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Card } from "@/components/ui/card";
import { DataTable } from "@/components/shared/data-table";
import { TableSkeleton } from "@/components/shared/table-skeleton";
import { EmptyState } from "@/components/self-hosted/empty-state";
import DeleteConfirmationModal from "@/components/ui/delete-confirmation-modal";
import {
  Sheet,
  SheetContent,
  SheetHeader,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet";
import { toast } from "@/components/ui/use-toast";
import { getErrorMessage } from "@/lib/error-message";
import { api } from "@/utils/api";
import { ENTITY_ENDPOINTS, MEMORY_ENDPOINTS } from "@/utils/api-endpoints";
import { useApiQuery } from "@/hooks/use-api-query";
import { Entity, Memory } from "@/types/api";

const PAGE_SIZE = 20;
export default function MemoriesPage() {
  const [level, setLevel] = useState("");
  const [userId, setUserId] = useState("");
  const [selectedMemory, setSelectedMemory] = useState<Memory | null>(null);
  const [memoryToDelete, setMemoryToDelete] = useState<Memory | null>(null);
  const [page, setPage] = useState(0);
  const apiUrl = process.env.NEXT_PUBLIC_API_URL || "/mem0-api";
  const { data: entities = [] } = useApiQuery<Entity[]>(
    async () => (await api.get(ENTITY_ENDPOINTS.BASE)).data,
  );
  const users = entities.filter(
    (e) =>
      e.type === "user" && !/^\d+-(baseline|extended)-[a-f0-9]{16}$/.test(e.id),
  );

  const [cursors, setCursors] = useState<string[]>([""]);
  const [filters, setFilters] = useState({ user_id: "", knowledge_level: "" });
  const { data, isLoading, refetch } = useApiQuery<{
    results: Memory[];
    count: number;
  }>(
    async () =>
      (
        await api.get("/site/index/dashboard", {
          params: {
            unmanaged: true,
            ...filters,
            after: cursors[page],
            limit: PAGE_SIZE,
          },
        })
      ).data,
    { errorToast: "Failed to load memories", enabled: false },
  );
  useEffect(() => {
    void refetch();
  }, [page, filters, refetch]);
  const apply = () => {
    setPage(0);
    setCursors([""]);
    setFilters({ user_id: userId.trim(), knowledge_level: level });
  };
  const paginatedMemories = data?.results ?? [];
  const count = data?.count ?? 0;
  const totalPages = Math.ceil(count / PAGE_SIZE);

  const handleDelete = async () => {
    if (!memoryToDelete) return;
    try {
      await api.delete(MEMORY_ENDPOINTS.BY_ID(memoryToDelete.id));
      toast({ title: "Memory deleted", variant: "success" });
      if (selectedMemory?.id === memoryToDelete.id) setSelectedMemory(null);
      setMemoryToDelete(null);
      void refetch();
    } catch (error) {
      toast({
        title: "Failed to delete memory",
        description: getErrorMessage(error),
        variant: "destructive",
      });
    }
  };

  const columns = [
    {
      key: "memory" as keyof Memory,
      label: "Content",
      width: 400,
      render: (value: string) => (
        <span className="line-clamp-2 text-sm">{value}</span>
      ),
    },
    { key: "user_id" as keyof Memory, label: "User", width: 100 },
    {
      key: "agent_id" as keyof Memory,
      label: "Level / Agent",
      width: 100,
      render: (value: string, row: Memory) => (
        <span className="text-xs rounded border px-2 py-1">
          {row.metadata?.knowledge_level || value || "—"}
        </span>
      ),
    },
    {
      key: "created_at" as keyof Memory,
      label: "Created",
      width: 120,
      render: (value: string) =>
        value ? format(new Date(value), "MMM d, yyyy") : "--",
    },
  ];

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold font-fustat">其他 Mem0 记忆</h1>

      <div className="flex gap-3">
        <select
          aria-label="知识层级"
          className="rounded-md border px-3 bg-background text-sm"
          value={level}
          onChange={(e) => setLevel(e.target.value)}
        >
          <option value="">全部层级</option>
          <option value="fact">事实 · Fact</option>
          <option value="memory">记忆 · Memory</option>
          <option value="observation">认知 · Observation</option>
          <option value="profile">画像 · Profile</option>
        </select>
        <datalist id="memory-users">
          {users.map((u) => (
            <option key={u.id} value={u.id}>
              {u.total_memories} memories
            </option>
          ))}
        </datalist>
        <Input
          list="memory-users"
          placeholder="Filter by User ID (optional)"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              apply();
            }
          }}
          className="w-80"
        />
        <Button
          variant="outline"
          onClick={() => {
            apply();
          }}
        >
          Filter
        </Button>
        <span className="ml-auto self-center text-sm text-muted-foreground">
          {isLoading ? "…" : count} memories · {users.length} users
        </span>
      </div>

      {isLoading ? (
        <TableSkeleton rows={5} columns={4} />
      ) : count === 0 ? (
        <EmptyState
          title="暂无非站点记忆"
          description="此处仅管理由其他客户端直接写入的独立记忆。"
        >
          <pre className="text-xs text-left bg-surface-default-secondary p-3 rounded font-mono overflow-x-auto mt-3 max-w-lg">
            {`curl -X POST ${apiUrl}/memories \\
  -H "X-API-Key: <your-key>" \\
  -H "Content-Type: application/json" \\
  -d '{"messages": [{"role": "user", "content": "I like hiking"}], "user_id": "alice"}'`}
          </pre>
          <a
            href="https://docs.mem0.ai/open-source/features/rest-api#memory-operations"
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-onSurface-default-tertiary underline underline-offset-4 hover:text-onSurface-default-primary mt-2"
          >
            REST API reference
          </a>
        </EmptyState>
      ) : (
        <>
          <Card className="border-memBorder-primary overflow-hidden">
            <DataTable
              data={paginatedMemories}
              columns={columns}
              getRowKey={(row) => row.id}
              onRowClick={(row) => setSelectedMemory(row)}
              getRowClassName={(row) =>
                selectedMemory?.id === row.id
                  ? "bg-surface-default-tertiary"
                  : undefined
              }
            />
          </Card>
          {totalPages > 1 && (
            <div className="flex items-center justify-between text-sm text-onSurface-default-tertiary">
              <span>
                {page * PAGE_SIZE + 1}–{Math.min((page + 1) * PAGE_SIZE, count)}{" "}
                of {count}
              </span>
              <div className="flex gap-2">
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page === 0}
                  onClick={() => setPage((p) => p - 1)}
                >
                  Previous
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  disabled={page >= totalPages - 1}
                  onClick={() => {
                    const last = paginatedMemories.at(-1);
                    if (!last) return;
                    setCursors([...cursors.slice(0, page + 1), last.id]);
                    setPage(page + 1);
                  }}
                >
                  Next
                </Button>
              </div>
            </div>
          )}
        </>
      )}

      <Sheet
        open={!!selectedMemory}
        onOpenChange={(open) => {
          if (!open) setSelectedMemory(null);
        }}
      >
        <SheetContent className="sm:max-w-md">
          <SheetHeader>
            <SheetTitle>Memory Detail</SheetTitle>
            <SheetDescription className="sr-only">
              View memory content and metadata
            </SheetDescription>
          </SheetHeader>
          {selectedMemory && (
            <div className="mt-6 space-y-4">
              <div className="space-y-1">
                <Label className="text-xs text-onSurface-default-tertiary">
                  Content
                </Label>
                <p className="text-sm">{selectedMemory.memory}</p>
              </div>
              <div className="grid grid-cols-2 gap-4">
                <div className="space-y-1">
                  <Label className="text-xs text-onSurface-default-tertiary">
                    ID
                  </Label>
                  <p className="text-xs font-mono break-all">
                    {selectedMemory.id}
                  </p>
                </div>
                {selectedMemory.user_id && (
                  <div className="space-y-1">
                    <Label className="text-xs text-onSurface-default-tertiary">
                      User
                    </Label>
                    <p className="text-sm">{selectedMemory.user_id}</p>
                  </div>
                )}
                {selectedMemory.agent_id && (
                  <div className="space-y-1">
                    <Label className="text-xs text-onSurface-default-tertiary">
                      Agent
                    </Label>
                    <p className="text-sm">{selectedMemory.agent_id}</p>
                  </div>
                )}
                {selectedMemory.created_at && (
                  <div className="space-y-1">
                    <Label className="text-xs text-onSurface-default-tertiary">
                      Created
                    </Label>
                    <p className="text-sm">
                      {new Date(selectedMemory.created_at).toLocaleString()}
                    </p>
                  </div>
                )}
              </div>
              {selectedMemory.metadata?.knowledge_level && (
                <dl className="text-xs space-y-2">
                  {Object.entries(selectedMemory.metadata)
                    .filter(([k]) =>
                      [
                        "knowledge_level",
                        "profile_type",
                        "topic",
                        "source",
                        "confidence",
                        "version",
                        "updated_time",
                        "status",
                        "evidence_count",
                        "evidence_ref",
                      ].includes(k),
                    )
                    .map(([key, v]) => (
                      <div
                        key={key}
                        className="grid grid-cols-[120px_1fr] gap-2"
                      >
                        <dt className="text-muted-foreground">{key}</dt>
                        <dd className="break-all">{String(v)}</dd>
                      </div>
                    ))}
                </dl>
              )}
              {selectedMemory.metadata?.write_key ? (
                <p className="text-sm text-muted-foreground">
                  由 Demo
                  同步发布。请在「画像与证据」中核对来源，通过撤回来源并同步来删除。
                </p>
              ) : (
                <Button
                  variant="outline"
                  size="sm"
                  className="text-onSurface-danger-primary"
                  onClick={() => setMemoryToDelete(selectedMemory)}
                >
                  <Trash2 className="size-3.5 mr-1" />
                  Delete memory
                </Button>
              )}
            </div>
          )}
        </SheetContent>
      </Sheet>

      <DeleteConfirmationModal
        isOpen={!!memoryToDelete}
        onClose={() => setMemoryToDelete(null)}
        onConfirm={handleDelete}
        title="Delete memory"
        description="This memory will be permanently removed. This cannot be undone."
        itemName={memoryToDelete?.id ?? ""}
        confirmButtonText="Delete"
      />
    </div>
  );
}

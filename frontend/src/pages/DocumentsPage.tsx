import { useState, useRef } from "react";
import { useMutation, useQuery } from "@tanstack/react-query";
import { FileText, Trash2, FileX, X, Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Badge } from "@/components/ui/badge";
import { deleteDocumentsDocumentsDelete, getAllDocumentsDocumentsAllGet } from "@/client/sdk.gen";
import type { DocumentMetadata } from "@/client/types.gen";
import { client } from "@/client/client.gen";


export default function DocumentsPage() {
  // ========== EDGAR: Multi-ticker input + tasks ==========
  type TaskStatus = "pending" | "downloading" | "embedding" | "completed" | "failed";
  type TaskInfo = { task_id: string; ticker: string; status: TaskStatus };

  const [tickers, setTickers] = useState<string[]>([]);
  const [currentTicker, setCurrentTicker] = useState("");
  const inputRef = useRef<HTMLInputElement | null>(null);

  const addTicker = (value: string) => {
    const t = value.trim().toUpperCase();
    if (!t) return;
    setTickers((prev) => (prev.includes(t) ? prev : [...prev, t]));
    setCurrentTicker("");
  };

  const removeTicker = (t: string) => {
    setTickers((prev) => prev.filter((x) => x !== t));
  };

  const onTickerKeyDown: React.KeyboardEventHandler<HTMLInputElement> = (e) => {
    if (e.key === " " || e.key === ",") {
      e.preventDefault();
      addTicker(currentTicker);
      return;
    }
    if (e.key === "Backspace" && currentTicker.length === 0 && tickers.length) {
      e.preventDefault();
      const last = tickers[tickers.length - 1];
      removeTicker(last);
      return;
    }
  };

  const startEdgarMutation = useMutation({
    mutationFn: async (symbols: string[]) =>
      client.post({
        url: "/edgar/",
        body: { tickers: symbols },
        headers: new Headers({ "Content-Type": "application/json" }),
        responseStyle: "data",
      }),
    onSuccess: () => {
      setTickers([]);
      setCurrentTicker("");
      tasksRefetch();
    },
  });

  const {
    data: runningTasks,
    refetch: tasksRefetch,
  } = useQuery<TaskInfo[]>({
    queryKey: ["edgar", "running-tasks"],
    queryFn: async () =>
      (await client.get({
        url: "/edgar/running-tasks",
        responseStyle: "data",
      })) as unknown as TaskInfo[],
    refetchInterval: 2000,
    initialData: [],
  });
  const {
    data: documents,
    isLoading,
    refetch,
    isError,
  } = useQuery({
    queryKey: ["documents"],
    queryFn: async () => {
      const res = await getAllDocumentsDocumentsAllGet({
        responseStyle: "data",
      });
      // res is the parsed data because of responseStyle: 'data'
      return (res as unknown as DocumentMetadata[]) ?? [];
    },
  });

  // Single add input only (per request)

  const deleteMutation = useMutation({
    mutationFn: async (paths: string[]) =>
      deleteDocumentsDocumentsDelete({ body: paths, responseStyle: "data" }),
    onSuccess: async () => {
      await refetch();
    },
  });

  // No bulk add paths anymore

  return (
    <div className="mx-auto max-w-4xl p-4 space-y-8">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-2xl font-semibold text-gray-900 dark:text-white">Documents</h2>
          <p className="text-sm text-gray-600 dark:text-gray-400">Manage embedded files in the vector database</p>
        </div>
      </div>

      {/* EDGAR ingestion */}
      <div className="rounded-xl border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 p-6">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400">
              <FileText className="h-5 w-5" />
            </div>
            <div>
              <div className="text-base font-semibold text-gray-900 dark:text-white">Ingest from EDGAR</div>
              <div className="text-xs text-gray-500 dark:text-gray-400">Add one or more tickers to fetch and embed filings.</div>
            </div>
          </div>
          <div className="flex items-center gap-2">
            {tickers.length > 0 && (
              <Badge variant="secondary" className="hidden sm:inline-flex">{tickers.length} selected</Badge>
            )}
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setTickers([]);
                setCurrentTicker("");
              }}
              disabled={tickers.length === 0 || startEdgarMutation.isPending}
            >
              Clear
            </Button>
            <Button
              type="button"
              onClick={() => startEdgarMutation.mutate(tickers)}
              disabled={startEdgarMutation.isPending || tickers.length === 0}
            >
              {startEdgarMutation.isPending ? "Starting…" : "Ingest"}
            </Button>
          </div>
        </div>

        <div className="mt-4 flex flex-col gap-3">
          <div
            className="flex flex-wrap items-center gap-2 rounded-lg border border-gray-200 dark:border-gray-700 bg-gray-50 dark:bg-gray-800/60 px-3 py-2"
            onClick={() => inputRef.current?.focus()}
          >
            {tickers.map((t) => (
              <Badge key={t} variant="secondary" className="flex items-center gap-1 pr-1">
                <span>{t}</span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    removeTicker(t);
                  }}
                  className="ml-1 inline-flex items-center rounded p-0.5 hover:bg-gray-300/60 dark:hover:bg-gray-700"
                  aria-label={`Remove ${t}`}
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </Badge>
            ))}
            <Input
              ref={inputRef}
              value={currentTicker}
              onChange={(e) => setCurrentTicker(e.target.value)}
              onKeyDown={onTickerKeyDown}
              placeholder={tickers.length ? "Add more tickers…" : "Type tickers and press space"}
              className="m-0 h-8 flex-1 border-0 bg-transparent p-0 focus-visible:ring-0 placeholder:text-gray-400 dark:placeholder:text-gray-500"
            />
          </div>
          <div className="text-xs text-gray-500 dark:text-gray-400">Press space or comma to add each ticker.</div>
        </div>

        {/* Running tasks */}
        <div className="mt-5">
          <div className="text-sm font-medium text-gray-900 dark:text-white">Active tasks</div>
          <div className="mt-2 space-y-2">
            {(runningTasks ?? []).length === 0 ? (
              <div className="text-sm text-gray-500 dark:text-gray-400">No active tasks</div>
            ) : (
              (runningTasks ?? []).map((task) => {
                const status = task.status;
                const variant =
                  status === "completed"
                    ? "success"
                    : status === "failed"
                    ? "destructive"
                    : status === "embedding"
                    ? "default"
                    : status === "downloading"
                    ? "warning"
                    : "secondary"; // pending
                return (
                  <div
                    key={task.task_id}
                    className="flex items-center justify-between rounded-md border border-gray-200 dark:border-gray-800 bg-white dark:bg-gray-900 px-3 py-2 text-sm"
                  >
                    <div className="flex items-center gap-3">
                      {(task.status === "embedding" || task.status === "downloading") && (
                        <Loader2 className="h-3.5 w-3.5 animate-spin text-blue-600 dark:text-blue-400" />
                      )}
                      <span className="font-medium">{task.ticker}</span>
                    </div>
                    <Badge variant={variant as any} className="capitalize">
                      {task.status}
                    </Badge>
                  </div>
                );
              })
            )}
          </div>
        </div>
      </div>

      {/* Documents grid with fewer columns per row for readability */}
      <div className="bg-transparent">
        <div className="flex items-center justify-between px-1">
          <div className="font-medium text-gray-900 dark:text-white">
            Embedded Files
          </div>
          {isLoading && (
            <div className="text-xs text-gray-500 dark:text-gray-400">
              Loading…
            </div>
          )}
          {isError && (
            <div className="text-xs text-red-500">Failed to load</div>
          )}
        </div>
        {(!documents || documents.length === 0) && !isLoading ? (
          <div className="flex flex-col items-center justify-center py-16 px-6">
            <div className="flex items-center justify-center w-16 h-16 rounded-full bg-gray-100 dark:bg-gray-800 mb-4">
              <FileX className="w-8 h-8 text-gray-400 dark:text-gray-500" />
            </div>
            <h3 className="text-lg font-medium text-gray-900 dark:text-white mb-2">
              No documents found
            </h3>

          </div>
        ) : (
          <div className="mt-3 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-6">
            {documents?.map((doc) => (
              <div
                key={doc.file_path}
                className="group relative rounded-xl border border-gray-200 dark:border-gray-700 bg-white dark:bg-gray-800 p-6 hover:shadow-lg hover:border-gray-300 dark:hover:border-gray-600 transition-all duration-200"
              >
                {/* Header with icon and metadata */}
                <div className="flex items-center gap-4">
                  <div className="flex items-center justify-center w-12 h-12 rounded-lg bg-blue-50 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 group-hover:bg-blue-100 dark:group-hover:bg-blue-900/50 transition-colors">
                    <FileText className="w-6 h-6" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <div className="text-sm font-medium text-blue-600 dark:text-blue-400 uppercase tracking-wide mb-1">
                      {doc.form_type || "Document"}
                    </div>
                    <div className="text-xs text-gray-500 dark:text-gray-400">
                      {doc.filing_date || "No date"}
                    </div>
                  </div>
                </div>

                {/* Company name - main content */}
                <div className="mt-6">
                  <h3 className="text-lg font-semibold text-gray-900 dark:text-white leading-tight break-words">
                    {doc.company_name || "Unknown Company"}
                  </h3>
                </div>

                {/* Delete button - positioned in top right */}
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="absolute top-3 right-3 text-red-600 hover:text-red-700 hover:bg-red-50 dark:text-red-400 dark:hover:text-red-300 dark:hover:bg-red-900/20 opacity-0 group-hover:opacity-100 transition-opacity"
                  onClick={() => deleteMutation.mutate([doc.file_path])}
                  disabled={deleteMutation.isPending}
                >
                  <Trash2 className="w-4 h-4" />
                </Button>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

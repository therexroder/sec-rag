import { useChat } from "@ai-sdk/react";
import { Send } from "lucide-react";
import { useState } from "react";
import * as React from "react";
import {
  Conversation,
  ConversationContent,
  ConversationEmptyState,
  ConversationScrollButton,
} from "@/components/ai-elements/conversation";
import { Message, MessageContent } from "@/components/ai-elements/message";
import {
  Sources,
  SourcesTrigger,
  SourcesContent,
  Source,
} from "@/components/ai-elements/sources";
import {
  PromptInput,
  PromptInputBody,
  PromptInputSubmit,
  PromptInputTextarea,
  type PromptInputMessage,
} from "@/components/ai-elements/prompt-input";
import {
  ChainOfThought,
  ChainOfThoughtContent,
  ChainOfThoughtHeader,
  ChainOfThoughtStep,
} from "@/components/ai-elements/chain-of-thought";

type StatusEntry = {
  id: string;
  type: string;
  label: string;
  sequence?: number;
  timestamp?: string;
  data?: Record<string, any>;
};

export default function ChatPage() {
  // State to track status timeline
  const [statusTimeline, setStatusTimeline] = useState<StatusEntry[]>([]);
  const [isChainOpen, setIsChainOpen] = useState(false);
  const [timelineMessageId, setTimelineMessageId] = useState<string | null>(
    null
  );

  const {
    messages,
    append,
    isLoading,
    error,
    data,
  } = useChat({
    api: "http://localhost:8000/ask/stream",
    streamProtocol: "data", // Use data protocol to support sources
    experimental_prepareRequestBody: ({ messages }) => {
      // Get the last user message and convert it to the backend format
      const lastMessage = messages[messages.length - 1];
      const question =
        lastMessage?.parts?.find((part) => part.type === "text")?.text ||
        lastMessage?.content ||
        "";

      return {
        question: question,
      };
    },
    onFinish: () => {
      // Collapse chain of thought when message is finished
      setIsChainOpen(false);
    },
    onError: (error) => {
      console.error("Chat error:", error);
      setStatusTimeline((prev) => [
        ...prev,
        {
          id: `error-${Date.now()}`,
          type: "Error",
          label: "Error while processing the query",
          data: { detail: error.message ?? "Unknown error" },
        },
      ]);
      setIsChainOpen(true);
    },
  });

  type ChatMessage = (typeof messages)[number];

  type NormalizedSource = {
    id: string;
    url: string;
    title: string;
    score?: number;
    contentPreview?: string;
    metadata?: Record<string, any>;
  };

  const getSourcesForMessage = (message: ChatMessage): NormalizedSource[] => {
    const parts = Array.isArray(message.parts) ? message.parts : [];

    return parts.flatMap((part: any, index: number) => {
      if (!part) return [];

      if (part.type === "source") {
        const payload = part.source ?? {};
        if (payload?.sourceType === "url" && typeof payload.url === "string") {
          const provider = (payload.providerMetadata?.["sec-rag"] ?? payload.providerMetadata?.["sec_rag"] ?? {}) as Record<string, any>;
          const title =
            typeof payload.title === "string" && payload.title.trim().length > 0
              ? payload.title
              : payload.url;

          return [
            {
              id:
                typeof payload.id === "string"
                  ? payload.id
                  : `${message.id}-source-${index}`,
              url: payload.url,
              title,
              score:
                typeof provider.score === "number"
                  ? provider.score
                  : typeof provider.score === "string"
                  ? Number(provider.score)
                  : undefined,
              contentPreview:
                typeof provider.content_preview === "string"
                  ? provider.content_preview
                  : undefined,
              metadata:
                (provider.metadata as Record<string, any> | undefined) ?? undefined,
            },
          ];
        }
      }

      if (part.type === "source-url") {
        const title =
          typeof part.title === "string" && part.title.length > 0
            ? part.title
            : typeof part.url === "string"
            ? part.url
            : "Source";

        const scoreValue = part.score;
        let score: number | undefined;
        if (typeof scoreValue === "number") {
          score = scoreValue;
        } else if (typeof scoreValue === "string") {
          const parsed = Number(scoreValue);
          score = Number.isFinite(parsed) ? parsed : undefined;
        }

        return [
          {
            id:
              typeof part.id === "string"
                ? part.id
                : `${message.id}-source-${index}`,
            url: typeof part.url === "string" ? part.url : "#",
            title,
            score,
            contentPreview:
              typeof part.content_preview === "string"
                ? part.content_preview
                : undefined,
            metadata: part.metadata ?? undefined,
          },
        ];
      }

      return [];
    });
  };

  // Process status updates from data stream
  React.useEffect(() => {
    if (!data || data.length === 0) {
      return;
    }

    const statusEntries: StatusEntry[] = data
      .filter((entry: any) => 
        typeof entry === "object" && 
        entry !== null && 
        "type" in entry && 
        entry.type === "status" &&
        "status" in entry
      )
      .map((entry: any) => entry.status as StatusEntry);

    if (statusEntries.length === 0) {
      return;
    }

    setStatusTimeline((prev) => {
      const seen = new Set(prev.map((status) => status.id));
      const additions = statusEntries.filter(
        (status) => status?.id && !seen.has(status.id)
      );

      if (additions.length === 0) {
        return prev;
      }

      const merged = [...prev, ...additions];
      merged.sort(
        (a: any, b: any) => (a.sequence ?? 0) - (b.sequence ?? 0)
      );
      return merged;
    });
  }, [data]);

  React.useEffect(() => {
    if (statusTimeline.length === 0) {
      return;
    }

    const lastUserMessage = [...messages]
      .reverse()
      .find((message) => message.role === "user");

    if (lastUserMessage && timelineMessageId !== lastUserMessage.id) {
      setTimelineMessageId(lastUserMessage.id);
    }
  }, [messages, statusTimeline, timelineMessageId]);

  const formatDetailKey = (key: string) =>
    key
      .replace(/_/g, " ")
      .replace(/\b\w/g, (match) => match.toUpperCase());

  const formatDetailValue = (value: any) => {
    if (Array.isArray(value)) {
      return value.join(", ");
    }

    if (typeof value === "object" && value !== null) {
      try {
        return JSON.stringify(value);
      } catch (error) {
        console.error("Failed to stringify status detail", error);
        return "[object]";
      }
    }

    if (typeof value === "string" && value.length > 200) {
      return `${value.slice(0, 197)}...`;
    }

    return value;
  };

  // Handler for PromptInput submission
  const handlePromptSubmit = (message: PromptInputMessage) => {
    const text = message.text?.trim() ?? "";
    const hasText = text.length > 0;
    const hasAttachments = Boolean(message.files?.length);

    if (!(hasText || hasAttachments) || isLoading) return;

    // Clear previous status timeline
    setStatusTimeline([]);
    setIsChainOpen(true);
    setTimelineMessageId(null);

    append(
      {
        role: "user",
        content: text,
        parts: hasText ? [{ type: "text", text }] : [],
      },
      {
        experimental_attachments: message.files,
      }
    ).catch((err) => {
      console.error("Failed to send message", err);
    });
  };


  return (
    <div className="mx-auto max-w-4xl p-4 space-y-4 min-h-screen bg-gray-50 dark:bg-gray-900">
      <div className="bg-white dark:bg-gray-800 rounded-lg shadow-lg border border-gray-200 dark:border-gray-700 min-h-[500px] flex flex-col">
        <Conversation className="flex-1">
          <ConversationContent>
            {messages.length === 0 ? (
              <ConversationEmptyState
                title="Welcome to SEC RAG Chat"
                description="Ask me anything about SEC filings, financial reports, or company data. I'll search through the documents and provide detailed answers."
                icon={
                  <div className="w-16 h-16 bg-gray-100 dark:bg-blue-900 rounded-full flex items-center justify-center">
                    <Send className="w-8 h-8 text-black-600 dark:text-black-400" />
                  </div>
                }
              />
            ) : (
              <div className="space-y-4">
                {messages.map((message) => {
                  const assistantSources =
                    message.role === "assistant"
                      ? getSourcesForMessage(message)
                      : [];

                  return (
                    <div key={message.id} className="space-y-2">
                      <Message
                        from={
                          message.role === "data" ? "assistant" : message.role
                        }
                      >
                        <MessageContent>
                          <div className="whitespace-pre-wrap">
                            {message.content || ""}
                          </div>
                        </MessageContent>
                      </Message>

                      {statusTimeline.length > 0 &&
                        message.role === "user" &&
                        timelineMessageId === message.id && (
                          <div className="ml-10">
                            <ChainOfThought
                              open={isChainOpen}
                              onOpenChange={setIsChainOpen}
                              className="rounded-lg border-none shadow-none bg-transparent"
                            >
                              <ChainOfThoughtHeader className="text-sm font-medium text-gray-900 dark:text-gray-100">
                                {isLoading ? "Processing" : "Processing steps"}
                              </ChainOfThoughtHeader>
                              <ChainOfThoughtContent className="max-h-52 overflow-y-auto space-y-3 py-1 transition-all duration-300 ease-out">
                                {statusTimeline.map((status, index, array) => (
                                  <ChainOfThoughtStep
                                    key={status.id}
                                    label={status.label}
                                    status={
                                      isLoading && index === array.length - 1
                                        ? "active"
                                        : "complete"
                                    }
                                    className="text-gray-900 dark:text-gray-100 animate-in fade-in slide-in-from-bottom-2"
                                  >
                                    {status.data && (
                                      <ul className="ml-1 text-xs text-gray-600 dark:text-gray-400 space-y-1">
                                        {Object.entries(status.data).map(([key, value]) => (
                                          <li key={key}>
                                            <span className="font-semibold text-gray-900 dark:text-gray-100">
                                              {formatDetailKey(key)}
                                            </span>
                                            : {formatDetailValue(value)}
                                          </li>
                                        ))}
                                      </ul>
                                    )}
                                  </ChainOfThoughtStep>
                                ))}
                              </ChainOfThoughtContent>
                            </ChainOfThought>
                          </div>
                        )}

                      {message.role === "assistant" && assistantSources.length > 0 && (
                        <div className="ml-10">
                          <Sources>
                            <SourcesTrigger count={assistantSources.length}>
                              Used {assistantSources.length} sources
                            </SourcesTrigger>
                            <SourcesContent>
                              {assistantSources.map((source) => {
                                const metadata = source.metadata ?? {};
                                const companyName =
                                  metadata.company_name ?? metadata.companyName ?? "SEC Filing";
                                const formType =
                                  metadata.form_type ?? metadata.formType ?? "Document";
                                const filingDate =
                                  metadata.filing_date ?? metadata.filingDate ?? "Unknown Date";

                                const relevance =
                                  typeof source.score === "number"
                                    ? ` • Relevance: ${(source.score * 100).toFixed(1)}%`
                                    : "";

                                return (
                                  <Source
                                    key={source.id}
                                    href={source.url}
                                    title={`${companyName} - ${formType} (${filingDate})`}
                                  >
                                    <div className="flex flex-col gap-1">
                                      <span className="font-medium text-sm">
                                        {companyName} - {formType}
                                      </span>
                                      <span className="text-xs text-muted-foreground">
                                        Filed: {filingDate}
                                        {relevance}
                                      </span>
                                      {source.contentPreview && (
                                        <span className="text-xs text-muted-foreground italic mt-1 line-clamp-2">
                                          {source.contentPreview}
                                        </span>
                                      )}
                                    </div>
                                  </Source>
                                );
                              })}
                            </SourcesContent>
                          </Sources>
                        </div>
                      )}
                    </div>
                  );
                })}

                {/* Show error message if there's an error */}
                {error && (
                  <Message from="assistant">
                    <MessageContent className="bg-red-100 dark:bg-red-900 text-red-900 dark:text-red-100">
                      <div className="text-sm font-medium mb-1">Error</div>
                      <div className="text-sm leading-relaxed">
                        {error.message ||
                          "An error occurred while processing your request."}
                      </div>
                    </MessageContent>
                  </Message>
                )}
              </div>
            )}
          </ConversationContent>
          <ConversationScrollButton />
        </Conversation>

        <div className="border-t border-gray-200 dark:border-gray-700">
          <div className="p-4 max-w-4xl mx-auto">
            <PromptInput
              onSubmit={handlePromptSubmit}
              className="w-full relative"
            >
              <div className="flex items-center items-end gap-3 bg-white dark:bg-gray-800 rounded-lg border border-gray-200 dark:border-gray-700 p-2 focus-within:ring-2 focus-within:ring-blue-500 focus-within:border-transparent">
                <PromptInputBody className="flex-1 min-h-0">
                  <PromptInputTextarea
                    placeholder="Ask something about SEC filings..."
                    disabled={isLoading}
                    className="w-full  resize-none px-2 py-2 bg-transparent border-none outline-none focus:ring-0 placeholder:text-gray-400 dark:placeholder:text-gray-500"
                    style={{
                      lineHeight: "1.4",
                      fontSize: "14px",
                    }}
                  />
                </PromptInputBody>
                  <PromptInputSubmit
                    disabled={isLoading}
                    status={isLoading ? "streaming" : "ready"}
                    className="shrink-0 rounded-md bg-black hover:bg-black disabled:bg-gray-300 disabled:cursor-not-allowed flex items-center justify-center text-white transition-colors"
                  />
              </div>
            </PromptInput>
          </div>
        </div>
      </div>
    </div>
  );
}

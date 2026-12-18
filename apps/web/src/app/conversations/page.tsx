"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, ConversationItem, MessageItem } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

export default function ConversationsPage() {
  const [conversations, setConversations] = useState<ConversationItem[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<ConversationItem[]>("/api/v1/conversations");
      setConversations(data);
      if (data.length > 0 && !selectedId) {
        setSelectedId(data[0].id);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load conversations");
    } finally {
      setLoading(false);
    }
  }, [selectedId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!selectedId) return;
    apiFetch<MessageItem[]>(`/api/v1/conversations/${selectedId}/messages`)
      .then(setMessages)
      .catch(() => setMessages([]));
  }, [selectedId]);

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;
  if (conversations.length === 0) {
    return (
      <EmptyState
        title="No Conversations"
        description="No opt-in messaging threads are linked to your accessible cases."
      />
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-navy-900">Conversations</h2>
        <p className="text-sm text-slate-600">
          Opt-in complainant &amp; victim messaging threads. External APIs remain disabled until authorized credentials are configured.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="space-y-2">
          {conversations.map((conv) => (
            <button
              key={conv.id}
              onClick={() => setSelectedId(conv.id)}
              className={`w-full text-left rounded-lg border p-4 transition ${
                selectedId === conv.id
                  ? "border-teal-600 bg-teal-50"
                  : "border-slate-200 bg-white hover:border-navy-700"
              }`}
            >
              <p className="text-xs font-semibold uppercase text-teal-600">
                {conv.provider}
              </p>
              <p className="mt-1 text-sm font-semibold text-navy-900">
                {conv.participant_label}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Opt-in: {conv.consent_opt_in ? "Yes" : "No"} · Status: {conv.status}
              </p>
            </button>
          ))}
        </div>

        <div className="lg:col-span-2 rounded-lg border border-slate-200 bg-white p-5 shadow-sm">
          <h3 className="text-sm font-bold text-navy-900 mb-3">Thread Messages</h3>
          {messages.length === 0 ? (
            <EmptyState title="No Messages" description="No messages recorded in this thread." />
          ) : (
            <div className="space-y-3">
              {messages.map((m) => (
                <div key={m.id} className="rounded border border-slate-200 bg-slate-50 p-3">
                  <div className="flex justify-between text-[11px] text-slate-500">
                    <span className="font-semibold uppercase text-navy-800">
                      {m.direction} · {m.sender_external_id}
                    </span>
                    <span>Status: {m.delivery_status}</span>
                  </div>
                  <p className="mt-1.5 text-sm text-navy-900">{m.body_text}</p>
                  <p className="mt-1 font-mono text-[10px] text-slate-400">
                    ID: {m.provider_message_id}
                  </p>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

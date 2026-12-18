"use client";

import React, { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Link2, ShieldCheck } from "lucide-react";
import { apiFetch, CaseItem, ConversationItem, OperationsStatus, OverviewMetrics } from "@/lib/api";
import { ErrorState, LoadingState } from "@/components/StateViews";

interface OutboundValidationResult {
  provider: string;
  status: string;
  live_transport_executed: boolean;
  error?: {
    code: string;
    message: string;
    policy_blocked: boolean;
  } | null;
}

export default function IntegrationsPage() {
  const [metrics, setMetrics] = useState<OverviewMetrics | null>(null);
  const [ops, setOps] = useState<OperationsStatus | null>(null);
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [convs, setConvs] = useState<ConversationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [testResult, setTestResult] = useState<OutboundValidationResult | null>(
    null
  );

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [m, c, cv, o] = await Promise.all([
        apiFetch<OverviewMetrics>("/api/v1/overview"),
        apiFetch<CaseItem[]>("/api/v1/cases"),
        apiFetch<ConversationItem[]>("/api/v1/conversations"),
        apiFetch<OperationsStatus>("/api/v1/operations"),
      ]);
      setMetrics(m);
      setCases(c);
      setConvs(cv);
      setOps(o);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load status");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const runPolicyCheck = async (category: string) => {
    const targetCase = cases[0];
    const targetConv = convs[0];
    if (!targetCase || !targetConv) return;
    const res = await apiFetch<OutboundValidationResult>(
      "/api/v1/integrations/messaging/outbound",
      {
        method: "POST",
        body: JSON.stringify({
          provider: "whatsapp_cloud",
          case_id: targetCase.id,
          conversation_id: targetConv.id,
          recipient_external_id: "919000000001",
          message_category: category,
          template_name:
            category === "bnss_193_status_update"
              ? "tn_ccw_case_update_90d"
              : null,
          body_text: "Contract verification payload.",
          idempotency_key: `ui-check-${Date.now()}`,
          within_customer_service_window: false,
        }),
      }
    );
    setTestResult(res);
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorState message={error} onRetry={load} />;

  return (
    <div className="space-y-5">
      <div className="rounded-xl border border-[#D29B37]/40 bg-vyuh-amberPale px-4 py-3 flex items-center gap-3 text-xs text-vyuh-navy">
        <AlertTriangle className="h-4 w-4 text-vyuh-amberText shrink-0" />
        <span>
          <strong>External connections are disabled.</strong> Neither WhatsApp
          Cloud API nor Telegram Bot API is connected to a live external
          endpoint in Phase 1.
        </span>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        {[
          {
            name: "WhatsApp Cloud API",
            status: metrics?.external_messaging_enabled
              ? "Configured"
              : "Disconnected (Stub Only)",
            notes:
              "Requires authorized Meta Business portfolio & approved utility templates. Enforces 24h Customer Service Window (131047) and blocks BNSS Sec 35 notices.",
          },
          {
            name: "Telegram Bot API",
            status: metrics?.external_messaging_enabled
              ? "Configured"
              : "Disconnected (Stub Only)",
            notes:
              "Requires authorized BotFather test token. Enforces platform prohibition against bots initiating contact before user start.",
          },
        ].map((item) => (
          <div
            key={item.name}
            className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2"
          >
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Link2 className="h-4 w-4 text-vyuh-teal" />
                <h3 className="text-sm font-bold text-vyuh-navy">{item.name}</h3>
              </div>
              <span className="rounded-full bg-[#FDF3DC] px-2.5 py-0.5 text-[11px] font-semibold text-vyuh-amberText">
                {item.status}
              </span>
            </div>
            <p className="text-xs text-slate-600 leading-relaxed">{item.notes}</p>
          </div>
        ))}
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-vyuh-teal" />
          <h3 className="text-sm font-bold text-vyuh-navy">
            Contract &amp; Statutory Policy Validator (Live API Check)
          </h3>
        </div>
        <p className="text-xs text-slate-600">
          Validate outbound dispatch rules against{" "}
          <code>POST /api/v1/integrations/messaging/outbound</code> without
          sending any external message.
        </p>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => runPolicyCheck("bnss_35_notice")}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-semibold text-vyuh-navy hover:bg-slate-50"
          >
            Test BNSS Sec 35 Notice (Must Block)
          </button>
          <button
            type="button"
            onClick={() => runPolicyCheck("bnss_193_status_update")}
            className="rounded-lg bg-vyuh-teal px-3 py-1.5 text-xs font-semibold text-white hover:bg-vyuh-tealHover"
          >
            Test Opt-in 90-Day Update (Disabled Stub)
          </button>
        </div>

        {testResult && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
            <p>
              Status: <strong className="uppercase">{testResult.status}</strong>{" "}
              · Live transport executed:{" "}
              <strong>{String(testResult.live_transport_executed)}</strong>
            </p>
            {testResult.error && (
              <p className="text-slate-700">
                [{testResult.error.code}] {testResult.error.message}
              </p>
            )}
          </div>
        )}
      </div>

      {ops && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h3 className="text-sm font-bold text-vyuh-navy">
            Operations Engine — Worker Health &amp; Durable Queue
          </h3>
          <div className="flex flex-wrap gap-3 text-xs">
            {Object.entries(ops.counts_by_status).map(([st, cnt]) => (
              <span
                key={st}
                className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 font-medium text-vyuh-navy"
              >
                {st}: <strong>{cnt}</strong>
              </span>
            ))}
          </div>
          <p className="text-xs text-slate-600">
            Active worker heartbeats: <strong>{ops.workers.length}</strong>
          </p>
          {ops.failed_jobs.length > 0 && (
            <div className="space-y-2 pt-1">
              {ops.failed_jobs.map((fj) => (
                <div
                  key={fj.id}
                  className="flex items-center justify-between rounded border border-red-200 bg-red-50 px-3 py-2 text-xs"
                >
                  <span className="text-red-900">
                    Job {fj.id.slice(0, 8)} ({fj.attempts}/{fj.max_attempts}):{" "}
                    {fj.last_error || "Failed"}
                  </span>
                  <button
                    type="button"
                    onClick={async () => {
                      await apiFetch(`/api/v1/jobs/${fj.id}/retry`, { method: "POST" });
                      await load();
                    }}
                    className="rounded bg-vyuh-navy px-2.5 py-1 text-[11px] font-semibold text-white"
                  >
                    Retry
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

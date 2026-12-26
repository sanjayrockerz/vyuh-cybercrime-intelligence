"use client";

import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, getSelectedDevUserId, resolveApiBaseUrl } from "@/lib/api";
import { ErrorState, LoadingState } from "@/components/StateViews";

type Case = { id: string; case_number: string; title: string };
type Conv = { id: string; case_id: string; provider: string; external_thread_id: string; participant_label: string; status: string };
type Eng = { id: string; conversation_id: string; status: string; status_reason?: string; replies_sent: number; max_autonomous_replies: number; objective: string };
type Msg = { id: string; direction: string; body_text: string; delivery_status: string; occurred_at: string };
type Connector = { provider: string; display_name: string; state: string; detail: string; live_verified: boolean; missing_requirements: string[] };
type Profile = { possible_fraud_types: { category: string; supporting_messages: number }[]; financial_identifiers: Record<string, { value: string }[]>; contact_identifiers: Record<string, { value: string }[]>; verification_status: string; cross_platform_matches: { level: string; other_account: string; review: string }[] };

const STATE_COLOR: Record<string, string> = {
  connected: "bg-green-100 text-green-800", restricted: "bg-amber-100 text-amber-800", disabled: "bg-slate-100 text-slate-600",
  error: "bg-red-100 text-red-800", pending_approval: "bg-amber-100 text-amber-800", active: "bg-green-100 text-green-800",
  escalated: "bg-red-100 text-red-800", paused: "bg-amber-100 text-amber-800", manual: "bg-blue-100 text-blue-800",
  stopped: "bg-red-100 text-red-800", completed: "bg-slate-100 text-slate-700",
};
const Pill = ({ v }: { v: string }) => <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${STATE_COLOR[v] || "bg-slate-100"}`}>{v.replace("_", " ")}</span>;
const btn = "rounded border border-slate-300 bg-white px-2 py-1 text-xs hover:bg-slate-50 disabled:opacity-40";

export default function HoneypotPage() {
  const [cases, setCases] = useState<Case[]>([]);
  const [caseId, setCaseId] = useState("");
  const [convs, setConvs] = useState<Conv[]>([]);
  const [engs, setEngs] = useState<Eng[]>([]);
  const [conns, setConns] = useState<Connector[]>([]);
  const [open, setOpen] = useState<string>("");
  const [msgs, setMsgs] = useState<Msg[]>([]);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [manual, setManual] = useState("");
  const [form, setForm] = useState({ provider: "telegram_bot", thread: "", label: "", consent: false, objective: "Identify payment and contact details" });
  const [note, setNote] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const guard = async (fn: () => Promise<unknown>) => { try { setError(""); await fn(); } catch (e) { setError((e as Error).message); } };

  const loadAll = useCallback(async () => {
    try {
      const [c, s] = await Promise.all([apiFetch<Case[]>("/api/v1/cases"), apiFetch<Connector[]>("/api/v1/integrations/status")]);
      setCases(c); setConns(s); if (!caseId && c[0]) setCaseId(c[0].id);
    } finally {
      setLoading(false);
    }
  }, [caseId]);
  const loadCase = useCallback(async () => {
    if (!caseId) return;
    const [cv, en] = await Promise.all([apiFetch<Conv[]>("/api/v1/conversations"), apiFetch<Eng[]>(`/api/v1/engagements?case_id=${caseId}`)]);
    setConvs(cv.filter((x) => x.case_id === caseId)); setEngs(en);
    if (open) { setMsgs(await apiFetch<Msg[]>(`/api/v1/conversations/${open}/messages`)); setProfile(await apiFetch<Profile>(`/api/v1/conversations/${open}/profile`)); }
  }, [caseId, open]);

  useEffect(() => { guard(loadAll); }, [loadAll]);
  useEffect(() => { guard(loadCase); const t = setInterval(() => guard(loadCase), 4000); return () => clearInterval(t); }, [loadCase]);

  const act = (id: string, verb: string, body?: object) => guard(async () => {
    await apiFetch(`/api/v1/engagements/${id}/${verb}`, { method: "POST", body: body ? JSON.stringify(body) : undefined }); await loadCase();
  });
  const register = () => guard(async () => {
    const c = await apiFetch<{ id: string }>("/api/v1/conversations", { method: "POST", body: JSON.stringify({ case_id: caseId, provider: form.provider, external_thread_id: form.thread, participant_label: form.label, consent_opt_in: form.consent }) });
    await apiFetch("/api/v1/engagements", { method: "POST", body: JSON.stringify({ case_id: caseId, conversation_id: c.id, objective: form.objective }) });
    setForm({ ...form, thread: "", label: "" }); await loadCase();
  });
  const download = (fmt: string) => guard(async () => {
    const r = await fetch(`${resolveApiBaseUrl()}/api/v1/cases/${caseId}/exports/${fmt}`, { method: "POST", headers: { "X-Dev-User-Id": getSelectedDevUserId() } });
    if (!r.ok) throw new Error(`Export failed (HTTP ${r.status})`);
    const name = /filename="([^"]+)"/.exec(r.headers.get("content-disposition") || "")?.[1] || `export.${fmt}`;
    const a = document.createElement("a"); a.href = URL.createObjectURL(await r.blob()); a.download = name; a.click();
    setNote(`${name} · SHA-256 ${r.headers.get("x-content-sha256")} · ${r.headers.get("x-export-time")}`);
  });

  if (loading) return <LoadingState />;
  const engOf = (cid: string) => engs.find((e) => e.conversation_id === cid);

  return (
    <div className="space-y-6">
      {error && <ErrorState message={error} onRetry={() => guard(loadAll)} />}
      <section className="rounded-lg border bg-white p-4">
        <h2 className="mb-2 text-sm font-semibold">Platform connections (real status; nothing is marked operational without a live probe)</h2>
        <div className="grid gap-2 md:grid-cols-3">
          {conns.map((c) => (
            <div key={c.provider} className="rounded border p-2 text-xs">
              <div className="flex items-center justify-between"><b>{c.display_name}</b><Pill v={c.state} /></div>
              <p className="mt-1 text-slate-600">{c.detail}</p>
              {c.missing_requirements.length > 0 && <p className="mt-1 text-slate-500">Needs: {c.missing_requirements.join(", ")}</p>}
            </div>
          ))}
        </div>
      </section>

      <section className="rounded-lg border bg-white p-4">
        <div className="flex flex-wrap items-center gap-2">
          <select className="rounded border p-1 text-sm" value={caseId} onChange={(e) => { setCaseId(e.target.value); setOpen(""); }}>
            {cases.map((c) => <option key={c.id} value={c.id}>{c.case_number} · {c.title}</option>)}
          </select>
          <span className="text-xs text-slate-500">Export case:</span>
          {["pdf", "xlsx", "csv_zip", "json"].map((f) => <button key={f} className={btn} onClick={() => download(f)}>{f.toUpperCase()}</button>)}
        </div>
        {note && <p className="mt-2 break-all font-mono text-xs text-slate-600">{note}</p>}
      </section>

      <section className="rounded-lg border bg-white p-4">
        <h2 className="mb-2 text-sm font-semibold">Register authorized account and request engagement approval</h2>
        <div className="flex flex-wrap items-end gap-2 text-sm">
          <select className="rounded border p-1" value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })}>
            <option value="telegram_bot">Telegram</option><option value="whatsapp_cloud">WhatsApp</option>
          </select>
          <input className="rounded border p-1" placeholder="chat id / phone" value={form.thread} onChange={(e) => setForm({ ...form, thread: e.target.value })} />
          <input className="rounded border p-1" placeholder="label" value={form.label} onChange={(e) => setForm({ ...form, label: e.target.value })} />
          <input className="min-w-64 rounded border p-1" value={form.objective} onChange={(e) => setForm({ ...form, objective: e.target.value })} />
          <label className="text-xs"><input type="checkbox" checked={form.consent} onChange={(e) => setForm({ ...form, consent: e.target.checked })} /> authorized / consenting test account</label>
          <button className={btn} disabled={!form.thread || !form.label || !form.consent} onClick={register}>Register</button>
        </div>
      </section>

      <section className="grid gap-4 lg:grid-cols-2">
        <div className="space-y-3">
          {convs.length === 0 && <p className="text-sm text-slate-500">No registered conversations for this case.</p>}
          {convs.map((c) => { const e = engOf(c.id); return (
            <div key={c.id} className={`rounded-lg border bg-white p-3 ${open === c.id ? "ring-2 ring-blue-300" : ""}`}>
              <div className="flex items-center justify-between">
                <button className="text-left text-sm font-semibold" onClick={() => setOpen(c.id)}>{c.participant_label} <span className="font-normal text-slate-500">· {c.provider} · {c.external_thread_id}</span></button>
                {e && <Pill v={e.status} />}
              </div>
              {e && <>
                <p className="mt-1 text-xs text-slate-600">{e.objective} · AI replies {e.replies_sent}/{e.max_autonomous_replies}</p>
                {e.status_reason && <p className="text-xs text-amber-700">{e.status_reason}</p>}
                <div className="mt-2 flex flex-wrap gap-1">
                  <button className={btn} disabled={!["pending_approval", "escalated"].includes(e.status)} onClick={() => act(e.id, "approve")}>Approve</button>
                  <button className={btn} disabled={!["active", "escalated"].includes(e.status)} onClick={() => act(e.id, "pause")}>Pause</button>
                  <button className={btn} disabled={!["paused", "escalated"].includes(e.status)} onClick={() => act(e.id, "resume")}>Resume</button>
                  <button className={btn} disabled={!["active", "paused", "escalated"].includes(e.status)} onClick={() => act(e.id, "takeover")}>Take over</button>
                  <button className={btn} disabled={e.status !== "manual"} onClick={() => act(e.id, "release")}>Release</button>
                  <button className={`${btn} text-red-700`} disabled={e.status === "stopped"} onClick={() => act(e.id, "stop", { reason: "Stopped by investigator" })}>Stop</button>
                </div>
                {e.status === "manual" && (
                  <div className="mt-2 flex gap-1">
                    <input className="flex-1 rounded border p-1 text-xs" placeholder="manual message" value={manual} onChange={(x) => setManual(x.target.value)} />
                    <button className={btn} disabled={!manual} onClick={() => { act(e.id, "manual-message", { body_text: manual }); setManual(""); }}>Send</button>
                  </div>)}
              </>}
            </div>); })}
        </div>

        <div className="rounded-lg border bg-white p-3">
          {!open ? <p className="text-sm text-slate-500">Select a conversation to see messages and the suspect profile.</p> : <>
            <h3 className="mb-2 text-sm font-semibold">Original messages</h3>
            <div className="max-h-72 space-y-1 overflow-y-auto">
              {msgs.map((m) => (
                <div key={m.id} className={`max-w-[85%] rounded p-2 text-xs ${m.direction === "inbound" ? "bg-slate-100" : "ml-auto bg-green-50"}`}>
                  {m.body_text}<div className="text-[10px] text-slate-500">{m.direction} · {m.delivery_status}</div>
                </div>))}
            </div>
            {profile && <div className="mt-3 space-y-1 text-xs">
              <h3 className="text-sm font-semibold">Profile (AI, unverified)</h3>
              <p>Fraud type: {profile.possible_fraud_types.map((f) => `${f.category} (${f.supporting_messages})`).join(", ") || "none detected"}</p>
              {[...Object.entries(profile.financial_identifiers), ...Object.entries(profile.contact_identifiers)].map(([t, v]) => <p key={t}>{t}: <span className="font-mono">{v.map((x) => x.value).join(", ")}</span></p>)}
              {profile.cross_platform_matches.map((m, i) => <p key={i}>Match ({m.level}) with {m.other_account} · review: {m.review}</p>)}
              <p className="text-slate-500">Verification: {profile.verification_status}. Investigative lead only, not an identification.</p>
            </div>}
          </>}
        </div>
      </section>
    </div>
  );
}

"use client";

import Link from "next/link";
import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, CaseItem } from "@/lib/api";
import { EmptyState, ErrorState, LoadingState } from "@/components/StateViews";

export default function CasesPage() {
  const [cases, setCases] = useState<CaseItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const [caseNumber, setCaseNumber] = useState("");
  const [title, setTitle] = useState("");
  const [scamCategory, setScamCategory] = useState("financial_fraud");
  const [reportedLossInr, setReportedLossInr] = useState("150000");
  const [summary, setSummary] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await apiFetch<CaseItem[]>("/api/v1/cases");
      setCases(data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cases");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setCreating(true);
    setCreateError(null);
    try {
      await apiFetch<CaseItem>("/api/v1/cases", {
        method: "POST",
        body: JSON.stringify({
          case_number: caseNumber,
          title,
          scam_category: scamCategory,
          reported_loss_inr: Number(reportedLossInr) || 0,
          summary,
        }),
      });
      setCaseNumber("");
      setTitle("");
      setSummary("");
      await load();
    } catch (err) {
      setCreateError(err instanceof Error ? err.message : "Failed to create case");
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-bold text-navy-900">Cases</h2>
        <p className="text-sm text-slate-600">
          Persistent cybercrime case registry with role-scoped access.
        </p>
      </div>

      <form
        onSubmit={handleCreate}
        className="rounded-lg border border-slate-200 bg-white p-5 shadow-sm space-y-4"
      >
        <h3 className="text-sm font-semibold text-navy-900">Register New Case</h3>
        {createError && (
          <div className="rounded bg-red-50 border border-red-200 px-3 py-2 text-xs text-red-800">
            {createError}
          </div>
        )}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <label className="block text-xs font-medium text-slate-700">Case Number</label>
            <input
              required
              value={caseNumber}
              onChange={(e) => setCaseNumber(e.target.value)}
              placeholder="TN-CCW-2026-SYN-0003"
              className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Title</label>
            <input
              required
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Synthetic UPI Mule Investigation"
              className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Category</label>
            <select
              value={scamCategory}
              onChange={(e) => setScamCategory(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
            >
              <option value="financial_fraud">Financial / UPI Fraud</option>
              <option value="investment_fraud">Investment Scam</option>
              <option value="digital_arrest">Digital Arrest Extortion</option>
              <option value="apk_malware">Deceptive APK / Malware</option>
            </select>
          </div>
          <div>
            <label className="block text-xs font-medium text-slate-700">Reported Loss (INR)</label>
            <input
              type="number"
              min="0"
              value={reportedLossInr}
              onChange={(e) => setReportedLossInr(e.target.value)}
              className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
            />
          </div>
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-700">Summary</label>
          <textarea
            rows={2}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Brief intake summary..."
            className="mt-1 w-full rounded border border-slate-300 px-3 py-1.5 text-sm focus:border-teal-600 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          disabled={creating}
          className="rounded bg-teal-600 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-500 disabled:opacity-50"
        >
          {creating ? "Creating..." : "Create Case"}
        </button>
      </form>

      {loading ? (
        <LoadingState />
      ) : error ? (
        <ErrorState message={error} onRetry={load} />
      ) : cases.length === 0 ? (
        <EmptyState
          title="No Accessible Cases"
          description="Your current test identity is not assigned to any cases yet."
        />
      ) : (
        <div className="space-y-3">
          {cases.map((c) => (
            <Link
              key={c.id}
              href={`/cases/${c.id}`}
              className="block rounded-lg border border-slate-200 bg-white p-5 shadow-sm transition hover:border-teal-500"
            >
              <div className="flex items-center justify-between">
                <div>
                  <span className="text-xs font-mono font-semibold text-teal-600">
                    {c.case_number}
                  </span>
                  <h3 className="text-base font-semibold text-navy-900">{c.title}</h3>
                </div>
                <span className="rounded-full bg-navy-900 px-3 py-1 text-xs font-medium text-white uppercase">
                  {c.status}
                </span>
              </div>
              <p className="mt-2 text-xs text-slate-600 line-clamp-2">{c.summary}</p>
              <div className="mt-3 flex gap-4 text-xs text-slate-500">
                <span>Unit: {c.jurisdiction_unit}</span>
                <span>Loss: INR {c.reported_loss_inr.toLocaleString("en-IN")}</span>
                <span>Category: {c.scam_category}</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}

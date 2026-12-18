"use client";

import React from "react";
import { X, ShieldCheck, ExternalLink } from "lucide-react";
import Link from "next/link";
import { EvidenceRecordItem } from "@/lib/api";

export function EvidencePreviewModal({
  record,
  onClose,
}: {
  record: EvidenceRecordItem | null;
  onClose: () => void;
}) {
  if (!record) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Evidence record preview"
    >
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white shadow-xl">
        <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-vyuh-teal">
              Immutable Evidence Record
            </span>
            <h3 className="text-base font-bold text-vyuh-navy">{record.title}</h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-vyuh-navy"
            aria-label="Close preview"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3.5">
            <p className="text-[11px] font-semibold uppercase text-slate-500">
              Original Content (Untouched)
            </p>
            <p className="mt-1.5 text-xs leading-relaxed text-vyuh-navy">
              {record.raw_content}
            </p>
          </div>

          <div className="space-y-1.5 text-xs">
            <div className="flex items-center gap-1.5 text-vyuh-teal font-medium">
              <ShieldCheck className="h-4 w-4" />
              <span>T0 {record.hash_algorithm.toUpperCase()} Digest</span>
            </div>
            <p className="font-mono text-[11px] text-slate-600 break-all rounded bg-slate-50 border border-slate-200 px-2.5 py-1.5">
              {record.sha256_digest}
            </p>
            <p className="text-[11px] text-slate-500 pt-1">
              BSA Sec 63 Part A:{" "}
              <span className="font-medium text-vyuh-navy">
                {record.bsa_63_part_a_ready ? "Ready" : "Missing"}
              </span>{" "}
              · Part B:{" "}
              <span className="font-medium text-vyuh-navy">
                {record.bsa_63_part_b_signed_by_id
                  ? "Signed by Forensic Expert"
                  : "Pending Human Sign-off"}
              </span>
            </p>
          </div>
        </div>

        <div className="flex items-center justify-between border-t border-slate-200 px-5 py-3 bg-slate-50 rounded-b-xl">
          <Link
            href={`/cases/${record.case_id}`}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-vyuh-teal hover:underline"
          >
            <span>Open parent case dossier</span>
            <ExternalLink className="h-3.5 w-3.5" />
          </Link>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 bg-white px-3.5 py-1.5 text-xs font-semibold text-vyuh-navy hover:bg-slate-100"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
}

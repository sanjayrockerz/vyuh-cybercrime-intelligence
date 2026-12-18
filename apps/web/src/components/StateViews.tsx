"use client";

import React from "react";

export function LoadingState({ label = "Loading live data from VYUH API..." }: { label?: string }) {
  return (
    <div className="rounded-xl border border-vyuh-border bg-white p-8 text-center shadow-sm">
      <div className="mx-auto mb-3 h-6 w-6 animate-spin rounded-full border-2 border-vyuh-teal border-t-transparent" />
      <p className="text-sm font-medium text-vyuh-text">{label}</p>
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
}: {
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div className="rounded-xl border border-red-200 bg-red-50 p-6 text-red-900">
      <p className="text-sm font-semibold">Request Failed</p>
      <p className="mt-1 text-sm">{message}</p>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="mt-3 rounded-lg bg-vyuh-navy px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-vyuh-navyHover"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function EmptyState({
  title,
  description,
}: {
  title: string;
  description: string;
}) {
  return (
    <div className="rounded-xl border border-dashed border-vyuh-border bg-white p-8 text-center">
      <p className="text-sm font-semibold text-vyuh-text">{title}</p>
      <p className="mt-1 text-xs text-vyuh-muted">{description}</p>
    </div>
  );
}

export interface LoadingStateProps {
  label?: string;
}

export function LoadingState({ label = "Loading..." }: LoadingStateProps) {
  return (
    <div className="flex min-h-[120px] items-center justify-center gap-3 rounded-xl border border-slate-200 bg-white px-4 py-8 text-base text-slate-600">
      <span
        className="h-5 w-5 animate-spin rounded-full border-2 border-slate-300 border-t-slate-900"
        aria-hidden="true"
      />
      <span>{label}</span>
    </div>
  );
}

export function ProcessingSkeleton() {
  return (
    <div className="animate-pulse space-y-6 rounded-xl border border-slate-700 bg-slate-900/80 p-6">
      <div>
        <div className="mb-2 h-4 w-24 rounded bg-slate-700" />
        <div className="h-6 w-3/4 rounded bg-slate-700" />
      </div>
      <div>
        <div className="mb-2 h-4 w-16 rounded bg-slate-700" />
        <div className="space-y-2">
          <div className="h-4 w-full rounded bg-slate-700" />
          <div className="h-4 w-5/6 rounded bg-slate-700" />
          <div className="h-4 w-4/6 rounded bg-slate-700" />
        </div>
      </div>
      <div className="grid grid-cols-2 gap-4">
        <div>
          <div className="mb-2 h-4 w-20 rounded bg-slate-700" />
          <div className="h-9 rounded bg-slate-700" />
        </div>
        <div>
          <div className="mb-2 h-4 w-24 rounded bg-slate-700" />
          <div className="h-9 rounded bg-slate-700" />
        </div>
      </div>
      <div>
        <div className="mb-2 h-4 w-28 rounded bg-slate-700" />
        <div className="flex flex-wrap gap-2">
          <div className="h-6 w-16 rounded-full bg-slate-700" />
          <div className="h-6 w-20 rounded-full bg-slate-700" />
          <div className="h-6 w-14 rounded-full bg-slate-700" />
        </div>
      </div>
    </div>
  );
}

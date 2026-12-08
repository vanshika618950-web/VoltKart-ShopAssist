import { AdminMetrics } from "../types";

export function CategoryBarChart({ data }: { data: AdminMetrics["queries_by_category"] }) {
  const max = Math.max(...data.map((d) => d.count), 1);

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
      <h3 className="text-sm font-semibold text-slate-900 mb-3">Queries by Category</h3>
      {data.length === 0 ? (
        <p className="text-xs text-slate-500">No queries recorded yet.</p>
      ) : (
        <div className="space-y-2.5">
          {data.map((item) => {
            const pct = Math.round((item.count / max) * 100);
            return (
              <div key={item.raw_category}>
                <div className="flex justify-between text-xs mb-1">
                  <span className="font-medium text-slate-700">{item.category}</span>
                  <span className="font-semibold text-slate-900">{item.count}</span>
                </div>
                <div className="w-full bg-slate-100 rounded-full h-2.5 overflow-hidden">
                  <div
                    className="bg-volt-600 h-2.5 rounded-full transition-all duration-300"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function TrendOverTimeChart({ data }: { data: AdminMetrics["trend_over_time"] }) {
  const maxDay = Math.max(...data.map((d) => d.resolved + d.escalated + d.unresolved), 1);

  return (
    <div className="bg-white border border-slate-200 rounded-xl p-4 shadow-sm">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-sm font-semibold text-slate-900">Outcomes Over Time (Last 7 Days)</h3>
        <div className="flex items-center gap-3 text-[11px] text-slate-600">
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-sm bg-emerald-500 inline-block" /> Resolved
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-sm bg-rose-500 inline-block" /> Escalated
          </span>
          <span className="inline-flex items-center gap-1">
            <span className="w-2.5 h-2.5 rounded-sm bg-amber-400 inline-block" /> Unresolved
          </span>
        </div>
      </div>

      <div className="grid grid-cols-7 gap-2 items-end h-36 pt-2 border-b border-slate-200">
        {data.map((day) => {
          const total = day.resolved + day.escalated + day.unresolved;
          const resH = Math.round((day.resolved / maxDay) * 100);
          const escH = Math.round((day.escalated / maxDay) * 100);
          const unrH = Math.round((day.unresolved / maxDay) * 100);
          return (
            <div key={day.date} className="flex flex-col items-center justify-end h-full">
              <div className="w-full max-w-[32px] flex flex-col-reverse justify-start rounded-t overflow-hidden bg-slate-50" style={{ height: "110px" }} title={`${day.date}: ${total} total`}>
                {day.resolved > 0 && (
                  <div className="bg-emerald-500 w-full" style={{ height: `${Math.max(resH, 10)}%` }} />
                )}
                {day.escalated > 0 && (
                  <div className="bg-rose-500 w-full" style={{ height: `${Math.max(escH, 10)}%` }} />
                )}
                {day.unresolved > 0 && (
                  <div className="bg-amber-400 w-full" style={{ height: `${Math.max(unrH, 10)}%` }} />
                )}
              </div>
            </div>
          );
        })}
      </div>
      <div className="grid grid-cols-7 gap-2 mt-1.5">
        {data.map((day) => (
          <div key={day.date} className="text-center text-[10px] text-slate-500">
            <div>{day.date}</div>
            <div className="font-semibold text-slate-700">{day.resolved + day.escalated + day.unresolved}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

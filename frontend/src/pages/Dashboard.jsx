import { useEffect, useState } from 'react';
import { TrendingUp, Award, History } from 'lucide-react';
import { api } from '../api';

export default function Dashboard() {
  const [history, setHistory] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .quizHistory()
      .then(setHistory)
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="text-sm text-slate-400 py-12 text-center">Loading progress metrics...</div>;
  }

  const avgScore =
    history.length > 0
      ? (history.reduce((sum, item) => sum + item.accuracy_pct, 0) / history.length).toFixed(1)
      : '0.0';

  const latestScore = history.length > 0 ? history[history.length - 1].accuracy_pct : 0;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Progress Dashboard</h2>
        <p className="text-sm text-slate-400 mt-1">
          Track score improvements across diagnostic quiz attempts over time.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5">
            <History className="w-4 h-4 text-indigo-400" /> Total Attempts
          </div>
          <div className="text-3xl font-bold text-white mt-2">{history.length}</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5">
            <TrendingUp className="w-4 h-4 text-emerald-400" /> Average Accuracy
          </div>
          <div className="text-3xl font-bold text-white mt-2">{avgScore}%</div>
        </div>
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <div className="text-xs text-slate-400 flex items-center gap-1.5">
            <Award className="w-4 h-4 text-amber-400" /> Latest Attempt
          </div>
          <div className="text-3xl font-bold text-white mt-2">{latestScore}%</div>
        </div>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4">
        <h3 className="text-base font-semibold text-white">Attempt-over-Attempt Accuracy</h3>
        {history.length === 0 ? (
          <p className="text-sm text-slate-400">No quiz attempts recorded yet.</p>
        ) : (
          <div className="flex items-end gap-3 h-48 pt-4 overflow-x-auto pb-2">
            {history.map((item) => {
              const barColor =
                item.accuracy_pct >= 80
                  ? 'bg-emerald-500'
                  : item.accuracy_pct >= 50
                  ? 'bg-amber-500'
                  : 'bg-rose-500';
              return (
                <div key={item.id} className="flex flex-col items-center justify-end h-full min-w-[72px] flex-1">
                  <div className="text-xs font-semibold text-slate-200 mb-1">{item.accuracy_pct}%</div>
                  <div className="w-full max-w-[44px] bg-slate-950 rounded-t-lg h-32 flex items-end overflow-hidden border border-slate-800">
                    <div
                      className={`w-full rounded-t-lg transition-all duration-500 ${barColor}`}
                      style={{ height: `${Math.max(item.accuracy_pct, 6)}%` }}
                    />
                  </div>
                  <div className="text-[11px] text-slate-400 mt-2 truncate max-w-[90px]" title={item.topic_name}>
                    {item.topic_name.split(' ')[0]} #{item.attempt_number}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 overflow-x-auto">
        <h3 className="text-base font-semibold text-white mb-4">Attempt Log</h3>
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-slate-800 text-xs text-slate-400">
              <th className="pb-2.5 font-medium">Topic</th>
              <th className="pb-2.5 font-medium">Attempt</th>
              <th className="pb-2.5 font-medium">Score</th>
              <th className="pb-2.5 font-medium">Accuracy</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {history.map((row) => (
              <tr key={row.id} className="text-slate-200">
                <td className="py-3 font-medium">{row.topic_name}</td>
                <td className="py-3 text-slate-400">#{row.attempt_number}</td>
                <td className="py-3">
                  {row.correct_answers}/{row.total_questions}
                </td>
                <td className="py-3 font-semibold">{row.accuracy_pct}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

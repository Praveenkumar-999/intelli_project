import { useEffect, useState } from 'react';
import { AlertTriangle, CheckCircle2, Activity, Sparkles, ArrowRight, Flame } from 'lucide-react';
import { api } from '../api';

const TIER_STYLES = {
  red: {
    border: 'border-rose-500/40',
    bg: 'bg-rose-950/20',
    badge: 'bg-rose-500/20 text-rose-300 border-rose-500/40',
    bar: 'bg-rose-500',
  },
  yellow: {
    border: 'border-amber-500/40',
    bg: 'bg-amber-950/20',
    badge: 'bg-amber-500/20 text-amber-300 border-amber-500/40',
    bar: 'bg-amber-500',
  },
  green: {
    border: 'border-emerald-500/40',
    bg: 'bg-emerald-950/20',
    badge: 'bg-emerald-500/20 text-emerald-300 border-emerald-500/40',
    bar: 'bg-emerald-500',
  },
};

export default function GapReport({ onStartQuiz, onOpenChat }) {
  const [report, setReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    setLoading(true);
    api
      .gapReport()
      .then(setReport)
      .catch((err) => setError(err.message))
      .finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="text-sm text-slate-400 py-12 text-center">Computing diagnostic gap report...</div>;
  }
  if (error) {
    return <div className="text-sm text-rose-300 bg-rose-950/60 border border-rose-800/60 rounded-xl p-4">{error}</div>;
  }
  if (!report) return null;

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Diagnostic Gap Report</h2>
        <p className="text-sm text-slate-400 mt-1">
          Topics sorted by Revision Priority = (1 − Accuracy) × Exam Weightage. Weak & high-weightage areas appear first.
        </p>
      </div>

      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="bg-slate-900 border border-slate-800 rounded-2xl p-4">
          <div className="text-xs text-slate-400 flex items-center gap-1.5">
            <Activity className="w-3.5 h-3.5 text-indigo-400" /> Overall Mastery
          </div>
          <div className="text-3xl font-bold text-white mt-2">{report.overall_accuracy_pct}%</div>
        </div>
        <div className="bg-rose-950/25 border border-rose-800/40 rounded-2xl p-4">
          <div className="text-xs text-rose-300 flex items-center gap-1.5">
            <AlertTriangle className="w-3.5 h-3.5" /> Weak (&lt; 50%)
          </div>
          <div className="text-3xl font-bold text-rose-200 mt-2">{report.weak_count}</div>
        </div>
        <div className="bg-amber-950/25 border border-amber-800/40 rounded-2xl p-4">
          <div className="text-xs text-amber-300">Medium (50% – 79%)</div>
          <div className="text-3xl font-bold text-amber-200 mt-2">{report.medium_count}</div>
        </div>
        <div className="bg-emerald-950/25 border border-emerald-800/40 rounded-2xl p-4">
          <div className="text-xs text-emerald-300 flex items-center gap-1.5">
            <CheckCircle2 className="w-3.5 h-3.5" /> Strong (≥ 80%)
          </div>
          <div className="text-3xl font-bold text-emerald-200 mt-2">{report.strong_count}</div>
        </div>
      </div>

      <div className="space-y-4">
        {report.topics.length === 0 ? (
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-8 text-center text-sm text-slate-400">
            No syllabus topics mapped yet. Go to Materials & Syllabus to extract topics.
          </div>
        ) : (
          report.topics.map((topic) => {
            const style = TIER_STYLES[topic.badge_color] || TIER_STYLES.red;
            return (
              <div key={topic.topic_id} className={`rounded-2xl border p-5 space-y-3 ${style.bg} ${style.border}`}>
                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
                  <div className="flex items-center gap-3 flex-wrap">
                    <span className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${style.badge}`}>
                      {topic.status}
                    </span>
                    <h3 className="text-lg font-bold text-white">{topic.topic_name}</h3>
                    <span className="inline-flex items-center gap-1 text-xs text-amber-300/90 bg-slate-950/60 px-2.5 py-0.5 rounded-full border border-slate-800">
                      <Flame className="w-3 h-3" /> {topic.past_paper_frequency} Past Qs • Priority {topic.priority_score}
                    </span>
                  </div>
                  <div className="text-right shrink-0">
                    <div className="text-xl font-bold text-white">{topic.accuracy_pct}%</div>
                    <div className="text-[11px] text-slate-400">
                      {topic.attempts_count > 0
                        ? `${topic.correct_answers}/${topic.total_questions} (${topic.attempts_count} attempt${topic.attempts_count > 1 ? 's' : ''})`
                        : 'Not yet tested'}
                    </div>
                  </div>
                </div>

                <div className="w-full h-2 bg-slate-950 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${style.bar}`}
                    style={{ width: `${Math.max(topic.accuracy_pct, 4)}%` }}
                  />
                </div>

                <div className="text-sm text-slate-200 bg-slate-950/60 border border-slate-800/80 rounded-xl p-3">
                  <span className="text-xs font-semibold uppercase tracking-wider text-slate-400 mr-2">Diagnosis:</span>
                  {topic.diagnostic_reason}
                </div>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    onClick={() => onStartQuiz(topic.topic_id)}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-xs font-semibold transition cursor-pointer"
                  >
                    Diagnose / Retest <ArrowRight className="w-3.5 h-3.5" />
                  </button>
                  <button
                    onClick={() => onOpenChat({ id: topic.topic_id, name: topic.topic_name })}
                    className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 text-xs font-semibold transition cursor-pointer"
                  >
                    <Sparkles className="w-3.5 h-3.5" /> Explain This Topic
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>
    </div>
  );
}

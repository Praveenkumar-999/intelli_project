import { useEffect, useState } from 'react';
import { CalendarClock, Loader2, Clock, CheckSquare } from 'lucide-react';
import { api } from '../api';

export default function RevisionPlan() {
  const [daysLeft, setDaysLeft] = useState(5);
  const [hoursPerDay, setHoursPerDay] = useState(2);
  const [plan, setPlan] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    api
      .latestRevisionPlan()
      .then((res) => {
        if (res) setPlan(res);
      })
      .catch(() => {});
  }, []);

  async function handleGenerate(e) {
    e.preventDefault();
    setLoading(true);
    setError('');
    try {
      const res = await api.generateRevisionPlan(daysLeft, hoursPerDay);
      setPlan(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-2xl font-bold text-white">Adaptive Revision Plan</h2>
        <p className="text-sm text-slate-400 mt-1">
          Generates a daily timetable tailored to your exam timeline and weighted by your latest Gap Report.
        </p>
      </div>

      <form
        onSubmit={handleGenerate}
        className="bg-slate-900 border border-slate-800 rounded-2xl p-5 grid grid-cols-1 sm:grid-cols-3 gap-4 items-end"
      >
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1.5">Days Until Exam</label>
          <input
            type="number"
            min={1}
            max={90}
            value={daysLeft}
            onChange={(e) => setDaysLeft(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white focus:outline-none focus:border-indigo-500"
          />
        </div>
        <div>
          <label className="block text-xs font-medium text-slate-400 mb-1.5">Study Hours / Day</label>
          <input
            type="number"
            min={0.5}
            max={16}
            step={0.5}
            value={hoursPerDay}
            onChange={(e) => setHoursPerDay(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white focus:outline-none focus:border-indigo-500"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-semibold transition cursor-pointer"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <CalendarClock className="w-4 h-4" />}
          {loading ? 'Building Schedule...' : 'Generate Adaptive Plan'}
        </button>
      </form>

      {error && (
        <div className="text-sm text-rose-300 bg-rose-950/60 border border-rose-800/60 rounded-xl p-4">{error}</div>
      )}

      {plan && (
        <div className="space-y-4">
          <div className="bg-indigo-950/35 border border-indigo-800/50 rounded-2xl p-4 text-sm text-indigo-200">
            <span className="font-semibold text-white">Strategy Summary:</span> {plan.summary}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {plan.schedule.map((day) => (
              <div key={day.day} className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
                <div className="flex items-center justify-between gap-2 border-b border-slate-800 pb-3">
                  <h3 className="font-bold text-white text-sm">{day.title}</h3>
                  <span className="inline-flex items-center gap-1 text-xs text-slate-400 shrink-0">
                    <Clock className="w-3.5 h-3.5" /> {day.total_hours}h
                  </span>
                </div>

                <div className="space-y-3">
                  {day.sessions.map((sess, idx) => (
                    <div key={idx} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800/80 space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-sm font-semibold text-white">{sess.topic_name}</span>
                        <span className="text-xs px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
                          {sess.priority} • {sess.hours}h
                        </span>
                      </div>
                      <ul className="space-y-1">
                        {sess.action_items.map((act, aIdx) => (
                          <li key={aIdx} className="text-xs text-slate-400 flex items-start gap-2">
                            <CheckSquare className="w-3.5 h-3.5 text-indigo-400 shrink-0 mt-0.5" />
                            <span>{act}</span>
                          </li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

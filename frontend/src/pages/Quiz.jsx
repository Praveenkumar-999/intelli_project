import { useEffect, useState } from 'react';
import { BookOpenCheck, CheckCircle2, XCircle, Loader2, FileBadge, Sparkles } from 'lucide-react';
import { api } from '../api';

export default function Quiz({ initialTopicId, onQuizCompleted, onOpenChat }) {
  const [topics, setTopics] = useState([]);
  const [selectedTopicId, setSelectedTopicId] = useState(initialTopicId || '');
  const [questions, setQuestions] = useState([]);
  const [answers, setAnswers] = useState({});
  const [loading, setLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  useEffect(() => {
    api.listTopics().then((list) => {
      setTopics(list);
      if (initialTopicId) {
        setSelectedTopicId(initialTopicId);
      } else if (list.length > 0 && !selectedTopicId) {
        setSelectedTopicId(list[0].id);
      }
    }).catch((err) => setError(err.message));
  }, [initialTopicId]);

  async function handleGenerate() {
    if (!selectedTopicId) return;
    setLoading(true);
    setError('');
    setResult(null);
    setAnswers({});
    try {
      const qs = await api.generateQuiz(selectedTopicId, 3);
      setQuestions(qs);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setSubmitting(true);
    setError('');
    try {
      const payload = questions.map((q) => ({
        question_id: q.id,
        question: q.question,
        question_type: q.question_type,
        options: q.options,
        correct_answer: q.correct_answer,
        student_answer: answers[q.id] || '',
        citation: q.citation,
        source_excerpt: q.source_excerpt || '',
        explanation: q.explanation || '',
      }));
      const res = await api.submitQuiz(Number(selectedTopicId), payload);
      setResult(res);
      if (onQuizCompleted) onQuizCompleted(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Grounded Diagnostic Quiz</h2>
          <p className="text-sm text-slate-400 mt-1">
            Every question is generated strictly from retrieved study chunks and displays its exact page citation.
          </p>
        </div>
        {selectedTopicId && onOpenChat && (
          <button
            onClick={() => {
              const t = topics.find((x) => x.id === Number(selectedTopicId));
              if (t) onOpenChat(t);
            }}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-indigo-300 text-xs font-semibold transition cursor-pointer shrink-0"
          >
            <Sparkles className="w-4 h-4" /> Ask Grounded Tutor
          </button>
        )}
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5 flex flex-col sm:flex-row items-stretch sm:items-end gap-4">
        <div className="flex-1">
          <label className="block text-xs font-medium text-slate-400 mb-1.5">Select Syllabus Topic to Diagnose</label>
          <select
            value={selectedTopicId}
            onChange={(e) => setSelectedTopicId(Number(e.target.value))}
            className="w-full px-3.5 py-2.5 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white focus:outline-none focus:border-indigo-500"
          >
            {topics.map((t) => (
              <option key={t.id} value={t.id}>
                {t.name} (Past Paper Freq: {t.past_paper_frequency})
              </option>
            ))}
          </select>
        </div>
        <button
          onClick={handleGenerate}
          disabled={loading || !selectedTopicId}
          className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-semibold transition cursor-pointer"
        >
          {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <BookOpenCheck className="w-4 h-4" />}
          {loading ? 'Retrieving & Generating...' : 'Generate Diagnostic Quiz'}
        </button>
      </div>

      {error && (
        <div className="text-sm text-rose-300 bg-rose-950/60 border border-rose-800/60 rounded-xl px-4 py-3">
          {error}
        </div>
      )}

      {questions.length > 0 && !result && (
        <form onSubmit={handleSubmit} className="space-y-4">
          {questions.map((q, idx) => (
            <div key={q.id} className="bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-3">
              <div className="flex items-start justify-between gap-3">
                <div className="text-sm font-semibold text-white">
                  <span className="text-indigo-400 mr-2">Q{idx + 1}.</span>
                  {q.question}
                </div>
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-indigo-950/70 border border-indigo-800/60 text-indigo-300 text-[11px] font-medium shrink-0">
                  <FileBadge className="w-3 h-3" /> {q.citation}
                </span>
              </div>

              {q.question_type === 'mcq' && q.options.length > 0 ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-1">
                  {q.options.map((opt, optIdx) => {
                    const selected = answers[q.id] === opt;
                    return (
                      <label
                        key={optIdx}
                        className={`flex items-center gap-2.5 p-3 rounded-xl border text-sm cursor-pointer transition ${
                          selected
                            ? 'bg-indigo-600/20 border-indigo-500 text-white'
                            : 'bg-slate-950/60 border-slate-800 text-slate-300 hover:border-slate-700'
                        }`}
                      >
                        <input
                          type="radio"
                          name={q.id}
                          value={opt}
                          checked={selected}
                          onChange={() => setAnswers((prev) => ({ ...prev, [q.id]: opt }))}
                          className="accent-indigo-500"
                        />
                        <span>{opt}</span>
                      </label>
                    );
                  })}
                </div>
              ) : (
                <textarea
                  rows={3}
                  placeholder="Write your short answer based on your study notes..."
                  value={answers[q.id] || ''}
                  onChange={(e) => setAnswers((prev) => ({ ...prev, [q.id]: e.target.value }))}
                  className="w-full p-3 rounded-xl bg-slate-950 border border-slate-800 text-sm text-white focus:outline-none focus:border-indigo-500"
                />
              )}
            </div>
          ))}

          <button
            type="submit"
            disabled={submitting}
            className="w-full py-3 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white font-semibold text-sm transition cursor-pointer"
          >
            {submitting ? 'Evaluating Answers...' : 'Submit Diagnostic Quiz'}
          </button>
        </form>
      )}

      {result && (
        <div className="space-y-4">
          <div className="bg-slate-900 border border-slate-800 rounded-2xl p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
            <div>
              <div className="text-xs uppercase tracking-wider text-slate-400 font-semibold">
                Attempt #{result.attempt_number} • {result.topic_name}
              </div>
              <div className="text-3xl font-bold text-white mt-1">
                {result.accuracy_pct}%{' '}
                <span className="text-sm font-normal text-slate-400">
                  ({result.correct_answers}/{result.total_questions} correct)
                </span>
              </div>
            </div>
            <button
              onClick={handleGenerate}
              className="px-4 py-2 rounded-xl bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-semibold transition cursor-pointer"
            >
              Retake Diagnostic Quiz
            </button>
          </div>

          {result.evaluations.map((ev, idx) => (
            <div
              key={ev.question_id}
              className={`p-5 rounded-2xl border space-y-2 ${
                ev.is_correct
                  ? 'bg-emerald-950/25 border-emerald-800/50'
                  : 'bg-rose-950/25 border-rose-800/50'
              }`}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2 text-sm font-semibold text-white">
                  {ev.is_correct ? (
                    <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
                  ) : (
                    <XCircle className="w-5 h-5 text-rose-400 shrink-0" />
                  )}
                  <span>
                    Q{idx + 1}: {ev.question}
                  </span>
                </div>
                <span className="text-xs px-2.5 py-1 rounded-full bg-slate-900 border border-slate-700 text-slate-300 shrink-0">
                  {ev.citation}
                </span>
              </div>
              <div className="text-xs text-slate-300 pl-7">
                <span className="text-slate-400">Your Answer:</span> {ev.student_answer || '(blank)'}
              </div>
              <div className="text-sm text-slate-200 pl-7">{ev.feedback}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

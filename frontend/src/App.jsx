import { useEffect, useState } from 'react';
import {
  Stethoscope,
  UploadCloud,
  BookOpenCheck,
  Activity,
  CalendarClock,
  TrendingUp,
  LogOut,
} from 'lucide-react';
import { api, getToken, setToken } from './api';
import Login from './pages/Login';
import Upload from './pages/Upload';
import Quiz from './pages/Quiz';
import GapReport from './pages/GapReport';
import RevisionPlan from './pages/RevisionPlan';
import Dashboard from './pages/Dashboard';
import TopicChat from './components/TopicChat';

const NAV_ITEMS = [
  { id: 'gap', label: 'Gap Report', icon: Activity },
  { id: 'upload', label: 'Materials & Map', icon: UploadCloud },
  { id: 'quiz', label: 'Diagnostic Quiz', icon: BookOpenCheck },
  { id: 'plan', label: 'Revision Plan', icon: CalendarClock },
  { id: 'dashboard', label: 'Progress', icon: TrendingUp },
];

export default function App() {
  const [user, setUser] = useState(null);
  const [checkingAuth, setCheckingAuth] = useState(true);
  const [activeTab, setActiveTab] = useState('gap');
  const [quizTopicId, setQuizTopicId] = useState(null);
  const [chatTopic, setChatTopic] = useState(null);

  useEffect(() => {
    if (!getToken()) {
      setCheckingAuth(false);
      return;
    }
    api
      .me()
      .then(setUser)
      .catch(() => setToken(null))
      .finally(() => setCheckingAuth(false));
  }, []);

  function handleLogout() {
    setToken(null);
    setUser(null);
  }

  function handleStartQuiz(topicId) {
    setQuizTopicId(topicId);
    setActiveTab('quiz');
  }

  if (checkingAuth) {
    return (
      <div className="min-h-screen bg-slate-950 flex items-center justify-center text-slate-400 text-sm">
        Initializing Study Clinic...
      </div>
    );
  }

  if (!user) {
    return <Login onSuccess={setUser} />;
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      <header className="border-b border-slate-800/80 bg-slate-900/70 backdrop-blur sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 py-3 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5">
            <div className="w-9 h-9 rounded-xl bg-indigo-600 flex items-center justify-center">
              <Stethoscope className="w-5 h-5 text-white" />
            </div>
            <div>
              <div className="text-sm font-bold text-white leading-tight">Intellina Study Doctor</div>
              <div className="text-[11px] text-slate-400">{user.name}</div>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-1">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  className={`inline-flex items-center gap-1.5 px-3 py-2 rounded-xl text-xs font-semibold transition cursor-pointer ${
                    active
                      ? 'bg-indigo-600 text-white'
                      : 'text-slate-400 hover:text-white hover:bg-slate-800/70'
                  }`}
                >
                  <Icon className="w-4 h-4" />
                  {item.label}
                </button>
              );
            })}
          </nav>

          <button
            onClick={handleLogout}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl text-xs font-medium text-slate-400 hover:text-white hover:bg-slate-800 transition cursor-pointer"
          >
            <LogOut className="w-4 h-4" /> Sign Out
          </button>
        </div>

        <div className="md:hidden flex items-center gap-1 overflow-x-auto px-4 pb-2.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveTab(item.id)}
                className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold shrink-0 cursor-pointer ${
                  active ? 'bg-indigo-600 text-white' : 'text-slate-400 bg-slate-900'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>
      </header>

      <main className="flex-1 max-w-6xl w-full mx-auto px-4 py-6">
        {activeTab === 'gap' && (
          <GapReport onStartQuiz={handleStartQuiz} onOpenChat={(t) => setChatTopic(t)} />
        )}
        {activeTab === 'upload' && <Upload />}
        {activeTab === 'quiz' && (
          <Quiz
            initialTopicId={quizTopicId}
            onOpenChat={(t) => setChatTopic(t)}
          />
        )}
        {activeTab === 'plan' && <RevisionPlan />}
        {activeTab === 'dashboard' && <Dashboard />}
      </main>

      {chatTopic && <TopicChat topic={chatTopic} onClose={() => setChatTopic(null)} />}
    </div>
  );
}

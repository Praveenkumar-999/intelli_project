const API_BASE = '/api';

export function getToken() {
  return localStorage.getItem('intellina_token');
}

export function setToken(token) {
  if (token) {
    localStorage.setItem('intellina_token', token);
  } else {
    localStorage.removeItem('intellina_token');
  }
}

async function request(path, options = {}) {
  const token = getToken();
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  if (!(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    let message = `Request failed (${res.status})`;
    try {
      const err = await res.json();
      message = err.detail || message;
    } catch {
      // ignore
    }
    throw new Error(message);
  }
  return res.json();
}

export const api = {
  health: () => request('/health'),
  login: (email, password) =>
    request('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    }),
  register: (name, email, password) =>
    request('/auth/register', {
      method: 'POST',
      body: JSON.stringify({ name, email, password }),
    }),
  me: () => request('/auth/me'),

  listDocuments: () => request('/documents'),
  uploadDocument: (file, docType) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('doc_type', docType);
    return request('/documents/upload', { method: 'POST', body: fd });
  },
  deleteDocument: (docId) => request(`/documents/${docId}`, { method: 'DELETE' }),

  listTopics: () => request('/topics'),
  mapTopics: () => request('/topics/map', { method: 'POST' }),

  generateQuiz: (topicId, numQuestions = 3) =>
    request(`/quiz/generate/${topicId}?num_questions=${numQuestions}`, { method: 'POST' }),
  submitQuiz: (topicId, answers) =>
    request('/quiz/submit', {
      method: 'POST',
      body: JSON.stringify({ topic_id: topicId, answers }),
    }),
  quizHistory: () => request('/quiz/history'),

  gapReport: () => request('/gap-report'),

  generateRevisionPlan: (daysLeft, hoursPerDay) =>
    request('/revision-plan', {
      method: 'POST',
      body: JSON.stringify({ days_left: Number(daysLeft), hours_per_day: Number(hoursPerDay) }),
    }),
  latestRevisionPlan: () => request('/revision-plan/latest'),

  explainTopic: (topicId, question, history = []) =>
    request('/chat/explain', {
      method: 'POST',
      body: JSON.stringify({ topic_id: topicId, question, history }),
    }),
};

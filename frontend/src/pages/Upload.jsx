import { useEffect, useState } from 'react';
import { UploadCloud, FileText, Trash2, GitBranch, Loader2, CheckCircle2, Flame } from 'lucide-react';
import { api } from '../api';

const DOC_TYPES = [
  { value: 'syllabus', label: 'Syllabus', desc: 'Course outline & unit list' },
  { value: 'notes', label: 'Study Material', desc: 'Textbook chapters & lecture notes' },
  { value: 'past_paper', label: 'Past Papers', desc: 'Previous exams for weightage' },
];

export default function Upload({ onTopicsUpdated }) {
  const [documents, setDocuments] = useState([]);
  const [topics, setTopics] = useState([]);
  const [docType, setDocType] = useState('notes');
  const [file, setFile] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [mapping, setMapping] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  async function loadData() {
    try {
      const [docsRes, topicsRes] = await Promise.all([api.listDocuments(), api.listTopics()]);
      setDocuments(docsRes);
      setTopics(topicsRes);
    } catch (err) {
      setError(err.message);
    }
  }

  useEffect(() => {
    loadData();
  }, []);

  async function handleUpload(e) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setError('');
    setMessage('');
    try {
      const uploaded = await api.uploadDocument(file, docType);
      setMessage(`Indexed "${uploaded.filename}" (${uploaded.page_count} pages, ${uploaded.chunk_count} chunks) into ChromaDB.`);
      setFile(null);
      await loadData();
    } catch (err) {
      setError(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function handleDelete(docId) {
    try {
      await api.deleteDocument(docId);
      await loadData();
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleMapTopics() {
    setMapping(true);
    setError('');
    setMessage('');
    try {
      const mapped = await api.mapTopics();
      setTopics(mapped);
      setMessage(`Extracted ${mapped.length} syllabus topics and calculated past-paper exam weightage.`);
      if (onTopicsUpdated) onTopicsUpdated(mapped);
    } catch (err) {
      setError(err.message);
    } finally {
      setMapping(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Course Materials & Syllabus Map</h2>
          <p className="text-sm text-slate-400 mt-1">
            Upload PDFs or `.txt` files. Every chunk is tagged with filename, page number, and section for strict citations.
          </p>
        </div>
        <button
          onClick={handleMapTopics}
          disabled={mapping}
          className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-sm font-semibold transition cursor-pointer shrink-0"
        >
          {mapping ? <Loader2 className="w-4 h-4 animate-spin" /> : <GitBranch className="w-4 h-4" />}
          {mapping ? 'Mapping Syllabus...' : 'Extract Syllabus & Weightage'}
        </button>
      </div>

      {message && (
        <div className="flex items-center gap-2 text-sm text-emerald-300 bg-emerald-950/60 border border-emerald-800/60 rounded-xl px-4 py-3">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{message}</span>
        </div>
      )}
      {error && (
        <div className="text-sm text-rose-300 bg-rose-950/60 border border-rose-800/60 rounded-xl px-4 py-3">
          {error}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <form
          onSubmit={handleUpload}
          className="lg:col-span-2 bg-slate-900 border border-slate-800 rounded-2xl p-5 space-y-4"
        >
          <h3 className="text-base font-semibold text-white flex items-center gap-2">
            <UploadCloud className="w-4 h-4 text-indigo-400" /> Upload Document
          </h3>

          <div className="space-y-2">
            <label className="text-xs font-medium text-slate-400">Document Category</label>
            <div className="grid grid-cols-1 gap-2">
              {DOC_TYPES.map((t) => (
                <button
                  key={t.value}
                  type="button"
                  onClick={() => setDocType(t.value)}
                  className={`text-left p-3 rounded-xl border transition cursor-pointer ${
                    docType === t.value
                      ? 'bg-indigo-600/15 border-indigo-500 text-white'
                      : 'bg-slate-950/60 border-slate-800 text-slate-300 hover:border-slate-700'
                  }`}
                >
                  <div className="text-sm font-medium">{t.label}</div>
                  <div className="text-xs text-slate-400">{t.desc}</div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <label className="block text-xs font-medium text-slate-400 mb-1.5">Select File (.pdf or .txt)</label>
            <input
              type="file"
              accept=".pdf,.txt"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-slate-300 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:bg-slate-800 file:text-slate-200 hover:file:bg-slate-700 cursor-pointer"
            />
          </div>

          <button
            type="submit"
            disabled={!file || uploading}
            className="w-full py-2.5 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-40 text-white text-sm font-semibold transition cursor-pointer"
          >
            {uploading ? 'Chunking & Embedding...' : 'Upload & Index'}
          </button>
        </form>

        <div className="lg:col-span-3 bg-slate-900 border border-slate-800 rounded-2xl p-5">
          <h3 className="text-base font-semibold text-white mb-4">Indexed Documents ({documents.length})</h3>
          {documents.length === 0 ? (
            <p className="text-sm text-slate-400">No documents uploaded yet.</p>
          ) : (
            <div className="space-y-2.5">
              {documents.map((doc) => (
                <div
                  key={doc.id}
                  className="flex items-center justify-between gap-3 p-3 rounded-xl bg-slate-950/70 border border-slate-800"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    <FileText className="w-5 h-5 text-indigo-400 shrink-0" />
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-white truncate">{doc.filename}</div>
                      <div className="text-xs text-slate-400 flex items-center gap-2 mt-0.5">
                        <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300 uppercase text-[10px] font-semibold">
                          {doc.doc_type.replace('_', ' ')}
                        </span>
                        <span>{doc.page_count} pages</span>
                        <span>•</span>
                        <span>{doc.chunk_count} chunks</span>
                      </div>
                    </div>
                  </div>
                  <button
                    onClick={() => handleDelete(doc.id)}
                    className="p-2 text-slate-500 hover:text-rose-400 transition cursor-pointer"
                    title="Delete document"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <div className="bg-slate-900 border border-slate-800 rounded-2xl p-5">
        <h3 className="text-base font-semibold text-white mb-4">
          Structured Syllabus Topic Tree & Exam Weightage ({topics.length} Topics)
        </h3>
        {topics.length === 0 ? (
          <p className="text-sm text-slate-400">
            Click "Extract Syllabus & Weightage" above to parse your syllabus and link past paper questions.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {topics.map((t) => (
              <div key={t.id} className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <h4 className="font-semibold text-white text-sm">{t.name}</h4>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs font-medium bg-amber-500/15 text-amber-300 border border-amber-500/30 shrink-0">
                    <Flame className="w-3 h-3" /> {t.past_paper_frequency} past Qs (Wt {t.exam_weightage}x)
                  </span>
                </div>
                <ul className="space-y-1">
                  {t.subtopics.map((sub, idx) => (
                    <li key={idx} className="text-xs text-slate-400 flex items-center gap-2">
                      <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 shrink-0" />
                      {sub}
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

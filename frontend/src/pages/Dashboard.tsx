import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import Navbar from "../components/Navbar";
import { useAuth } from "../context/AuthContext";
import api, { getApiErrorMessage } from "../services/api";
import ReactMarkdown from "react-markdown";
interface Doc { id: string; original_filename: string; file_size_bytes: number; page_count: number | null; status: string; chunk_count: number; created_at: string; }
interface Source { page_number: number; chunk_index: number; excerpt: string; }
interface AskResult { answer: string; sources: Source[]; }
interface Message { role: "user" | "assistant"; content: string; sources?: Source[] | null; }
const EMPTY_MESSAGES: Message[] = [];
export default function Dashboard() {
  const { user } = useAuth();
  const fileRef = useRef<HTMLInputElement>(null);
  const chatRef = useRef<HTMLDivElement>(null);
  const documentMenuRef = useRef<HTMLDivElement>(null);
  const loadedMessageDocumentIds = useRef(new Set<string>());
  const loadingMessageDocumentIds = useRef(new Set<string>());
  const deletedDocumentIds = useRef(new Set<string>());
  const [docs, setDocs] = useState<Doc[]>([]);
  const [selected, setSelected] = useState<Doc | null>(null);
  const [openDocumentMenuId, setOpenDocumentMenuId] = useState<string | null>(null);
  const [deletingDocumentId, setDeletingDocumentId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [viewerPage, setViewerPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [asking, setAsking] = useState(false);
  const [askingDocumentId, setAskingDocumentId] = useState<string | null>(null);
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<Record<string, Message[]>>({});
  const [messageLoadStatuses, setMessageLoadStatuses] = useState<Record<string, "loading" | "loaded" | "error">>({});
  const [conversationLoadAttempt, setConversationLoadAttempt] = useState(0);
  const [error, setError] = useState("");
  const activeMessages = selected ? messages[selected.id] ?? EMPTY_MESSAGES : EMPTY_MESSAGES;
  const isAskingSelectedDocument = asking && askingDocumentId === selected?.id;
  const isConversationLoadError = selected !== null
    && !loadedMessageDocumentIds.current.has(selected.id)
    && messageLoadStatuses[selected.id] === "error";
  const isLoadingConversation = selected !== null
    && !loadedMessageDocumentIds.current.has(selected.id)
    && !isConversationLoadError;
  useEffect(() => {
    if (chatRef.current) chatRef.current.scrollTop = chatRef.current.scrollHeight;
  }, [selected?.id, activeMessages, isAskingSelectedDocument, isLoadingConversation, isConversationLoadError]);
  useEffect(() => {
    if (!openDocumentMenuId) return;
    const closeOnOutsideClick = (event: MouseEvent) => {
      if (documentMenuRef.current && !documentMenuRef.current.contains(event.target as Node)) {
        setOpenDocumentMenuId(null);
      }
    };
    document.addEventListener("mousedown", closeOnOutsideClick);
    return () => document.removeEventListener("mousedown", closeOnOutsideClick);
  }, [openDocumentMenuId]);
  useEffect(() => {
    const documentId = selected?.id;
    setViewerPage(1);
    if (!documentId) {
      setPreviewUrl(null);
      setPreviewLoading(false);
      setPreviewError("");
      return;
    }
    let cancelled = false;
    let objectUrl: string | null = null;
    setPreviewUrl(null);
    setPreviewError("");
    setPreviewLoading(true);
    api.get<Blob>(`/api/documents/${documentId}/file`, { responseType: "blob" })
      .then(({ data }) => {
        objectUrl = URL.createObjectURL(data);
        if (cancelled) {
          URL.revokeObjectURL(objectUrl);
          return;
        }
        setPreviewUrl(objectUrl);
      })
      .catch(err => {
        if (!cancelled) setPreviewError(getApiErrorMessage(err, "Could not load PDF preview."));
      })
      .finally(() => {
        if (!cancelled) setPreviewLoading(false);
      });
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [selected?.id]);
  useEffect(() => {
    const documentId = selected?.id;
    if (!documentId || loadedMessageDocumentIds.current.has(documentId) || loadingMessageDocumentIds.current.has(documentId)) return;
    loadingMessageDocumentIds.current.add(documentId);
    setMessageLoadStatuses(prev => ({ ...prev, [documentId]: "loading" }));
    api.get<Message[]>(`/api/documents/${documentId}/messages`)
      .then(({ data }) => {
        if (deletedDocumentIds.current.has(documentId)) return;
        setMessages(prev => ({ ...prev, [documentId]: prev[documentId] ?? data }));
        loadedMessageDocumentIds.current.add(documentId);
        setMessageLoadStatuses(prev => ({ ...prev, [documentId]: "loaded" }));
      })
      .catch(() => {
        if (deletedDocumentIds.current.has(documentId)) return;
        setMessageLoadStatuses(prev => ({ ...prev, [documentId]: "error" }));
      })
      .finally(() => {
        loadingMessageDocumentIds.current.delete(documentId);
      });
  }, [selected?.id, conversationLoadAttempt]);
  const load = useCallback(async () => {
    try { const { data } = await api.get<Doc[]>("/api/documents"); setDocs(data); setSelected(prev => prev ?? data.find(d => d.status === "processed") ?? data[0] ?? null); }
    catch (e) { setError(getApiErrorMessage(e, "Could not load documents.")); }
    finally { setLoading(false); }
  }, []);
  useEffect(() => { load(); }, [load]);
  async function onUpload(file: File | undefined) {
    if (!file) return;
    setError(""); setUploading(true);
    const form = new FormData(); form.append("file", file);
    try {
      const { data } = await api.post<Doc>("/api/documents/upload", form, { headers: { "Content-Type": "multipart/form-data" } });
      setDocs(prev => [data, ...prev]); setSelected(data);
    } catch (e) { setError(getApiErrorMessage(e, "Upload failed.")); }
    finally { setUploading(false); if (fileRef.current) fileRef.current.value = ""; }
  }
  async function onDeleteDocument(document: Doc) {
    if (!window.confirm(`Delete "${document.original_filename}" and its conversation?`)) return;
    setError("");
    setDeletingDocumentId(document.id);
    try {
      await api.delete(`/api/documents/${document.id}`);
      deletedDocumentIds.current.add(document.id);
      const deletedIndex = docs.findIndex(item => item.id === document.id);
      const nextSelected = docs[deletedIndex + 1] ?? docs[deletedIndex - 1] ?? null;
      setDocs(prev => prev.filter(item => item.id !== document.id));
      setSelected(prev => prev?.id === document.id ? nextSelected : prev);
      setMessages(prev => {
        const next = { ...prev };
        delete next[document.id];
        return next;
      });
      loadedMessageDocumentIds.current.delete(document.id);
      loadingMessageDocumentIds.current.delete(document.id);
      setMessageLoadStatuses(prev => {
        const next = { ...prev };
        delete next[document.id];
        return next;
      });
    } catch (err) {
      setError(getApiErrorMessage(err, "Could not delete document."));
    } finally {
      setDeletingDocumentId(null);
    }
  }
  async function onAsk(e: FormEvent) {
    e.preventDefault();
    const documentId = selected?.id;
    const prompt = question.trim();
    if (!documentId || asking || isLoadingConversation || isConversationLoadError || prompt.length < 3) return;
    setError("");
    setQuestion("");
    setAsking(true);
    setAskingDocumentId(documentId);
    setMessages(prev => ({
      ...prev,
      [documentId]: [...(prev[documentId] ?? []), { role: "user", content: prompt }],
    }));
    try {
      const { data } = await api.post<AskResult>(`/api/documents/${documentId}/ask`, { question: prompt });
      setMessages(prev => ({
        ...prev,
        [documentId]: [...(prev[documentId] ?? []), { role: "assistant", content: data.answer, sources: data.sources }],
      }));
    } catch (err) {
      const errorMessage = getApiErrorMessage(err, "Could not answer. Try again.");
      setMessages(prev => ({
        ...prev,
        [documentId]: [...(prev[documentId] ?? []), { role: "assistant", content: errorMessage }],
      }));
    } finally {
      setAsking(false);
      setAskingDocumentId(null);
    }
  }
  return (
    <div className="min-h-screen bg-canvas md:flex">
      <Navbar />
      <main className="flex-1 px-5 py-8 sm:px-8 lg:px-12 lg:py-12">
        <div className="mx-auto max-w-6xl">
          <div className="flex flex-wrap items-end justify-between gap-4 border-b border-slate-200 pb-7">
            <div>
              <p className="text-sm font-medium text-accent">Your workspace</p>
              <h1 className="mt-2 text-3xl font-semibold tracking-tight text-ink">Ask your PDFs, {user?.name?.split(" ")[0]}.</h1>
              <p className="mt-2 text-sm text-slate-500">Answers come with page citations you can verify.</p>
            </div>
            <div>
              <input ref={fileRef} type="file" accept="application/pdf" className="hidden" onChange={e => onUpload(e.target.files?.[0])} />
              <button onClick={() => fileRef.current?.click()} disabled={uploading} className="rounded-xl bg-ink px-5 py-3 text-sm font-semibold text-white disabled:opacity-50">
                {uploading ? "Processing PDF..." : "+ Upload PDF"}
              </button>
            </div>
          </div>
          {error && <p className="mt-5 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
          <div className="mt-8 grid gap-6 lg:grid-cols-[320px_1fr]">
            <section className="rounded-2xl border border-slate-200/80 bg-white p-4 shadow-panel">
              <h2 className="px-2 text-sm font-semibold text-ink">Documents ({docs.length})</h2>
              {loading ? <p className="px-2 py-6 text-sm text-slate-500">Loading...</p>
              : docs.length === 0 ? <p className="px-2 py-6 text-sm text-slate-500">No PDFs yet. Upload one to start.</p>
              : <ul className="mt-3 space-y-2">{docs.map(d => (
                <li key={d.id} className="relative">
                  <button
                    onClick={() => { setSelected(d); setOpenDocumentMenuId(null); }}
                    className={`w-full rounded-xl px-3 py-3 pr-12 text-left ${selected?.id === d.id ? "bg-slate-100 ring-1 ring-slate-300" : "hover:bg-slate-50"}`}
                  >
                    <span className="flex min-w-0 items-start gap-3">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-red-50 text-[10px] font-bold text-red-600">PDF</span>
                      <span className="min-w-0 flex-1">
                        <span className="block truncate text-sm font-medium text-slate-800">{d.original_filename}</span>
                        <span className="mt-1 block text-xs text-slate-500">{d.page_count ?? "?"} pages · {d.chunk_count} chunks</span>
                        <span className={`mt-2 inline-flex rounded-full px-2 py-0.5 text-xs font-medium ${d.status === "processed" ? "bg-emerald-50 text-emerald-700" : d.status === "no_text" ? "bg-amber-50 text-amber-700" : "bg-slate-100 text-slate-600"}`}>
                          {d.status === "processed" ? "Ready" : d.status === "no_text" ? "No text" : d.status}
                        </span>
                      </span>
                    </span>
                  </button>
                  <div ref={openDocumentMenuId === d.id ? documentMenuRef : undefined} className="absolute right-2 top-2 z-10">
                    <button
                      type="button"
                      aria-label={`Actions for ${d.original_filename}`}
                      aria-expanded={openDocumentMenuId === d.id}
                      onClick={event => {
                        event.stopPropagation();
                        setOpenDocumentMenuId(current => current === d.id ? null : d.id);
                      }}
                      className="rounded-md px-2 py-1 text-lg leading-none text-slate-500 hover:bg-slate-200"
                    >⋯</button>
                    {openDocumentMenuId === d.id && <div className="absolute right-0 mt-1 w-32 rounded-lg border border-slate-200 bg-white p-1 shadow-lg">
                      <button
                        type="button"
                        disabled={deletingDocumentId === d.id}
                        onClick={event => {
                          event.stopPropagation();
                          setOpenDocumentMenuId(null);
                          void onDeleteDocument(d);
                        }}
                        className="w-full rounded-md px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50 disabled:opacity-50"
                      >Delete</button>
                    </div>}
                  </div>
                </li>))}</ul>}
            </section>
            <section className="grid min-w-0 gap-6 lg:grid-cols-2">
              {!selected ? <div className="rounded-2xl border border-slate-200/80 bg-white p-6 shadow-panel sm:p-8">
                <p className="text-sm text-slate-500">Select or upload a document.</p>
              </div> : <>
                <div className="min-w-0 rounded-2xl border border-slate-200/80 bg-white p-4 shadow-panel">
                  <div className="h-[70vh] min-h-[28rem] overflow-hidden rounded-xl bg-slate-100">
                    {previewLoading
                      ? <p className="flex h-full items-center justify-center text-sm text-slate-500">Loading PDF preview...</p>
                      : previewError
                      ? <p role="alert" className="flex h-full items-center justify-center px-4 text-sm text-red-700">{previewError}</p>
                      : previewUrl
                      ? <iframe
                        key={`${selected.id}-${viewerPage}`}
                        src={`${previewUrl}#page=${viewerPage}`}
                        title={selected.original_filename}
                        className="h-full w-full border-0"
                      />
                      : <p className="flex h-full items-center justify-center text-sm text-slate-500">PDF preview unavailable.</p>}
                  </div>
                </div>
                <section className="min-w-0 rounded-2xl border border-slate-200/80 bg-white p-6 shadow-panel sm:p-8">
                <p className="truncate text-sm font-semibold text-ink">{selected.original_filename}</p>
                <div ref={chatRef} className="mt-4 h-96 space-y-5 overflow-y-auto rounded-xl border border-slate-100 p-4">
                  {isLoadingConversation
                    ? <p className="flex h-full items-center justify-center text-sm text-slate-500">Loading conversation...</p>
                    : isConversationLoadError
                    ? <div className="flex h-full flex-col items-center justify-center gap-2 text-sm text-slate-500">
                      <p>Could not load conversation.</p>
                      <button type="button" onClick={() => setConversationLoadAttempt(prev => prev + 1)} className="font-medium text-accent">Retry</button>
                    </div>
                    : activeMessages.length === 0 && !isAskingSelectedDocument
                    ? <p className="flex h-full items-center justify-center text-sm text-slate-500">Ask your first question about this document.</p>
                    : activeMessages.map((message, index) => (
                      <div key={`${selected.id}-${index}`} className={`flex ${message.role === "user" ? "justify-end" : "justify-start"}`}>
                        <div className={message.role === "user"
                          ? "max-w-[80%] rounded-2xl bg-accent px-4 py-3 text-white"
                          : "max-w-[90%] text-slate-800"}>
                          {message.role === "user"
                            ? <p className="whitespace-pre-wrap">{message.content}</p>
                            : <>
                              <ReactMarkdown components={{
                                p: ({ children }) => <p className="mb-3 leading-7">{children}</p>,
                                ul: ({ children }) => <ul className="mb-3 list-disc pl-5">{children}</ul>,
                                ol: ({ children }) => <ol className="mb-3 list-decimal pl-5">{children}</ol>,
                                strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
                                code: ({ children }) => <code className="rounded bg-slate-100 px-1 text-sm">{children}</code>,
                              }}>{message.content}</ReactMarkdown>
                              {message.sources && message.sources.length > 0 && <>
                                <div className="mb-3 flex flex-wrap gap-2">
                                  {[...new Set(message.sources.map(source => source.page_number))].map(page => (
                                    <button
                                      key={page}
                                      type="button"
                                      onClick={() => setViewerPage(page)}
                                      aria-pressed={viewerPage === page}
                                      className={`rounded-full px-2.5 py-1 text-xs ring-1 ${viewerPage === page ? "bg-accent text-white ring-accent" : "bg-indigo-50 text-accent ring-indigo-200"}`}
                                    >Page {page}</button>
                                  ))}
                                </div>
                                <details className="mb-3 text-sm">
                                  <summary className="cursor-pointer text-slate-500">Sources ({message.sources.length})</summary>
                                  <div className="mt-3 space-y-3">{message.sources.map((source, sourceIndex) => (
                                    <button
                                      key={`${source.page_number}-${source.chunk_index}-${sourceIndex}`}
                                      type="button"
                                      onClick={() => setViewerPage(source.page_number)}
                                      className="block w-full rounded-xl bg-slate-50 px-4 py-3 text-left hover:bg-slate-100"
                                    >
                                      <span className="block text-xs font-semibold text-accent">Page {source.page_number}</span>
                                      <span className="mt-1 block line-clamp-3 text-sm text-slate-600">{source.excerpt}</span>
                                    </button>
                                  ))}</div>
                                </details>
                              </>}
                            </>}
                        </div>
                      </div>
                    ))}
                  {isAskingSelectedDocument && <p className="animate-pulse text-sm text-slate-500">Thinking...</p>}
                </div>
                <form onSubmit={onAsk} className="mt-4 flex gap-3">
                  <input value={question} onChange={e => setQuestion(e.target.value)} disabled={asking || isLoadingConversation || isConversationLoadError} placeholder="Ask about this document..." className="min-w-0 flex-1 rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-accent disabled:bg-slate-50" />
                  <button disabled={asking || isLoadingConversation || isConversationLoadError || selected.status !== "processed"} className="shrink-0 rounded-xl bg-accent px-5 py-3 text-sm font-semibold text-white disabled:opacity-50">{asking ? "Thinking..." : "Ask"}</button>
                </form>
                {selected.status !== "processed" && <p className="mt-3 text-sm text-amber-700">This document is not processed yet.</p>}
                </section>
              </>}
            </section>
          </div>
        </div>
      </main>
    </div>
  );
}

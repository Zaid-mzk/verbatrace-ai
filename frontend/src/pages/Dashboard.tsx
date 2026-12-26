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
function linkifyPageCitations(content: string) {
  return content.replace(/\[Page\s+\d+(?:\s*,\s*(?:Page\s+)?\d+)*\s*\]/gi, citation =>
    [...citation.matchAll(/\d+/g)]
      .map(([page]) => `[📄 Page ${page}](#citation-${page})`)
      .join(" "),
  );
}
function PdfIcon() {
  return <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-red-50 text-[10px] font-bold text-red-600">PDF</span>;
}
function DocumentStatus({ status }: { status: string }) {
  const label = status === "processed" ? "Ready" : status === "no_text" ? "No text" : status;
  const color = status === "processed" ? "bg-emerald-50 text-emerald-700" : status === "no_text" ? "bg-amber-50 text-amber-700" : "bg-slate-100 text-slate-600";
  return <span className={`inline-flex shrink-0 whitespace-nowrap rounded-full px-2 py-0.5 text-xs font-medium ${color}`}>{label}</span>;
}
export default function Dashboard() {
  const { user } = useAuth();
  const fileRef = useRef<HTMLInputElement>(null);
  const chatRef = useRef<HTMLDivElement>(null);
  const documentSelectorRef = useRef<HTMLDivElement>(null);
  const documentMenuRef = useRef<HTMLDivElement>(null);
  const loadedMessageDocumentIds = useRef(new Set<string>());
  const loadingMessageDocumentIds = useRef(new Set<string>());
  const deletedDocumentIds = useRef(new Set<string>());
  const [docs, setDocs] = useState<Doc[]>([]);
  const [selected, setSelected] = useState<Doc | null>(null);
  const [documentSelectorOpen, setDocumentSelectorOpen] = useState(false);
  const [openDocumentMenuId, setOpenDocumentMenuId] = useState<string | null>(null);
  const [deletingDocumentId, setDeletingDocumentId] = useState<string | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [currentPage, setCurrentPage] = useState(1);
  const [pageInput, setPageInput] = useState("1");
  const [mobilePanel, setMobilePanel] = useState<"chat" | "pdf">("chat");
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
  const totalPages = Math.max(1, selected?.page_count ?? 1);
  useEffect(() => {
    if (chatRef.current) chatRef.current.scrollTop = chatRef.current.scrollHeight;
  }, [selected?.id, activeMessages, isAskingSelectedDocument, isLoadingConversation, isConversationLoadError]);
  useEffect(() => {
    setPageInput(String(currentPage));
  }, [currentPage]);
  useEffect(() => {
    if (!documentSelectorOpen && !openDocumentMenuId) return;
    const closeOnOutsideClick = (event: MouseEvent) => {
      const target = event.target as Node;
      if (documentSelectorOpen && documentSelectorRef.current && !documentSelectorRef.current.contains(target)) {
        setDocumentSelectorOpen(false);
      }
      if (openDocumentMenuId && documentMenuRef.current && !documentMenuRef.current.contains(target)) {
        setOpenDocumentMenuId(null);
      }
    };
    document.addEventListener("mousedown", closeOnOutsideClick);
    return () => document.removeEventListener("mousedown", closeOnOutsideClick);
  }, [documentSelectorOpen, openDocumentMenuId]);
  useEffect(() => {
    const documentId = selected?.id;
    setCurrentPage(1);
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
      if (docs.length <= 1) setDocumentSelectorOpen(false);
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
  function navigateToSourcePage(page: number) {
    setCurrentPage(Math.min(totalPages, Math.max(1, page)));
    if (!window.matchMedia("(min-width: 1024px)").matches) setMobilePanel("pdf");
  }
  function jumpToPage() {
    const parsedPage = Number(pageInput);
    const nextPage = Number.isFinite(parsedPage)
      ? Math.min(totalPages, Math.max(1, Math.trunc(parsedPage)))
      : currentPage;
    setCurrentPage(nextPage);
    setPageInput(String(nextPage));
  }
  return (
    <div className="min-h-screen bg-canvas md:flex">
      <Navbar />
      <main className="min-w-0 flex-1 px-5 py-8 sm:px-8 lg:px-12 lg:py-12">
        <div className="mx-auto min-w-0 max-w-6xl">
          <header className="flex min-w-0 flex-col gap-5 border-b border-slate-200 pb-7 lg:flex-row lg:items-end lg:justify-between">
            <div className="min-w-0">
              <p className="text-sm font-medium text-accent">Your workspace</p>
              <h1 className="mt-2 text-3xl font-semibold tracking-tight text-ink">Ask your PDFs, {user?.name?.split(" ")[0]}.</h1>
              <p className="mt-2 text-sm text-slate-500">Answers come with page citations you can verify.</p>
            </div>
            <div className="flex w-full min-w-0 items-center gap-3 lg:max-w-[42rem] lg:flex-1">
              <div ref={documentSelectorRef} className="relative min-w-0 flex-1">
                <button
                  type="button"
                  disabled={loading || docs.length === 0}
                  aria-expanded={documentSelectorOpen}
                  onClick={() => setDocumentSelectorOpen(open => !open)}
                  className="flex w-full min-w-0 items-center gap-2 rounded-xl border border-slate-300 bg-white px-3 py-2.5 text-left shadow-sm transition hover:border-slate-400 disabled:cursor-not-allowed disabled:bg-slate-50 disabled:opacity-70"
                >
                  {selected && <PdfIcon />}
                  <span className="min-w-0 flex-1 truncate text-sm font-medium text-slate-800">
                    {loading ? "Loading documents..." : selected?.original_filename ?? "Select a document"}
                  </span>
                  {selected && <DocumentStatus status={selected.status} />}
                  <svg aria-hidden="true" viewBox="0 0 20 20" fill="none" className={`h-4 w-4 shrink-0 text-slate-500 transition-transform ${documentSelectorOpen ? "rotate-180" : ""}`}>
                    <path d="m5 7.5 5 5 5-5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                </button>
                {documentSelectorOpen && docs.length > 0 && <div className="absolute left-0 top-full z-30 mt-2 w-full overflow-hidden rounded-xl border border-slate-200 bg-white shadow-xl">
                  <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3">
                    <p className="text-sm font-semibold text-slate-800">Documents</p>
                    <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-600">{docs.length}</span>
                  </div>
                  <ul className="max-h-72 space-y-1 overflow-y-auto p-2">
                    {docs.map(document => (
                      <li key={document.id} className="relative">
                        <button
                          type="button"
                          onClick={() => {
                            setSelected(document);
                            setDocumentSelectorOpen(false);
                            setOpenDocumentMenuId(null);
                          }}
                          className={`flex w-full min-w-0 items-center gap-2 rounded-lg py-2.5 pl-2 pr-12 text-left transition ${
                            selected?.id === document.id ? "bg-indigo-50" : "hover:bg-slate-50"
                          }`}
                        >
                          <PdfIcon />
                          <span className="min-w-0 flex-1">
                            <span className="block truncate text-sm font-medium text-slate-800">{document.original_filename}</span>
                            <span className="mt-1 block truncate text-xs text-slate-500">{document.page_count ?? "?"} pages · {document.chunk_count} chunks</span>
                          </span>
                          <DocumentStatus status={document.status} />
                        </button>
                        <div ref={openDocumentMenuId === document.id ? documentMenuRef : undefined} className="absolute right-2 top-2 z-10">
                          <button
                            type="button"
                            aria-label={`Actions for ${document.original_filename}`}
                            aria-expanded={openDocumentMenuId === document.id}
                            onClick={event => {
                              event.stopPropagation();
                              setOpenDocumentMenuId(current => current === document.id ? null : document.id);
                            }}
                            className="rounded-md px-2 py-1 text-lg leading-none text-slate-500 hover:bg-slate-200"
                          >⋯</button>
                          {openDocumentMenuId === document.id && <div className="absolute right-0 mt-1 w-32 rounded-lg border border-slate-200 bg-white p-1 shadow-lg">
                            <button
                              type="button"
                              disabled={deletingDocumentId === document.id}
                              onClick={event => {
                                event.stopPropagation();
                                setOpenDocumentMenuId(null);
                                void onDeleteDocument(document);
                              }}
                              className="w-full rounded-md px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50 disabled:opacity-50"
                            >Delete</button>
                          </div>}
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>}
              </div>
              <input ref={fileRef} type="file" accept="application/pdf" className="hidden" onChange={e => onUpload(e.target.files?.[0])} />
              <button onClick={() => fileRef.current?.click()} disabled={uploading} className="shrink-0 whitespace-nowrap rounded-xl bg-accent px-3 py-3 text-xs font-semibold text-white shadow-sm shadow-indigo-950/15 transition-colors hover:bg-[#5547d4] disabled:cursor-not-allowed disabled:opacity-50 sm:px-5 sm:text-sm">
                {uploading ? "Processing PDF..." : "+ Upload PDF"}
              </button>
            </div>
          </header>
          {error && <p className="mt-5 rounded-xl bg-red-50 px-4 py-3 text-sm text-red-700">{error}</p>}
          {loading ? <div className="mt-8 grid min-w-0 gap-6 lg:grid-cols-[minmax(0,42fr)_minmax(0,58fr)]">
            <div className="h-[calc(100vh-220px)] min-h-[24rem] animate-pulse rounded-2xl border border-slate-200 bg-white" />
            <div className="h-[calc(100vh-220px)] min-h-[24rem] animate-pulse rounded-2xl border border-slate-200 bg-white" />
          </div> : docs.length === 0 ? <div className="mt-8 flex min-h-[28rem] w-full flex-col items-center justify-center rounded-2xl border-2 border-dashed border-slate-300 bg-white px-6 py-10 text-center">
            <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" className="h-10 w-10 text-accent">
              <path d="M12 15V4m0 0L8 8m4-4 4 4M5 14v5h14v-5" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            <p className="mt-4 text-base font-semibold text-slate-800">Upload your first PDF</p>
            <p className="mt-1 text-sm text-slate-500">Add a document to start asking questions.</p>
            <button
              onClick={() => fileRef.current?.click()}
              disabled={uploading}
              className="mt-5 rounded-xl bg-accent px-5 py-3 text-sm font-semibold text-white shadow-sm transition-colors hover:bg-[#5547d4] disabled:cursor-not-allowed disabled:opacity-50"
            >{uploading ? "Processing PDF..." : "Upload PDF"}</button>
          </div> : selected ? <>
            <div role="tablist" aria-label="Document panels" className="mt-6 grid grid-cols-2 rounded-xl bg-slate-200/70 p-1 lg:hidden">
              <button
                type="button"
                role="tab"
                aria-selected={mobilePanel === "chat"}
                onClick={() => setMobilePanel("chat")}
                className={`rounded-lg px-3 py-2 text-sm font-medium ${mobilePanel === "chat" ? "bg-white text-ink shadow-sm" : "text-slate-500"}`}
              >Chat</button>
              <button
                type="button"
                role="tab"
                aria-selected={mobilePanel === "pdf"}
                onClick={() => setMobilePanel("pdf")}
                className={`rounded-lg px-3 py-2 text-sm font-medium ${mobilePanel === "pdf" ? "bg-white text-ink shadow-sm" : "text-slate-500"}`}
              >PDF</button>
            </div>
            <div className="mt-4 grid min-w-0 gap-6 lg:mt-6 lg:grid-cols-[minmax(0,42fr)_minmax(0,58fr)]">
              <section className={`${mobilePanel === "pdf" ? "block" : "hidden"} h-[calc(100vh-220px)] min-w-0 min-h-[24rem] rounded-2xl border border-slate-200/80 bg-white p-4 shadow-panel lg:block`}>
                <div className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl border border-slate-200 bg-white">
                  <div className="flex shrink-0 items-center justify-between gap-3 border-b border-slate-200 px-3 py-2">
                    <button
                      type="button"
                      disabled={currentPage <= 1}
                      onClick={() => setCurrentPage(page => Math.max(1, page - 1))}
                      className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:border-accent hover:text-accent disabled:cursor-not-allowed disabled:opacity-40"
                    >Prev</button>
                    <div className="flex min-w-0 items-center gap-2 text-sm text-slate-600">
                      <span>Page</span>
                      <input
                        type="number"
                        min={1}
                        max={totalPages}
                        value={pageInput}
                        aria-label="Current PDF page"
                        onChange={event => setPageInput(event.target.value)}
                        onBlur={jumpToPage}
                        onKeyDown={event => {
                          if (event.key === "Enter") {
                            event.preventDefault();
                            jumpToPage();
                            event.currentTarget.blur();
                          }
                        }}
                        className="w-14 rounded-md border border-slate-300 px-2 py-1 text-center text-sm text-slate-800 outline-none focus:border-accent"
                      />
                      <span className="whitespace-nowrap">/ {selected.page_count ?? "?"}</span>
                    </div>
                    <button
                      type="button"
                      disabled={currentPage >= totalPages}
                      onClick={() => setCurrentPage(page => Math.min(totalPages, page + 1))}
                      className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 transition hover:border-accent hover:text-accent disabled:cursor-not-allowed disabled:opacity-40"
                    >Next</button>
                  </div>
                  <div className="min-h-0 flex-1 overflow-hidden bg-slate-100">
                    {previewLoading
                      ? <p className="flex h-full items-center justify-center text-sm text-slate-500">Loading PDF preview...</p>
                      : previewError
                      ? <p role="alert" className="flex h-full items-center justify-center px-4 text-sm text-red-700">{previewError}</p>
                      : previewUrl
                      ? <iframe
                        key={`${selected.id}-${currentPage}`}
                        src={`${previewUrl}#page=${currentPage}&toolbar=0&navpanes=0&scrollbar=0&view=FitH`}
                        title={selected.original_filename}
                        className="h-full w-full flex-1 border-0"
                      />
                      : <p className="flex h-full items-center justify-center text-sm text-slate-500">PDF preview unavailable.</p>}
                  </div>
                </div>
              </section>
              <section className={`${mobilePanel === "chat" ? "flex" : "hidden"} h-[calc(100vh-220px)] min-w-0 min-h-[24rem] flex-col rounded-2xl border border-slate-200/80 bg-white p-5 shadow-panel sm:p-7 lg:flex`}>
                <p className="truncate text-sm font-semibold text-ink">{selected.original_filename}</p>
                <div ref={chatRef} className="mt-4 min-h-0 min-w-0 flex-1 space-y-5 overflow-y-auto rounded-xl border border-slate-100 p-4">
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
                          ? "min-w-0 max-w-[80%] break-words rounded-2xl bg-accent px-4 py-3 text-white"
                          : "min-w-0 max-w-[90%] break-words text-slate-800"}>
                          {message.role === "user"
                            ? <p className="whitespace-pre-wrap">{message.content}</p>
                            : <>
                              <ReactMarkdown components={{
                                p: ({ children }) => <p className="mb-3 leading-7">{children}</p>,
                                ul: ({ children }) => <ul className="mb-3 list-disc pl-5">{children}</ul>,
                                ol: ({ children }) => <ol className="mb-3 list-decimal pl-5">{children}</ol>,
                                strong: ({ children }) => <strong className="font-semibold">{children}</strong>,
                                code: ({ children }) => <code className="rounded bg-slate-100 px-1 text-sm">{children}</code>,
                                a: ({ href, children }) => {
                                  const citation = href?.match(/^#citation-(\d+)$/);
                                  if (citation) {
                                    const page = Number(citation[1]);
                                    return (
                                      <button
                                        type="button"
                                        onClick={() => navigateToSourcePage(page)}
                                        aria-label={`Go to page ${page}`}
                                        className="mx-1 inline-flex cursor-pointer items-center align-middle rounded-full bg-indigo-100 px-2 py-0.5 text-xs font-medium text-accent transition hover:bg-indigo-200 hover:text-indigo-800"
                                      >{children}</button>
                                    );
                                  }
                                  return <a href={href} className="text-accent underline">{children}</a>;
                                },
                              }}>{linkifyPageCitations(message.content)}</ReactMarkdown>
                              {message.sources && message.sources.length > 0 && <>
                                <details className="mb-3 text-sm">
                                  <summary className="cursor-pointer text-slate-500">Sources ({message.sources.length})</summary>
                                  <div className="mt-3 space-y-3">{message.sources.map((source, sourceIndex) => (
                                    <button
                                      key={`${source.page_number}-${source.chunk_index}-${sourceIndex}`}
                                      type="button"
                                      onClick={() => navigateToSourcePage(source.page_number)}
                                      className="block w-full rounded-xl bg-slate-50 px-4 py-3 text-left hover:bg-slate-100"
                                    >
                                      <span className="block text-xs font-semibold text-accent">Page {source.page_number}</span>
                                      <span className="mt-1 block break-words line-clamp-3 text-sm text-slate-600">{source.excerpt}</span>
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
                {selected.status !== "processed" && <p className="mt-3 text-sm text-amber-700">This document is not processed yet.</p>}
                <form onSubmit={onAsk} className="mt-4 flex gap-3">
                  <input value={question} onChange={e => setQuestion(e.target.value)} disabled={asking || isLoadingConversation || isConversationLoadError} placeholder="Ask about this document..." className="min-w-0 flex-1 rounded-xl border border-slate-300 px-4 py-3 text-sm outline-none focus:border-accent disabled:bg-slate-50" />
                  <button disabled={asking || isLoadingConversation || isConversationLoadError || selected.status !== "processed"} className="shrink-0 rounded-xl bg-accent px-5 py-3 text-sm font-semibold text-white disabled:opacity-50">{asking ? "Thinking..." : "Ask"}</button>
                </form>
              </section>
            </div>
          </> : <div className="mt-8 flex min-h-[24rem] items-center justify-center text-center text-sm text-slate-500">
            Select a document to view its PDF and conversation.
          </div>}
        </div>
      </main>
    </div>
  );
}

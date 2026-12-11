"use client";

import { useSupabaseAuth } from "@/components/auth/auth-provider";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  FileImage,
  FileText,
  History,
  Loader2,
  MessageSquarePlus,
  RefreshCw,
  Send,
  Shield,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { Alert } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/textarea";
import { SourceSearchPanel } from "@/components/ask-dastak/source-search-panel";
import {
  type AssistantChatResponse,
  type ChatMessageRead,
  deleteConversation,
  deleteDocument,
  type DocumentExtractionRead,
  type DocumentRead,
  fetchConversationDetail,
  fetchConversations,
  fetchDocumentContentBlobUrl,
  fetchDocumentSignedUrl,
  type LanguageCode,
  sendAssistantChat,
  updateDocumentExtraction,
  uploadDocument,
} from "@/lib/api";
import { StructuredResponseCards } from "./structured-response-cards";

type ProcessingStage =
  | "idle"
  | "uploading"
  | "processing_document"
  | "extracting_text"
  | "waiting_for_ai"
  | "generating_explanation"
  | "completed"
  | "failed";

const STAGE_LABELS: Record<ProcessingStage, string> = {
  idle: "",
  uploading: "Uploading document securely to private storage...",
  processing_document: "Validating file signature and preparing document...",
  extracting_text: "Extracting text and running OCR...",
  waiting_for_ai: "Masking sensitive IDs and sending request to AI...",
  generating_explanation: "Generating structured explanation...",
  completed: "Completed",
  failed: "Operation failed",
};

const ACCEPTED_TYPES = ["application/pdf", "image/png", "image/jpeg", "image/webp"];
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

export function AskDastakWorkspace() {
  const { isLoaded, isSignedIn, getToken } = useSupabaseAuth();
  const queryClient = useQueryClient();
  const searchParams = useSearchParams();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [language, setLanguage] = useState<LanguageCode>("ur");
  const [inputMode, setInputMode] = useState<"text" | "sms">("text");
  const [includeOnlineResearch, setIncludeOnlineResearch] = useState(false);
  const [questionText, setQuestionText] = useState("");
  const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessageRead[]>([]);
  const [lastRedactedByMsg, setLastRedactedByMsg] = useState<Record<string, string[]>>({});

  const [uploadedDoc, setUploadedDoc] = useState<DocumentRead | null>(null);
  const [extraction, setExtraction] = useState<DocumentExtractionRead | null>(null);
  const [editableText, setEditableText] = useState("");
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [previewMime, setPreviewMime] = useState<string | null>(null);

  const [stage, setStage] = useState<ProcessingStage>("idle");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const conversationsQuery = useQuery({
    queryKey: ["conversations"],
    enabled: Boolean(isLoaded && isSignedIn),
    queryFn: async () => {
      const token = await getToken();
      if (!token) throw new Error("Missing session token");
      return fetchConversations(token);
    },
  });

  const loadConversation = useCallback(
    async (convId: string) => {
      setErrorMessage(null);
      try {
        const token = await getToken();
        if (!token) throw new Error("Authentication required");
        const detail = await fetchConversationDetail(token, convId);
        setActiveConversationId(detail.id);
        setMessages(detail.messages);
        if (detail.preferred_language === "ur" || detail.preferred_language === "ps" || detail.preferred_language === "en") {
          setLanguage(detail.preferred_language);
        }
        setStage("completed");
      } catch (err) {
        setErrorMessage((err as Error).message || "Unable to load conversation.");
      }
    },
    [getToken]
  );

  useEffect(() => {
    const paramConv = searchParams.get("conversation");
    if (!paramConv || !isLoaded || !isSignedIn || paramConv === activeConversationId) {
      return;
    }
    let cancelled = false;
    (async () => {
      try {
        const token = await getToken();
        if (!token || cancelled) return;
        const detail = await fetchConversationDetail(token, paramConv);
        if (cancelled) return;
        setActiveConversationId(detail.id);
        setMessages(detail.messages);
        if (
          detail.preferred_language === "ur" ||
          detail.preferred_language === "ps" ||
          detail.preferred_language === "en"
        ) {
          setLanguage(detail.preferred_language);
        }
        setStage("completed");
      } catch (err) {
        if (!cancelled) {
          setErrorMessage((err as Error).message || "Unable to load conversation.");
        }
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [searchParams, isLoaded, isSignedIn, activeConversationId, getToken]);

  useEffect(() => {
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
  }, [previewUrl]);

  const handleFileSelected = async (file: File) => {
    setErrorMessage(null);

    if (!ACCEPTED_TYPES.includes(file.type) && !/\.(pdf|png|jpe?g|webp)$/i.test(file.name)) {
      setStage("failed");
      setErrorMessage("Unsupported file type. Please upload a PDF, PNG, JPG, or WebP file.");
      return;
    }
    if (file.size > MAX_UPLOAD_BYTES) {
      setStage("failed");
      setErrorMessage("File is larger than 10 MB. Please upload a smaller document.");
      return;
    }

    if (previewUrl) {
      URL.revokeObjectURL(previewUrl);
      setPreviewUrl(null);
      setPreviewMime(null);
    }

    try {
      setStage("uploading");
      const token = await getToken();
      if (!token) throw new Error("Please sign in again to upload documents.");

      setStage("processing_document");
      const uploadPromise = uploadDocument(token, file, language);
      setStage("extracting_text");

      const result = await uploadPromise;
      setUploadedDoc(result.document);
      setExtraction(result.extraction);
      setEditableText(result.extraction.effective_text || "");

      if (result.document.processing_status === "failed") {
        setStage("failed");
        setErrorMessage(
          result.document.error_message ||
            "Text extraction failed. You can still type or paste the text below."
        );
      } else {
        setStage("completed");
      }

      // Load authenticated preview from backend
      try {
        const blobPreview = await fetchDocumentContentBlobUrl(token, result.document.id);
        setPreviewUrl(blobPreview.url);
        setPreviewMime(blobPreview.contentType);
      } catch {
        // Non-fatal if browser blocks blob preview
      }
    } catch (err) {
      setStage("failed");
      setErrorMessage((err as Error).message || "Document upload failed.");
    }
  };

  const saveExtractionMutation = useMutation({
    mutationFn: async (textToSave: string) => {
      if (!uploadedDoc) throw new Error("No document selected");
      const token = await getToken();
      if (!token) throw new Error("Authentication required");
      return updateDocumentExtraction(token, uploadedDoc.id, textToSave);
    },
    onSuccess: (updated) => {
      setExtraction(updated);
      setErrorMessage(null);
    },
    onError: (err) => {
      setErrorMessage((err as Error).message || "Could not save edited text.");
    },
  });

  const handleOpenSignedUrl = async () => {
    if (!uploadedDoc) return;
    try {
      const token = await getToken();
      if (!token) throw new Error("Authentication required");
      const res = await fetchDocumentSignedUrl(token, uploadedDoc.id);
      window.open(res.signed_url, "_blank", "noopener,noreferrer");
    } catch (err) {
      setErrorMessage((err as Error).message || "Could not open document link.");
    }
  };

  const handleRemoveAttachedDoc = async (deleteRemote: boolean) => {
    if (deleteRemote && uploadedDoc) {
      try {
        const token = await getToken();
        if (token) await deleteDocument(token, uploadedDoc.id);
      } catch (err) {
        setErrorMessage((err as Error).message || "Could not delete document.");
        return;
      }
    }
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    setUploadedDoc(null);
    setExtraction(null);
    setEditableText("");
    setPreviewUrl(null);
    setPreviewMime(null);
    setStage("idle");
  };

  const submitToAssistant = async () => {
    setErrorMessage(null);
    const trimmedInput = questionText.trim();
    const trimmedDocText = editableText.trim();

    if (!trimmedInput && !uploadedDoc) {
      setErrorMessage("Enter a question, paste an SMS/announcement, or upload a document first.");
      return;
    }

    try {
      const token = await getToken();
      if (!token) throw new Error("Your session has expired. Please sign in again.");

      // Persist user edits before sending to AI if document text was modified
      if (uploadedDoc && trimmedDocText && trimmedDocText !== (extraction?.effective_text || "").trim()) {
        const savedExt = await updateDocumentExtraction(token, uploadedDoc.id, trimmedDocText);
        setExtraction(savedExt);
      }

      setStage("waiting_for_ai");
      const inputSource = uploadedDoc
        ? trimmedInput
          ? "document_plus_question"
          : "document"
        : inputMode === "sms"
          ? "sms"
          : "text";

      const chatPromise = sendAssistantChat(token, {
        conversation_id: activeConversationId,
        document_id: uploadedDoc?.id || null,
        question: inputMode === "text" ? trimmedInput || null : null,
        pasted_text: inputMode === "sms" ? trimmedInput || null : null,
        input_source: inputSource,
        preferred_language: language,
        include_online_research: includeOnlineResearch,
      });

      setStage("generating_explanation");
      const res: AssistantChatResponse = await chatPromise;

      setActiveConversationId(res.conversation_id);
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
      setLastRedactedByMsg((prev) => ({
        ...prev,
        [res.assistant_message.id]: res.pii_redacted_categories,
      }));
      setQuestionText("");
      setStage("completed");
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    } catch (err) {
      setStage("failed");
      setErrorMessage((err as Error).message || "Failed to generate explanation.");
    }
  };

  const handleDeleteConversation = async (convId: string) => {
    try {
      const token = await getToken();
      if (!token) return;
      await deleteConversation(token, convId);
      if (activeConversationId === convId) {
        setActiveConversationId(null);
        setMessages([]);
      }
      queryClient.invalidateQueries({ queryKey: ["conversations"] });
    } catch (err) {
      setErrorMessage((err as Error).message || "Unable to delete conversation.");
    }
  };

  const startNewConversation = () => {
    setActiveConversationId(null);
    setMessages([]);
    setQuestionText("");
    setErrorMessage(null);
    setStage("idle");
  };

  const isBusy =
    stage === "uploading" ||
    stage === "processing_document" ||
    stage === "extracting_text" ||
    stage === "waiting_for_ai" ||
    stage === "generating_explanation";

  return (
    <main className="container py-8 md:py-10">
      <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
        <div>
          <div className="eyebrow">Ask Dastak</div>
          <h1 className="mt-1 text-3xl font-bold tracking-tight text-[#102a43]">
            Understand schemes, notices, and documents
          </h1>
        </div>
        <div className="flex items-center gap-2">
          <label htmlFor="lang-select" className="text-xs font-semibold text-[#52606d]">
            Response language:
          </label>
          <select
            id="lang-select"
            value={language}
            onChange={(e) => setLanguage(e.target.value as LanguageCode)}
            className="h-9 rounded-full border border-[#b9d6d1] bg-white px-3 text-sm font-medium text-[#102a43]"
          >
            <option value="ur">Urdu (اردو)</option>
            <option value="ps">Pashto (پښتو)</option>
            <option value="en">English</option>
          </select>
        </div>
      </div>

      <Alert className="mb-6 flex items-start gap-3">
        <Shield className="mt-0.5 h-5 w-5 shrink-0 text-[#0f766e]" />
        <div className="text-xs leading-relaxed text-[#334e68]">
          <strong>Privacy & AI notice:</strong> Uploaded documents are stored in a private bucket
          accessible only to your account. Before sending text to our external AI provider
          (OpenRouter) for explanation, Dastak automatically masks CNIC numbers, mobile numbers,
          emails, and bank account numbers. Citizen uploads are not used to train AI models. Phase
          2 explains your provided text only and does not check live government portals.
        </div>
      </Alert>

      <div className="grid gap-6 lg:grid-cols-[280px_1fr]">
        {/* Conversation History Sidebar */}
        <aside className="space-y-4">
          <Card className="p-4 shadow-sm">
            <div className="mb-3 flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-sm font-bold text-[#102a43]">
                <History className="h-4 w-4 text-[#0f766e]" /> History
              </span>
              <Button size="sm" variant="secondary" onClick={startNewConversation}>
                <MessageSquarePlus className="h-3.5 w-3.5" /> New
              </Button>
            </div>

            {conversationsQuery.isLoading ? (
              <p className="py-4 text-xs text-[#52606d]">Loading history...</p>
            ) : (conversationsQuery.data || []).length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#b9d6d1] p-4 text-center text-xs text-[#52606d]">
                No conversations yet. Ask a question or upload a notice to start.
              </div>
            ) : (
              <div className="max-h-[460px] space-y-2 overflow-y-auto pr-1">
                {(conversationsQuery.data || []).map((conv) => (
                  <div
                    key={conv.id}
                    className={`group flex items-center justify-between gap-2 rounded-xl border p-2.5 text-xs transition-colors ${
                      activeConversationId === conv.id
                        ? "border-[#0f766e] bg-[#e7f5f3]"
                        : "border-[#d9e8e5] bg-white hover:bg-[#f8f6f1]"
                    }`}
                  >
                    <button
                      type="button"
                      className="min-w-0 flex-1 text-left"
                      onClick={() => loadConversation(conv.id)}
                    >
                      <p className="truncate font-semibold text-[#102a43]">{conv.title}</p>
                      <p className="mt-0.5 text-[11px] text-[#52606d]">
                        {conv.preferred_language.toUpperCase()} ·{" "}
                        {new Date(conv.updated_at).toLocaleDateString()}
                      </p>
                    </button>
                    <button
                      type="button"
                      aria-label="Delete conversation"
                      className="rounded p-1 text-[#7b8794] hover:bg-red-50 hover:text-red-600"
                      onClick={() => handleDeleteConversation(conv.id)}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </Card>
        </aside>

        {/* Main Workspace */}
        <div className="space-y-6">
          {/* Conversation Output Thread */}
          {messages.length === 0 ? (
            <Card className="border-dashed bg-white/80 p-8 text-center shadow-sm">
              <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-[#e7f5f3] text-[#0f766e]">
                <FileText className="h-6 w-6" />
              </div>
              <h2 className="text-lg font-bold text-[#102a43]">
                Paste an SMS, ask a question, or upload a document
              </h2>
              <p className="mx-auto mt-2 max-w-lg text-sm text-[#52606d]">
                Supports English, اردو, and پښتو. Upload a PDF, photo, or screenshot below to
                extract and review its text before asking Dastak to explain it.
              </p>
            </Card>
          ) : (
            <div className="space-y-5">
              {messages.map((msg) => (
                <div
                  key={msg.id}
                  className={
                    msg.role === "user"
                      ? "ml-auto max-w-2xl rounded-2xl bg-[#102a43] px-5 py-3.5 text-sm text-white shadow-sm"
                      : "rounded-2xl border border-[#d9e8e5] bg-white p-5 shadow-sm"
                  }
                >
                  {msg.role === "user" ? (
                    <p className="whitespace-pre-wrap leading-relaxed">{msg.content}</p>
                  ) : msg.analysis ? (
                    <StructuredResponseCards
                      analysis={msg.analysis}
                      piiRedactedCategories={lastRedactedByMsg[msg.id] || []}
                    />
                  ) : (
                    <p className="whitespace-pre-wrap text-sm leading-relaxed text-[#102a43]">
                      {msg.content}
                    </p>
                  )}
                </div>
              ))}
            </div>
          )}

          {/* Status & Error Indicators */}
          {stage !== "idle" && stage !== "completed" && stage !== "failed" && (
            <Alert className="flex items-center gap-3">
              <Loader2 className="h-4 w-4 animate-spin text-[#0f766e]" />
              <span className="font-medium text-[#102a43]">{STAGE_LABELS[stage]}</span>
            </Alert>
          )}

          {stage === "failed" && errorMessage && (
            <Alert variant="destructive" className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                <span>{errorMessage}</span>
              </div>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={submitToAssistant}
                disabled={isBusy}
              >
                <RefreshCw className="h-3.5 w-3.5" /> Retry
              </Button>
            </Alert>
          )}

          {stage !== "failed" && errorMessage && (
            <Alert variant="destructive">{errorMessage}</Alert>
          )}

          {/* Document Preview & Editable Extracted Text */}
          {uploadedDoc && (
            <Card className="border-[#b9d6d1] shadow-sm">
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base">
                      {uploadedDoc.mime_type === "application/pdf" ? (
                        <FileText className="h-4 w-4 text-[#0f766e]" />
                      ) : (
                        <FileImage className="h-4 w-4 text-[#0f766e]" />
                      )}
                      {uploadedDoc.original_filename}
                    </CardTitle>
                    <CardDescription className="mt-1 flex flex-wrap items-center gap-2">
                      <span>{(uploadedDoc.file_size / 1024).toFixed(1)} KB</span>
                      {uploadedDoc.ocr_engine && (
                        <Badge variant="secondary">Engine: {uploadedDoc.ocr_engine}</Badge>
                      )}
                      {uploadedDoc.detected_language && (
                        <Badge variant="outline">
                          Script: {uploadedDoc.detected_language}
                        </Badge>
                      )}
                      {uploadedDoc.ocr_confidence !== null && (
                        <Badge
                          variant={uploadedDoc.low_confidence ? "warning" : "success"}
                        >
                          Confidence: {Math.round(uploadedDoc.ocr_confidence * 100)}%
                        </Badge>
                      )}
                      {extraction?.is_user_edited && (
                        <Badge variant="default">Edited by you</Badge>
                      )}
                    </CardDescription>
                  </div>
                  <div className="flex items-center gap-2">
                    <Button type="button" size="sm" variant="outline" onClick={handleOpenSignedUrl}>
                      <ExternalLink className="h-3.5 w-3.5" /> Open original
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      aria-label="Remove document"
                      onClick={() => handleRemoveAttachedDoc(true)}
                    >
                      <X className="h-4 w-4" />
                    </Button>
                  </div>
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                {(uploadedDoc.low_confidence ||
                  (uploadedDoc.ocr_metadata?.warnings?.length ?? 0) > 0) && (
                  <Alert variant="warning" className="text-xs">
                    <div className="flex items-start gap-2">
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                      <div className="space-y-1">
                        <p className="font-semibold">
                          Please review the extracted text carefully before submitting.
                        </p>
                        {(uploadedDoc.ocr_metadata?.warnings || []).map((w, idx) => (
                          <p key={`warn-${idx}`}>{w}</p>
                        ))}
                      </div>
                    </div>
                  </Alert>
                )}

                <div className="grid gap-4 md:grid-cols-2">
                  {/* Document Preview */}
                  <div className="rounded-xl border border-[#d9e8e5] bg-[#f8f6f1] p-3">
                    <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[#52606d]">
                      Document preview
                    </p>
                    {previewUrl && previewMime?.startsWith("image/") ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img
                        src={previewUrl}
                        alt={uploadedDoc.original_filename}
                        className="max-h-64 w-full rounded-lg object-contain bg-white"
                      />
                    ) : previewUrl && previewMime === "application/pdf" ? (
                      <object
                        data={previewUrl}
                        type="application/pdf"
                        className="h-64 w-full rounded-lg bg-white"
                      >
                        <p className="p-4 text-xs text-[#52606d]">
                          PDF preview unavailable in this browser. Use &ldquo;Open original&rdquo;
                          above.
                        </p>
                      </object>
                    ) : (
                      <div className="flex h-44 items-center justify-center text-xs text-[#52606d]">
                        Preview stored securely in private storage.
                      </div>
                    )}
                  </div>

                  {/* Editable Extracted Text */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between">
                      <label
                        htmlFor="extracted-text-editor"
                        className="text-xs font-semibold uppercase tracking-wide text-[#52606d]"
                      >
                        Extracted text (editable)
                      </label>
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        disabled={
                          saveExtractionMutation.isPending ||
                          !editableText.trim() ||
                          editableText.trim() === (extraction?.effective_text || "").trim()
                        }
                        onClick={() => saveExtractionMutation.mutate(editableText)}
                      >
                        {saveExtractionMutation.isPending ? "Saving..." : "Save edits"}
                      </Button>
                    </div>
                    <Textarea
                      id="extracted-text-editor"
                      value={editableText}
                      onChange={(e) => setEditableText(e.target.value)}
                      placeholder="Extracted document text will appear here. You can fix any OCR mistakes before sending to AI..."
                      className="min-h-[210px] font-mono text-xs leading-relaxed"
                    />
                    {saveExtractionMutation.isSuccess && (
                      <p className="flex items-center gap-1 text-xs text-emerald-700">
                        <CheckCircle2 className="h-3.5 w-3.5" /> Edited text saved.
                      </p>
                    )}
                  </div>
                </div>
              </CardContent>
            </Card>
          )}

          {/* Composer & Drag-and-Drop Upload */}
          <Card className="p-5 shadow-sm">
            <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
              <div className="inline-flex rounded-full border border-[#d9e8e5] bg-[#f8f6f1] p-1 text-xs font-semibold">
                <button
                  type="button"
                  onClick={() => setInputMode("text")}
                  className={`rounded-full px-3.5 py-1.5 transition-colors ${
                    inputMode === "text" ? "bg-[#0f766e] text-white" : "text-[#52606d]"
                  }`}
                >
                  Ask a question
                </button>
                <button
                  type="button"
                  onClick={() => setInputMode("sms")}
                  className={`rounded-full px-3.5 py-1.5 transition-colors ${
                    inputMode === "sms" ? "bg-[#0f766e] text-white" : "text-[#52606d]"
                  }`}
                >
                  Paste SMS / Announcement
                </button>
              </div>
              <span className="text-xs text-[#52606d]">
                Supported: PDF, PNG, JPG, WebP (max 10 MB, 15 PDF pages)
              </span>
            </div>

            {/* Drag and Drop Area */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                const dropped = e.dataTransfer.files?.[0];
                if (dropped) handleFileSelected(dropped);
              }}
              className={`mb-4 flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-dashed px-4 py-3 text-sm transition-colors ${
                dragActive
                  ? "border-[#0f766e] bg-[#e7f5f3]"
                  : "border-[#b9d6d1] bg-[#f8f6f1]/70"
              }`}
            >
              <div className="flex items-center gap-2.5 text-xs text-[#52606d]">
                <Upload className="h-4 w-4 text-[#0f766e]" />
                <span>Drag & drop an official notice, screenshot, or PDF here</span>
              </div>
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,.png,.jpg,.jpeg,.webp,application/pdf,image/png,image/jpeg,image/webp"
                className="hidden"
                onChange={(e) => {
                  const chosen = e.target.files?.[0];
                  if (chosen) handleFileSelected(chosen);
                  e.target.value = "";
                }}
              />
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={isBusy}
                onClick={() => fileInputRef.current?.click()}
              >
                <Upload className="h-3.5 w-3.5" /> Upload file
              </Button>
            </div>

            <label htmlFor="ask-dastak-input" className="sr-only">
              Your question or pasted SMS message
            </label>
            <Textarea
              id="ask-dastak-input"
              value={questionText}
              onChange={(e) => setQuestionText(e.target.value)}
              placeholder={
                inputMode === "sms"
                  ? "Paste the SMS, WhatsApp forward, or government announcement here..."
                  : uploadedDoc
                    ? "Optional: ask a specific question about the uploaded document..."
                    : "Ask a question in English, اردو, or پښتو (e.g. What does this BISP SMS mean?)..."
              }
              className="min-h-[120px]"
            />

            <div className="mt-3 rounded-xl border border-[#d9e8e5] bg-[#f8f6f1] p-3">
              <label className="flex cursor-pointer items-start gap-2.5 text-sm font-semibold text-[#102a43]">
                <input
                  type="checkbox"
                  className="mt-0.5 h-4 w-4 accent-[#0f766e]"
                  checked={includeOnlineResearch}
                  onChange={(event) => setIncludeOnlineResearch(event.target.checked)}
                />
                Search public government and education websites using my question
              </label>
              <p className="mb-0 ml-6 mt-1 text-xs leading-relaxed text-[#52606d]">
                Optional. Only a separate typed question is sent to Tavily after detected IDs and contact details are masked. Uploaded files, pasted SMS text, and conversation history are not sent in this search. Results are source candidates, not official verification.
              </p>
              {includeOnlineResearch && inputMode === "sms" && (
                <p className="mb-0 ml-6 mt-1 text-xs text-amber-800">
                  Switch to “Ask a question” and enter a separate question to search; the pasted SMS itself will not be sent.
                </p>
              )}
            </div>

            <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
              <span className="text-xs text-[#52606d]">
                {uploadedDoc
                  ? `Attached: ${uploadedDoc.original_filename}`
                  : "No file attached — text or SMS inquiry"}
              </span>
              <Button type="button" onClick={submitToAssistant} disabled={isBusy}>
                {isBusy ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Processing...
                  </>
                ) : (
                  <>
                    <Send className="h-4 w-4" />
                    Explain with Dastak
                  </>
                )}
              </Button>
            </div>
          </Card>
        </div>
      </div>
      <section className="mt-8" aria-label="Manual public source search">
        <SourceSearchPanel />
      </section>
    </main>
  );
}

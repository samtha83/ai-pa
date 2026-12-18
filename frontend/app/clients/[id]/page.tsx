"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";

import {
  ClientForm,
  type ClientFormValues,
} from "@/components/client-form";
import { WorkspaceShell } from "@/components/workspace-shell";
import {
  approveSummaryDraft,
  createFileSessionInput,
  createSummaryDraft,
  createTextSessionInput,
  fetchClient,
  fetchClientSummaries,
  fetchSessionInputs,
  regenerateSummaryDraft,
  rejectSummaryDraft,
  saveSummaryDraft,
  updateClient,
  updateSummaryDraft,
  type ClientRecord,
  type ClientWrite,
  type SummaryDraft,
  type SummaryReview,
  type SummaryTemplate,
  type SessionInputRecord,
} from "@/lib/api";

const SUMMARY_TEMPLATE_LABELS: Record<SummaryTemplate, string> = {
  standard: "Standard",
  concise: "Concise",
  detailed: "Detailed",
  soap: "SOAP",
  dap: "DAP",
  coaching_recap: "Coaching recap",
};

function toFormValues(client: ClientRecord): ClientFormValues {
  return {
    name: client.name,
    email: client.email ?? "",
    phone: client.phone ?? "",
    timezone: client.timezone,
    service_type: client.service_type ?? "",
    goals: client.goals.join("\n"),
    status: client.status,
  };
}

export default function ClientDetailPage() {
  const { id } = useParams<{ id: string }>();
  const [client, setClient] = useState<ClientRecord | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [sessionInputs, setSessionInputs] = useState<SessionInputRecord[]>([]);
  const [isInputsLoading, setIsInputsLoading] = useState(true);
  const [inputsError, setInputsError] = useState<string | null>(null);
  const [captureError, setCaptureError] = useState<string | null>(null);
  const [captureNotice, setCaptureNotice] = useState<string | null>(null);
  const [captureMode, setCaptureMode] = useState<"text" | "file">("text");
  const [rawText, setRawText] = useState("");
  const [transcript, setTranscript] = useState<File | null>(null);
  const [isCapturing, setIsCapturing] = useState(false);
  const [generatingInputId, setGeneratingInputId] = useState<string | null>(null);
  const [summaryDraft, setSummaryDraft] = useState<SummaryDraft | null>(null);
  const [summaryError, setSummaryError] = useState<string | null>(null);
  const [summaries, setSummaries] = useState<SummaryReview[]>([]);
  const [isSummariesLoading, setIsSummariesLoading] = useState(true);
  const [summariesError, setSummariesError] = useState<string | null>(null);
  const [activeReview, setActiveReview] = useState<SummaryReview | null>(null);
  const [isReviewActionRunning, setIsReviewActionRunning] = useState(false);
  const [reviewError, setReviewError] = useState<string | null>(null);
  const [reviewNotice, setReviewNotice] = useState<string | null>(null);

  useEffect(() => {
    let isCurrent = true;
    setIsLoading(true);
    setLoadError(null);
    fetchClient(id)
      .then((record) => {
        if (isCurrent) {
          setClient(record);
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) {
          setLoadError(
            error instanceof Error ? error.message : "Unable to load client.",
          );
        }
      })
      .finally(() => {
        if (isCurrent) {
          setIsLoading(false);
        }
      });

    return () => {
      isCurrent = false;
    };
  }, [id]);

  async function handleUpdate(values: ClientWrite): Promise<boolean> {
    setIsSaving(true);
    setSaveError(null);
    setNotice(null);
    try {
      const saved = await updateClient(id, values);
      setClient(saved);
      setNotice("Client details saved.");
      return true;
    } catch (error) {
      setSaveError(
        error instanceof Error ? error.message : "Unable to save client.",
      );
      return false;
    } finally {
      setIsSaving(false);
    }
  }

  async function loadSessionInputs() {
    setIsInputsLoading(true);
    setInputsError(null);
    try {
      setSessionInputs(await fetchSessionInputs(id));
    } catch (error) {
      setInputsError(
        error instanceof Error ? error.message : "Unable to load session inputs.",
      );
    } finally {
      setIsInputsLoading(false);
    }
  }

  useEffect(() => {
    if (client) {
      void loadSessionInputs();
      void loadClientSummaries();
    }
  }, [client?.id]);

  async function loadClientSummaries() {
    setIsSummariesLoading(true);
    setSummariesError(null);
    try {
      setSummaries(await fetchClientSummaries(id));
    } catch (error) {
      setSummariesError(
        error instanceof Error ? error.message : "Unable to load saved summaries.",
      );
    } finally {
      setIsSummariesLoading(false);
    }
  }

  async function handleCapture() {
    if (captureMode === "text" && !rawText.trim()) {
      setCaptureError("Enter session notes before saving.");
      return;
    }
    if (captureMode === "file" && !transcript) {
      setCaptureError("Select a transcript file before saving.");
      return;
    }

    setIsCapturing(true);
    setCaptureError(null);
    setCaptureNotice(null);
    try {
      const saved = captureMode === "text"
        ? await createTextSessionInput(id, rawText)
        : await createFileSessionInput(id, transcript as File);
      setSessionInputs((current) => [saved, ...current]);
      setCaptureNotice(
        captureMode === "text"
          ? "Session notes saved."
          : "Transcript uploaded.",
      );
      setRawText("");
      setTranscript(null);
    } catch (error) {
      setCaptureError(
        error instanceof Error ? error.message : "Unable to save session input.",
      );
    } finally {
      setIsCapturing(false);
    }
  }

  async function handleGenerateSummary(sessionInputId: string) {
    if (
      hasUnsavedChanges &&
      !window.confirm("Discard your unsaved summary edits and generate a new draft?")
    ) {
      return;
    }
    setGeneratingInputId(sessionInputId);
    setSummaryError(null);
    setReviewError(null);
    setReviewNotice(null);
    setActiveReview(null);
    setSummaryDraft(null);
    try {
      setSummaryDraft(await createSummaryDraft(sessionInputId));
    } catch (error) {
      setSummaryError(
        error instanceof Error ? error.message : "Unable to generate summary.",
      );
    } finally {
      setGeneratingInputId(null);
    }
  }

  function applyReviewResult(review: SummaryReview, notice: string) {
    setActiveReview(review);
    setSummaryDraft(review.content);
    setSummaries((current) => [
      review,
      ...current.filter((item) => item.id !== review.id),
    ]);
    setReviewNotice(notice);
    setReviewError(null);
  }

  async function handleSaveSummaryDraft() {
    if (!summaryDraft || activeReview?.status === "approved") {
      return;
    }
    setIsReviewActionRunning(true);
    setReviewError(null);
    setReviewNotice(null);
    try {
      const saved = activeReview
        ? await updateSummaryDraft(
            activeReview.id,
            activeReview.current_version,
            summaryDraft,
          )
        : await saveSummaryDraft(summaryDraft.session_input_id, summaryDraft);
      applyReviewResult(saved, `Draft saved as version ${saved.current_version}.`);
    } catch (error) {
      setReviewError(
        error instanceof Error ? error.message : "Unable to save the summary draft.",
      );
    } finally {
      setIsReviewActionRunning(false);
    }
  }

  async function handleRegenerateSummary() {
    if (!activeReview || activeReview.status === "approved" || hasUnsavedChanges) {
      return;
    }
    setIsReviewActionRunning(true);
    setReviewError(null);
    setReviewNotice(null);
    try {
      const regenerated = await regenerateSummaryDraft(
        activeReview.id,
        activeReview.current_version,
      );
      applyReviewResult(
        regenerated,
        `A new draft version (${regenerated.current_version}) was generated.`,
      );
    } catch (error) {
      setReviewError(
        error instanceof Error ? error.message : "Unable to regenerate the summary.",
      );
    } finally {
      setIsReviewActionRunning(false);
    }
  }

  async function handleRejectSummary() {
    if (
      !activeReview ||
      activeReview.status !== "draft" ||
      hasUnsavedChanges ||
      !window.confirm("Reject this saved summary draft?")
    ) {
      return;
    }
    setIsReviewActionRunning(true);
    setReviewError(null);
    setReviewNotice(null);
    try {
      const rejected = await rejectSummaryDraft(
        activeReview.id,
        activeReview.current_version,
      );
      applyReviewResult(rejected, "Summary draft rejected.");
    } catch (error) {
      setReviewError(
        error instanceof Error ? error.message : "Unable to reject the summary.",
      );
    } finally {
      setIsReviewActionRunning(false);
    }
  }

  async function handleApproveSummary() {
    if (
      !activeReview ||
      activeReview.status !== "draft" ||
      hasUnsavedChanges ||
      !window.confirm(
        "Approve this saved summary version? Approved summaries cannot be edited.",
      )
    ) {
      return;
    }
    setIsReviewActionRunning(true);
    setReviewError(null);
    setReviewNotice(null);
    try {
      const approved = await approveSummaryDraft(
        activeReview.id,
        activeReview.current_version,
      );
      applyReviewResult(approved, "Summary approved and approval recorded.");
    } catch (error) {
      setReviewError(
        error instanceof Error ? error.message : "Unable to approve the summary.",
      );
    } finally {
      setIsReviewActionRunning(false);
    }
  }

  function updateStatementText(
    sectionIndex: number,
    statementIndex: number,
    text: string,
  ) {
    setSummaryDraft((current) =>
      current
        ? {
            ...current,
            sections: current.sections.map((section, currentSectionIndex) =>
              currentSectionIndex === sectionIndex
                ? {
                    ...section,
                    statements: section.statements.map(
                      (statement, currentStatementIndex) =>
                        currentStatementIndex === statementIndex
                          ? {
                              ...statement,
                              text,
                              classification: "inference",
                              sources: [],
                            }
                          : statement,
                    ),
                  }
                : section,
            ),
          }
        : current,
    );
  }

  function updateNoteText(
    list: "uncertainties" | "missing_information",
    noteIndex: number,
    text: string,
  ) {
    setSummaryDraft((current) =>
      current
        ? {
            ...current,
            [list]: current[list].map((note, index) =>
              index === noteIndex ? { ...note, text } : note,
            ),
          }
        : current,
    );
  }

  const hasUnsavedChanges =
    summaryDraft !== null &&
    (activeReview === null ||
      JSON.stringify(summaryDraft) !== JSON.stringify(activeReview.content));
  const isReviewLocked =
    isReviewActionRunning ||
    (activeReview !== null && activeReview.status !== "draft");

  return (
    <WorkspaceShell
      title={client?.name ?? "Client details"}
      description="Review and update the saved client profile."
    >
      <p className="mb-5 text-sm">
        <Link className="font-medium text-blue-700 hover:underline" href="/clients">
          Back to clients
        </Link>
      </p>

      {isLoading ? (
        <p className="rounded-lg border border-slate-200 bg-white p-5 text-sm text-slate-600" role="status">
          Loading client details...
        </p>
      ) : loadError ? (
        <p className="rounded-lg border border-red-200 bg-red-50 p-5 text-sm text-red-700" role="alert">
          Unable to load client: {loadError}
        </p>
      ) : client ? (
        <div className="grid gap-6 lg:grid-cols-[minmax(18rem,1fr)_minmax(18rem,1fr)]">
          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="mb-5 flex items-center justify-between gap-4">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">
                  Client profile
                </h2>
                <p className="mt-1 text-sm text-slate-600">
                  Last updated {client.updated_at.slice(0, 10)}
                </p>
              </div>
              <span
                className={`rounded-full px-2.5 py-1 text-xs font-semibold capitalize ${
                  client.status === "active"
                    ? "bg-emerald-100 text-emerald-800"
                    : "bg-slate-100 text-slate-700"
                }`}
              >
                {client.status}
              </span>
            </div>
            {saveError ? (
              <p className="mb-4 text-sm text-red-700" role="alert">
                Unable to save client: {saveError}
              </p>
            ) : null}
            {notice ? (
              <p className="mb-4 text-sm text-emerald-700" role="status">
                {notice}
              </p>
            ) : null}
            <ClientForm
              initialValues={toFormValues(client)}
              isSubmitting={isSaving}
              key={`${client.id}-${client.updated_at}`}
              onSubmit={handleUpdate}
              submitLabel="Save client"
            />
          </section>

          <div className="space-y-6">
            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-semibold text-slate-900">Capture session input</h2>
              <div className="mt-4 flex gap-2" role="tablist" aria-label="Session input type">
                <button
                  type="button"
                  role="tab"
                  aria-selected={captureMode === "text"}
                  className={`rounded-md px-3 py-2 text-sm font-medium ${captureMode === "text" ? "bg-slate-900 text-white" : "border border-slate-300 text-slate-700"}`}
                  onClick={() => { setCaptureMode("text"); setCaptureError(null); }}
                >
                  Text notes
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-selected={captureMode === "file"}
                  className={`rounded-md px-3 py-2 text-sm font-medium ${captureMode === "file" ? "bg-slate-900 text-white" : "border border-slate-300 text-slate-700"}`}
                  onClick={() => { setCaptureMode("file"); setCaptureError(null); }}
                >
                  Transcript file
                </button>
              </div>

              {captureMode === "text" ? (
                <label className="mt-4 block text-sm font-medium text-slate-700">
                  Session notes
                  <textarea
                    className="mt-2 min-h-36 w-full rounded-md border border-slate-300 px-3 py-2 text-sm"
                    value={rawText}
                    onChange={(event) => setRawText(event.target.value)}
                    maxLength={100000}
                    disabled={isCapturing}
                  />
                </label>
              ) : (
                <label className="mt-4 block text-sm font-medium text-slate-700">
                  Transcript (.txt, .md, or .vtt; up to 10 MB)
                  <input
                    className="mt-2 block w-full text-sm"
                    type="file"
                    accept=".txt,.md,.vtt,text/plain,text/markdown,text/vtt"
                    onChange={(event) => setTranscript(event.target.files?.[0] ?? null)}
                    disabled={isCapturing}
                  />
                </label>
              )}

              {captureError ? <p className="mt-3 text-sm text-red-700" role="alert">{captureError}</p> : null}
              {captureNotice ? <p className="mt-3 text-sm text-emerald-700" role="status">{captureNotice}</p> : null}
              <button
                type="button"
                className="mt-4 rounded-md bg-blue-700 px-4 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60"
                onClick={() => void handleCapture()}
                disabled={isCapturing}
              >
                {isCapturing ? "Saving..." : "Save session input"}
              </button>
            </section>

            <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
              <h2 className="text-lg font-semibold text-slate-900">Saved session inputs</h2>
              <p className="mt-1 text-sm text-slate-600">
                Generate a reviewable draft from saved notes using your{" "}
                <Link
                  className="font-medium text-blue-700 hover:underline"
                  href="/settings"
                >
                  selected summary template
                </Link>
                .
              </p>
              {isInputsLoading ? (
                <p className="mt-4 text-sm text-slate-600" role="status">Loading session inputs...</p>
              ) : inputsError ? (
                <div className="mt-4">
                  <p className="text-sm text-red-700" role="alert">Unable to load session inputs: {inputsError}</p>
                  <button type="button" className="mt-3 rounded-md border border-slate-300 px-3 py-2 text-sm" onClick={() => void loadSessionInputs()}>
                    Try again
                  </button>
                </div>
              ) : sessionInputs.length === 0 ? (
                <p className="mt-4 text-sm text-slate-600">No session inputs saved yet.</p>
              ) : (
                <ul className="mt-4 divide-y divide-slate-200">
                  {sessionInputs.map((input) => (
                    <li className="py-3 first:pt-0" key={input.id}>
                      <div className="flex items-center justify-between gap-3">
                        <div>
                          <span className="text-sm font-medium text-slate-900">
                            {input.input_type === "raw_text" ? "Text notes" : "Transcript file"}
                          </span>
                          <span className="ml-2 rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold capitalize text-slate-700">
                            {input.processing_status}
                          </span>
                          <p className="mt-1 text-xs text-slate-500">
                            Saved {input.created_at.slice(0, 10)}
                          </p>
                        </div>
                        <button
                          type="button"
                          className="shrink-0 rounded-md bg-blue-700 px-3 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60"
                          disabled={generatingInputId !== null}
                          onClick={() => void handleGenerateSummary(input.id)}
                        >
                          {generatingInputId === input.id
                            ? "Generating..."
                            : "Generate summary"}
                        </button>
                      </div>
                    </li>
                  ))}
                </ul>
              )}
              {summaryError ? (
                <p className="mt-4 text-sm text-red-700" role="alert">
                  Unable to generate summary: {summaryError}
                </p>
              ) : null}
              <section className="mt-6 border-t border-slate-200 pt-5">
                <h3 className="text-base font-semibold text-slate-900">
                  Saved summaries
                </h3>
                {isSummariesLoading ? (
                  <p className="mt-2 text-sm text-slate-600" role="status">
                    Loading saved summaries...
                  </p>
                ) : summariesError ? (
                  <div className="mt-2">
                    <p className="text-sm text-red-700" role="alert">
                      Unable to load saved summaries: {summariesError}
                    </p>
                    <button
                      type="button"
                      className="mt-2 rounded-md border border-slate-300 px-3 py-1.5 text-sm"
                      onClick={() => void loadClientSummaries()}
                    >
                      Try again
                    </button>
                  </div>
                ) : summaries.length === 0 ? (
                  <p className="mt-2 text-sm text-slate-600">
                    No summaries have been saved for this client.
                  </p>
                ) : (
                  <ul className="mt-2 divide-y divide-slate-200">
                    {summaries.map((summary) => (
                      <li
                        className="flex items-center justify-between gap-3 py-3"
                        key={summary.id}
                      >
                        <div>
                          <p className="text-sm font-medium text-slate-800">
                            {SUMMARY_TEMPLATE_LABELS[summary.content.template]} ·{" "}
                            {summary.status}
                          </p>
                          <p className="text-xs text-slate-500">
                            Version {summary.current_version} · Updated{" "}
                            {summary.updated_at.slice(0, 10)}
                          </p>
                        </div>
                        <button
                          type="button"
                          className="shrink-0 rounded-md border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700"
                          onClick={() => {
                            if (
                              hasUnsavedChanges &&
                              !window.confirm(
                                "Discard your unsaved summary edits and open this saved summary?",
                              )
                            ) {
                              return;
                            }
                            setActiveReview(summary);
                            setSummaryDraft(summary.content);
                            setReviewError(null);
                            setReviewNotice(null);
                            setSummaryError(null);
                          }}
                        >
                          Review
                        </button>
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              {summaryDraft ? (
                <article
                  aria-labelledby="generated-summary-title"
                  className="mt-6 rounded-lg border border-blue-200 bg-blue-50 p-4"
                >
                  <h3
                    className="text-base font-semibold text-slate-900"
                    id="generated-summary-title"
                  >
                    {activeReview
                      ? `Summary review · ${SUMMARY_TEMPLATE_LABELS[summaryDraft.template]}`
                      : `Generated draft · ${SUMMARY_TEMPLATE_LABELS[summaryDraft.template]}`}
                  </h3>
                  <p className="mt-1 text-xs text-slate-600">
                    Status: {activeReview?.status ?? "unsaved draft"}
                    {activeReview ? ` · Version ${activeReview.current_version}` : ""}
                    {activeReview?.approved_at
                      ? ` · Approved ${activeReview.approved_at.slice(0, 10)} by ${activeReview.approved_by}`
                      : ""}
                  </p>
                  <p className="mt-2 text-sm text-slate-600">
                    Editing a statement marks it as an inference and removes its
                    original citations. Verify edited statements before approval.
                  </p>
                  {hasUnsavedChanges && activeReview ? (
                    <p className="mt-2 text-sm text-amber-800" role="status">
                      Unsaved edits. Save them before taking another review action.
                    </p>
                  ) : null}
                  {reviewError ? (
                    <p className="mt-2 text-sm text-red-700" role="alert">
                      {reviewError}
                    </p>
                  ) : null}
                  {reviewNotice ? (
                    <p className="mt-2 text-sm text-emerald-700" role="status">
                      {reviewNotice}
                    </p>
                  ) : null}
                  <div className="mt-4 space-y-4">
                    {summaryDraft.sections.map((section, sectionIndex) => (
                      <section key={section.title}>
                        <h4 className="font-semibold text-slate-800">
                          {section.title}
                        </h4>
                        {section.statements.length ? (
                          <ul className="mt-2 space-y-3">
                            {section.statements.map((statement, index) => (
                              <li
                                className="text-sm text-slate-700"
                                key={`${section.title}-${index}`}
                              >
                                <textarea
                                  aria-label={`Edit ${section.title} statement ${index + 1}`}
                                  className="min-h-16 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-100"
                                  disabled={isReviewLocked}
                                  value={statement.text}
                                  onChange={(event) =>
                                    updateStatementText(
                                      sectionIndex,
                                      index,
                                      event.target.value,
                                    )
                                  }
                                />
                                <span className="ml-2 inline-block rounded bg-white px-2 py-0.5 text-xs text-slate-600">
                                  {statement.classification === "source_supported"
                                    ? "Source-supported"
                                    : "Inference"}
                                </span>
                                <ul className="mt-1 space-y-1 pl-4 text-xs text-slate-500">
                                  {statement.sources.map((source) => (
                                    <li
                                      key={`${source.session_input_id}-${source.line_number}`}
                                    >
                                      Source line {source.line_number}: {source.excerpt}
                                    </li>
                                  ))}
                                </ul>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="mt-1 text-sm text-slate-600">
                            No source-supported details for this section.
                          </p>
                        )}
                      </section>
                    ))}
                    <section>
                      <h4 className="font-semibold text-slate-800">
                        Uncertainties
                      </h4>
                      {summaryDraft.uncertainties.length ? (
                        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
                          {summaryDraft.uncertainties.map((note, index) => (
                            <li key={`uncertainty-${index}`}>
                              <textarea
                                aria-label={`Edit uncertainty ${index + 1}`}
                                className="min-h-16 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-100"
                                disabled={isReviewLocked}
                                value={note.text}
                                onChange={(event) =>
                                  updateNoteText(
                                    "uncertainties",
                                    index,
                                    event.target.value,
                                  )
                                }
                              />
                              {note.sources.map((source) => (
                                <span
                                  className="block text-xs text-slate-500"
                                  key={`${source.session_input_id}-${source.line_number}`}
                                >
                                  Source line {source.line_number}: {source.excerpt}
                                </span>
                              ))}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="mt-1 text-sm text-slate-600">
                          No uncertainty identified.
                        </p>
                      )}
                    </section>
                    <section>
                      <h4 className="font-semibold text-slate-800">
                        Missing information
                      </h4>
                      {summaryDraft.missing_information.length ? (
                        <ul className="mt-1 list-disc space-y-1 pl-5 text-sm text-slate-700">
                          {summaryDraft.missing_information.map((note, index) => (
                            <li key={`missing-${index}`}>
                              <textarea
                                aria-label={`Edit missing information ${index + 1}`}
                                className="min-h-16 w-full rounded-md border border-slate-300 bg-white px-3 py-2 text-sm disabled:bg-slate-100"
                                disabled={isReviewLocked}
                                value={note.text}
                                onChange={(event) =>
                                  updateNoteText(
                                    "missing_information",
                                    index,
                                    event.target.value,
                                  )
                                }
                              />
                              {note.sources.map((source) => (
                                <span
                                  className="block text-xs text-slate-500"
                                  key={`${source.session_input_id}-${source.line_number}`}
                                >
                                  Source line {source.line_number}: {source.excerpt}
                                </span>
                              ))}
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="mt-1 text-sm text-slate-600">
                          No missing information identified.
                        </p>
                      )}
                    </section>
                  </div>
                  <div className="mt-5 flex flex-wrap gap-2 border-t border-blue-200 pt-4">
                    <button
                      type="button"
                      className="rounded-md bg-blue-700 px-3 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60"
                      disabled={
                        isReviewActionRunning ||
                        (activeReview !== null &&
                          activeReview.status !== "draft") ||
                        !hasUnsavedChanges
                      }
                      onClick={() => void handleSaveSummaryDraft()}
                    >
                      {isReviewActionRunning
                        ? "Saving..."
                        : activeReview
                          ? "Save edits"
                          : "Save draft"}
                    </button>
                    {activeReview ? (
                      <>
                        <button
                          type="button"
                          className="rounded-md border border-slate-300 px-3 py-2 text-sm font-medium text-slate-700 disabled:cursor-not-allowed disabled:opacity-60"
                          disabled={
                            isReviewActionRunning ||
                            activeReview.status === "approved" ||
                            hasUnsavedChanges
                          }
                          onClick={() => void handleRegenerateSummary()}
                        >
                          Regenerate
                        </button>
                        <button
                          type="button"
                          className="rounded-md border border-red-300 px-3 py-2 text-sm font-medium text-red-700 disabled:cursor-not-allowed disabled:opacity-60"
                          disabled={
                            isReviewActionRunning ||
                            activeReview.status !== "draft" ||
                            hasUnsavedChanges
                          }
                          onClick={() => void handleRejectSummary()}
                        >
                          Reject
                        </button>
                        <button
                          type="button"
                          className="rounded-md bg-emerald-700 px-3 py-2 text-sm font-semibold text-white disabled:cursor-not-allowed disabled:opacity-60"
                          disabled={
                            isReviewActionRunning ||
                            activeReview.status !== "draft" ||
                            hasUnsavedChanges
                          }
                          onClick={() => void handleApproveSummary()}
                        >
                          Approve version
                        </button>
                      </>
                    ) : null}
                  </div>
                </article>
              ) : null}
            </section>
          </div>
        </div>
      ) : null}
    </WorkspaceShell>
  );
}

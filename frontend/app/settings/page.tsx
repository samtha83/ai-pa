"use client";

import { useEffect, useState, type FormEvent } from "react";

import { WorkspaceShell } from "@/components/workspace-shell";
import { getStoredSession, setStoredSession } from "@/lib/auth";
import {
  fetchProviderPreferences,
  fetchProviderProfile,
  updateProviderProfile,
  updateProviderPreferences,
  type ProviderPreferences,
  type ProviderProfile,
  type SummaryTemplate,
} from "@/lib/api";

type ProfileFields = {
  name: string;
  business_name: string;
  timezone: string;
};

const SUMMARY_TEMPLATE_OPTIONS: { value: SummaryTemplate; label: string }[] = [
  { value: "soap", label: "SOAP (Subjective, Objective, Assessment, Plan)" },
  { value: "dap", label: "DAP (Data, Assessment, Plan)" },
  { value: "coaching_recap", label: "Coaching recap" },
  { value: "standard", label: "Standard summary" },
  { value: "detailed", label: "Detailed summary" },
  { value: "concise", label: "Concise summary" },
];

function toFields(profile: ProviderProfile): ProfileFields {
  return {
    name: profile.name,
    business_name: profile.business_name ?? "",
    timezone: profile.timezone,
  };
}

export default function SettingsPage() {
  const [fields, setFields] = useState<ProfileFields>({
    name: "",
    business_name: "",
    timezone: "UTC",
  });
  const [preferences, setPreferences] = useState<ProviderPreferences | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [isSaving, setIsSaving] = useState(false);
  const [isSavingTemplate, setIsSavingTemplate] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [templateSaveError, setTemplateSaveError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [templateNotice, setTemplateNotice] = useState<string | null>(null);

  useEffect(() => {
    let isCurrent = true;
    Promise.all([fetchProviderProfile(), fetchProviderPreferences()])
      .then(([profile, providerPreferences]) => {
        if (isCurrent) {
          setFields(toFields(profile));
          setPreferences(providerPreferences);
          setLoadError(null);
        }
      })
      .catch((error: unknown) => {
        if (isCurrent) {
          setLoadError(
            error instanceof Error
              ? error.message
              : "Unable to load provider settings.",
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
  }, []);

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setIsSaving(true);
    setSaveError(null);
    setNotice(null);

    try {
      const profile = await updateProviderProfile({
        name: fields.name.trim(),
        business_name: fields.business_name.trim() || null,
        timezone: fields.timezone.trim(),
      });
      setFields(toFields(profile));
      const session = getStoredSession();
      if (session) {
        setStoredSession({
          ...session,
          providerName: profile.name,
          businessName: profile.business_name ?? undefined,
        });
      }
      setNotice("Provider profile saved.");
    } catch (error) {
      setSaveError(
        error instanceof Error
          ? error.message
          : "Unable to save provider settings.",
      );
    } finally {
      setIsSaving(false);
    }
  }

  async function handleTemplateSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!preferences) {
      setTemplateSaveError("Provider preferences are not available.");
      return;
    }

    setIsSavingTemplate(true);
    setTemplateSaveError(null);
    setTemplateNotice(null);
    try {
      const saved = await updateProviderPreferences({
        working_hours: preferences.working_hours,
        session_duration: preferences.session_duration,
        buffer_time: preferences.buffer_time,
        blackout_dates: preferences.blackout_dates,
        max_sessions_per_day: preferences.max_sessions_per_day,
        summary_template: preferences.summary_template,
      });
      setPreferences(saved);
      setTemplateNotice("Summary template saved.");
    } catch (error) {
      setTemplateSaveError(
        error instanceof Error
          ? error.message
          : "Unable to save the summary template.",
      );
    } finally {
      setIsSavingTemplate(false);
    }
  }

  const inputClassName =
    "mt-1 block w-full rounded-md border border-slate-300 px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200";

  return (
    <WorkspaceShell
      title="Provider Settings"
      description="Manage your provider profile and the format used for generated session summaries."
    >
      <div className="max-w-2xl space-y-6">
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="mb-5 text-lg font-semibold text-slate-900">
            Provider profile
          </h2>
        {isLoading ? (
          <p role="status" className="text-sm text-slate-600">
            Loading provider settings...
          </p>
        ) : loadError ? (
          <p role="alert" className="text-sm text-red-700">
            Unable to load provider settings: {loadError}
          </p>
        ) : (
          <form className="space-y-5" onSubmit={handleSubmit}>
            <label className="block text-sm font-medium text-slate-700">
              Provider name
              <input
                autoComplete="name"
                className={inputClassName}
                maxLength={255}
                onChange={(event) =>
                  setFields((current) => ({
                    ...current,
                    name: event.target.value,
                  }))
                }
                required
                value={fields.name}
              />
            </label>

            <label className="block text-sm font-medium text-slate-700">
              Business name
              <input
                autoComplete="organization"
                className={inputClassName}
                maxLength={255}
                onChange={(event) =>
                  setFields((current) => ({
                    ...current,
                    business_name: event.target.value,
                  }))
                }
                value={fields.business_name}
              />
            </label>

            <label className="block text-sm font-medium text-slate-700">
              Timezone
              <input
                className={inputClassName}
                maxLength={64}
                onChange={(event) =>
                  setFields((current) => ({
                    ...current,
                    timezone: event.target.value,
                  }))
                }
                required
                value={fields.timezone}
              />
            </label>

            {saveError ? (
              <p role="alert" className="text-sm text-red-700">
                Unable to save provider settings: {saveError}
              </p>
            ) : null}
            {notice ? (
              <p role="status" className="text-sm text-emerald-700">
                {notice}
              </p>
            ) : null}
            <button
              className="inline-flex items-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-blue-300"
              disabled={isSaving}
              type="submit"
            >
              {isSaving ? "Saving..." : "Save profile"}
            </button>
          </form>
        )}
        </section>

        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">
            Session summary template
          </h2>
          <p className="mt-2 text-sm text-slate-600">
            Choose the structure used when you generate a summary from saved
            session notes. The draft will only include details supported by
            those notes and will label missing information.
          </p>
          {preferences ? (
            <form className="mt-5 space-y-4" onSubmit={handleTemplateSubmit}>
              <label className="block text-sm font-medium text-slate-700">
                Summary format
                <select
                  className={inputClassName}
                  onChange={(event) => {
                    const selected = SUMMARY_TEMPLATE_OPTIONS.find(
                      (option) => option.value === event.target.value,
                    );
                    if (!selected) {
                      return;
                    }
                    setPreferences((current) =>
                      current
                        ? {
                            ...current,
                            summary_template: selected.value,
                          }
                        : current,
                    );
                    setTemplateSaveError(null);
                    setTemplateNotice(null);
                  }}
                  value={preferences.summary_template}
                >
                  {SUMMARY_TEMPLATE_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </select>
              </label>
              {templateSaveError ? (
                <p role="alert" className="text-sm text-red-700">
                  Unable to save summary template: {templateSaveError}
                </p>
              ) : null}
              {templateNotice ? (
                <p role="status" className="text-sm text-emerald-700">
                  {templateNotice}
                </p>
              ) : null}
              <button
                className="inline-flex items-center rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-blue-700 disabled:cursor-not-allowed disabled:bg-blue-300"
                disabled={isSavingTemplate}
                type="submit"
              >
                {isSavingTemplate ? "Saving..." : "Save summary template"}
              </button>
            </form>
          ) : isLoading ? (
            <p role="status" className="mt-4 text-sm text-slate-600">
              Loading summary template...
            </p>
          ) : loadError ? (
            <p role="alert" className="mt-4 text-sm text-red-700">
              Unable to load summary template: {loadError}
            </p>
          ) : null}
        </section>
      </div>
    </WorkspaceShell>
  );
}

export const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

type ApiErrorPayload = {
  error?: { message?: string };
  detail?: string;
};

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: "include",
    headers,
  });
  const responseText = await response.text();

  let payload: T | ApiErrorPayload;
  try {
    payload = JSON.parse(responseText) as T | ApiErrorPayload;
  } catch {
    if (!response.ok) {
      throw new Error(`Request failed with status ${response.status}.`);
    }
    throw new Error("The server returned an invalid JSON response.");
  }

  if (!response.ok) {
    const errorPayload = payload as ApiErrorPayload;
    throw new Error(
      errorPayload.error?.message ??
        errorPayload.detail ??
        `Request failed with status ${response.status}.`,
    );
  }

  return payload as T;
}

export type ProviderProfile = {
  id: string;
  name: string;
  business_name: string | null;
  timezone: string;
  tone: string | null;
  modality: string | null;
  service_type: string | null;
  template_settings: Record<string, unknown> | null;
  boundaries: Record<string, unknown> | null;
  created_at: string;
  updated_at: string;
};

export type ProviderProfileUpdate = Pick<
  ProviderProfile,
  "name" | "business_name" | "timezone"
>;

export type ClientStatus = "active" | "inactive";

export type ClientRecord = {
  id: string;
  provider_id: string;
  name: string;
  email: string | null;
  phone: string | null;
  timezone: string;
  service_type: string | null;
  goals: string[];
  status: ClientStatus;
  created_at: string;
  updated_at: string;
};

export type ClientWrite = {
  name: string;
  email: string | null;
  phone: string | null;
  timezone: string;
  service_type: string | null;
  goals: string[];
  status: ClientStatus;
};

export type SessionInputType = "raw_text" | "file_reference";
export type SessionInputStatus = "pending" | "processing" | "completed" | "failed";

export type SessionInputRecord = {
  id: string;
  client_id: string;
  input_type: SessionInputType;
  processing_status: SessionInputStatus;
  created_at: string;
};

export type SummaryTemplate =
  | "standard"
  | "concise"
  | "detailed"
  | "soap"
  | "dap"
  | "coaching_recap";

export type Weekday =
  | "monday"
  | "tuesday"
  | "wednesday"
  | "thursday"
  | "friday"
  | "saturday"
  | "sunday";

export type ProviderPreferences = {
  provider_id: string;
  working_hours: Partial<Record<Weekday, { start: string; end: string }>>;
  session_duration: number;
  buffer_time: number;
  blackout_dates: string[];
  max_sessions_per_day: number;
  summary_template: SummaryTemplate;
  created_at: string;
  updated_at: string;
};

export type ProviderPreferencesUpdate = Pick<
  ProviderPreferences,
  | "working_hours"
  | "session_duration"
  | "buffer_time"
  | "blackout_dates"
  | "max_sessions_per_day"
  | "summary_template"
>;

export type SummarySource = {
  session_input_id: string;
  line_number: number;
  excerpt: string;
};

export type SummaryDraftStatement = {
  text: string;
  classification: "source_supported" | "inference";
  sources: SummarySource[];
};

export type SummaryDraftNote = {
  text: string;
  sources: SummarySource[];
};

export type SummaryDraft = {
  session_input_id: string;
  template: SummaryTemplate;
  sections: {
    title: string;
    statements: SummaryDraftStatement[];
  }[];
  uncertainties: SummaryDraftNote[];
  missing_information: SummaryDraftNote[];
};

export type SummaryReviewStatus = "draft" | "rejected" | "approved";

export type SummaryVersion = {
  id: string;
  version_number: number;
  content: SummaryDraft;
  created_by: string;
  created_at: string;
};

export type SummaryReview = {
  id: string;
  client_id: string;
  session_input_id: string;
  status: SummaryReviewStatus;
  current_version: number;
  content: SummaryDraft;
  approved_version: SummaryVersion | null;
  approved_at: string | null;
  approved_by: string | null;
  created_at: string;
  updated_at: string;
};

export async function fetchProviderPreferences(): Promise<ProviderPreferences> {
  return apiRequest<ProviderPreferences>("/api/v1/providers/me/preferences");
}

export async function updateProviderPreferences(
  preferences: ProviderPreferencesUpdate,
): Promise<ProviderPreferences> {
  return apiRequest<ProviderPreferences>("/api/v1/providers/me/preferences", {
    method: "PUT",
    body: JSON.stringify(preferences),
  });
}

export async function fetchSessionInputs(
  clientId: string,
): Promise<SessionInputRecord[]> {
  return apiRequest<SessionInputRecord[]>(
    `/api/v1/clients/${encodeURIComponent(clientId)}/session-inputs`,
  );
}

export async function createTextSessionInput(
  clientId: string,
  rawText: string,
): Promise<SessionInputRecord> {
  return apiRequest<SessionInputRecord>(
    `/api/v1/clients/${encodeURIComponent(clientId)}/session-inputs/text`,
    {
      method: "POST",
      body: JSON.stringify({ raw_text: rawText }),
    },
  );
}

export async function createFileSessionInput(
  clientId: string,
  transcript: File,
): Promise<SessionInputRecord> {
  const form = new FormData();
  form.set("transcript", transcript);
  return apiRequest<SessionInputRecord>(
    `/api/v1/clients/${encodeURIComponent(clientId)}/session-inputs/file`,
    {
      method: "POST",
      body: form,
    },
  );
}

export async function createSummaryDraft(
  sessionInputId: string,
): Promise<SummaryDraft> {
  return apiRequest<SummaryDraft>(
    `/api/v1/session-inputs/${encodeURIComponent(sessionInputId)}/summary-draft`,
    { method: "POST" },
  );
}

export async function fetchClientSummaries(
  clientId: string,
): Promise<SummaryReview[]> {
  return apiRequest<SummaryReview[]>(
    `/api/v1/clients/${encodeURIComponent(clientId)}/summaries`,
  );
}

export async function saveSummaryDraft(
  sessionInputId: string,
  content: SummaryDraft,
): Promise<SummaryReview> {
  return apiRequest<SummaryReview>(
    `/api/v1/session-inputs/${encodeURIComponent(sessionInputId)}/summaries`,
    {
      method: "POST",
      body: JSON.stringify({ content }),
    },
  );
}

export async function updateSummaryDraft(
  summaryId: string,
  expectedVersion: number,
  content: SummaryDraft,
): Promise<SummaryReview> {
  return apiRequest<SummaryReview>(
    `/api/v1/summaries/${encodeURIComponent(summaryId)}`,
    {
      method: "PUT",
      body: JSON.stringify({ expected_version: expectedVersion, content }),
    },
  );
}

export async function regenerateSummaryDraft(
  summaryId: string,
  expectedVersion: number,
): Promise<SummaryReview> {
  return apiRequest<SummaryReview>(
    `/api/v1/summaries/${encodeURIComponent(summaryId)}/regenerate`,
    {
      method: "POST",
      body: JSON.stringify({ expected_version: expectedVersion }),
    },
  );
}

export async function rejectSummaryDraft(
  summaryId: string,
  expectedVersion: number,
): Promise<SummaryReview> {
  return apiRequest<SummaryReview>(
    `/api/v1/summaries/${encodeURIComponent(summaryId)}/reject`,
    {
      method: "POST",
      body: JSON.stringify({ expected_version: expectedVersion }),
    },
  );
}

export async function approveSummaryDraft(
  summaryId: string,
  expectedVersion: number,
): Promise<SummaryReview> {
  return apiRequest<SummaryReview>(
    `/api/v1/summaries/${encodeURIComponent(summaryId)}/approve`,
    {
      method: "POST",
      body: JSON.stringify({ expected_version: expectedVersion }),
    },
  );
}

export async function fetchProviderProfile(): Promise<ProviderProfile> {
  return apiRequest<ProviderProfile>("/api/v1/providers/me");
}

export async function updateProviderProfile(
  profile: ProviderProfileUpdate,
): Promise<ProviderProfile> {
  return apiRequest<ProviderProfile>("/api/v1/providers/me", {
    method: "PATCH",
    body: JSON.stringify(profile),
  });
}

export async function fetchClients(): Promise<ClientRecord[]> {
  return apiRequest<ClientRecord[]>("/api/v1/clients");
}

export async function createClient(client: ClientWrite): Promise<ClientRecord> {
  return apiRequest<ClientRecord>("/api/v1/clients", {
    method: "POST",
    body: JSON.stringify(client),
  });
}

export async function fetchClient(clientId: string): Promise<ClientRecord> {
  return apiRequest<ClientRecord>(
    `/api/v1/clients/${encodeURIComponent(clientId)}`,
  );
}

export async function updateClient(
  clientId: string,
  client: ClientWrite,
): Promise<ClientRecord> {
  return apiRequest<ClientRecord>(
    `/api/v1/clients/${encodeURIComponent(clientId)}`,
    {
      method: "PATCH",
      body: JSON.stringify(client),
    },
  );
}

export async function fetchJson<T>(path: string): Promise<T> {
  return apiRequest<T>(path);
}

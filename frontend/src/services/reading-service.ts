import { apiFetch } from "@/lib/http-client";

export type ReadingStatus = { enabled: boolean; adult_confirmed: boolean };
export type ReadingSkillRef = { slug: string; name: string };
export type ReadingChallengeSummary = {
  id: number;
  title: string;
  genre: string;
  universe: string;
  complexity: number;
  estimated_minutes: number;
  question_count: number;
  answered_count: number;
  skills: ReadingSkillRef[];
};
export type ReadingHome = {
  recommended: ReadingChallengeSummary | null;
  in_progress: ReadingChallengeSummary | null;
  diagnostic: ReadingChallengeSummary[];
};
export type ReadingTrail = { skill: ReadingSkillRef; challenges: ReadingChallengeSummary[] };
export type ReadingLevel = "sem-evidencia" | "em-pratica" | "consolidando" | "transferindo";
export type ReadingSkillProgress = {
  skill: ReadingSkillRef;
  practiced: number;
  correct_first_try: number;
  genres_correct: number;
  level: ReadingLevel;
};
export type ReadingQuestion = {
  id: number;
  kind: "choice" | "short";
  prompt: string;
  options: { key: string; text: string }[];
  has_hint: boolean;
  answered: boolean;
};
export type ReadingChallenge = {
  id: number;
  title: string;
  text_title: string;
  text_body: string;
  genre: string;
  source: string;
  author: string;
  license: string;
  accessibility_note: string;
  questions: ReadingQuestion[];
};
export type ReadingAnswerResult = {
  is_correct: boolean | null;
  feedback: string;
  explanation: string;
  application: string;
  expected_answer: string;
  can_retry: boolean;
};

export const readingApi = {
  status: () => apiFetch<ReadingStatus>("/reading/status"),
  confirmAdult: () => apiFetch<ReadingStatus>("/reading/confirm-adult", { method: "POST" }),
  home: () => apiFetch<ReadingHome>("/reading/home"),
  trails: () => apiFetch<ReadingTrail[]>("/reading/trails"),
  progress: () => apiFetch<ReadingSkillProgress[]>("/reading/progress"),
  challenge: (id: number) => apiFetch<ReadingChallenge>(`/reading/challenges/${id}`),
  hint: (questionId: number) => apiFetch<{ hint: string }>(`/reading/questions/${questionId}/hint`, { method: "POST" }),
  tutor: (questionId: number, answer: string) =>
    apiFetch<{ message: string; from_ai: boolean }>(`/reading/questions/${questionId}/tutor`, {
      method: "POST",
      body: JSON.stringify({ answer }),
    }),
  requestReview: (questionId: number, message: string) =>
    apiFetch<{ message: string }>(`/reading/questions/${questionId}/review-request`, {
      method: "POST",
      body: JSON.stringify({ message }),
    }),
  answer: (questionId: number, answer: string, usedHint: boolean) =>
    apiFetch<ReadingAnswerResult>(`/reading/questions/${questionId}/answer`, {
      method: "POST",
      body: JSON.stringify({ answer, used_hint: usedHint }),
    }),
};

export type AdminReadingText = {
  id: number;
  title: string;
  body: string;
  genre: string;
  universe: string;
  source: string;
  author: string;
  license: string;
};
export type AdminReadingQuestion = {
  skill_id: number;
  kind: "choice" | "short";
  prompt: string;
  options: { key: string; text: string; feedback: string }[];
  correct_key: string;
  expected_answer: string;
  hint: string;
  explanation: string;
  application: string;
};
export type AdminReadingChallengeInput = {
  text_id: number;
  title: string;
  complexity: number;
  estimated_minutes: number;
  accessibility_note: string;
  is_diagnostic: boolean;
  questions: AdminReadingQuestion[];
};
export type AdminReadingChallenge = AdminReadingChallengeInput & { id: number; status: "draft" | "published" | "archived"; version: number };
export type AdminReadingSkill = { id: number; slug: string; name: string; description: string; order: number };

const send = <T>(path: string, method: string, body: unknown) => apiFetch<T>(path, { method, body: JSON.stringify(body) });

export type AdminReadingMetrics = {
  confirmed_users: number;
  activated_users: number;
  users_who_completed: number;
  active_users_30d: number;
  transfer_users: number;
  retention: { days: number; eligible: number; returned: number }[];
  ai_cost_micro_usd_per_active_user: number;
};

export const adminReadingApi = {
  metrics: () => apiFetch<AdminReadingMetrics>("/admin/reading/metrics"),
  skills: () => apiFetch<AdminReadingSkill[]>("/admin/reading/skills"),
  texts: () => apiFetch<AdminReadingText[]>("/admin/reading/texts"),
  saveText: (body: Omit<AdminReadingText, "id">, id?: number) =>
    send<AdminReadingText>(`/admin/reading/texts${id ? `/${id}` : ""}`, id ? "PUT" : "POST", body),
  challenges: () => apiFetch<AdminReadingChallenge[]>("/admin/reading/challenges"),
  saveChallenge: (body: AdminReadingChallengeInput, id?: number) =>
    send<AdminReadingChallenge>(`/admin/reading/challenges${id ? `/${id}` : ""}`, id ? "PUT" : "POST", body),
  setStatus: (id: number, status: AdminReadingChallenge["status"]) =>
    send<AdminReadingChallenge>(`/admin/reading/challenges/${id}/status`, "POST", { status }),
};

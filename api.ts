export const API = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

export type Voice = { id: string; label: string; provider: string; natural: boolean };
export type AudioAsset = { id: string; label: string; kind: "music" | "effect"; license: string; origin: string };
export type StyleResult = { id: string; name: string; music_id: string; confidence: string; explanation: string; voice_tone_controlled: boolean };
export type JobResult = { job_id: string; status: string; error?: string; duration_seconds?: number; segments?: number };

export async function callApi<T>(path: string, data?: unknown): Promise<T> {
  const response = await fetch(`${API}${path}`, data === undefined ? undefined : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
  });
  if (!response.ok) {
    const json = await response.json().catch(() => ({}));
    const detail = typeof json.detail === "string" ? json.detail : `فشل الطلب (${response.status})`;
    throw new Error(detail);
  }
  return response.json() as Promise<T>;
}

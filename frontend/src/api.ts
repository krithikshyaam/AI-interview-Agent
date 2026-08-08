import type { Candidate, InterviewResponse } from './types'

// Empty base URL => same-origin requests, which the Vite dev proxy forwards
// to the backend. Set VITE_API_BASE_URL when the frontend is deployed apart
// from the API.
const BASE = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

async function post(body: unknown): Promise<InterviewResponse> {
  const res = await fetch(`${BASE}/api/interview`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })

  if (!res.ok) {
    let detail = `Request failed (${res.status})`
    try {
      const data = await res.json()
      if (data?.detail) detail = String(data.detail)
    } catch {
      /* non-JSON error body */
    }
    throw new Error(detail)
  }
  return (await res.json()) as InterviewResponse
}

/** First request: opens the session with the full candidate object. */
export function startInterview(sessionId: string, candidate: Candidate) {
  return post({ sessionId, candidate })
}

/** Every later request: just the session id and the candidate's answer. */
export function sendMessage(sessionId: string, message: string) {
  return post({ sessionId, message })
}

export async function fetchCandidates(): Promise<Candidate[]> {
  const res = await fetch(`${BASE}/api/candidates`)
  if (!res.ok) throw new Error('Could not load candidates.json from the backend')
  const data = await res.json()
  return (data?.candidates ?? []) as Candidate[]
}

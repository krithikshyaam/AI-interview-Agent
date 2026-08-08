export type Mission = {
  day: number
  title?: string
  passed?: boolean
  skipped?: boolean
  attempts?: number
}

export type Member = {
  id: string
  name: string
  jobRole: string
  yearsExperience: number
  education: string
  status?: string
}

export type Candidate = {
  member: Member
  missions: Mission[]
  signals?: {
    commitDays?: number
    missionsCompleted?: number
    missionsFirstTry?: number
  }
}

/** Exactly the backend feedback contract. */
export type Feedback = {
  summary: string
  strengths: string[]
  gaps: string[]
  next: string[]
}

export type InterviewResponse = {
  reply: string
  done: boolean
  feedback?: Feedback
}

export type ChatMessage = {
  role: 'interviewer' | 'candidate'
  content: string
}

import { useEffect, useMemo, useState } from 'react'
import { CandidatePicker } from './components/CandidatePicker'
import { ChatPanel } from './components/ChatPanel'
import { FeedbackPanel } from './components/FeedbackPanel'
import { fetchCandidates, sendMessage, startInterview } from './api'
import type { Candidate, ChatMessage, Feedback } from './types'

function newSessionId(): string {
  if (crypto.randomUUID) return crypto.randomUUID()
  return `session-${Date.now()}-${Math.floor(Math.random() * 1e6)}`
}

export function App() {
  const [candidates, setCandidates] = useState<Candidate[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [sessionId, setSessionId] = useState<string | null>(null)
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [draft, setDraft] = useState('')
  const [thinking, setThinking] = useState(false)
  const [feedback, setFeedback] = useState<Feedback | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    fetchCandidates()
      .then(setCandidates)
      .catch(() => setError('Could not reach the backend. Is it running on port 8000?'))
  }, [])

  const selected = useMemo(
    () => candidates.find((c) => c.member.id === selectedId) ?? null,
    [candidates, selectedId],
  )

  // The API never reports a question number, so we count interviewer turns
  // locally. Follow-ups can extend the interview, hence "4+" rather than "4/8".
  const questionNumber = messages.filter(
    (m) => m.role === 'interviewer' && m.content !== 'Interview completed.',
  ).length

  const interviewActive = sessionId !== null && feedback === null

  async function handleStart() {
    if (!selected) return
    const id = newSessionId()
    setError(null)
    setThinking(true)
    setSessionId(id)
    setMessages([])
    setFeedback(null)
    try {
      const res = await startInterview(id, selected)
      setMessages([{ role: 'interviewer', content: res.reply }])
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to start the interview.')
      setSessionId(null)
    } finally {
      setThinking(false)
    }
  }

  async function handleSend() {
    const answer = draft.trim()
    if (!answer || !sessionId || thinking) return

    setMessages((prev) => [...prev, { role: 'candidate', content: answer }])
    setDraft('')
    setThinking(true)
    setError(null)

    try {
      const res = await sendMessage(sessionId, answer)
      setMessages((prev) => [...prev, { role: 'interviewer', content: res.reply }])
      if (res.done && res.feedback) setFeedback(res.feedback)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to send your answer.')
    } finally {
      setThinking(false)
    }
  }

  function handleReset() {
    setSessionId(null)
    setMessages([])
    setFeedback(null)
    setDraft('')
    setError(null)
  }

  return (
    <div className="app">
      <header className="header">
        <div className="header-row">
          <div className="brand">
            <div className="mark" aria-hidden="true" />
            <div>
              <h1>AI Interview Agent</h1>
              <p>Adaptive technical interviews grounded in the 31-day AI Cohort curriculum.</p>
            </div>
          </div>
          {sessionId && (
            <div className="progress">
              <span className={`dot${feedback ? ' done' : ''}`} />
              {feedback ? (
                <span>
                  Interview complete · <strong>{questionNumber}</strong> questions
                </span>
              ) : (
                <span>
                  Interview in progress · Question <strong>{questionNumber}+</strong>
                </span>
              )}
            </div>
          )}
        </div>
      </header>

      {!sessionId && (
        <>
          <CandidatePicker
            candidates={candidates}
            selectedId={selectedId}
            onSelect={setSelectedId}
            disabled={thinking}
          />
          <div className="start-bar">
            <button className="primary" onClick={handleStart} disabled={!selected || thinking}>
              {thinking ? 'Starting…' : 'Start Interview'}
            </button>
            <span className="hint">
              {selected
                ? `Interviewing ${selected.member.name} — questions are generated from this candidate's own cohort record.`
                : 'Select a candidate to begin.'}
            </span>
          </div>
        </>
      )}

      {sessionId && (
        <>
          <ChatPanel messages={messages} thinking={thinking} />

          {interviewActive && (
            <>
              <div className="composer">
                <textarea
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                      e.preventDefault()
                      void handleSend()
                    }
                  }}
                  placeholder="Type your answer…"
                  disabled={thinking}
                  aria-label="Your answer"
                />
                <button className="primary" onClick={handleSend} disabled={thinking || !draft.trim()}>
                  Send
                </button>
              </div>
              <div className="hint">Ctrl/Cmd + Enter to send.</div>
            </>
          )}

          {feedback && <FeedbackPanel feedback={feedback} />}

          <div className="start-bar" style={{ marginTop: 18 }}>
            <button className="ghost" onClick={handleReset}>
              {feedback ? 'Interview another candidate' : 'Cancel interview'}
            </button>
          </div>
        </>
      )}

      {error && <div className="error">{error}</div>}
    </div>
  )
}

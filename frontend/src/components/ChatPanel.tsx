import { useEffect, useRef } from 'react'
import type { ChatMessage } from '../types'

type Props = {
  messages: ChatMessage[]
  thinking: boolean
}

export function ChatPanel({ messages, thinking }: Props) {
  const endRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [messages.length, thinking])

  return (
    <div className="chat" role="log" aria-live="polite">
      {messages.map((message, i) => (
        <div key={i} className={`bubble ${message.role}`}>
          <span className="who">
            {message.role === 'interviewer' ? 'Interviewer' : 'You'}
          </span>
          {message.content}
        </div>
      ))}
      {thinking && (
        <div className="typing">
          <i />
          <i />
          <i />
          <span>Interviewer is thinking</span>
        </div>
      )}
      <div ref={endRef} />
    </div>
  )
}

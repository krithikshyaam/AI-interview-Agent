import type { Feedback } from '../types'

/** Renders the backend feedback contract verbatim: summary/strengths/gaps/next. */
export function FeedbackPanel({ feedback }: { feedback: Feedback }) {
  const sections = [
    { key: 's-strengths', title: 'Strengths', items: feedback.strengths },
    { key: 's-gaps', title: 'Gaps', items: feedback.gaps },
    { key: 's-next', title: 'Next steps', items: feedback.next },
  ]

  return (
    <div className="feedback">
      <h2>Interview feedback</h2>
      <p className="summary">{feedback.summary}</p>

      <div className="feedback-grid">
        {sections.map(({ key, title, items }) => (
          <section key={key} className={key}>
            <h3>{title}</h3>
            <ul>
              {items.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  )
}

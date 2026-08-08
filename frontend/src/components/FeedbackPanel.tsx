import type { Feedback } from '../types'

/** Renders the backend feedback contract verbatim: summary/strengths/gaps/next. */
export function FeedbackPanel({ feedback }: { feedback: Feedback }) {
  return (
    <div className="feedback">
      <h2>Interview feedback</h2>
      <p className="summary">{feedback.summary}</p>

      <section>
        <h3>Strengths</h3>
        <ul className="strengths">
          {feedback.strengths.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      </section>

      <section>
        <h3>Gaps</h3>
        <ul className="gaps">
          {feedback.gaps.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      </section>

      <section>
        <h3>Next steps</h3>
        <ul className="next">
          {feedback.next.map((item, i) => (
            <li key={i}>{item}</li>
          ))}
        </ul>
      </section>
    </div>
  )
}

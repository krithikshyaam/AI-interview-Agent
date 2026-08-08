import type { Candidate } from '../types'

type Props = {
  candidates: Candidate[]
  selectedId: string | null
  onSelect: (id: string) => void
  disabled?: boolean
}

/**
 * Judge-friendly candidate selection.
 *
 * Deliberately shows only public profile information. Attempt counts, pass
 * and skip flags drive interview strategy on the server and are never
 * surfaced here.
 */
export function CandidatePicker({ candidates, selectedId, onSelect, disabled }: Props) {
  return (
    <div className="grid">
      {candidates.map((candidate) => {
        const { id, name, jobRole, yearsExperience, education } = candidate.member
        return (
          <button
            key={id}
            className={`card${selectedId === id ? ' selected' : ''}`}
            onClick={() => onSelect(id)}
            disabled={disabled}
            aria-pressed={selectedId === id}
          >
            <h3>{name}</h3>
            <div className="role">{jobRole}</div>
            <div className="meta">
              {yearsExperience} {yearsExperience === 1 ? 'year' : 'years'} experience
              {education ? ` · ${education}` : ''}
            </div>
          </button>
        )
      })}
    </div>
  )
}

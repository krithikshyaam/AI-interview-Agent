import type { MouseEvent, SyntheticEvent } from 'react'
import type { Candidate } from '../types'

type Props = {
  candidates: Candidate[]
  selectedId: string | null
  onSelect: (id: string) => void
  disabled?: boolean
}

const MAX_TILT_DEG = 7

/**
 * Judge-friendly candidate selection.
 *
 * Cards tilt toward the cursor to reinforce the elevation in the stylesheet.
 * The transform is written straight to the node rather than held in state -
 * re-rendering 20 cards on every mousemove would make the effect stutter.
 *
 * Deliberately shows only public profile information. Attempt counts, pass
 * and skip flags drive interview strategy on the server and are never
 * surfaced here.
 */
export function CandidatePicker({ candidates, selectedId, onSelect, disabled }: Props) {
  function tilt(event: MouseEvent<HTMLButtonElement>) {
    if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return
    const card = event.currentTarget
    const { width, height, left, top } = card.getBoundingClientRect()
    const px = (event.clientX - left) / width - 0.5
    const py = (event.clientY - top) / height - 0.5
    card.style.transform =
      `perspective(900px) rotateX(${-py * MAX_TILT_DEG}deg) ` +
      `rotateY(${px * MAX_TILT_DEG}deg) translateZ(8px)`
  }

  // Shared by mouseleave and blur, so the tilt also clears on keyboard exit.
  function reset(event: SyntheticEvent<HTMLButtonElement>) {
    event.currentTarget.style.transform = ''
  }

  return (
    <div className="grid">
      {candidates.map((candidate) => {
        const { id, name, jobRole, yearsExperience, education } = candidate.member
        return (
          <button
            key={id}
            className={`card${selectedId === id ? ' selected' : ''}`}
            onClick={() => onSelect(id)}
            onMouseMove={tilt}
            onMouseLeave={reset}
            onBlur={reset}
            disabled={disabled}
            aria-pressed={selectedId === id}
          >
            <h3>{name}</h3>
            <div className="role">{jobRole}</div>
            <div className="meta">
              {yearsExperience === 0
                ? 'Entry level'
                : `${yearsExperience} ${yearsExperience === 1 ? 'year' : 'years'} experience`}
              {education ? ` · ${education}` : ''}
            </div>
          </button>
        )
      })}
    </div>
  )
}

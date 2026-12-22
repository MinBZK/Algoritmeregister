import { describe, it, expect, beforeEach } from 'vitest'

import {
  firstTermsInRunningText,
  toggleGlossaryDefinition,
  upgradeGlossaryTerms,
} from '../../../app/composables/useAkGlossaryTerms'
import { findTermRanges } from '../../../app/composables/useSearchTermMarks'
import { findPassage } from '../../../app/composables/useSourcePassage'

const RISICO = 'De kans op schade.'
const label = (term: string) => `Uitleg over het begrip '${term}'`

let root: HTMLElement

beforeEach(() => {
  document.body.innerHTML = `<div class="ak-body">
    <div>
      <h2><abbr title="${RISICO}">risico</abbr></h2>
      <p>Zie <a href="/x"><abbr title="${RISICO}">risico</abbr></a>.</p>
      <table><tr><th><abbr title="Een regel.">norm</abbr></th></tr></table>
    </div>
    <div>
      <p>Het <abbr title="${RISICO}">risico</abbr> en de <abbr title="Een regel.">norm</abbr>.</p>
      <p>Weer een <abbr title="${RISICO}">risico</abbr>.</p>
      <p><abbr title="&lt;b&gt;vet&lt;/b&gt;">opmaak</abbr></p>
    </div>
  </div>`
  root = document.querySelector('.ak-body') as HTMLElement
})

const toggles = () => [
  ...root.querySelectorAll<HTMLElement>('.ak-term__toggle'),
]

describe('firstTermsInRunningText', () => {
  it('takes the first occurrence per term, skipping headings, links and table headers', () => {
    const firsts = firstTermsInRunningText(root)

    expect(firsts.map((abbr) => abbr.textContent)).toEqual([
      'risico',
      'norm',
      'opmaak',
    ])
    expect(firsts.every((abbr) => abbr.closest('p'))).toBe(true)
    expect(firsts[0]?.parentElement?.textContent).toBe('Het risico en de norm.')
  })
})

describe('upgradeGlossaryTerms', () => {
  it('underlines every occurrence and gives only the first in running text a button', () => {
    upgradeGlossaryTerms(root, label)

    expect(root.querySelectorAll('abbr.ak-term')).toHaveLength(7)
    expect(
      toggles().map((toggle) => toggle.getAttribute('aria-label'))
    ).toEqual([
      "Uitleg over het begrip 'risico'",
      "Uitleg over het begrip 'norm'",
      "Uitleg over het begrip 'opmaak'",
    ])
    expect(root.querySelector('h2 .ak-term__toggle')).toBeNull()
    expect(root.querySelector('a .ak-term__toggle')).toBeNull()
    expect(root.querySelector('th .ak-term__toggle')).toBeNull()
  })

  it('puts a closed button and a hidden definition right after the term', () => {
    upgradeGlossaryTerms(root, label)
    const toggle = toggles()[0] as HTMLButtonElement
    const definition = toggle.nextElementSibling as HTMLElement

    expect(toggle.tagName).toBe('BUTTON')
    expect(toggle.type).toBe('button')
    expect(toggle.previousSibling?.textContent).toBe('risico')
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(toggle.getAttribute('aria-controls')).toBe(definition.id)
    expect(definition.tagName).toBe('SPAN')
    expect(definition.hidden).toBe(true)
    expect(definition.textContent).toBe(RISICO)
  })

  it('keeps punctuation closing the term before the definition', () => {
    root.innerHTML = `<p>De <abbr title="Een regel.">norm</abbr>, het <abbr title="${RISICO}">risico</abbr>'s en de <abbr title="Data.">data</abbr>.</p>`
    upgradeGlossaryTerms(root, label)
    const [norm, risico, data] = toggles()

    expect(norm?.nextSibling?.textContent).toBe(',')
    expect(norm?.nextSibling?.nextSibling).toBe(
      root.querySelector('.ak-term__definition')
    )
    expect(risico?.nextElementSibling?.previousSibling).toBe(risico)
    expect(data?.nextSibling?.textContent).toBe('.')
    expect(data?.nextSibling?.nextSibling?.textContent).toBe('Data.')
    expect(root.textContent).toBe(
      "De norm,Een regel. het risicoDe kans op schade.'s en de data.Data."
    )
  })

  it('inserts the definition as text, not HTML', () => {
    upgradeGlossaryTerms(root, label)
    const definition = toggles()[2]?.nextElementSibling as HTMLElement

    expect(definition.textContent).toBe('<b>vet</b>')
    expect(definition.querySelector('b')).toBeNull()
  })

  it('gives every definition a unique id', () => {
    upgradeGlossaryTerms(root, label)
    const ids = toggles().map((toggle) => toggle.getAttribute('aria-controls'))

    expect(new Set(ids).size).toBe(ids.length)
  })

  it('leaves an upgraded body alone, keeping an open definition open', () => {
    upgradeGlossaryTerms(root, label)
    const toggle = toggles()[0] as HTMLElement
    toggleGlossaryDefinition(toggle)

    upgradeGlossaryTerms(root, label)

    expect(toggles()).toHaveLength(3)
    expect(toggles()[0]).toBe(toggle)
    expect(toggle.getAttribute('aria-expanded')).toBe('true')
  })

  it('moves the button when a segment is re-rendered', () => {
    upgradeGlossaryTerms(root, label)
    const second = root.children[1] as HTMLElement
    second.innerHTML = `<p>Alleen <abbr title="Een regel.">norm</abbr>.</p>`

    upgradeGlossaryTerms(root, label)

    expect(toggles()).toHaveLength(1)
    expect(toggles()[0]?.previousSibling?.textContent).toBe('norm')
    expect(root.querySelectorAll('.ak-term__definition')).toHaveLength(1)
  })
})

describe('toggleGlossaryDefinition', () => {
  it('opens and closes the definition', () => {
    upgradeGlossaryTerms(root, label)
    const toggle = toggles()[0] as HTMLElement
    const definition = toggle.nextElementSibling as HTMLElement

    toggleGlossaryDefinition(toggle)
    expect(toggle.getAttribute('aria-expanded')).toBe('true')
    expect(definition.hidden).toBe(false)

    toggleGlossaryDefinition(toggle)
    expect(toggle.getAttribute('aria-expanded')).toBe('false')
    expect(definition.hidden).toBe(true)
  })
})

describe('other text matching on the page', () => {
  it('ignores the inserted definitions', () => {
    upgradeGlossaryTerms(root, label)
    for (const toggle of toggles()) toggleGlossaryDefinition(toggle)

    expect(findTermRanges(root, ['schade'])).toEqual([])
    const passage = findPassage(root, 'het risico en', 'de norm.')
    expect(passage?.startContainer.textContent).toBe('Het ')
    expect(passage?.endContainer.textContent).toBe('.')
  })
})

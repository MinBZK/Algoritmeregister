export const GLOSSARY_TERM_CLASS = 'ak-term'
export const GLOSSARY_TOGGLE_CLASS = 'ak-term__toggle'
export const GLOSSARY_DEFINITION_CLASS = 'ak-term__definition'

const NO_TOGGLE =
  'a, h1, h2, h3, h4, h5, h6, button, summary, th, [role="button"]'

const termOf = (abbr: HTMLElement) => abbr.textContent?.trim() ?? ''

const slugOf = (term: string) =>
  term
    .toLocaleLowerCase('nl')
    .normalize('NFKD')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-/, '')
    .replace(/-$/, '')

const glossaryTerms = (root: HTMLElement): HTMLElement[] =>
  [...root.querySelectorAll<HTMLElement>('abbr[title]')].filter(
    (abbr) => termOf(abbr) && abbr.title.trim()
  )

export const firstTermsInRunningText = (root: HTMLElement): HTMLElement[] => {
  const seen = new Set<string>()
  return glossaryTerms(root).filter((abbr) => {
    const term = termOf(abbr)
    if (seen.has(term) || abbr.closest(NO_TOGGLE)) return false
    seen.add(term)
    return true
  })
}

const hasToggle = (abbr: HTMLElement, toggles: Element[]) =>
  toggles.some((toggle) => toggle.previousSibling === abbr)

export const upgradeGlossaryTerms = (
  root: HTMLElement,
  label: (term: string) => string
): void => {
  for (const abbr of glossaryTerms(root))
    abbr.classList.add(GLOSSARY_TERM_CLASS)

  const firsts = firstTermsInRunningText(root)
  const toggles = [...root.querySelectorAll(`.${GLOSSARY_TOGGLE_CLASS}`)]
  if (
    toggles.length === firsts.length &&
    firsts.every((abbr) => hasToggle(abbr, toggles))
  )
    return

  for (const node of root.querySelectorAll(
    `.${GLOSSARY_TOGGLE_CLASS}, .${GLOSSARY_DEFINITION_CLASS}`
  ))
    node.remove()

  const doc = root.ownerDocument
  firsts.forEach((abbr, i) => {
    const term = termOf(abbr)
    const id = `ak-term-${slugOf(term) || 'begrip'}-${i + 1}`

    const toggle = doc.createElement('button')
    toggle.type = 'button'
    toggle.className = `question-mark ${GLOSSARY_TOGGLE_CLASS}`
    toggle.setAttribute('aria-label', label(term))
    toggle.setAttribute('aria-expanded', 'false')
    toggle.setAttribute('aria-controls', id)

    const definition = doc.createElement('span')
    definition.className = GLOSSARY_DEFINITION_CLASS
    definition.id = id
    definition.hidden = true
    definition.textContent = abbr.title

    abbr.after(toggle)
    afterClosingPunctuation(toggle).after(definition)
  })
}

const CLOSING_PUNCTUATION = /^[.,;:!?)\]»”’'"]+(?=\s|$)/

const afterClosingPunctuation = (node: ChildNode): ChildNode => {
  const next = node.nextSibling
  if (next?.nodeType !== Node.TEXT_NODE) return node
  const punctuation = CLOSING_PUNCTUATION.exec(next.textContent ?? '')?.[0]
  if (!punctuation) return node
  const text = next as Text
  if (punctuation.length < text.length) text.splitText(punctuation.length)
  return text
}

export const toggleGlossaryDefinition = (toggle: HTMLElement): void => {
  const id = toggle.getAttribute('aria-controls')
  const definition = id ? toggle.ownerDocument.getElementById(id) : null
  if (!definition) return
  const open = toggle.getAttribute('aria-expanded') !== 'true'
  toggle.setAttribute('aria-expanded', String(open))
  definition.hidden = !open
}

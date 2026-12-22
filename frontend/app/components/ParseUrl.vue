<template>
  <span ref="target" class="word-break" ca> <slot> </slot> </span>
</template>

<script setup lang="ts">
const { t } = useI18n()

const urlPattern =
  // eslint-disable-next-line
  /(\b(?:https?|ftp):\/\/(?:[-A-Z0-9+&@#\/%?=~_|!:,.;]|\([-A-Z0-9+&@#\/%?=~_|!:,.;]*\))*(?:[-A-Z0-9+&@#\/%=~_|]|\([-A-Z0-9+&@#\/%?=~_|!:,.;]*\)))/gim
// eslint-disable-next-line
const mailPattern = /(([a-zA-Z0-9\-\_\.])+@[a-zA-Z\_]+?(\.[a-zA-Z]{2,6})+)/gim

const normaliseWww = (text: string) =>
  text
    .replaceAll(/(?<!(http(s)?:\/\/))www\./gm, 'https://')
    .replaceAll(/(?<=http(s)?:\/\/)www\./gm, '')

const createLink = (
  doc: Document,
  href: string,
  text: string,
  className: string,
  label: string
) => {
  const link = doc.createElement('a')
  link.setAttribute('href', href)
  link.setAttribute('target', '_blank')
  link.className = className
  const hidden = doc.createElement('span')
  hidden.className = 'visually-hidden'
  hidden.textContent = label
  link.append(hidden, ` ${text}`)
  return link
}

const splitOn = (
  text: string,
  pattern: RegExp,
  toNode: (match: string) => Node,
  rest: (part: string) => (string | Node)[]
) => {
  const parts: (string | Node)[] = []
  let last = 0
  for (const match of text.matchAll(pattern)) {
    parts.push(...rest(text.slice(last, match.index)), toNode(match[0]))
    last = match.index + match[0].length
  }
  parts.push(...rest(text.slice(last)))
  return parts
}

const linkifyText = (doc: Document, text: string) => {
  const mailLink = (mail: string) =>
    createLink(
      doc,
      `mailto:${mail}`,
      mail,
      'is-external-mail-icon',
      t('mailLink')
    )
  const urlLink = (url: string) =>
    createLink(doc, url, url, 'is-external-link-icon', t('externalLink'))
  const plain = (part: string) => (part ? [part] : [])
  return splitOn(text, urlPattern, urlLink, (part) =>
    splitOn(part, mailPattern, mailLink, plain)
  )
}

const linkify = (root: HTMLElement) => {
  const doc = root.ownerDocument
  const walker = doc.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  const textNodes: Text[] = []
  while (walker.nextNode()) {
    const node = walker.currentNode as Text
    if (!node.parentElement?.closest('a')) textNodes.push(node)
  }
  for (const node of textNodes) {
    const text = normaliseWww(node.data)
    const parts = linkifyText(doc, text)
    if (parts.some((part) => typeof part !== 'string')) {
      node.replaceWith(...parts)
    } else if (text !== node.data) {
      node.data = text
    }
  }
}

const target = ref<HTMLElement | null>(null)

onMounted(() => {
  if (target.value) linkify(target.value)
})
</script>

import {
  GLOSSARY_TOGGLE_CLASS,
  toggleGlossaryDefinition,
  upgradeGlossaryTerms,
} from '@/composables/useAkGlossaryTerms'
import { unescapeI18nParam } from '@/utils/unescape-i18n-param'

type HandlerEl = HTMLElement & {
  __akGlossaryHandler?: (e: MouseEvent) => void
}

export default defineNuxtPlugin((nuxtApp) => {
  const label = (term: string) =>
    unescapeI18nParam(nuxtApp.$i18n.t('getAkTermExplanation', { term }))

  nuxtApp.vueApp.directive('ak-glossary-terms', {
    mounted(el: HTMLElement) {
      const handler = (e: MouseEvent) => {
        const toggle = (e.target as Element | null)?.closest<HTMLElement>(
          `.${GLOSSARY_TOGGLE_CLASS}`
        )
        if (toggle && el.contains(toggle)) toggleGlossaryDefinition(toggle)
      }
      el.addEventListener('click', handler)
      ;(el as HandlerEl).__akGlossaryHandler = handler
      upgradeGlossaryTerms(el, label)
    },
    updated(el: HTMLElement) {
      upgradeGlossaryTerms(el, label)
    },
    beforeUnmount(el: HTMLElement) {
      const handler = (el as HandlerEl).__akGlossaryHandler
      if (handler) {
        el.removeEventListener('click', handler)
        delete (el as HandlerEl).__akGlossaryHandler
      }
    },
  })
})

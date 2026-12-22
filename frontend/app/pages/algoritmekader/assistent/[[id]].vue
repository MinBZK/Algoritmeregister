<template>
  <div data-ida-widget data-view="page" class="assistant-page" />
</template>

<script setup lang="ts">
// IDA ziet het element met data-view="page" en zet hier de hele
// gespreksweergave neer (zijbalk, gesprekkenlijst) in plaats van het zwevende
// venster, net als op versnellers.nl/ida: de app is het hele scherm, zonder
// sitekop. Het gesprek-id leest IDA zelf uit de url (fullPagePath), zodat
// 'openen buiten chatvenster' hetzelfde gesprek toont.
definePageMeta({ layout: false })

// Zonder de assistent bestaat deze pagina niet; een lege pagina met een
// dode container zou suggereren dat er iets kapot is.
if (!useRuntimeConfig().public.assistantEnabled) {
  throw createError({ statusCode: 404, statusMessage: 'Pagina niet gevonden' })
}

// Zonder layout zet niets anders de taal op <html>; schermlezers hebben die
// nodig om Nederlands als Nederlands uit te spreken.
const { locale } = useI18n()

useHead({
  title: 'Assistent Algoritmeregister',
  // De site houdt onderaan ruimte vrij voor de voettekst; die is hier niet.
  htmlAttrs: { lang: locale, class: 'ida-fullpage' },
})
</script>

<style>
/* Niet scoped: IDA leest elk data-attribuut op dit element als instelling. */
/* IDA's schil verwacht het hele venster: de zijbalk staat position:fixed en
   het invoerveld rekent met de vensterhoogte. */
.assistant-page {
  display: flex;
  min-height: 100vh;
}
</style>

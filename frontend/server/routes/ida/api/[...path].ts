import { createError, defineEventHandler, proxyRequest } from 'h3'

// De ingesloten assistent leidt zijn API-basis af van window.origin, dus zijn
// verzoeken komen hier binnen in plaats van bij de backend. In een uitgerolde
// omgeving routeert de ingress /ida/api; lokaal doet deze handler dat.
//
// Bewust een Nitro-route en geen nitro.devProxy: die laat een POST met body
// vanuit de browser hangen, waardoor de widget stilvalt zonder foutmelding.
// proxyRequest geeft body en streaming (SSE) wel correct door.
export default defineEventHandler(async (event) => {
  if (!import.meta.dev) throw createError({ statusCode: 404 })
  const target = process.env.NUXT_IDA_API_TARGET || 'http://localhost:8000'
  return proxyRequest(event, `${target}${event.path}`)
})

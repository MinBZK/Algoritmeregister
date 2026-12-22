// Stub voor de assistent-API, zodat de widget zonder Bigo-credentials en
// zonder draaiende backend te testen is. Vormen komen uit
// backend/app/schemas/ida.py en backend/app/routers/public/ida.py; het
// SSE-frame uit to_ida_sse: ": \n\n" vooraf, dan "data: <tekst>\n\n" per
// delta, afgesloten met "data: [DONE]".
//
// Start: node tests/e2e/fixtures/ida-stub.mjs [poort]
// Gebruik: NUXT_IDA_API_TARGET=http://localhost:8099 npm run dev
//
// Twee stuurwoorden in de vraag, zodat een test een foutpad kan uitlokken
// zonder zijkanaal:
//   BREEK_STREAM  - verbinding verbreken middenin het antwoord
//   TRAAG         - langzaam streamen, om tijdens het streamen te kunnen meten
import { createServer } from 'node:http'

const POORT = Number(process.argv[2] || 8099)

const ANTWOORD = [
  'Een algoritme is een set regels en instructies die een computer ',
  'geautomatiseerd volgt bij het maken van berekeningen. ',
  'Het doel is een probleem op te lossen of een vraag te beantwoorden. ',
  'Dit kunnen simpele rekenregels zijn, maar ook zelflerende systemen. ',
  'Meer hierover staat in het Algoritmekader. ',
]

const json = (res, data, status = 200) => {
  const body = JSON.stringify(data)
  res.writeHead(status, {
    'content-type': 'application/json',
    'content-length': Buffer.byteLength(body),
  })
  res.end(body)
}

const nu = new Date().toISOString()

const server = createServer(async (req, res) => {
  const pad = (req.url || '').split('?')[0]
  if (process.env.IDA_STUB_VERBOSE) console.log(`${req.method} ${pad}`)

  if (pad === '/ida/api/config/') {
    return json(res, {
      keycloak_url: '',
      keycloak_realm: '',
      keycloak_client_id: '',
      max_input_length: 1000,
      max_conversations_per_user: 200,
      assistant_available: true,
      welcome_message:
        'Hallo! Ik ben de AI-assistent van het Algoritmeregister en het Algoritmekader.',
    })
  }

  if (pad === '/ida/api/user/me') {
    return json(res, {
      id: '00000000-0000-0000-0000-000000000000',
      name: 'Bezoeker',
      created_at: nu,
      updated_at: nu,
    })
  }

  // De widget vraagt deze op; een 404 laat een foutdialoog zien.
  if (pad === '/ida/api/conversations/') return json(res, [])

  if (pad === '/ida/api/messages/stream' && req.method === 'POST') {
    const brokken = []
    for await (const c of req) brokken.push(c)
    let vraag
    try {
      vraag =
        JSON.parse(Buffer.concat(brokken).toString() || '{}').content || ''
    } catch {
      vraag = ''
    }
    const breken = vraag.includes('BREEK_STREAM')
    const traag = vraag.includes('TRAAG') || breken

    res.writeHead(200, {
      'content-type': 'text/event-stream',
      'cache-control': 'no-cache',
      'x-accel-buffering': 'no',
      connection: 'keep-alive',
    })
    res.write(': \n\n') // zie _opened() in de backend

    for (let i = 0; i < ANTWOORD.length; i++) {
      if (breken && i === 2) {
        // Headers en een deel van het antwoord zijn verstuurd; de lezer in de
        // widget krijgt nu een leesfout in plaats van een nette afsluiting.
        res.socket?.destroy()
        return
      }
      res.write(`data: ${ANTWOORD[i]}\n\n`)
      if (traag) await new Promise((r) => setTimeout(r, 700))
    }
    res.write('data: [DONE]\n\n')
    return res.end()
  }

  json(res, { detail: 'Not found' }, 404)
})

server.listen(POORT, () => {
  console.log(`ida-stub luistert op http://localhost:${POORT}`)
})

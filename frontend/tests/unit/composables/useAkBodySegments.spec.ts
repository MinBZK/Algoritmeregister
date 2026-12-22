import { describe, it, expect } from 'vitest'

import { splitAkBodySegments } from '../../../app/composables/useAkBodySegments'

describe('splitAkBodySegments', () => {
  it('returns a single html segment when there are no placeholders', () => {
    const html = '<p>Gewone tekst</p>'
    expect(splitAkBodySegments(html)).toEqual([{ type: 'html', html }])
  })

  it('returns an empty array for an empty string', () => {
    expect(splitAkBodySegments('')).toEqual([])
  })

  it('splits html around a list-block placeholder, keeping prose on both sides', () => {
    const html =
      '<p>Voor</p>' +
      '<div class="ak-list-block" data-config=\'{"pageType":"VEREISTE","hiddenColumns":[]}\'></div>' +
      '<p>Na</p>'

    const segments = splitAkBodySegments(html)
    expect(segments).toEqual([
      { type: 'html', html: '<p>Voor</p>' },
      {
        type: 'list-block',
        config: { pageType: 'VEREISTE', hiddenColumns: [] },
      },
      { type: 'html', html: '<p>Na</p>' },
    ])
  })

  it('parses a taxonomy-scoped list-block config, including hiddenColumns', () => {
    const html =
      '<div class="ak-list-block" data-config=\'{"pageType":"MAATREGEL",' +
      '"hiddenColumns":["rol","levenscyclus","onderwerp"],' +
      '"scope":{"kind":"taxonomy","taxonomyType":"LEVENSCYCLUS","value":"implementatie"}}\'></div>'

    const [segment] = splitAkBodySegments(html)
    expect(segment).toEqual({
      type: 'list-block',
      config: {
        pageType: 'MAATREGEL',
        hiddenColumns: ['rol', 'levenscyclus', 'onderwerp'],
        scope: {
          kind: 'taxonomy',
          taxonomyType: 'LEVENSCYCLUS',
          value: 'implementatie',
        },
      },
    })
  })

  it('parses a relation-scoped list-block config', () => {
    const html =
      '<div class="ak-list-block" data-config=\'{"pageType":"MAATREGEL","hiddenColumns":[],' +
      '"scope":{"kind":"relation","targetPath":"/voldoen-aan-wetten-en-regels/vereisten/aia-00"}}\'></div>'

    const [segment] = splitAkBodySegments(html)
    expect(segment).toEqual({
      type: 'list-block',
      config: {
        pageType: 'MAATREGEL',
        hiddenColumns: [],
        scope: {
          kind: 'relation',
          targetPath: '/voldoen-aan-wetten-en-regels/vereisten/aia-00',
        },
      },
    })
  })

  it('parses a related-block placeholder', () => {
    const html =
      '<div class="ak-related-block" data-config=\'{"relationType":"VEREISTE"}\'></div>'

    expect(splitAkBodySegments(html)).toEqual([
      { type: 'related-block', config: { relationType: 'VEREISTE' } },
    ])
  })

  it('defaults an unrecognized tags-block variant to "default"', () => {
    const html = '<div class="ak-tags-block" data-variant="ai-act"></div>'
    expect(splitAkBodySegments(html)).toEqual([
      { type: 'tags-block', variant: 'ai-act' },
    ])

    const bare = '<div class="ak-tags-block" data-variant="default"></div>'
    expect(splitAkBodySegments(bare)).toEqual([
      { type: 'tags-block', variant: 'default' },
    ])
  })

  it('drops a placeholder whose data-config is not valid JSON rather than throwing', () => {
    const html = '<div class="ak-list-block" data-config=\'not json\'></div>'
    expect(splitAkBodySegments(html)).toEqual([])
  })

  it('handles multiple placeholders in one body', () => {
    const html =
      '<h2>Vereisten</h2>' +
      '<div class="ak-list-block" data-config=\'{"pageType":"VEREISTE","hiddenColumns":[]}\'></div>' +
      '<h2>Maatregelen</h2>' +
      '<div class="ak-list-block" data-config=\'{"pageType":"MAATREGEL","hiddenColumns":[]}\'></div>'

    const segments = splitAkBodySegments(html)
    expect(segments.map((s) => s.type)).toEqual([
      'html',
      'list-block',
      'html',
      'list-block',
    ])
  })

  it('keeps a placeholder inside its expander instead of cutting the <details> open', () => {
    const html =
      '<h2 id="bijbehorende-vereisten">Bijbehorende vereiste(n)</h2>\n' +
      '<details class="expander">\n' +
      '<summary>Bekijk alle vereisten</summary>\n' +
      '<p><div class="ak-related-block" data-config=\'{"relationType":"VEREISTE"}\'></div></p>\n' +
      '</details>\n' +
      '<h2 id="bronnen">Bronnen</h2>'

    expect(splitAkBodySegments(html)).toEqual([
      {
        type: 'html',
        html: '<h2 id="bijbehorende-vereisten">Bijbehorende vereiste(n)</h2>\n',
      },
      {
        type: 'expander',
        className: 'expander',
        open: false,
        summary: 'Bekijk alle vereisten',
        children: [
          { type: 'related-block', config: { relationType: 'VEREISTE' } },
        ],
      },
      { type: 'html', html: '\n<h2 id="bronnen">Bronnen</h2>' },
    ])
  })

  it('keeps prose next to the placeholder inside the expander and honours open', () => {
    const html =
      '<details class="expander" open="open"><summary>Lijst</summary>' +
      '<p>Uitleg</p>' +
      '<div class="ak-list-block" data-config=\'{"pageType":"VEREISTE","hiddenColumns":[]}\'></div>' +
      '</details>'

    expect(splitAkBodySegments(html)).toEqual([
      {
        type: 'expander',
        className: 'expander',
        open: true,
        summary: 'Lijst',
        children: [
          { type: 'html', html: '<p>Uitleg</p>' },
          {
            type: 'list-block',
            config: { pageType: 'VEREISTE', hiddenColumns: [] },
          },
        ],
      },
    ])
  })

  it('leaves an expander without a placeholder in the html', () => {
    const html =
      '<details class="expander"><summary>Meer</summary><p>Tekst</p></details>'
    expect(splitAkBodySegments(html)).toEqual([{ type: 'html', html }])
  })

  it('consumes the <p> markdown wraps around a placeholder', () => {
    const html =
      '<p>Voor</p><p><div class="ak-glossary-block"></div></p><p>Na</p>'
    expect(splitAkBodySegments(html)).toEqual([
      { type: 'html', html: '<p>Voor</p>' },
      { type: 'glossary-block' },
      { type: 'html', html: '<p>Na</p>' },
    ])
  })

  it('recognises the glossary block, which takes no config', () => {
    expect(
      splitAkBodySegments('<p>Intro</p><div class="ak-glossary-block"></div>')
    ).toEqual([
      { type: 'html', html: '<p>Intro</p>' },
      { type: 'glossary-block' },
    ])
  })
})

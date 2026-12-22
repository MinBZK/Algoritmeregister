import { afterEach, describe, expect, it } from 'vitest'
import { defineComponent, h, nextTick } from 'vue'
import { mount } from '@vue/test-utils'

import { useIdaWidgetReady } from '../../../app/utils/ida-widget'

// The chatbot skiplink may only show once the bundle has created its target,
// #chat-widget-trigger. This replaced a `body:not(:has(#chat-widget-trigger))`
// CSS rule that made every DOM change restyle the whole page.
const Host = defineComponent({
  setup() {
    const ready = useIdaWidgetReady()
    return () => h('span', ready.value ? 'ready' : 'waiting')
  },
})

const addTrigger = () => {
  const el = document.createElement('button')
  el.id = 'chat-widget-trigger'
  document.body.appendChild(el)
}

afterEach(() => {
  document.getElementById('chat-widget-trigger')?.remove()
})

describe('useIdaWidgetReady', () => {
  it('is ready at once when the widget trigger already exists', async () => {
    addTrigger()
    const wrapper = mount(Host, { attachTo: document.body })
    await nextTick()
    expect(wrapper.text()).toBe('ready')
    wrapper.unmount()
  })

  it('waits until the widget adds its trigger', async () => {
    const wrapper = mount(Host, { attachTo: document.body })
    await nextTick()
    expect(wrapper.text()).toBe('waiting')

    addTrigger()
    await new Promise((resolve) => setTimeout(resolve, 0)) // let the observer run
    await nextTick()
    expect(wrapper.text()).toBe('ready')
    wrapper.unmount()
  })

  it('stays hidden when the widget never loads', async () => {
    const wrapper = mount(Host, { attachTo: document.body })
    document.body.appendChild(document.createElement('div'))
    await new Promise((resolve) => setTimeout(resolve, 0))
    await nextTick()
    expect(wrapper.text()).toBe('waiting')
    wrapper.unmount()
  })
})

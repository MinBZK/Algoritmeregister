const changeHash = (hash: string | undefined) => {
  const router = useRouter()
  if (typeof hash === 'string') {
    router.replace({
      hash: '#' + hash,
    })
  } else {
    router.replace({
      hash: '',
    })
  }
}

interface PageTitleInfo {
  title: string
  labelType: 'locale-index' | 'text-loader-index' | 'plain-text'
}
const pageTitleInfo = ref<PageTitleInfo>({
  title: '',
  labelType: 'plain-text',
})
const providePageTitle = (
  input: PageTitleInfo = { title: '', labelType: 'plain-text' }
) => {
  pageTitleInfo.value = input
}

const objectMap = (
  obj: object,
  fn: Function // eslint-disable-line
) =>
  Object.fromEntries(Object.entries(obj).map(([k, v], i) => [k, fn(v, k, i)]))

export { objectMap, changeHash, providePageTitle, pageTitleInfo }

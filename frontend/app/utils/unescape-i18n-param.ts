// vue-i18n's `escapeParameter: true` HTML-escapes interpolated t() parameters,
// which corrupts them in plain-text sinks like aria-label ("Veiligheidsregio's"
// becomes "Veiligheidsregio&apos;s"). Undo it for those call sites.
// `&amp;` goes last so a literal "&amp;" is not double-unescaped.
export function unescapeI18nParam(text: string): string {
  return text
    .replace(/&#x3D;/g, '=')
    .replace(/&#x2F;/g, '/')
    .replace(/&apos;/g, "'")
    .replace(/&quot;/g, '"')
    .replace(/&gt;/g, '>')
    .replace(/&lt;/g, '<')
    .replace(/&amp;/g, '&')
}

import LanguageSelector from './i18n/LanguageSelector'

export default function SiteHeader({ className, children }) {
  return (
    <header className={`shared-header ${className}`}>
      {children}
      <LanguageSelector />
    </header>
  )
}

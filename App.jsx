import { useState } from 'react'
import { Link } from 'react-router-dom'
import SiteHeader from './SiteHeader'
import { useLanguage } from './i18n/language'
import './App.css'

function Icon({ type = 'leaf', ...props }) {
  const paths = {
    leaf: <><path d="M20 4C10 2 3 6 4 13c1 7 12 9 16-9Z"/><path d="m5 20 10-11M9 15v-5m0 5h5"/></>,
    scan: <><path d="M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M8 12h8M12 8v8"/></>,
    chart: <><path d="M4 4v16h17M8 15l4-5 4 2 5-7"/></>,
    chat: <><path d="M21 11a9 9 0 0 1-9 9H4l-2 2V11a9 9 0 0 1 19 0Z"/><path d="M7 10h10M7 14h6"/></>,
    upload: <><path d="M12 16V3m-5 5 5-5 5 5M4 16v5h16v-5"/></>,
    arrow: <><path d="M4 12h16m-6-6 6 6-6 6"/></>,
  }
  return <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" {...props}>{paths[type]}</svg>
}

function CottonIllustration({ label }) {
  return <svg className="cotton-art" viewBox="0 0 520 480" role="img" aria-label={label}>
    <defs><radialGradient id="boll"><stop stopColor="#fff"/><stop offset="1" stopColor="#e4e8d9"/></radialGradient></defs>
    <circle cx="270" cy="235" r="193" fill="#e5edda"/>
    <circle cx="270" cy="235" r="158" fill="none" stroke="#c8d6bb" strokeDasharray="3 8"/>
    <g fill="none" stroke="#597447" strokeWidth="7" strokeLinecap="round"><path d="M258 438q35-133-1-281M272 330q-67-25-105-108M272 280q63-23 93-89M270 365q74-6 116-63"/></g>
    <g fill="#507a45"><path d="M262 309q-102 3-121-73 87-11 121 73Z"/><path d="M277 345q23-79 99-78-12 79-99 78Z"/><path d="M270 245q-8-71 57-100 15 74-57 100Z"/></g>
    <g stroke="#91ac79" fill="none" strokeWidth="2"><path d="m156 248 88 52m49 31 67-48m-80-56 34-61"/></g>
    <g fill="#8d9761"><path d="m151 241-37-43 67 6 10 40Z"/><path d="m239 182-28-48 83 2-21 54Z"/><path d="m350 207-16-46 68 13-21 40Z"/></g>
    <g fill="url(#boll)" stroke="#d3d9c7" strokeWidth="1.5"><circle cx="137" cy="191" r="30"/><circle cx="175" cy="186" r="30"/><circle cx="153" cy="165" r="32"/><circle cx="153" cy="204" r="29"/><circle cx="234" cy="128" r="32"/><circle cx="276" cy="125" r="33"/><circle cx="252" cy="102" r="34"/><circle cx="255" cy="148" r="32"/><circle cx="349" cy="161" r="28"/><circle cx="385" cy="164" r="29"/><circle cx="369" cy="141" r="31"/><circle cx="367" cy="185" r="28"/></g>
    <g fill="#b1c391"><circle cx="100" cy="296" r="5"/><circle cx="422" cy="246" r="4"/><circle cx="370" cy="85" r="5"/></g>
  </svg>
}

const features = [
  { type: 'scan', id: 'disease-feature', to: '/detect' },
  { type: 'chart', id: 'risk-analysis', to: '/crop-risk' },
  { type: 'chat', id: 'farmer-advisory', to: '/advisory' },
]

function App() {
  const [menuOpen, setMenuOpen] = useState(false)

  const { copy } = useLanguage()
  const t = copy.landing

  return <>
    <a className="skip-link" href="#main">{copy.skip}</a>
    <SiteHeader className="site-header">
      <a className="brand" href="#home" aria-label={`CottonGuard AI · ${copy.home}`}><span className="brand-icon"><Icon /></span><span>CottonGuard<span className="brand-ai"> AI</span><small>{t.motto}</small></span></a>
      <button className="menu-button" aria-expanded={menuOpen} aria-controls="navigation" onClick={() => setMenuOpen(!menuOpen)}>{menuOpen ? copy.close : copy.menu} <span aria-hidden="true">☰</span></button>
      <nav id="navigation" className={menuOpen ? 'navigation open' : 'navigation'} aria-label={copy.navigation}>
        {[[copy.home, '#home'], [copy.detection, '/detect'], [copy.advisory, '/advisory'], [copy.about, '#about']].map(([label, href]) => href.startsWith('/') ? <Link key={href} to={href} onClick={() => setMenuOpen(false)}>{label}</Link> : <a key={href} href={href} onClick={() => setMenuOpen(false)}>{label}</a>)}
        <Link className="login-button" to="/login">{copy.login} <span aria-hidden="true">↗</span></Link>
      </nav>
    </SiteHeader>
    <main id="main">
      <section className="hero section-wrap" id="home">
        <div className="hero-copy"><p className="eyebrow"><span />{t.eyebrow}</p><p className="welcome">{t.welcome}</p><h1>{t.headline}<br /><em>{t.headlineEnd}</em></h1><p className="hero-description">{t.intro}</p><div className="hero-actions"><Link className="button primary" to="/detect"><Icon type="upload" />{copy.upload}</Link><a className="text-link" href="#features">{t.explore}<Icon type="arrow" /></a></div><p className="preview-note"><span className="small-dot" />{t.experimental}</p></div>
        <div className="hero-visual"><div className="visual-topline"><span>{t.visualTop}</span><span>{t.cotton}</span></div><CottonIllustration label={t.visual} /><div className="plant-caption"><span className="caption-icon"><Icon /></span><div><strong>{t.caption}</strong><p>{t.captionBody}</p></div></div></div>
      </section>
      <div className="values-strip"><span><Icon />{t.values[0]}</span><span><Icon type="scan" />{t.values[1]}</span><span><Icon type="chat" />{t.values[2]}</span></div>
      <section className="section-wrap features-section" id="features">
        <div className="section-heading"><div><p className="eyebrow">{t.featuresEyebrow}</p><h2>{t.featuresTitle}</h2></div><p>{t.featuresIntro}</p></div>
        <div className="feature-grid">
          {features.map(({ id, type, to }, index) => {
            const [title, description, footer] = t.features[index]
            const titleId = `${id}-title`
            const content = <>
              <div className="card-top">
                <span className="feature-icon"><Icon type={type} /></span>
                {!to && <span className="coming-soon">{t.comingSoon}</span>}
              </div>
              <span className="feature-number" aria-hidden="true">0{index + 1}</span>
              <h3 id={titleId}>{title}</h3>
              <p>{description}</p>
              <div className="card-footer">{footer}{to && <Icon type="arrow" />}</div>
            </>
            return to ? (
              <Link className="feature-card" id={id} key={id} to={to} aria-labelledby={titleId}>{content}</Link>
            ) : (
              <article className="feature-card" id={id} key={id}>{content}</article>
            )
          })}
        </div>
      </section>
      <section className="section-wrap upload-section" id="disease-detection">
        <div><p className="eyebrow">{copy.singleLeaf}</p><h2>{t.uploadTitle}</h2><p>{t.uploadBody}</p></div>
        <div className="upload-box">
          <span className="upload-icon"><Icon type="upload" width="30" height="30" /></span>
          <Link className="button primary" to="/detect">{copy.upload}</Link>
          <p>{copy.fileHelp}</p>
        </div>
      </section>
      <section className="section-wrap about-section" id="about"><span className="about-leaf"><Icon width="38" height="38" /></span><div><p className="eyebrow">{t.aboutEyebrow}</p><h2>{t.aboutTitle}</h2><p>{t.aboutBody}</p></div></section>
    </main>
    <footer className="site-footer"><a className="footer-brand" href="#home"><Icon /> CottonGuard AI</a><p>{t.footer}</p><span>{t.project} · {new Date().getFullYear()}</span></footer>
  </>
}
export default App

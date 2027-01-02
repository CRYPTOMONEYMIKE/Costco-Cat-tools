export function Header() {
  return (
    <header className="site-header">
      <a className="skip-link" href="#main">
        Skip to case studies
      </a>
      <div className="header-inner">
        <div className="brand-lockup">
          <span className="brand-mark" aria-hidden="true">
            CC
          </span>
          <div>
            <p className="brand-kicker">Costco Cat Safety Tools</p>
            <p className="brand-name">Red-Flag Wall</p>
          </div>
        </div>
        <p className="header-nfa">NFA · Research aid only</p>
      </div>
    </header>
  );
}

import React from 'react';
import { Link } from 'react-router-dom';
import { BrandLogo, AntheraMark, ANTHERA_URL } from '../components/Brand';
import { BrandHeader } from '../components/BrandShell';

// Icone lineari (stile coerente con il resto dell'app)
const I = {
  inbox: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M22 12h-6l-2 3h-4l-2-3H2"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/></svg>,
  check: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>,
  calendar: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/></svg>,
  wallet: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="2" y="6" width="20" height="14" rx="2"/><path d="M16 13h2"/><path d="M2 10h20"/></svg>,
  flag: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"/><line x1="4" y1="22" x2="4" y2="15"/></svg>,
  chart: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>,
  megaphone: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>,
  users: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/></svg>,
  shield: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>,
  spark: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M12 3l1.9 5.6L19.5 10l-5.6 1.9L12 17.5l-1.9-5.6L4.5 10l5.6-1.4z"/><path d="M19 17l.8 2.2L22 20l-2.2.8L19 23l-.8-2.2L16 20l2.2-.8z"/></svg>,
  tag: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M20.59 13.41l-7.17 7.17a2 2 0 0 1-2.83 0L2 12V2h10l8.59 8.59a2 2 0 0 1 0 2.82z"/><line x1="7" y1="7" x2="7.01" y2="7"/></svg>,
  doc: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>,
  building: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><rect x="4" y="2" width="16" height="20" rx="2"/><path d="M9 22v-4h6v4"/><path d="M8 6h.01M16 6h.01M12 6h.01M12 10h.01M12 14h.01M16 10h.01M16 14h.01M8 10h.01M8 14h.01"/></svg>,
  user: <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/></svg>,
};

const NAV = [
  ['#come-funziona', 'Come funziona'],
  ['#funzionalita', 'Funzionalità'],
  ['#assistente-ai', 'Assistente AI'],
  ['#per-chi', 'Per chi è'],
];

const FEATURES = [
  { icon: I.inbox, title: 'Richieste in un unico posto', desc: 'Ferie, permessi, malattia e congedi con tipo, date e durata (giornata, mezza giornata o ore). Ogni richiesta ha uno stato chiaro.' },
  { icon: I.check, title: 'Approvazione con un clic', desc: "L'amministratore vede le richieste in attesa e approva o rifiuta dalla dashboard, senza catene di email." },
  { icon: I.calendar, title: 'Calendario del team', desc: 'Assenze approvate e in attesa sul calendario mensile, insieme a festività e chiusure aziendali.' },
  { icon: I.wallet, title: 'Saldi aggiornati da soli', desc: "Ogni approvazione scala i giorni dal saldo del dipendente, per tipo di assenza e per anno." },
  { icon: I.flag, title: 'Festività e chiusure', desc: "Festività nazionali italiane già incluse (Pasqua e Pasquetta comprese), chiusure aziendali con possibilità di deroga." },
  { icon: I.chart, title: 'Statistiche ed export CSV', desc: 'Andamento per mese e per tipo di assenza, utilizzo delle ferie, esportazione delle richieste in CSV.' },
  { icon: I.megaphone, title: 'Bacheca annunci', desc: 'Comunicazioni interne al team nello stesso strumento in cui si gestiscono le assenze.' },
  { icon: I.users, title: 'Team e ruoli', desc: 'Inviti i colleghi con una password temporanea da cambiare al primo accesso; ruoli amministratore e dipendente.' },
  { icon: I.shield, title: 'Dati separati per azienda', desc: 'Ogni organizzazione vede solo i propri dati. Password cifrate (bcrypt), sessione in cookie HttpOnly, limite ai tentativi di accesso.' },
];

const AI = [
  { icon: I.spark, title: 'AI Insights', desc: 'Sulla dashboard amministratore: giorni con troppe assenze insieme, presenze della settimana, dipendenti con poche ferie residue.', needsKey: false },
  { icon: I.tag, title: 'Suggerimento tipo di assenza', desc: 'Nel modulo di richiesta propone il tipo di assenza più adatto in base alle note scritte.', needsKey: true },
  { icon: I.doc, title: 'Report mensile', desc: 'Nelle statistiche: un riepilogo in linguaggio naturale delle assenze del mese.', needsKey: true },
];

const AUDIENCE = [
  { icon: I.building, kicker: 'PMI', title: 'Piccole e medie imprese', desc: 'Per chi oggi tiene ferie e permessi su fogli Excel, email o messaggi e vuole un unico registro affidabile.' },
  { icon: I.users, kicker: 'Responsabili e HR', title: 'Chi approva', desc: 'Una coda di richieste da smaltire, il calendario per vedere chi manca e i saldi sempre allineati.' },
  { icon: I.user, kicker: 'Dipendenti', title: 'Chi chiede', desc: 'Richiesta in pochi passaggi, stato sempre visibile, saldo residuo consultabile in autonomia.' },
];

const FAQ = [
  { q: 'PowerLeave è già utilizzabile?', a: "Sì. L'applicazione è attiva: registri la tua azienda, diventi amministratore e puoi invitare il team subito." },
  { q: 'Quanto costa?', a: 'PowerLeave è in fase beta aperta: registrandoti accedi gratuitamente a tutte le funzionalità.' },
  { q: "Come funzionano le funzioni di intelligenza artificiale?", a: "Sono in beta. Suggerimento del tipo di assenza e report mensile si attivano solo se è configurata una chiave per un modello linguistico (LLM); senza chiave restano spente e il resto di PowerLeave funziona normalmente. AI Insights usa solo i dati di calendario e saldi." },
  { q: 'Posso esportare i dati?', a: 'Sì: le richieste e le statistiche si esportano in CSV.' },
  { q: 'Funziona da smartphone?', a: "Sì, l'interfaccia è responsive e si usa dal browser di computer, tablet e smartphone." },
];

const CAL = [
  ['', ''], ['', ''], ['1', ''], ['2', ''], ['3', ''], ['4', ''], ['5', ''],
  ['6', ''], ['7', ''], ['8', 'hol'], ['9', ''], ['10', ''], ['11', ''], ['12', ''],
  ['13', ''], ['14', 'on'], ['15', 'on'], ['16', ''], ['17', ''], ['18', ''], ['19', ''],
];

function ProductPreview() {
  return (
    <div className="pl-preview" role="img" aria-label="Anteprima del flusso: richiesta di Mario in attesa, approvazione, giorni approvati nel calendario">
      <div className="pl-preview-bar" aria-hidden="true">
        <span /><span /><span />
        <div className="pl-preview-label">ANTEPRIMA · DATI DI ESEMPIO</div>
      </div>
      <div className="pl-flow" aria-hidden="true">
        <div className="pl-flow-card">
          <div className="pl-flow-step">01 · Richiesta</div>
          <div className="pl-flow-row"><span>Dipendente</span><strong>Mario Bianchi</strong></div>
          <div className="pl-flow-row"><span>Tipo</span><strong>Ferie</strong></div>
          <div className="pl-flow-row"><span>Periodo</span><strong>14 → 15 dic</strong></div>
          <div className="pl-flow-row"><span>Stato</span><span className="pl-pill pl-pill-wait">In attesa</span></div>
        </div>
        <div className="pl-flow-card">
          <div className="pl-flow-step">02 · Approvazione</div>
          <div className="pl-flow-row"><span>Mario Bianchi · Ferie</span><strong>2 giorni</strong></div>
          <div className="pl-flow-actions">
            <span style={{ background: 'rgba(34,197,94,.16)', color: '#86EFAC' }}>Approva</span>
            <span style={{ background: 'rgba(239,68,68,.12)', color: '#FCA5A5' }}>Rifiuta</span>
          </div>
          <div className="pl-flow-row" style={{ marginTop: 10 }}><span>Stato</span><span className="pl-pill pl-pill-ok">Approvata</span></div>
        </div>
        <div className="pl-flow-card">
          <div className="pl-flow-step">03 · Calendario e saldi</div>
          <div className="pl-cal">
            {CAL.map(([d, c], i) => <span key={i} className={c}>{d}</span>)}
          </div>
          <div className="pl-flow-row" style={{ marginTop: 8 }}><span>Saldo ferie</span><strong>aggiornato</strong></div>
        </div>
      </div>
    </div>
  );
}

export default function LandingPage() {
  return (
    <div className="pl-brand">
      <a href="#contenuto" className="pl-skip">Vai al contenuto</a>
      <BrandHeader nav={NAV} />

      <main id="contenuto">
        {/* HERO */}
        <section className="pl-hero">
          <div className="pl-glow" aria-hidden="true" />
          <div className="pl-grid-bg" aria-hidden="true" />
          <div className="pl-container">
            <div className="pl-hero-inner">
              <div className="pl-eyebrow"><span className="pl-dot" aria-hidden="true" />PowerLeave · Online e utilizzabile</div>
              <h1 className="pl-h1">
                Ferie e permessi senza fogli Excel <span className="pl-gradient-text">e senza inseguire approvazioni.</span>
              </h1>
              <p className="pl-lead">
                Il dipendente fa la richiesta, il responsabile approva con un clic, calendario e saldi
                si aggiornano da soli. Pensato per PMI e team italiani.
              </p>
              <div className="pl-hero-cta">
                <Link to="/register" className="pl-btn pl-btn-primary" data-testid="hero-register">Registra la tua azienda</Link>
                <Link to="/login" className="pl-btn pl-btn-outline" data-testid="hero-login">Accedi</Link>
              </div>
              <p className="pl-hero-note">Beta aperta e gratuita · nessuna installazione, funziona dal browser</p>
            </div>
            <ProductPreview />
          </div>
        </section>

        {/* PROBLEMA / SOLUZIONE */}
        <section className="pl-section" aria-labelledby="problema">
          <div className="pl-container">
            <div className="pl-section-head">
              <div className="pl-kicker">Il problema</div>
              <h2 id="problema" className="pl-h2">Le assenze non dovrebbero richiedere tre strumenti diversi</h2>
              <p className="pl-sub">Foglio condiviso, email per chiedere, messaggi per sollecitare: le informazioni si perdono e i saldi non tornano.</p>
            </div>
            <div className="pl-compare">
              <div className="pl-card pl-before">
                <div className="pl-tag">Senza PowerLeave</div>
                <ul>
                  <li>Richieste sparse tra email, chat e corridoio.</li>
                  <li>Approvazioni da sollecitare una per una.</li>
                  <li>Un foglio Excel da aggiornare a mano, spesso in ritardo.</li>
                  <li>Saldi ricalcolati a fine anno, con sorprese.</li>
                </ul>
              </div>
              <div className="pl-card pl-after">
                <div className="pl-tag" style={{ color: '#93C5FD' }}>Con PowerLeave</div>
                <ul>
                  <li>Una richiesta, con tipo, date e note, sempre tracciata.</li>
                  <li>Una coda di approvazione unica per il responsabile.</li>
                  <li>Calendario del team aggiornato all'approvazione.</li>
                  <li>Saldi scalati automaticamente, consultabili da tutti.</li>
                </ul>
              </div>
            </div>
          </div>
        </section>

        {/* COME FUNZIONA */}
        <section id="come-funziona" className="pl-section pl-section-alt" aria-labelledby="come-funziona-t">
          <div className="pl-container">
            <div className="pl-section-head">
              <div className="pl-kicker">Come funziona</div>
              <h2 id="come-funziona-t" className="pl-h2">Richiesta → approvazione → calendario e saldi</h2>
              <p className="pl-sub">Tre passaggi, sempre gli stessi, per ogni tipo di assenza.</p>
            </div>
            <ol className="pl-steps" style={{ listStyle: 'none' }}>
              <li className="pl-card">
                <div className="pl-step-num">01</div>
                <h3>Richiesta</h3>
                <p>Il dipendente sceglie tipo di assenza, date e durata e aggiunge una nota se serve.</p>
              </li>
              <li className="pl-card">
                <div className="pl-step-num">02</div>
                <h3>Approvazione</h3>
                <p>Il responsabile trova la richiesta in dashboard e la approva o la rifiuta con un clic.</p>
              </li>
              <li className="pl-card">
                <div className="pl-step-num">03</div>
                <h3>Calendario e saldi</h3>
                <p>L'assenza approvata compare nel calendario del team e i giorni vengono scalati dal saldo.</p>
              </li>
            </ol>
          </div>
        </section>

        {/* FUNZIONALITA' */}
        <section id="funzionalita" className="pl-section" aria-labelledby="funzionalita-t">
          <div className="pl-container">
            <div className="pl-section-head">
              <div className="pl-kicker">Funzionalità</div>
              <h2 id="funzionalita-t" className="pl-h2">Quello che serve per gestire le assenze, niente di più</h2>
            </div>
            <div className="pl-grid pl-grid-3">
              {FEATURES.map((f) => (
                <article key={f.title} className="pl-card">
                  <div className="pl-icon" aria-hidden="true">{f.icon}</div>
                  <h3>{f.title}</h3>
                  <p>{f.desc}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* ASSISTENTE AI */}
        <section id="assistente-ai" className="pl-section pl-section-alt" aria-labelledby="ai-t">
          <div className="pl-container">
            <div className="pl-section-head">
              <div className="pl-kicker" style={{ color: '#C4B5FD' }}>Assistente AI · Beta</div>
              <h2 id="ai-t" className="pl-h2">Un assistente silenzioso, solo dove aiuta</h2>
              <p className="pl-sub">Nessuna chat da imparare: tre funzioni integrate nelle schermate che usi già.</p>
            </div>
            <div className="pl-grid pl-grid-3">
              {AI.map((f) => (
                <article key={f.title} className="pl-card pl-ai-card">
                  <div className="pl-icon" aria-hidden="true">{f.icon}</div>
                  <h3>{f.title}<span className="pl-beta">BETA</span></h3>
                  <p>{f.desc}</p>
                  <p className="pl-tag" style={{ marginTop: 14 }}>
                    {f.needsKey ? 'Richiede chiave LLM' : 'Calcolato dai dati, senza chiave LLM'}
                  </p>
                </article>
              ))}
            </div>
            <p className="pl-note">
              Le funzioni AI sono in beta. Suggerimento del tipo di assenza e report mensile
              richiedono una chiave per un modello linguistico (LLM) configurata
              dall'amministratore del servizio: senza chiave restano spente e il resto di
              PowerLeave funziona normalmente. AI Insights è calcolato dai dati di calendario e
              saldi e funziona anche senza chiave.
            </p>
          </div>
        </section>

        {/* PER CHI E' */}
        <section id="per-chi" className="pl-section" aria-labelledby="per-chi-t">
          <div className="pl-container">
            <div className="pl-section-head">
              <div className="pl-kicker">Per chi è</div>
              <h2 id="per-chi-t" className="pl-h2">Per PMI e team che vogliono ordine, senza burocrazia</h2>
            </div>
            <div className="pl-grid pl-grid-3">
              {AUDIENCE.map((a) => (
                <article key={a.title} className="pl-card">
                  <div className="pl-icon" aria-hidden="true">{a.icon}</div>
                  <div className="pl-tag" style={{ marginTop: 16 }}>{a.kicker}</div>
                  <h3 style={{ marginTop: 6 }}>{a.title}</h3>
                  <p>{a.desc}</p>
                </article>
              ))}
            </div>
          </div>
        </section>

        {/* FAQ */}
        <section className="pl-section pl-section-alt" aria-labelledby="faq-t">
          <div className="pl-container">
            <div className="pl-section-head">
              <div className="pl-kicker">Domande frequenti</div>
              <h2 id="faq-t" className="pl-h2">Prima di iniziare</h2>
            </div>
            <div className="pl-faq">
              {FAQ.map((f) => (
                <details key={f.q}>
                  <summary>{f.q}</summary>
                  <p>{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        {/* CTA FINALE */}
        <section className="pl-section" aria-labelledby="cta-t">
          <div className="pl-container">
            <div className="pl-cta">
              <BrandLogo variant="mark" height={64} decorative style={{ margin: '0 auto 18px' }} />
              <h2 id="cta-t" className="pl-h2" style={{ marginTop: 0 }}>Porta ferie e permessi del tuo team in un solo posto</h2>
              <p className="pl-sub" style={{ maxWidth: 560, margin: '0 auto' }}>
                Registra l'azienda, invita i colleghi e gestisci la prima richiesta oggi stesso.
              </p>
              <div className="pl-hero-cta">
                <Link to="/register" className="pl-btn pl-btn-primary">Registra la tua azienda</Link>
                <Link to="/login" className="pl-btn pl-btn-outline">Accedi</Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      {/* FOOTER */}
      <footer className="pl-footer">
        <div className="pl-container">
          <div className="pl-footer-top">
            <div style={{ maxWidth: 340 }}>
              <BrandLogo variant="horizontal" tone="on-dark" height={36} />
              <p style={{ marginTop: 16, fontSize: 14, lineHeight: 1.6, color: 'var(--pl-text-2)' }}>
                Gestione di ferie, permessi e assenze per PMI e team italiani.
              </p>
              <p style={{ marginTop: 10, fontSize: 13, color: 'var(--pl-muted)' }}>
                Prossimamente anche su powerleave.antherasystems.com.
              </p>
            </div>
            <div className="pl-footer-cols">
              <div>
                <h4>Prodotto</h4>
                <div className="pl-footer-links">
                  <a href="#come-funziona">Come funziona</a>
                  <a href="#funzionalita">Funzionalità</a>
                  <a href="#assistente-ai">Assistente AI</a>
                  <Link to="/login">Accedi</Link>
                  <Link to="/register">Registrati</Link>
                </div>
              </div>
              <div>
                <h4>Anthera Systems</h4>
                <div className="pl-footer-links">
                  <a href={ANTHERA_URL} target="_blank" rel="noopener noreferrer">www.antherasystems.com</a>
                  <a href={`${ANTHERA_URL}/powerleave`} target="_blank" rel="noopener noreferrer">PowerLeave sul sito Anthera</a>
                  <a href={`${ANTHERA_URL}/privacy`} target="_blank" rel="noopener noreferrer">Privacy</a>
                  <a href={`${ANTHERA_URL}/terms`} target="_blank" rel="noopener noreferrer">Termini di servizio</a>
                  <a href={`${ANTHERA_URL}/contact`} target="_blank" rel="noopener noreferrer">Contatti</a>
                </div>
              </div>
            </div>
          </div>
          <div className="pl-footer-bottom">
            <span>© {new Date().getFullYear()} Anthera Systems. PowerLeave è un prodotto Anthera Systems.</span>
            <a href={ANTHERA_URL} target="_blank" rel="noopener noreferrer" className="pl-anthera-link">
              <AntheraMark height={22} />
              <span><strong>ANTHERA</strong> Systems</span>
            </a>
          </div>
        </div>
      </footer>
    </div>
  );
}

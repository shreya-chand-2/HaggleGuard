import en from '../i18n/en.json';

export function HowItWorksPage() {
  const steps = en.howItWorks.steps;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      <div>
        <h1 style={{ margin: 0 }}>{en.howItWorks.title}</h1>
        <p className="muted" style={{ maxWidth: '68ch', margin: '0.4rem 0 0' }}>
          {en.howItWorks.subtitle}
        </p>
      </div>

      <section className="card" aria-label="Architecture diagram">
        <svg
          className="svg-flow"
          viewBox="0 0 980 130"
          role="img"
          aria-label="5-step flow: Buyer, Seller AI, Strategy Decides Price, Safety Layer Checks, Message"
        >
          {steps.map((step, i) => {
            const x = 10 + i * 196;
            return (
              <g key={step.title}>
                <rect
                  x={x}
                  y={20}
                  width={168}
                  height={88}
                  rx={10}
                  fill="var(--surface-alt)"
                  stroke="var(--primary)"
                  strokeWidth={2}
                />
                <text
                  x={x + 84}
                  y={55}
                  textAnchor="middle"
                  fill="var(--text)"
                  fontWeight={700}
                  fontSize={13}
                >
                  {i + 1}. {step.title.split(' ').slice(0, 2).join(' ')}
                </text>
                <text
                  x={x + 84}
                  y={76}
                  textAnchor="middle"
                  fill="var(--text-muted)"
                  fontSize={12}
                >
                  {step.title.split(' ').slice(2).join(' ')}
                </text>
                {i < steps.length - 1 && (
                  <g>
                    <line
                      x1={x + 168}
                      y1={64}
                      x2={x + 190}
                      y2={64}
                      stroke="var(--primary)"
                      strokeWidth={2.5}
                    />
                    <polygon
                      points={`${x + 190},58 ${x + 198},64 ${x + 190},70`}
                      fill="var(--primary)"
                    />
                  </g>
                )}
              </g>
            );
          })}
        </svg>

        <div className="grid-3" style={{ marginTop: '1rem' }}>
          {steps.map((step, i) => (
            <div key={step.title} style={{ padding: '0.5rem 0' }}>
              <strong>
                {i + 1}. {step.title}
              </strong>
              <p className="muted" style={{ margin: '0.2rem 0 0', fontSize: '0.9rem' }}>
                {step.desc}
              </p>
            </div>
          ))}
        </div>
      </section>

      <section className="card">
        <h2 style={{ marginTop: 0, fontSize: '1.15rem' }}>{en.howItWorks.tableTitle}</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>{en.howItWorks.colArea}</th>
                <th>{en.howItWorks.colAi}</th>
                <th>{en.howItWorks.colCode}</th>
              </tr>
            </thead>
            <tbody>
              {en.howItWorks.rows.map(([area, ai, code]) => (
                <tr key={area}>
                  <td>
                    <strong>{area}</strong>
                  </td>
                  <td>{ai}</td>
                  <td>{code}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}

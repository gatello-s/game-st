import type { ReactNode } from 'react';
import { Link } from 'react-router-dom';

interface Props {
  subtitle?: ReactNode;
  right?: ReactNode;
}

export function SiteHeader({ subtitle, right }: Props) {
  return (
    <header className="room-header">
      <div>
        <h1>
          <Link to="/" className="brand-link">
            Гострі язики
          </Link>
        </h1>
        {subtitle && <span className="muted">{subtitle}</span>}
      </div>
      <div className="header-right">
        <Link to="/" className="secondary tiny home-link">
          ← На головну
        </Link>
        {right}
      </div>
    </header>
  );
}

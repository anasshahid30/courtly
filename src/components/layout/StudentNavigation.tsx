import Link from 'next/link';

const links = [
  ['/dashboard#case-library', 'Case Library'],
  ['/history', 'Hearing History'],
  ['/progress', 'Progress'],
  ['/performance', 'Performance'],
  ['/certificates', 'Certificates'],
  ['/subscription', 'Subscription'],
  ['/profile', 'Profile & Settings'],
] as const;

export function StudentNavigation({ administrator = false }: { administrator?: boolean }) {
  return (
    <nav aria-label="Account navigation" className="flex flex-wrap gap-2 border-b border-border/60 pb-4">
      {links.map(([href, label]) => (
        <Link key={href} href={href} className="rounded-md border border-border/70 px-3 py-2 text-sm text-muted-foreground transition hover:border-primary/40 hover:text-foreground">
          {label}
        </Link>
      ))}
      {administrator && (
        <Link href="/admin" className="rounded-md border border-primary/30 bg-primary/5 px-3 py-2 text-sm font-medium text-primary">
          Administration
        </Link>
      )}
    </nav>
  );
}

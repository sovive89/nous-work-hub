import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = { title: 'NøüS Workspace', description: 'Orquestração de agentes' };
export default function Layout({children}: Readonly<{children: React.ReactNode}>) {
  return <html lang="pt-BR"><body>{children}</body></html>;
}

import type {Metadata} from 'next';
import {headers} from 'next/headers';
import Theme from '@/components/Theme';
export const metadata: Metadata = {title: 'Ledger ERP Lite', description: 'Sales, inventory and accounting in one workspace', robots: 'noindex, nofollow'};
export default async function RootLayout({children}: {children: React.ReactNode}) {
  await headers();
  return <html lang="en"><body><Theme/>{children}</body></html>;
}

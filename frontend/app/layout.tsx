import type { Metadata } from 'next';
import { Noto_Sans_Malayalam, Poppins } from 'next/font/google';
import './globals.css';
import { AppProvider } from '@/lib/app-context';

const poppins = Poppins({
  subsets: ['latin'],
  weight: ['400', '500', '600', '700'],
  variable: '--font-poppins',
});

const notoMalayalam = Noto_Sans_Malayalam({
  subsets: ['malayalam'],
  weight: ['400', '600'],
  variable: '--font-malayalam',
});

export const metadata: Metadata = {
  title: 'Sreerudra AI Receptionist & Leads',
  description: 'Multi-tenant AI Voice Receptionist and Hospital Lead CRM',
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${poppins.variable} ${notoMalayalam.variable}`}>
      <body className="antialiased">
        <AppProvider>{children}</AppProvider>
      </body>
    </html>
  );
}

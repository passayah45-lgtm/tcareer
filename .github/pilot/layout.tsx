import "./globals.css";
export const metadata = { title: "T-Career | Private pilot review", robots: "noindex,nofollow" };

export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en"><body>{children}</body></html>;
}

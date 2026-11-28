import type { Metadata, Viewport } from "next";
import Link from "next/link";
import { LogoApunta, LogoOblicua } from "@/components/Logo";
import { Sesion } from "@/components/Sesion";
import "./globals.css";

export const metadata: Metadata = {
  title: "Apuntá · Recorridos de aprendizaje con IA",
  description: "Cada materia con su recorrido, ejercicios y un tutor que responde solo con el material aprobado.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#14281d" };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es-AR">
      <body className="min-h-screen font-sans antialiased">
        <header className="bg-pizarra text-white">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
            <Link href="/" aria-label="Apuntá, inicio">
              <LogoApunta alto={28} blanco />
            </Link>
            <Sesion />
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
        <footer className="mx-auto flex max-w-6xl items-center gap-2 px-4 pb-8 text-xs text-stone-500">
          <span>Apuntá es un producto de</span>
          <LogoOblicua alto={13} />
        </footer>
      </body>
    </html>
  );
}

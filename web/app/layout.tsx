import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Tiza · Recorridos de aprendizaje con IA",
  description: "Cada materia con su recorrido, ejercicios y un tutor que responde solo con el material aprobado.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="es-AR">
      <body className="min-h-screen font-sans antialiased">
        <header className="bg-pizarra text-white">
          <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-3">
            <Link href="/" className="text-xl font-extrabold tracking-tight">
              Tiza
            </Link>
            <nav className="flex gap-4 text-sm text-green-100/80">
              <Link href="/docente" className="hover:text-white">
                Docente
              </Link>
              <Link href="/" className="hover:text-white">
                Estudiantes
              </Link>
            </nav>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-4 py-6">{children}</main>
      </body>
    </html>
  );
}

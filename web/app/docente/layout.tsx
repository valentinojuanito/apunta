import { AccesoDocente } from "@/components/AccesoDocente";

export default function DocenteLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <AccesoDocente>{children}</AccesoDocente>;
}

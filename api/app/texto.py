"""Utilidades de texto: normalización y búsqueda simple (BM25) sobre el material aprobado."""

import math
import re
import unicodedata
from collections import Counter

PALABRAS_VACIAS = set(
    "a al algo algun alguna como con cual cuales cuando de del desde donde el ella ellas ellos en entre era es esa "
    "ese eso esta este esto estos fue hay la las le les lo los mas me mi muy no nos o otra otro para pero por porque "
    "que se sea ser si sin sobre son su sus tambien te tiene tu un una uno unos y ya yo vos sos hace hacer puedo "
    "puede quiero sirve usar uso cuanto cuanta diferencia entonces".split()
)


def normalizar(texto: str) -> str:
    texto = unicodedata.normalize("NFKD", texto.lower())
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9_ ]+", " ", texto)


def _raiz(palabra: str) -> str:
    """Raíz muy simple para que «datos», «dato» y «datas» se parezcan."""
    for fin in ("aciones", "acion", "ones", "es", "s"):
        if palabra.endswith(fin) and len(palabra) - len(fin) >= 4:
            return palabra[: -len(fin)]
    return palabra


def terminos(texto: str) -> list[str]:
    return [_raiz(p) for p in normalizar(texto).split() if p not in PALABRAS_VACIAS and len(p) > 2]


FIN_DE_ORACION = re.compile(r"(?<=[.!?;:…])\s+")


def _juntar(trozos: list[str], maximo: int, union: str) -> list[str]:
    """Agrupa trozos seguidos mientras entren en `maximo` caracteres."""
    partes, actual = [], ""
    for t in trozos:
        if actual and len(actual) + len(union) + len(t) > maximo:
            partes.append(actual)
            actual = t
        else:
            actual = f"{actual}{union}{t}" if actual else t
    if actual:
        partes.append(actual)
    return partes


def _dividir(bloque: str, maximo: int) -> list[str]:
    """Un bloque más largo que `maximo` se corta por renglones; un renglón largo, por oraciones; y una oración
    larguísima, por palabras."""
    if len(bloque) <= maximo:
        return [bloque]
    for corte, union in ((re.compile(r"\n"), "\n"), (FIN_DE_ORACION, " "), (re.compile(r"\s+"), " ")):
        trozos = [t.rstrip() for t in corte.split(bloque) if t.strip()]
        if len(trozos) > 1:
            return _juntar([p for t in trozos for p in _dividir(t, maximo)], maximo, union)
    return [bloque[i:i + maximo] for i in range(0, len(bloque), maximo)]


def fragmentar(texto: str, maximo: int = 1200) -> list[str]:
    """Corta un texto en fragmentos de hasta `maximo` caracteres, respetando los párrafos. El texto de un PDF suele
    venir sin renglones en blanco: ese bloque se corta por renglones y, si hace falta, por oraciones."""
    parrafos = [p.strip() for p in re.split(r"\n\s*\n", texto) if p.strip()]
    return _juntar([parte for p in parrafos for parte in _dividir(p, maximo)], maximo, "\n\n")


class Buscador:
    """BM25 sobre fragmentos. Alcanza para un curso; para muchos cursos, pasar a embeddings."""

    def __init__(self, docs: list[dict], k1: float = 1.4, b: float = 0.75):
        self.docs = docs  # [{"texto", "leccion_id", "titulo"}]
        self.tf = [Counter(terminos(d["titulo"] + " " + d["texto"])) for d in docs]
        self.largos = [sum(tf.values()) for tf in self.tf]
        self.promedio = (sum(self.largos) / len(self.largos)) if self.largos else 1
        df: Counter[str] = Counter()
        for tf in self.tf:
            df.update(tf.keys())
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}
        self.k1, self.b = k1, b

    def buscar(self, consulta: str, cuantos: int = 3) -> list[tuple[float, dict]]:
        q = terminos(consulta)
        resultados = []
        for i, tf in enumerate(self.tf):
            puntaje = 0.0
            for t in q:
                if t in tf:
                    frec = tf[t]
                    puntaje += self.idf[t] * frec * (self.k1 + 1) / (
                        frec + self.k1 * (1 - self.b + self.b * self.largos[i] / self.promedio))
            if puntaje > 0:
                resultados.append((puntaje, self.docs[i]))
        resultados.sort(key=lambda x: x[0], reverse=True)
        return resultados[:cuantos]

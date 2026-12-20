"""Motore di regole: trasforma i dati del canale in una pagella, tre priorità e idee video.
Gratuito e locale. Ogni consiglio nasce da un dato, lo cita e mostra quanto è affidabile.

Il flusso parte da report.generate_report(); gli altri file scrivono ognuno una parte del report."""
from .common import GRADE_LABEL
from .export import to_markdown
from .report import generate_report

__all__ = ["GRADE_LABEL", "generate_report", "to_markdown"]

"""Uso da riga di comando: python cli.py @canale [numero_video] > strategia.md"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from advisor import to_markdown
from pipeline import analyze

load_dotenv(Path(__file__).parent / ".env")
res = analyze(os.environ["YOUTUBE_API_KEY"], sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 100,
              track=False,  # da riga di comando il canale non viene aggiunto allo storico
              log=lambda m: print(m.replace("**", ""), file=sys.stderr))
print(to_markdown(res["channel"], res["report"]))

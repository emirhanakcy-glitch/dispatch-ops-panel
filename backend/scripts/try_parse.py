"""SMS ayrıştırıcıyı terminalden dene:
    python -m scripts.try_parse "Şirket Kodu: INSA1 Plaka: 34 ABC 123 Alındığı Yer: Kadıköy Gidilen Yer: Pendik"
    python -m scripts.try_parse --no-ai "..."
"""
import asyncio
import json
import sys

from app.services.sms_parser import parse_sms

if __name__ == "__main__":
    args = sys.argv[1:]
    use_ai = None
    if args and args[0] == "--no-ai":
        use_ai, args = False, args[1:]
    text = " ".join(args) or sys.stdin.read()
    print(json.dumps(asyncio.run(parse_sms(text, use_ai=use_ai)).model_dump(), ensure_ascii=False, indent=2))

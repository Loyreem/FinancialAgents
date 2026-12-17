"""Build a local minute tape from Binance BTCUSDT daily archives and settlements."""
import csv
import gzip
import hashlib
import json
import sys
from datetime import datetime, timezone, timedelta
from io import TextIOWrapper
from pathlib import Path
from zipfile import ZipFile

TARGET = Path(__file__).parent / "data" / "btc.csv.gz"


def build(folder):
    record = json.loads((folder / "BTCUSDT-funding-settlements.json").read_text())
    rates = {int(x["fundingTime"]) // 60000: float(x["fundingRate"]) * float(x["markPrice"])
             for x in record if x["symbol"] == "BTCUSDT"}
    day = datetime(2026, 6, 20, tzinfo=timezone.utc)
    first_trade = int(datetime(2026, 7, 1, tzinfo=timezone.utc).timestamp()) // 60
    end = datetime(2026, 11, 1, tzinfo=timezone.utc)
    TARGET.parent.mkdir(exist_ok=True)
    temp = TARGET.with_suffix(".tmp")
    with gzip.open(temp, "wt", newline="", compresslevel=3) as out:
        writer = csv.writer(out)
        while day < end:
            path = folder / "klines" / "BTCUSDT" / "1m" / f"BTCUSDT-1m-{day:%Y-%m-%d}.zip"
            if hashlib.sha256(path.read_bytes()).hexdigest() != Path(str(path)+".CHECKSUM").read_text().split()[0]:
                raise ValueError(f"checksum mismatch {path}")
            with ZipFile(path) as archive, archive.open(archive.namelist()[0]) as stream:
                rows = list(csv.reader(TextIOWrapper(stream)))
            if rows[0][0] == "open_time":
                rows = rows[1:]
            if len(rows) != 1440:
                raise ValueError(f"incomplete {day}")
            for i,row in enumerate(rows):
                t = int(day.timestamp()) // 60 + i
                if int(row[0]) != t*60000:
                    raise ValueError(f"missing minute at {day} + {i}")
                if t >= first_trade and t % 480 == 0 and t not in rates:
                    raise ValueError(f"missing settlement {day} + {i}")
                writer.writerow([t, *row[1:5], rates.get(t, 0)])
            day += timedelta(days=1)
    temp.replace(TARGET)
    print("Local data ready:", TARGET)


if __name__ == "__main__":
    build(Path(sys.argv[1]))

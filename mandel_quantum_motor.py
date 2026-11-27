import sqlite3, json, random, math, pathlib, sys
from datetime import date, datetime, timedelta
from collections import Counter

DB = pathlib.Path(__file__).resolve().parent / "loto_ARSIV_ENTEGRASYON_TEST_20261123_144828.sqlite3"

GAMES = {
    "sayisal": {
        "table": "sayisal_archive", "main": "main_numbers_json",
        "extra": "extra_numbers_json", "count": 6, "maximum": 90,
        "extra_count": 2, "extra_max": 90, "days": {0, 2, 5}
    },
    "super": {
        "table": "super_archive", "main": "main_numbers_json",
        "extra": None, "count": 6, "maximum": 60,
        "extra_count": 0, "extra_max": 0, "days": {1, 3, 6}
    },
    "sans": {
        "table": "sans_archive", "main": "main_numbers_json",
        "extra": "extra_numbers_json", "count": 5, "maximum": 34,
        "extra_count": 1, "extra_max": 14, "days": {2, 6}
    },
    "on_numara": {
        "table": "on_numara_archive", "main": "numbers_json",
        "extra": None, "count": 10, "maximum": 80,
        "extra_count": 0, "extra_max": 0, "days": {0, 4}
    }
}

METHODS = ("STEFAN_MANDEL", "QUANTUM", "QUANTUM_MANDEL")
VERSION = "mandel-quantum-" + datetime.now().strftime("%Y%m%d-%H%M%S")

def decode(value):
    try:
        result = json.loads(value or "[]")
        return result if isinstance(result, list) else []
    except Exception:
        return []

def next_draw(days):
    today = date.today()
    for offset in range(1, 9):
        candidate = today + timedelta(days=offset)
        if candidate.weekday() in days:
            return candidate.isoformat()
    raise RuntimeError("Hedef cekilis tarihi hesaplanamadi.")

def weighted_pick(weights, count, rng):
    available = list(range(1, len(weights)))
    chosen = []
    for _ in range(min(count, len(available))):
        total = sum(max(0.00001, weights[n]) for n in available)
        point = rng.random() * total
        running = 0
        selected = available[-1]
        for n in available:
            running += max(0.00001, weights[n])
            if running >= point:
                selected = n
                break
        chosen.append(selected)
        available.remove(selected)
    return sorted(chosen)

def make_weights(history, maximum):
    # Tum gecmis + son 30 cekilis + zamana gore azalan agirlik.
    counts = [0.0] * (maximum + 1)
    recent = [0.0] * (maximum + 1)
    for age, row in enumerate(history):
        main = row["main"]
        time_weight = math.exp(-age / max(12.0, len(history) * 0.35))
        for n in main:
            if 1 <= n <= maximum:
                counts[n] += 1.0
                recent[n] += time_weight
    last30 = Counter()
    for row in history[:30]:
        last30.update(n for n in row["main"] if 1 <= n <= maximum)

    weights = [0.0] * (maximum + 1)
    for n in range(1, maximum + 1):
        weights[n] = (
            1.0
            + counts[n] * 0.35
            + recent[n] * 0.65
            + last30[n] * 0.20
        )
    return weights

def build_pool(weights, count, maximum, rng):
    pool_size = min(maximum, count + max(4, min(8, count // 2)))
    return weighted_pick(weights, pool_size, rng)

def covered_ticket(pool, count, weights, used_pairs, rng):
    best = None
    best_score = -1e30
    for _ in range(500):
        local = [0.0] * (max(pool) + 1)
        for n in pool:
            local[n] = weights[n]
        ticket = weighted_pick(local, count, rng)
        pairs = {
            (min(a, b), max(a, b))
            for i, a in enumerate(ticket)
            for b in ticket[i + 1:]
        }
        new_pairs = len(pairs - used_pairs)
        score = new_pairs + rng.random() * 0.001
        if score > best_score:
            best, best_score = ticket, score
        if new_pairs == len(pairs):
            break
    return best

def make_mandel_tickets(weights, count, maximum, rng):
    pool = build_pool(weights, count, maximum, rng)
    used_pairs = set()
    tickets = []
    for _ in range(2):
        ticket = covered_ticket(pool, count, weights, used_pairs, rng)
        tickets.append(ticket)
        used_pairs.update(
            (min(a, b), max(a, b))
            for i, a in enumerate(ticket)
            for b in ticket[i + 1:]
        )
    return tickets

def make_quantum_weights(base, history, maximum):
    # Klasik bilgisayarda calisan quantum-inspired olasiliksal agirliklandirma.
    # Gercek kuantum donanimi veya kuantum hesaplama iddiasi degildir.
    result = base[:]
    for n in range(1, maximum + 1):
        pair_signal = 0.0
        for row in history[:60]:
            if n in row["main"]:
                pair_signal += 0.015
        phase = math.sin(n * 1.61803398875 + len(history) * 0.137)
        result[n] *= max(0.15, 1.0 + pair_signal + 0.12 * phase)
    return result

def make_extra(history, cfg, rng):
    count = cfg["extra_count"]
    maximum = cfg["extra_max"]
    if not count:
        return []
    counts = [1.0] * (maximum + 1)
    for row in history:
        for n in row["extra"]:
            if isinstance(n, int) and 1 <= n <= maximum:
                counts[n] += 1
    return weighted_pick(counts, count, rng)

def load_history(con, game, cfg):
    table = cfg["table"]
    main_col = cfg["main"]
    extra_col = cfg["extra"]
    columns = {r[1] for r in con.execute(f'PRAGMA table_info("{table}")')}
    required = {"draw_date", main_col, "validation_status"}
    if not required.issubset(columns):
        raise RuntimeError(f"{table}: gerekli kolonlar eksik.")

    if "date_conflict" in columns:
        where = "validation_status IN ('ok','two_source_cross_checked') AND COALESCE(date_conflict,0)=0"
    else:
        where = "validation_status IN ('ok','two_source_cross_checked')"

    sql = f'SELECT draw_date, "{main_col}"'
    sql += f', "{extra_col}"' if extra_col else ""
    sql += f' FROM "{table}" WHERE {where} ORDER BY draw_date DESC'

    history = []
    seen = set()
    for row in con.execute(sql):
        draw_date = row[0]
        if not draw_date or draw_date in seen:
            continue
        main = decode(row[1])
        extra = decode(row[2]) if extra_col else []
        expected_history_count = 22 if game == "on_numara" else cfg["count"]
        if len(main) != expected_history_count:
            continue
        if len(set(main)) != len(main):
            continue
        if any(not isinstance(n, int) or n < 1 or n > cfg["maximum"] for n in main):
            continue
        if cfg["extra_count"] and len(extra) != cfg["extra_count"]:
            continue
        seen.add(draw_date)
        history.append({"date": draw_date, "main": main, "extra": extra})
    return history

def main():
    if not DB.exists():
        raise FileNotFoundError(DB)

    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys=ON")
    con.execute("PRAGMA busy_timeout=10000")

    expected = {
        "game", "target_draw_date", "ticket_no", "numbers_json",
        "extra_numbers_json", "generated_at", "model_version",
        "method", "seed", "training_count", "history_through_date"
    }
    actual = {r[1] for r in con.execute("PRAGMA table_info(archive_predictions)")}
    if not expected.issubset(actual):
        raise RuntimeError("archive_predictions kolon yapisi beklenenden farkli.")

    generated = 0
    report = []

    try:
        with con:
            for game, cfg in GAMES.items():
                history = load_history(con, game, cfg)
                if len(history) < 10:
                    raise RuntimeError(f"{game}: yeterli dogrulanmis arsiv yok ({len(history)}).")

                target = next_draw(cfg["days"])
                base = make_weights(history, cfg["maximum"])
                quantum = make_quantum_weights(base, history, cfg["maximum"])
                rng = random.Random(
                    int(datetime.now().timestamp() * 1000000) ^ sum(map(ord, game))
                )

                mandel = make_mandel_tickets(
                    base, cfg["count"], cfg["maximum"], rng
                )
                quantum_tickets = [
                    weighted_pick(quantum, cfg["count"], rng)
                    for _ in range(2)
                ]
                combined = make_mandel_tickets(
                    quantum, cfg["count"], cfg["maximum"], rng
                )

                groups = [
                    ("STEFAN_MANDEL", mandel),
                    ("QUANTUM", quantum_tickets),
                    ("QUANTUM_MANDEL", combined)
                ]

                ticket_no = 1
                for method, tickets in groups:
                    for numbers in tickets:
                        extras = make_extra(history, cfg, rng)
                        con.execute("""
                            INSERT INTO archive_predictions
                            (game,target_draw_date,ticket_no,numbers_json,
                             extra_numbers_json,generated_at,model_version,
                             method,seed,training_count,history_through_date)
                            VALUES (?,?,?,?,?,?,?,?,?,?,?)
                        """, (
                            game, target, ticket_no,
                            json.dumps(numbers, ensure_ascii=False),
                            json.dumps(extras, ensure_ascii=False),
                            datetime.now().isoformat(timespec="seconds"),
                            VERSION, method, rng.randrange(1, 2**31),
                            len(history), history[0]["date"]
                        ))
                        ticket_no += 1
                        generated += 1

                con.execute("""
                    INSERT INTO archive_model_versions
                    (game,version,created_at,parameters_json)
                    VALUES (?,?,?,?)
                """, (
                    game, VERSION, datetime.now().isoformat(timespec="seconds"),
                    json.dumps({
                        "methods": list(METHODS),
                        "tickets_per_method": 2,
                        "training_count": len(history),
                        "target_draw_date": target,
                        "note": "Mandel coverage heuristic and classical quantum-inspired weighting; no winning guarantee."
                    }, ensure_ascii=False)
                ))
                report.append((game, target, len(history)))

        check = con.execute("PRAGMA integrity_check").fetchone()[0]
        if check != "ok":
            raise RuntimeError("Veritabani butunluk kontrolu basarisiz: " + str(check))

        print("\nURETIM TAMAMLANDI")
        print("Model:", VERSION)
        print("Yeni kupon:", generated)
        for game, target, count in report:
            print(f"\n{game} | hedef {target} | egitim cekilisi {count}")
            rows = con.execute("""
                SELECT ticket_no,numbers_json,extra_numbers_json,method
                FROM archive_predictions
                WHERE game=? AND model_version=?
                ORDER BY ticket_no
            """, (game, VERSION)).fetchall()
            for row in rows:
                print(
                    f'{row["ticket_no"]:02} | {row["method"]:16} | '
                    f'{row["numbers_json"]} | Ek: {row["extra_numbers_json"]}'
                )
        print("\nVERITABANI:", check)
    finally:
        con.close()

if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("HATA:", repr(exc))
        sys.exit(1)

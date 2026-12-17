"""Programmation bilingue du samedi soir et du dimanche, sans cumul sur un week-end."""
from copy import deepcopy
from datetime import date, timedelta
import random
from history_protection import is_history_row_active



def validate_service_day_rotation(rows, history=()):
    """Contrôle chronologique individuel, sans modifier l'historique."""
    last = {}
    for row in sorted(history, key=lambda r: str(r.get("date", ""))):
        if not is_history_row_active(row):
            continue
        day = date.fromisoformat(row["date"])
        if day.weekday() not in (5, 6):
            continue
        for key in ("r1", "r2", "f_mon", "m_mon"):
            code = (row.get("codes") or {}).get(key)
            if code:
                last[code] = day.weekday()
    for row in sorted(rows, key=lambda r: r["date"]):
        day = date.fromisoformat(row["date"])
        if day.weekday() not in (5, 6):
            continue
        for key in ("r1", "r2", "f_mon", "m_mon"):
            code = (row.get("codes") or {}).get(key)
            if not code:
                continue
            if last.get(code) == day.weekday():
                raise ValueError(f"Rotation samedi/dimanche non respectée : {code}, {day.isoformat()}.")
            last[code] = day.weekday()
    return True


def validate_bilingual_rows(rows):
    """Refuse toute célébration incomplète avant son enregistrement."""
    weekend_languages = {}
    for row in rows:
        codes = row.get("codes") or {}
        required = ("r1", "r2", "f_mon", "m_mon")
        if any(not codes.get(key) for key in required):
            raise ValueError(f"Affectations incomplètes pour {row.get('date', '?')}.")
        if (codes["r1"].startswith("F") == codes["r2"].startswith("F")
                or not codes["f_mon"].startswith("F")
                or not codes["m_mon"].startswith("M")):
            raise ValueError(f"Langues des affectations incorrectes pour {row.get('date', '?')}.")
        weekend_key = row.get("liturgical_date")
        first_lang = "FR" if codes["r1"].startswith("F") else "MO"
        if weekend_key in weekend_languages and weekend_languages[weekend_key] != first_lang:
            raise ValueError(f"Ordre des langues incohérent pour le week-end du {weekend_key}.")
        weekend_languages[weekend_key] = first_lang
        if len({codes[key] for key in required}) != 4:
            raise ValueError(f"Intervenants en double pour {row.get('date', '?')}.")
        monitions = row.get("Monition + P.U.", "")
        expected_first = "FR" if codes["r1"].startswith("F") else "MO"
        expected_second = "MO" if expected_first == "FR" else "FR"
        # Les lignes peuvent être séparées par un saut réel ou par le texte \\n.
        normalized_monitions = monitions.replace(chr(92) + "n", chr(10))
        lines = normalized_monitions.splitlines()
        if (len(lines) != 2 or not lines[0].startswith(expected_first + " : ")
                or not lines[1].startswith(expected_second + " : ")):
            raise ValueError("Ordre des monitions différent des lectures.")
        if not ("FR : " in monitions and "MO : " in monitions):
            raise ValueError(f"Monitions bilingues manquantes pour {row.get('date', '?')}.")
        if row.get("Annonces") or codes.get("f_ann") or codes.get("m_ann"):
            raise ValueError(f"Annonces non autorisées pour {row.get('date', '?')}.")
    return True

def weekend_dates(sundays, year, month):
    dates = []
    for sunday in sundays(year, month):
        dates.extend([sunday - timedelta(days=1), sunday])
    return dates


def generate_bilingual_weekends(state, year, month, refs, seed, sundays,
                                normalize_state, programmable_codes, assign):
    """Retourne (lignes, état simulé). Ne sauvegarde ni ne publie rien."""
    working = normalize_state(deepcopy(state))
    dates = weekend_dates(sundays, year, month)
    existing = {row.get("date") for row in working.get("history", []) if is_history_row_active(row)}
    if existing.intersection(d.isoformat() for d in dates):
        raise ValueError("Une célébration de cette période est déjà publiée.")
    prior = [row for row in working.get("history", [])
             if is_history_row_active(row) and str(row.get("date", "")) < dates[0].isoformat()]
    last_day = {}
    for row in sorted(prior, key=lambda r: r["date"]):
        day = date.fromisoformat(row["date"])
        if day.weekday() in (5, 6):
            for key in ("r1", "r2", "f_mon", "m_mon"):
                code = (row.get("codes") or {}).get(key)
                if code:
                    last_day[code] = day.weekday()
    rng = random.Random(seed + year * 100 + month)
    rows = []
    previous_pairs = {frozenset(pair) for pair in working.get("reading_pairs", []) if len(pair) == 2}
    # Continue alternation from the latest active published weekend, even across years.
    active_previous = [
        row for row in working.get("history", [])
        if is_history_row_active(row)
        and str(row.get("liturgical_date", "")) < dates[0].isoformat()
        and (row.get("codes") or {}).get("r1")
    ]
    if active_previous:
        last = max(active_previous, key=lambda row: str(row.get("liturgical_date", "")))
        last_first = "FR" if last["codes"]["r1"].startswith("F") else "MO"
        working["next_first_language"] = "MO" if last_first == "FR" else "FR"
    for sunday in sundays(year, month):
        first = working.get("next_first_language", "FR")
        used_weekend = set()
        reference = refs.get(sunday.isoformat(), {})
        if not reference.get("r1") or not reference.get("ev"):
            raise ValueError(f"Références bibliques incomplètes pour {sunday.isoformat()}.")
        for service_day, label in ((sunday - timedelta(days=1), "Samedi soir"),
                                   (sunday, "Dimanche")):
            available = {}
            for lang in ("FR", "MO"):
                available[lang] = [
                    c for c in programmable_codes(working, lang, sunday)
                    if c not in used_weekend
                    and last_day.get(c) != service_day.weekday()
                ]
                if len(available[lang]) < 2:
                    raise ValueError(
                        f"Effectif insuffisant pour {label} du {service_day.isoformat()} "
                        f"({lang}). Éviter un doublon exige au moins quatre personnes "
                        "par langue sur le week-end."
                    )
            chosen = {}
            for lang in ("FR", "MO"):
                readers = [c for c in available[lang]
                           if working["people"][c].get("next_role") in (None, "LECTURE")]
                if not readers:
                    raise ValueError(f"Aucun lecteur {lang} compatible avec l'alternance.")
                other_lang = "MO" if lang == "FR" else "FR"
                partner = chosen.get(other_lang + "_read")
                readers.sort(key=lambda c: (
                    int(partner is not None and frozenset((c, partner)) in previous_pairs),
                    working["people"][c].get("reading_count", 0),
                    working["people"][c].get("last_service") or "", rng.random()))
                chosen[lang + "_read"] = readers[0]
                available[lang].remove(readers[0])
                monitions = [c for c in available[lang]
                             if working["people"][c].get("next_role") in (None, "MONITION")]
                if not monitions:
                    raise ValueError(f"Aucune monition {lang} compatible avec l'alternance.")
                monitions.sort(key=lambda c: (
                    working["people"][c].get("monition_count", 0),
                    working["people"][c].get("last_service") or "", rng.random()))
                chosen[lang + "_mon"] = monitions[0]
                available[lang].remove(monitions[0])
            r1, r2 = (chosen["FR_read"], chosen["MO_read"]) if first == "FR" else (
                chosen["MO_read"], chosen["FR_read"])
            codes = {
                "r1": r1, "r2": r2, "f_mon": chosen["FR_mon"],
                "m_mon": chosen["MO_mon"],
            }
            names = working["names"]
            row = {
                "date": service_day.isoformat(),
                "Dimanche": service_day.strftime("%d/%m/%Y"),
                "celebration": label,
                "liturgical_date": sunday.isoformat(),
                "Références": f"1re : {reference['r1']}\\n2e : {reference.get('r2', '')}\\nÉv. : {reference['ev']}",
                "Lecteurs": f"1re ({first}) : {names[r1]}\\n2e ({'MO' if first == 'FR' else 'FR'}) : {names[r2]}",
                "Monition + P.U.": (f"FR : {names[codes['f_mon']]}\\nMO : {names[codes['m_mon']]}"
                                     if first == "FR" else
                                     f"MO : {names[codes['m_mon']]}\\nFR : {names[codes['f_mon']]}"),

                "Source références": reference.get("source", ""),
                "Source URL": reference.get("source_url", ""),
                "codes": codes,
            }
            rows.append(row)
            used_weekend.update(codes.values())
            for code in codes.values():
                last_day[code] = service_day.weekday()
            for role in ("r1", "r2"):
                assign(working, codes[role], "LECTURE", service_day)
            for role in ("f_mon", "m_mon"):
                assign(working, codes[role], "MONITION", service_day)
            working["reading_pairs"].append([chosen["FR_read"], chosen["MO_read"]])
            previous_pairs.add(frozenset((chosen["FR_read"], chosen["MO_read"])))
            working["monition_pairs"].append([codes["f_mon"], codes["m_mon"]])
        working["next_first_language"] = "MO" if first == "FR" else "FR"
    validate_bilingual_rows(rows)
    validate_service_day_rotation(rows, prior)
    working["history"].extend(deepcopy(rows))
    return rows, working

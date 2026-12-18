"""Programmation bilingue du samedi soir et du dimanche, sans cumul sur un week-end."""
from copy import deepcopy
from datetime import date, timedelta
import random
from history_protection import is_history_row_active



def transition_exception(before, after):
    """Exception unique autorisée : premier passage de janvier 2027."""
    return before < date(2027, 1, 1) and date(2027, 1, 1) <= after < date(2027, 2, 1)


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
                last[code] = day
    for row in sorted(rows, key=lambda r: r["date"]):
        day = date.fromisoformat(row["date"])
        if day.weekday() not in (5, 6):
            continue
        for key in ("r1", "r2", "f_mon", "m_mon"):
            code = (row.get("codes") or {}).get(key)
            if not code:
                continue
            if code in last and last[code].weekday() == day.weekday() and not transition_exception(last[code], day):
                raise ValueError(f"Rotation samedi/dimanche non respectée : {code}, {day.isoformat()}.")
            last[code] = day
    return True


def rotation_violations(history):
    """Identifie les transitions invalides dans les lignes actives."""
    last = {}
    violations = set()
    for row in sorted(history, key=lambda r: str(r.get("date", ""))):
        if not is_history_row_active(row):
            continue
        try:
            day = date.fromisoformat(row["date"])
        except (KeyError, ValueError, TypeError):
            continue
        if day.weekday() not in (5, 6):
            continue
        for key in ("r1", "r2", "f_mon", "m_mon"):
            code = (row.get("codes") or {}).get(key)
            if not code:
                continue
            if code in last and last[code].weekday() == day.weekday() and not transition_exception(last[code], day):
                violations.add((code, last[code].isoformat(), day.isoformat()))
            last[code] = day
    return violations


def validate_rotation_change(previous, proposed):
    """Bloque les nouvelles violations sans réécrire les anciennes."""
    new = rotation_violations(proposed) - rotation_violations(previous)
    if new:
        code, before, after = sorted(new)[0]
        raise ValueError(f"Rotation samedi/dimanche : {code}, {before} puis {after}.")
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

def validate_month_rotation(rows, history, expected_dates=None, state=None, programmable_codes=None):
    """Contrôle indépendant avant publication ou export d'un mois complet."""
    rows = sorted(rows, key=lambda r: r["date"])
    validate_bilingual_rows(rows)
    if not rows:
        raise ValueError("Programme vide.")
    dates = [r["date"] for r in rows]
    if len(set(dates)) != len(dates) or (expected_dates is not None and set(dates) != set(expected_dates)):
        raise ValueError("Célébrations manquantes ou en double.")
    prior = [r for r in history if is_history_row_active(r) and r.get("date", "") < dates[0]]
    validate_service_day_rotation(rows, prior)
    last_role = {}
    used = {}
    language = {}
    for row in sorted(prior, key=lambda r: r["date"]) + rows:
        current = row in rows
        day = date.fromisoformat(row["date"])
        weekend = (day + timedelta(days=1) if day.weekday() == 5 else day).isoformat()
        if current:
            first = row["codes"]["r1"][0]
            if weekend in language and language[weekend] != first:
                raise ValueError("Ordre des langues incohérent.")
            language[weekend] = first
        for key in ("r1", "r2", "f_mon", "m_mon"):
            code = (row.get("codes") or {}).get(key)
            if not code:
                continue
            role = "LECTURE" if key in ("r1", "r2") else "MONITION"
            if current:
                if last_role.get(code) == role:
                    raise ValueError(f"Rotation des fonctions : {code}, {day}.")
                if code in used.setdefault(weekend, set()):
                    raise ValueError(f"Cumul sur le week-end : {code}, {weekend}.")
                used[weekend].add(code)
                if state is not None and programmable_codes is not None:
                    lang = "FR" if code.startswith("F") else "MO"
                    if code not in programmable_codes(state, lang, day):
                        raise ValueError(f"Membre non programmable : {code}, {day}.")
            last_role[code] = role
    firsts = [language[k] for k in sorted(language)]
    if any(a == b for a, b in zip(firsts, firsts[1:])):
        raise ValueError("Alternance des langues entre weekends non respectée.")
    return True


def weekend_dates(sundays, year, month):
    dates = []
    for sunday in sundays(year, month):
        dates.extend([sunday - timedelta(days=1), sunday])
    return dates


def plan_language(state, lang, dates, programmable_codes, last_day, rng, partner_plan=None):
    """Recherche avec retour arrière, sans relâcher les contraintes."""
    from itertools import product
    from functools import lru_cache
    pools = [tuple(programmable_codes(state, lang, d)) for d in dates]
    codes = sorted(set(c for pool in pools for c in pool))
    index = {c: i for i, c in enumerate(codes)}
    initial = tuple((last_day.get(c, -1), state["people"][c].get("next_role") or "",
                     state["people"][c].get("reading_count", 0) + state["people"][c].get("monition_count", 0),
                     state["people"][c].get("last_service") or "") for c in codes)
    tie = {c: rng.random() for c in codes}
    historical_pairs = [
        {frozenset(p) for p in state.get(key, []) if len(p) == 2}
        for key in ("reading_pairs", "monition_pairs")
    ]
    visits = 0
    deepest = [-1, '']

    @lru_cache(maxsize=100000)
    def search(i, status, used):
        nonlocal visits
        visits += 1
        if visits > 100000:
            raise ValueError(f"Recherche de rotation {lang} : limite atteinte, aucune publication.")
        if i == len(dates):
            return ()
        day = dates[i]
        if day.weekday() == 5:
            used = ()
        def candidates(role):
            return sorted((c for c in pools[i] if c not in used
                           and status[index[c]][0] != day.weekday()
                           and status[index[c]][1] in ("", role)),
                          key=lambda c: (status[index[c]][2], status[index[c]][3], tie[c]))
        readers, monitions = candidates("LECTURE"), candidates("MONITION")
        if not any(r != m for r in readers for m in monitions):
            if i > deepest[0]:
                def describe(role, available):
                    names = state.get("names", {})
                    roster = state.get("roster", {}).get(lang, codes)
                    excluded = [names.get(c, c) for c in roster if c not in pools[i]]
                    return (f"{role} : candidats compatibles = "
                            + (", ".join(names.get(c, c) for c in available) or "aucun")
                            + "; hors vivier programmable = "
                            + (", ".join(excluded) or "aucun"))
                deepest[:] = [i, f"{day.strftime('%d/%m/%Y')} ({'samedi' if day.weekday() == 5 else 'dimanche'}) : "
                              + describe("Lecture", readers) + " | "
                              + describe("Monition + P.U.", monitions)]
        pairs = [(r, m) for r, m in product(readers, monitions) if r != m]
        if partner_plan is not None:
            partners = partner_plan[day]
            pairs.sort(key=lambda pair: (
                sum(frozenset((c, partner)) in historical_pairs[k]
                    for k, (c, partner) in enumerate(zip(pair, partners))),
                sum(status[index[c]][2] for c in pair),
            ))
        for reader, monition in pairs:
            if reader == monition:
                continue
            updated = list(status)
            for c, next_role in ((reader, "MONITION"), (monition, "LECTURE")):
                updated[index[c]] = (day.weekday(), next_role, status[index[c]][2]+1, day.isoformat())
            tail = search(i+1, tuple(updated), tuple(sorted(set(used) | {reader, monition})))
            if tail is not None:
                return ((reader, monition),) + tail
        return None
    result = search(0, initial, ())
    if result is None:
        raise ValueError(f"Rotation stricte impossible pour {lang}. Blocage rencontré : {deepest[1]}. Vérifiez les présences, disponibilités et dernières affectations ; aucune dérogation automatique.")
    return dict(zip(dates, result))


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
    if (year, month) == (2027, 1):
        last_day.clear()  # Exception initiale autorisée, rôles conservés.
    rng = random.Random(seed + year * 100 + month)
    plans = {}
    plans["FR"] = plan_language(working, "FR", dates, programmable_codes, last_day, rng)
    plans["MO"] = plan_language(working, "MO", dates, programmable_codes, last_day, rng,
                                partner_plan=plans["FR"])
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
            chosen = {}
            for lang in ("FR", "MO"):
                chosen[lang + "_read"], chosen[lang + "_mon"] = plans[lang][service_day]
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
    validate_month_rotation(rows, prior, [d.isoformat() for d in dates], state, programmable_codes)
    working["history"].extend(deepcopy(rows))
    return rows, working
